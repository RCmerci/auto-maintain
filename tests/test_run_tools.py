"""Run-local tools and observed usage."""

import datetime
import json
import shutil
import subprocess
import sys
import unittest

from test_operations import TOOLS, Sandbox, sha


class RunTools(Sandbox):
    def test_run_helpers_stay_private_and_outside_tool_pins(self):
        helpers = self.run / "tmp/helpers"
        self.assertTrue(helpers.is_dir())
        self.assertEqual(helpers.stat().st_mode & 0o077, 0)
        (helpers / "measure.py").write_text("raise SystemExit(1)")
        self.record("note", "note", title="Worked", lines=["Replay is available"])
        (helpers / "redirect").symlink_to(helpers / "measure.py")
        self.assertEqual(self.cli("leader", "progress", self.run)["helpers"], ["measure.py"])
        self.assertEqual(self.cli("leader", "finish", self.run)["helpers"], ["measure.py"])
        self.assertFalse((self.repo / "tmp").exists())

    def test_metrics_ignore_missing_usage_outside_window(self):
        rollout = self.root / "leader.jsonl"
        rows = [
            dict(timestamp="2000-01-01T00:00:00Z", payload={}),
            dict(timestamp=self.ctx["started_at"], payload={"usage": {"output_tokens": 0}}),
            dict(timestamp="2100-01-01T00:00:00Z"),
            dict(timestamp="2100-01-01T00:00:01Z", payload=None),
        ]
        rollout.write_text("".join(json.dumps(dict(row, type="token_usage_record")) + "\n" for row in rows))
        facts = self.cli("leader", "metrics", self.run, "--rollout", rollout)
        self.assertEqual(facts["leader"], {"requests": 1, "output_tokens": 0})

    def test_metrics_null_fields_are_unknown(self):
        rollout = self.root / "leader.jsonl"
        row = dict(type="token_usage_record", timestamp=self.ctx["started_at"])
        with rollout.open("w") as stream:
            for cache, output in ((None, 0), (50, None)):
                usage = dict(input_tokens=100, cached_input_tokens=cache, output_tokens=output)
                print(json.dumps(dict(row, payload={"usage": usage})), file=stream)
        facts = self.cli("leader", "metrics", self.run, "--rollout", rollout)
        self.assertEqual(facts["leader"], {"requests": 2, "input_tokens": 200})

    def test_metrics_omit_incomplete_token_totals(self):
        rollout = self.root / "leader.jsonl"
        with rollout.open("w") as stream:
            for usage in (
                {"input_tokens": 100, "cached_input_tokens": 95, "output_tokens": 0},
                {"input_tokens": 30},
            ):
                row = {
                    "type": "token_usage_record",
                    "timestamp": self.ctx["started_at"],
                    "payload": {"usage": usage},
                }
                print(json.dumps(row), file=stream)
        facts = self.cli("leader", "metrics", self.run, "--rollout", rollout)
        self.assertEqual(facts["leader"], {"requests": 2, "input_tokens": 130})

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

    def test_uploaded_video_diagnostics_are_bounded_and_failures_propagate(self):
        source = self.root / "review.mp4"
        source.write_bytes(b"reviewed video")
        self.fake(
            "curl",
            """
Path(args[args.index("--output")+1]).write_bytes((root/"review.mp4").read_bytes())
print("200")
""",
        )
        self.fake(
            "ffprobe",
            """
print(json.dumps(dict(streams=[dict(width=16,height=16,codec_name="mpeg4")],
                      packets=[dict(pts_time="0",dts_time="0")],format=dict(duration="1"))))
""",
        )
        self.fake(
            "ffmpeg",
            """
for _ in range(500):
    print("repeated timestamp diagnostic", file=sys.stderr)
print("frame=24")
sys.exit(int((root/"fail").exists()))
""",
        )
        cmd = [
            sys.executable,
            "-B",
            TOOLS / "media.py",
            "verify-upload",
            source,
            "https://github.com/user-attachments/assets/video",
            "--host",
            "github.com",
            "--sha256",
            sha(source.read_bytes()),
        ]
        for fail in (False, True):
            if fail:
                (self.root / "fail").touch()
            result = subprocess.run(
                cmd, capture_output=True, text=True, env=dict(self.env, TMPDIR=str(self.root)), cwd=self.root
            )
            self.assertEqual(result.returncode != 0, fail)
            self.assertLess(len(result.stdout + result.stderr), 2000)
            self.assertIn("500", result.stderr)
            self.assertIn("repeated timestamp diagnostic", result.stderr)
            if not fail:
                self.assertEqual(json.loads(result.stdout)["video"]["frames"], 24)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_verify_uploaded_webm_without_duration(self):
        source = self.root / "review.webm"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=128x96:r=8:d=1",
                "-live",
                "1",
                source,
            ],
            check=True,
        )
        self.fake(
            "curl",
            """
Path(args[args.index("--output")+1]).write_bytes((root/"review.webm").read_bytes())
print("200")
""",
        )
        result = self.cli(
            "media",
            "verify-upload",
            source,
            "https://github.com/user-attachments/assets/video",
            "--host",
            "github.com",
            "--sha256",
            sha(source.read_bytes()),
        )
        self.assertTrue(result["verified"])
        self.assertEqual(result["video"]["frames"], 8)
        self.assertIsNone(result["video"]["duration"])
        self.cli("media", "clip", source, self.root / "clip.mp4", "--start", "0", "--end", "0.5", ok=False)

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
