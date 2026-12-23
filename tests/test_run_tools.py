"""Run-local tools and observed usage."""

import datetime
import json
import shutil
import subprocess
import unittest

from test_operations import Sandbox, sha


class RunTools(Sandbox):
    def test_run_helpers_stay_private_and_outside_tool_pins(self):
        helpers = self.run / "tmp/helpers"
        self.assertTrue(helpers.is_dir())
        self.assertEqual(helpers.stat().st_mode & 0o077, 0)
        (helpers / "measure.py").write_text("raise SystemExit(1)")
        self.record("note", "note", title="Worked", lines=["Replay is available"])
        self.assertEqual(self.cli("leader", "finish", self.run)["helpers"], ["measure.py"])
        self.assertFalse((self.repo / "tmp").exists())

    def test_metrics_count_overlaps_once_and_unknown_usage_separately(self):
        for key in ("a", "b"):
            self.record(key, "task", phase="baseline", vm="vm", agent=key, pane=key)
        text = "↑10k ↓1k R1M CH99%\n↑15k ↓2.5k R2M CH99%"
        path = self.run / ("a-" + sha(text.encode()) + ".txt")
        path.write_text(text)
        self.record("a-read", "observation", task="a", transcript=str(path))
        self.record("a-end", "resource", task="a", status="exited", transcript=str(path))
        self.record("b-end", "resource", task="b", status="exited")
        journal = self.run / "run.json"
        data = json.loads(journal.read_text())
        start = datetime.datetime.fromisoformat(self.ctx["started_at"])
        for key, offset in zip(data["timestamps"], (0, 2, 3, 6, 7)):
            data["timestamps"][key] = (start + datetime.timedelta(seconds=offset)).isoformat()
        journal.write_text(json.dumps(data))
        rollout = self.root / "leader.jsonl"
        rows = [
            dict(
                type="token_usage_record",
                timestamp=start.isoformat(),
                payload={"usage": {"output_tokens": 45}},
            ),
            dict(type="compacted", timestamp=start.isoformat()),
            dict(type="compacted", timestamp=(start - datetime.timedelta(hours=1)).isoformat()),
        ]
        rollout.write_text("".join(json.dumps(row) + "\n" for row in rows))
        facts = self.cli("leader", "metrics", self.run, "--rollout", rollout)
        self.assertEqual(facts["leader"], dict(requests=1, compactions=1, output_tokens=45))
        self.assertEqual(facts["worker_seconds"], 7)
        self.assertEqual(facts["task_seconds"], 11)
        self.assertEqual(facts["single_worker_seconds"], 3)
        self.assertEqual(facts["by_phase"]["baseline"]["wall_seconds"], 7)
        self.assertEqual(facts["estimated_tokens"]["output"], 2500)
        self.assertEqual(facts["missing_usage"], ["b"])
        self.assertIsNone(facts["tasks"]["b"]["estimated_tokens"])
        path.write_text("↑90k ↓90k R90M CH99%")
        self.cli("leader", "metrics", self.run, ok=False)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_review_video_artifacts(self):
        source = self.root / "source.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=128x96:r=8:d=2",
                "-c:v",
                "mpeg4",
                "-bf",
                "2",
                source,
            ],
            check=True,
        )
        meta = self.cli("media", "inspect", source)
        self.assertEqual(meta["sha256"], sha(source.read_bytes()))
        self.assertEqual(meta["frames"], 16)
        output = self.root / "review"
        self.cli("media", "frames", source, output, "--interval", "0.5")
        self.assertTrue((output / "sheet.jpg").is_file())
        self.assertEqual(len(list(output.glob("frame-*.jpg"))), 4)
        clip = self.root / "clip.mp4"
        self.cli("media", "clip", source, clip, "--start", "0.5", "--end", "1.5")
        self.assertEqual(self.cli("media", "inspect", clip)["frames"], 8)
        self.cli("media", "clip", source, clip, "--start", "0", "--end", "1", ok=False)
        self.cli("media", "clip", source, self.root / "bad.mp4", "--start", "2", "--end", "1", ok=False)

        for start, end in (("1", "9"), ("4", "7")):
            bad = self.root / "out-of-bounds.mp4"
            self.cli("media", "clip", source, bad, "--start", start, "--end", end, ok=False)
            self.assertFalse(bad.exists())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_sparse_clips_cover_exact_window(self):
        source = self.root / "sparse.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=128x96:r=10:d=9",
                "-vf",
                "select='eq(n,0)+eq(n,40)+eq(n,80)+eq(n,89)'",
                "-fps_mode",
                "vfr",
                "-c:v",
                "libx264",
                "-bf",
                "0",
                source,
            ],
            check=True,
        )
        for begin, end in ((1, 3), (2, 7), (4, 6)):
            for rate in ([], ["--fps", "10"]):
                with self.subTest(begin=begin, end=end, rate=rate):
                    out = self.root / f"clip-{begin}-{len(rate)}.mp4"
                    stats = self.cli(
                        "media", "clip", source, out, "--start", str(begin), "--end", str(end), *rate
                    )
                    self.assertAlmostEqual(stats["duration"], end - begin, delta=0.04)
