"""Local-only ComfyUI image generation and illustrated scene rendering."""
import json
import math
import os
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import imageio_ffmpeg
import requests
from PIL import Image

from utils import PROJECT_ROOT, TEMP_DIR

STYLE = (
    "modern flat 2D editorial illustration, minimalist cartoon, clean geometric shapes, flat shading, "
    "simple composition, dark navy background, muted purple and teal, small pink and yellow accents"
)
NEGATIVE = "text, letters, words, watermark, logo, subtitles, infographic, chart, photograph, photorealistic, 3d render, busy background, cluttered, neon, blurry, malformed, extra fingers"


class VisualsCancelled(Exception):
    pass


class ComfyUIClient:
    def __init__(self, base_url: str | None = None, session=None):
        self.base_url = (base_url or os.getenv("COMFYUI_BASE_URL", "http://127.0.0.1:8188")).rstrip("/")
        url = urlparse(self.base_url)
        if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"} or url.username or url.password:
            raise ValueError("ComfyUI debe ejecutarse en una dirección HTTP local, sin credenciales.")
        self.session = session or requests.Session()

    def checkpoints(self) -> list[str]:
        try:
            response = self.session.get(f"{self.base_url}/object_info/CheckpointLoaderSimple", timeout=5)
            response.raise_for_status()
            return response.json()["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        except (requests.RequestException, KeyError, TypeError) as err:
            raise RuntimeError("Abre ComfyUI local para generar las ilustraciones.") from err

    def generate(self, prompt: str, destination: Path, checkpoint: str, seed: int,
                 is_cancelled=None, timeout: float = 600) -> Path:
        graph = {
            "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": f"{prompt}, {STYLE}", "clip": ["1", 1]}},
            "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["1", 1]}},
            "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 512, "height": 768, "batch_size": 1}},
            "5": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 24, "cfg": 7,
                  "sampler_name": "euler", "scheduler": "normal", "denoise": 1,
                  "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
            "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
            "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": f"moneyx/{uuid4().hex}", "images": ["6", 0]}},
        }
        response = self.session.post(f"{self.base_url}/prompt", json={"prompt": graph}, timeout=30)
        response.raise_for_status()
        prompt_id = response.json().get("prompt_id")
        if not prompt_id:
            raise RuntimeError("ComfyUI rechazó el flujo de ilustración.")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if is_cancelled and is_cancelled():
                # Remove only our pending job; never interrupt another user's workflow.
                self.session.post(f"{self.base_url}/queue", json={"delete": [prompt_id]}, timeout=5)
                raise VisualsCancelled("Generación de imágenes cancelada; una imagen ya en ejecución puede terminar en ComfyUI.")
            result = self.session.get(f"{self.base_url}/history/{prompt_id}", timeout=10)
            result.raise_for_status()
            item = result.json().get(prompt_id)
            if item:
                if item.get("status", {}).get("status_str") == "error":
                    raise RuntimeError("ComfyUI no pudo generar la imagen. Revisa su registro local.")
                images = item.get("outputs", {}).get("7", {}).get("images", [])
                if images:
                    media = self.session.get(f"{self.base_url}/view", params=images[0], timeout=30)
                    media.raise_for_status()
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(media.content)
                    with Image.open(destination) as image:
                        image.verify()
                    return destination
                if item.get("status", {}).get("completed"):
                    raise RuntimeError("ComfyUI terminó sin devolver una imagen.")
            time.sleep(0.5)
        raise TimeoutError("ComfyUI superó el tiempo máximo para una escena.")


def plan_prompts(script: str, topic: str, ai_model: str, count: int) -> list[str]:
    from gpt import generate_response
    instruction = (
        f"Return ONLY a JSON array of exactly {count} short English visual prompts for a video. "
        "Each prompt describes a different concrete scene with objects or actions matching the narration, in order. "
        "Use one main subject per scene and at most two simple props on a plain background. "
        "Use a friendly robot for AI, a calendar for scheduling, a suitcase for travel, and a human approval gesture for consent. "
        "Avoid groups, collages, crowded offices and abstract business meetings. Keep each prompt under 35 words. "
        "Never ask for text, labels, slides, charts or UI screenshots. Do not include the narration in the image. "
        f"Topic: {topic}\nNarration: {script}"
    )
    result = generate_response(instruction, ai_model)
    match = re.search(r"\[[\s\S]*\]", result)
    try:
        prompts = json.loads(match.group() if match else result)
    except (json.JSONDecodeError, AttributeError) as err:
        raise RuntimeError("La IA no devolvió un storyboard válido. Prueba un guion más breve.") from err
    if not isinstance(prompts, list) or len(prompts) != count or not all(isinstance(p, str) and p.strip() for p in prompts):
        raise RuntimeError("El storyboard debe contener una descripción por escena.")
    return [p.strip()[:700] for p in prompts]


def create_illustrations(prompts: list[str], is_cancelled, emit) -> list[str]:
    if not 1 <= len(prompts) <= 8:
        raise ValueError("Usa entre una y ocho escenas.")
    client = ComfyUIClient()
    available = client.checkpoints()
    checkpoint = os.getenv("COMFYUI_CHECKPOINT", "").strip() or (available[0] if available else "")
    if checkpoint not in available:
        raise RuntimeError("Instala un checkpoint de Stable Diffusion en ComfyUI y selecciónalo en .env.")
    directory = PROJECT_ROOT / "images" / uuid4().hex
    paths = []
    for index, prompt in enumerate(prompts):
        emit(f"Ilustrando escena {index + 1} de {len(prompts)} en tu equipo…", "info")
        path = client.generate(prompt, directory / f"scene_{index + 1:02d}.png", checkpoint,
                               seed=42000 + index, is_cancelled=is_cancelled)
        paths.append(str(path))
    (directory / "storyboard.json").write_text(json.dumps({"prompts": prompts}, ensure_ascii=False, indent=2), encoding="utf-8")
    return paths


def render_image_sequence(paths: list[str], duration: float, threads: int = 2,
                          is_cancelled=None, size: tuple[int, int] = (1080, 1920)) -> str:
    if not paths or not math.isfinite(duration) or duration <= 0:
        raise ValueError("Se necesitan imágenes y una duración positiva.")
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    width, height = size
    per_scene = duration / len(paths)
    clips = []
    for index, path in enumerate(paths):
        if is_cancelled and is_cancelled():
            raise VisualsCancelled("Montaje cancelado.")
        with Image.open(path) as image:
            image.verify()
        frames = math.ceil(per_scene * 30)
        clip = TEMP_DIR / f"{uuid4().hex}.mp4"
        direction = "iw/2-iw/zoom/2" if index % 2 == 0 else "(iw-iw/zoom)*0.35"
        filters = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
            f"zoompan=z='1+0.045*on/{frames}':x='{direction}':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps=30,format=yuv420p"
        )
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-i", str(path),
                        "-vf", filters, "-frames:v", str(frames), "-c:v", "libx264", "-preset", "fast",
                        "-threads", str(threads), "-an", str(clip)], check=True, capture_output=True)
        clips.append(clip)
    listing = TEMP_DIR / f"{uuid4().hex}.txt"
    # Absolute paths also work when a sandbox directory contains a URL fragment (#).
    # Escape apostrophes for the concat demuxer's token parser, not a command shell.
    entries = ["file '" + p.as_posix().replace("'", "'\\''") + "'\n" for p in clips]
    listing.write_text("".join(entries), encoding="utf-8")
    output = TEMP_DIR / f"{uuid4().hex}.mp4"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-c", "copy", "-t", str(duration), str(output)], check=True, capture_output=True)
    return str(output)
