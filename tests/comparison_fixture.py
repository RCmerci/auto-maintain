"""Render real, private comparison fixtures with the worker CLI."""

import hashlib
import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

RENDER = Path(__file__).resolve().parents[1] / "skills/before-after/scripts/compare.py"


def uv_env():
    cache = subprocess.check_output(["uv", "cache", "dir"], text=True).strip()
    return dict(UV_CACHE_DIR=cache, UV_OFFLINE="1")


@lru_cache(None)
def rendered(case, task, cycle, suffix):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        inputs = []
        for color in (["red", "blue", "green", "yellow"] if suffix == ".webp" else ["red", "blue"]):
            path = folder / (color + (".mp4" if suffix == ".mp4" else ".png"))
            flags = ["-c:v", "libx264"] if suffix == ".mp4" else ["-frames:v", "1"]
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                            f"color={color}:s=320x180:r=30:d=0.6", *flags, path], check=True)
            inputs.append(path)
        subprocess.run(["uv", "run", "--offline", "--no-project", RENDER, *inputs,
                        "--context", "demo", cycle, task, case, "--title", case,
                        "-o", folder / (case + suffix)], check=True, stdout=subprocess.PIPE)
        return {p.name: p.read_bytes() for p in folder.iterdir()}


def comparison(root, case, task, cycle="01", suffix=".png"):
    for name, data in rendered(case, task, cycle, suffix).items():
        (root / name).write_bytes(data)
    raw = (root / (case + suffix + ".json")).read_bytes()
    return dict(directory=str(root), receipt=json.loads(raw)), hashlib.sha256(raw).hexdigest()
