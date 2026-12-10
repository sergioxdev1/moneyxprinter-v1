"""Run the Money X Printer pipeline with an optional reviewed Spanish narration."""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "Backend"))

import requests
from dotenv import load_dotenv


def main() -> None:
    parser = argparse.ArgumentParser(description="Generar un video con Money X Printer")
    parser.add_argument("--tema", required=True)
    parser.add_argument("--guion", type=Path, help="Guion revisado UTF-8; sin él se usa Ollama")
    parser.add_argument("--salida", default="video.mp4", help="Nombre del MP4 dentro de output/")
    parser.add_argument("--modo", choices=["illustrated", "images", "stock"], default="illustrated")
    parser.add_argument("--escenas", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--subtitulos", choices=["minimal", "none", "classic"], default="minimal")
    parser.add_argument("--storyboard", type=Path, help="JSON opcional con una lista prompts")
    args = parser.parse_args()
    narration_path = args.guion.resolve() if args.guion else None
    storyboard_path = args.storyboard.resolve() if args.storyboard else None
    output_dir = REPO / "output"
    destination = (output_dir / args.salida).resolve()
    if destination.parent != output_dir.resolve() or destination.suffix.lower() != ".mp4":
        parser.error("La salida debe ser un nombre MP4 dentro de output/.")
    load_dotenv(REPO / ".env")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
    owned_server = None
    log_file = None
    try:
        try:
            response = requests.get(f"{base_url}/api/tags", timeout=3)
            response.raise_for_status()
        except requests.RequestException:
            if base_url not in {"http://localhost:11434", "http://127.0.0.1:11434"}:
                raise RuntimeError("Inicia el servidor Ollama indicado en .env.")
            binary = shutil.which("ollama")
            if not binary:
                raise RuntimeError("Instala Ollama desde su web oficial y ejecuta ollama serve.")
            runtime = REPO / "runtime"
            runtime.mkdir(exist_ok=True)
            log_file = (runtime / "ollama.log").open("ab")
            environment = os.environ.copy()
            environment["OLLAMA_HOST"] = "127.0.0.1:11434"
            owned_server = subprocess.Popen(
                [binary, "serve"], env=environment, stdout=log_file, stderr=log_file,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            for _ in range(60):
                try:
                    response = requests.get(f"{base_url}/api/tags", timeout=1)
                    response.raise_for_status()
                    break
                except requests.RequestException:
                    time.sleep(0.5)
            else:
                raise RuntimeError("Ollama no arrancó; revisa runtime/ollama.log.")
        if model not in {item["name"] for item in response.json().get("models", [])}:
            raise RuntimeError(f"Instala el modelo con: ollama pull {model}")
        os.chdir(REPO)
        from pipeline import run_generation_pipeline
        from utils import SUBTITLES_DIR, TEMP_DIR, check_env_vars
        os.environ["VISUAL_MODE"] = args.modo
        check_env_vars()
        output_dir.mkdir(exist_ok=True)
        TEMP_DIR.mkdir(exist_ok=True)
        SUBTITLES_DIR.mkdir(exist_ok=True)
        payload = {
            "videoSubject": args.tema, "aiModel": model, "voice": "es_mx_002",
            "paragraphNumber": 1, "threads": 4, "subtitlesPosition": "center,bottom",
            "color": "#F4FF39", "customPrompt": "Escribe un guion breve en español neutro, en un único párrafo, sin títulos.",
            "useMusic": False, "automateYoutubeUpload": False,
            "visualMode": args.modo, "sceneCount": args.escenas, "captionStyle": args.subtitulos,
        }
        if storyboard_path:
            import json
            payload["scenePrompts"] = json.loads(storyboard_path.read_text(encoding="utf-8"))["prompts"]
        if narration_path:
            payload["scriptText"] = narration_path.read_text(encoding="utf-8-sig").strip()
            if not payload["scriptText"]:
                raise RuntimeError("El archivo de guion está vacío.")
        result = run_generation_pipeline(payload, is_cancelled=lambda: False, on_log=None)
        shutil.copy2(REPO / result, destination)
        print(f"VIDEO: {destination}")
    finally:
        if owned_server is not None:
            owned_server.terminate()
            try:
                owned_server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                owned_server.kill()
        if log_file is not None:
            log_file.close()


if __name__ == "__main__":
    main()
