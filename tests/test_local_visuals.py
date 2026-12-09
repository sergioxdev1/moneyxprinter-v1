import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from moviepy import VideoFileClip

import local_visuals


class Reply:
    def __init__(self, data=None, content=b""):
        self.data = data
        self.content = content

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class LocalServer:
    def __init__(self, failure=False):
        self.calls = []
        self.failure = failure

    def post(self, url, json, timeout):
        self.calls.append((url, json))
        return Reply({"prompt_id": "owned-job"})

    def get(self, url, timeout, params=None):
        if "/object_info/" in url:
            return Reply({"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["local.safetensors"]]}}}})
        if "/history/" in url:
            if self.failure:
                return Reply({"owned-job": {"status": {"status_str": "error"}}})
            return Reply({"owned-job": {"outputs": {"7": {"images": [{"filename": "scene.png", "type": "output", "subfolder": "moneyx"}]}}}})
        image = io.BytesIO()
        Image.new("RGB", (32, 48), "purple").save(image, format="PNG")
        return Reply(content=image.getvalue())


@pytest.mark.parametrize("url", ["https://example.com", "http://example.com", "http://user:secret@localhost:8188"])
def test_local_mode_never_connects_to_cloud_provider(url):
    with pytest.raises(ValueError, match="local"):
        local_visuals.ComfyUIClient(url)


def test_comfyui_contract_downloads_verified_image(tmp_path: Path):
    server = LocalServer()
    client = local_visuals.ComfyUIClient(session=server)
    assert client.checkpoints() == ["local.safetensors"]
    path = client.generate("A robot helping a person", tmp_path / "scene.png", "local.safetensors", 1)
    with Image.open(path) as image:
        assert image.size == (32, 48)
    graph = server.calls[0][1]["prompt"]
    assert {node["class_type"] for node in graph.values()} == {
        "CheckpointLoaderSimple", "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage"
    }


def test_comfyui_failure_does_not_report_success(tmp_path: Path):
    client = local_visuals.ComfyUIClient(session=LocalServer(failure=True))
    with pytest.raises(RuntimeError, match="no pudo"):
        client.generate("A robot", tmp_path / "scene.png", "local.safetensors", 1)
    assert not (tmp_path / "scene.png").exists()


def test_cancellation_only_deletes_its_own_pending_job(tmp_path: Path):
    server = LocalServer()
    client = local_visuals.ComfyUIClient(session=server)
    with pytest.raises(local_visuals.VisualsCancelled):
        client.generate("A robot", tmp_path / "scene.png", "local.safetensors", 1, is_cancelled=lambda: True)
    assert server.calls[-1][0].endswith("/queue")
    assert server.calls[-1][1] == {"delete": ["owned-job"]}
    assert not any(url.endswith("/interrupt") for url, _ in server.calls)


def test_scene_render_preserves_order_duration_and_portrait_frame(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(local_visuals, "TEMP_DIR", tmp_path / "render's")
    sources = []
    for index, color in enumerate(("red", "blue")):
        path = tmp_path / f"{index}.png"
        Image.new("RGB", (128, 160), color).save(path)
        sources.append(str(path))
    output = local_visuals.render_image_sequence(sources, 1.2, size=(90, 160))
    with VideoFileClip(output) as clip:
        assert clip.size == [90, 160]
        assert abs(clip.duration - 1.2) < .05
        first = np.mean(clip.get_frame(.15), axis=(0, 1))
        last = np.mean(clip.get_frame(1.0), axis=(0, 1))
        assert first[0] > first[2] + 100
        assert last[2] > last[0] + 100
