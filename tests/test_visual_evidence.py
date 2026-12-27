"""Offline checks of worker rendering, evidence identity and rendered PRs."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from comparison_fixture import RENDER, comparison


class RenderTests(unittest.TestCase):
    def test_verify_rejects_replaced_inputs_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for ext in (".png", ".mp4", ".webp"):
                info, _ = comparison(root, "search", "observer", suffix=ext)
                receipt = root / ("search" + ext + ".json")
                cmd = ["uv", "run", "--offline", "--no-project", RENDER, "--verify", receipt]
                self.assertEqual(json.loads(subprocess.check_output(cmd)), info["receipt"])
                for item in [*info["receipt"]["inputs"], info["receipt"]["output"]]:
                    path = root / item["name"]
                    original = path.read_bytes()
                    path.write_bytes(b"\x89PNG\r\n\x1a\n")
                    self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
                    path.write_bytes(original)

    def test_recording_timing_is_bound_to_the_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            comparison(root, "timing", "observer", suffix=".mp4")
            receipt = root / "timing.mp4.json"
            saved = json.loads(receipt.read_bytes())
            saved["duration"] -= .05
            receipt.write_text(json.dumps(saved))
            cmd = ["uv", "run", "--offline", "--no-project", RENDER, "--verify", receipt]
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
