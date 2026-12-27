"""Exercise read-only maintenance analysis through its public command."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/auto-maintain-analyze/scripts/analyze.py"
SESSION = "01234567-1234-1234-1234-123456789abc"


def at(second):
    return f"2026-01-01T00:00:{second:02d}Z"


class Analysis(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "auto-maintain/runs/current"
        self.root.mkdir(parents=True, mode=0o700)
        self.path = self.root / "run.json"
        self.data = {
            "context": {
                "run_id": "current",
                "repo": "owner/repo",
                "repo_id": 123,
                "branch": "main",
                "host": "github.com",
                "skills_sha": "a" * 40,
                "started_at": at(2),
                "deadline": at(50),
            },
            "tools": {},
            "events": {},
            "timestamps": {},
        }

    def add(self, second, key, kind, **fields):
        self.data["events"][key] = dict(kind=kind, cycle="01", **fields)
        self.data["timestamps"][key] = at(second)

    def write(self):
        self.path.write_text(json.dumps(self.data))
        self.path.chmod(0o600)

    def invoke(self, source=None, fail=False, extra=()):
        before = self.path.read_bytes() if self.path.exists() else None
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, source or self.root, *extra],
            check=False,
            env=dict(os.environ, CODEX_HOME=str(self.home), XDG_STATE_HOME=str(self.home)),
            text=True,
            capture_output=True,
        )
        self.assertEqual(self.path.read_bytes() if self.path.exists() else None, before)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_leader_and_analyzer_share_state_layout(self):
        self.home = self.home / "state with spaces"
        self.root = self.home / "auto-maintain/runs/current"
        self.path = self.root / "run.json"
        ctx = self.data["context"]
        ctx.update(base="b" * 40, authorization="Offline test")
        subprocess.run(
            [SCRIPT.parents[2] / "auto-maintain-mode/scripts/leader.py", "run-manifest", "init", self.root],
            input=json.dumps(ctx), text=True, check=True, env=dict(os.environ, XDG_STATE_HOME=str(self.home)),
        )
        self.rollout()
        self.assertEqual(self.invoke(SESSION)["run"]["run_id"], "current")
        self.assertEqual(self.invoke()["run"]["run_id"], "current")
        self.assertTrue((self.home / "auto-maintain-analyze/history.sqlite3").is_file())

    def test_reject_nonstandard_journal_layout(self):
        self.root = self.home / "auto-maintain/current"
        self.root.mkdir(mode=0o700)
        self.path = self.root / "run.json"
        self.write()
        self.rollout()
        self.invoke(SESSION, fail=True)
        self.invoke(fail=True)

    def test_empty(self):
        self.write()
        report = self.invoke()
        self.assertEqual(report["elapsed_seconds"], 0)
        self.assertFalse(report["cycles"])

    def test_overlap_and_rereads(self):
        self.add(3, "a", "task", phase="verify")
        self.add(5, "b", "task", phase="verify")
        for i, digest in enumerate("aab"):
            self.add(
                6 + i,
                f"read{i}",
                "observation",
                task="a",
                agent_status="done",
                transcript=f"a-{digest * 64}.txt",
            )
        self.add(9, "exit", "resource", task="a", status="exited")
        self.add(12, "end", "note", text="private detail")
        self.write()
        d = self.invoke()
        self.assertEqual((d["worker_seconds"], d["task_seconds"]), (9, 13))
        self.assertEqual(d["missing_usage"], ["a", "b"])
        self.assertTrue(d["tasks"]["b"]["partial"])
        ready = d["tasks"]["a"]["after_ready"]
        self.assertEqual((ready["rereads"], ready["changed"]), (2, 1))
        self.assertEqual(ready["ready_to_exit_seconds"], 3)
        self.assertNotIn("private detail", json.dumps(d))

    def test_distinct_trees(self):
        self.add(3, "check", "checklist", item="x")
        self.add(4, "w", "task", phase="implement", item="x")
        for i, tree in enumerate(["a", "b"]):
            self.add(5 + i, tree, "result", case="test", tree=tree, verdict="pass")
        self.add(
            7, "proof", "verification", item="x", parent="base", verified="a", implementer="w", verdict="pass"
        )
        self.add(8, "pr", "pr", parent="base", tree="b", number=1)
        self.write()
        cycle = self.invoke()["cycles"]["01"]
        self.assertNotEqual(cycle["a"]["tree"], cycle["b"]["tree"])
        self.assertNotIn("proof", cycle["pr"])
        self.data["events"]["pr"]["tree"] = "a"
        self.write()
        self.assertEqual(self.invoke()["cycles"]["01"]["pr"]["proof_to_pr_seconds"], 1)

    def test_session_with_previous_run_and_interrupted_sleep(self):
        self.add(4, "a", "task", phase="verify")
        self.add(9, "last", "note")
        self.write()
        command = self.init_command()
        old = self.root.parent / "previous"
        old.mkdir(mode=0o700)
        self.data["context"].update(run_id="previous", started_at=at(0))
        (old / "run.json").write_text(json.dumps(self.data))
        (old / "run.json").chmod(0o600)
        folder = self.home / "sessions"
        folder.mkdir()
        rows = [
            (1, "session_meta", {"id": SESSION}),
            (
                2,
                "response_item",
                {
                    "type": "custom_tool_call",
                    "name": "exec",
                    "input": command + "\ncat previous/run.json",
                },
            ),
            (2, "token_usage_record", {"usage": {"input_tokens": 100, "cached_input_tokens": 95}}),
            (3, "response_item", {"type": "function_call", "name": "sleep", "call_id": "x"}),
            (4, "token_usage_record", {"usage": {"input_tokens": 30, "cached_input_tokens": 10}}),
            (5, "response_item", {"type": "function_call_output", "call_id": "x", "output": "interrupted"}),
            (10, "token_usage_record", {"usage": {"input_tokens": 100}}),
        ]
        (folder / f"rollout-{SESSION}.jsonl").write_text(
            "".join(
                json.dumps({"ordinal": i, "timestamp": at(t), "type": k, "payload": p}) + "\n"
                for i, (t, k, p) in enumerate(rows)
            )
        )
        d = self.invoke(SESSION)
        self.assertEqual(d["run"]["run_id"], "current")
        self.assertEqual(d["leader"]["sleep_without_workers_seconds"], 1)
        self.assertEqual(d["leader"]["usage"]["uncached_input_tokens"], 25)
        self.assertEqual(d["leader"]["largest_uncached_inputs"][0]["tokens"], 20)
        self.assertEqual(d["gaps"][0]["sleep_seconds"], 1)
        self.assertEqual(d["gaps"][0]["observed_uncached_input_tokens"], 5)
        self.assertEqual(d["gaps"][0]["usage_records"], 1)

    def test_reject_redirect_and_duplicates(self):
        self.write()
        link = self.home / "redirect"
        link.symlink_to(self.root)
        self.invoke(link, fail=True)
        self.path.write_text('{"tools":{},' + self.path.read_text()[1:])
        self.invoke(fail=True)

    def test_saved_comparison_without_journals(self):
        self.add(3, "worker", "task", phase="implement", mode="bugfix")
        self.add(7, "done", "resource", task="worker", status="exited")
        self.add(8, "note", "note", text="private review")
        self.write()
        self.invoke()
        self.invoke()
        self.root.rename(self.root.parent / "unused")
        self.root = self.root.parent / "next"
        self.root.mkdir(mode=0o700)
        self.path = self.root / "run.json"
        self.data["context"].update(run_id="next", started_at=at(10))
        self.data["timestamps"].update(worker=at(11), done=at(13), note=at(16))
        self.write()
        comparison = self.invoke()["comparison"]
        group = comparison["matched_groups"][0]
        self.assertEqual(group["changes"]["median_seconds"]["percent"], -50)
        self.assertNotIn("median_estimated_input", group["changes"])
        self.assertEqual(self.invoke(extra=("--baseline", "current"))["comparison"], comparison)
        self.path.unlink()
        saved = self.invoke("--history")
        self.assertEqual(len(saved), 2)
        self.assertNotIn("private review", json.dumps(saved))
        self.assertEqual(self.invoke("--compare", extra=("current", "next")), comparison)
        self.invoke("--compare", extra=("next", "current"), fail=True)

    def test_unrelated_run_excluded(self):
        self.add(3, "task", "task", phase="verify")
        self.add(4, "exit", "resource", task="task", status="exited")
        self.write()
        self.invoke()
        self.root = self.root.parent / "other"
        self.root.mkdir(mode=0o700)
        self.path = self.root / "run.json"
        self.data["context"].update(run_id="other", repo_id=321, started_at=at(5))
        self.data["timestamps"].update(task=at(6), exit=at(7))
        self.write()
        self.assertIsNone(self.invoke()["comparison"])
        self.invoke(extra=("--baseline", "current"), fail=True)

    def init_command(self):
        ctx = self.data["context"]
        return (
            f'run_id="{self.root.name}"\nleader run-manifest init "{self.root}" <<EOF\n{json.dumps(ctx)}\nEOF'
        )

    def rollout(self, identifier=SESSION, command=None, end=10):
        folder = self.home / "sessions"
        folder.mkdir(exist_ok=True)
        rows = [
            (1, "session_meta", {"id": identifier}),
            (
                2,
                "response_item",
                {"type": "custom_tool_call", "name": "exec", "input": command or self.init_command()},
            ),
            (
                3,
                "token_usage_record",
                {"usage": {"input_tokens": 100, "cached_input_tokens": 95, "output_tokens": 20}},
            ),
            (3, "compacted", {}),
            (4, "token_usage_record", {"usage": {"input_tokens": 20}}),
            (end, "response_item", {"type": "message"}),
        ]
        (folder / f"rollout-{identifier}.jsonl").write_text(
            "".join(
                json.dumps({"ordinal": i, "timestamp": at(t), "type": k, "payload": p}) + "\n"
                for i, (t, k, p) in enumerate(rows)
            )
        )

    def test_session_binding_and_incidental_mentions(self):
        self.add(9, "last", "note")
        self.write()
        self.rollout(command="echo current")
        self.invoke(SESSION, fail=True)
        self.rollout()
        self.invoke(SESSION)
        other = SESSION[:-1] + "d"
        self.rollout(other)
        self.invoke(other, fail=True)
        self.assertEqual(self.invoke("--history")[0]["session_id"], SESSION)

    def test_truncated_leader(self):
        self.add(9, "last", "note")
        self.write()
        self.rollout(end=5)
        self.invoke(SESSION)
        saved = self.invoke("--history")[0]
        self.assertFalse(saved["leader_complete"])
        self.assertEqual(saved["leader_through"], "2026-01-01T00:00:05+00:00")
        self.assertEqual(list(saved["rates"]), ["worker_gap_fraction"])

    def test_null_samples_and_missing_usage_outside_window(self):
        self.add(9, "last", "note")
        self.write()
        self.rollout()
        path = self.home / "sessions" / f"rollout-{SESSION}.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[4]["payload"]["usage"].update(cached_input_tokens=None, output_tokens=None)
        for second, payload in ((11, {}), (12, None)):
            rows.append(dict(ordinal=len(rows), timestamp=at(second), type="token_usage_record", payload=payload))
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        result = self.invoke(SESSION)["leader"]
        self.assertEqual(result["usage"], {"requests": 2, "compactions": 1, "input_tokens": 120})
        self.assertEqual(result["output_samples"], 1)
        self.assertEqual(result["requests_with_cache_data"], 1)
        self.assertEqual(self.invoke("--history")[0]["leader_usage"], result["usage"])

    def test_partial_usage_keeps_observed_samples(self):
        self.add(9, "last", "note")
        self.write()
        self.rollout()
        observed = self.invoke(SESSION)
        self.assertEqual(observed["gaps"][0]["usage_records"], 2)
        self.assertEqual(observed["gaps"][0]["observed_uncached_input_tokens"], 5)
        self.assertEqual(
            observed["leader"]["largest_uncached_inputs"], [{"at": "2026-01-01T00:00:03+00:00", "tokens": 5}]
        )
        row = self.invoke("--history")[0]
        self.assertEqual(row["leader_usage"], {"requests": 2, "compactions": 1, "input_tokens": 120})
        self.assertEqual(row["requests_with_cache_data"], 1)
        self.assertNotIn("output_tokens_per_request", row["rates"])
        self.assertEqual(row["output_samples"], 1)

    def test_equal_window_offline(self):
        self.add(3, "w", "task", phase="verify", mode="testing")
        self.add(5, "exit", "resource", task="w", status="exited")
        self.add(6, "later", "task", phase="verify", mode="testing")
        self.add(10, "exit2", "resource", task="later", status="exited")
        self.add(19, "last", "note")
        self.write()
        self.invoke()
        self.root = self.root.parent / "next"
        self.root.mkdir(mode=0o700)
        self.path = self.root / "run.json"
        self.data["context"].update(run_id="next", started_at=at(20))
        self.data.update(events={}, timestamps={})
        self.add(21, "w", "task", phase="verify", mode="testing")
        self.add(23, "exit", "resource", task="w", status="exited")
        self.add(24, "last", "note")
        self.write()
        c = self.invoke()["comparison"]
        self.assertEqual(c["window_seconds"], 4)
        self.assertEqual(c["matched_groups"][0]["counts"]["tasks"], [1, 1])
        self.assertEqual(c["descriptive_rates"]["worker_gap_fraction"]["delta"], 0)
        self.assertEqual(c, self.invoke("--compare", extra=("current", "next")))

    def test_aligned_leader_counts_and_sleep(self):
        self.add(3, "w", "task", phase="verify")
        self.add(4, "exit", "resource", task="w", status="exited")
        self.add(19, "last", "note")
        self.write()
        folder = self.home / "sessions"
        folder.mkdir()
        for start, identifier in [(2, SESSION), (20, SESSION[:-1] + "d")]:
            if start == 20:
                self.root = self.root.parent / "next"
                self.root.mkdir(mode=0o700)
                self.path = self.root / "run.json"
                self.data["context"].update(run_id="next", started_at=at(start))
                self.data["timestamps"].update(w=at(21), exit=at(22), last=at(24))
                self.write()
            rows = [
                (start - 1, "session_meta", {"id": identifier}),
                (
                    start,
                    "response_item",
                    {"type": "custom_tool_call", "name": "exec", "input": self.init_command()},
                ),
                (start + 1, "token_usage_record", {"usage": {"output_tokens": 20}}),
                (start + 2, "response_item", {"type": "function_call", "name": "sleep", "call_id": "x"}),
                (start + 6, "response_item", {"type": "function_call_output", "call_id": "x"}),
                (start + 7, "token_usage_record", {"usage": {"output_tokens": 1000}}),
                (start + 18, "response_item", {"type": "message"}),
            ]
            (folder / f"rollout-{identifier}.jsonl").write_text(
                "".join(
                    json.dumps({"ordinal": i, "timestamp": at(t), "type": k, "payload": p}) + "\n"
                    for i, (t, k, p) in enumerate(rows)
                )
            )
            c = self.invoke(identifier)["comparison"]
        self.assertEqual(c["requests"], [1, 1])
        self.assertEqual(c["token_totals"]["output_tokens"]["delta"], 0)
        self.assertEqual(c["descriptive_rates"]["sleep_without_workers_fraction"]["before"], 0.5)
        self.assertEqual(c, self.invoke("--compare", extra=("current", "next")))

    def test_read_only_commands_cannot_claim_run(self):
        self.add(9, "last", "note")
        self.write()
        for command in (
            f'#/path/leader.py run-manifest init "{self.root}" {json.dumps(self.data["context"])}',
            'store("id","current")\nstore("ctx",{run_id:load("id"),repo:"owner/repo",started_at:"2026-01-01T00:00:02Z"})\nawait nodeRepl.write(`leader run-manifest init "$run"`)',
            "cat <<EXAMPLE\n" + self.init_command() + "\nEXAMPLE",
            'cat <<EOF\n{"run_id":"current"}\nEOF',
            f"cat {self.path}",
            'store("id","current")',
        ):
            self.rollout(command=command)
            self.invoke(SESSION, fail=True)
        self.assertFalse(self.invoke("--history"))

    def test_internal_gap_keeps_snapshot(self):
        self.add(9, "last", "note")
        self.write()
        self.rollout()
        self.invoke(SESSION)
        saved = self.invoke("--history")
        source = next((self.home / "sessions").glob("*.jsonl"))
        lines = source.read_bytes().splitlines(keepends=True)
        del lines[2]
        source.write_bytes(b"".join(lines))
        self.invoke(SESSION, fail=True)
        self.assertEqual(saved, self.invoke("--history"))

    def test_refresh_after_transcript_recovery_and_cleanup(self):
        body = "↑1k ↓3 R2".encode()
        path = self.root / f"worker-{hashlib.sha256(body).hexdigest()}.txt"
        self.add(3, "worker", "task", phase="verify")
        self.add(8, "exit", "resource", task="worker", status="exited", transcript=str(path))
        self.write()
        self.rollout()
        self.invoke(SESSION)
        original = self.invoke("--history")[0]
        self.assertEqual(original["samples"][0]["meters"], 0)
        path.write_bytes(body)
        self.invoke()
        recovered = self.invoke("--history")[0]
        self.assertEqual(recovered["samples"][0]["median_estimated_input"], 1000)
        self.assertEqual(recovered["leader_usage"], original["leader_usage"])
        path.unlink()
        self.invoke(SESSION, fail=True)
        self.assertEqual(self.invoke("--history"), [recovered])

    def test_linked_initialization(self):
        self.add(9, "last", "note")
        self.write()
        body = (
            'store("id","current")\n'
            'store("ctx",{run_id:load("id"),repo:"owner/repo",started_at:"2026-01-01T00:00:02Z"})\n'
            'await eval(load("rc"))(`"$leader" run-manifest init "$run" <<JSON\n'
            '${JSON.stringify(load("ctx"))}\nJSON`)'
        )
        self.rollout(command=body.replace('eval(load("rc"))', "nodeRepl.write"))
        self.invoke(SESSION, fail=True)
        self.rollout(command=body)
        self.assertEqual(self.invoke(SESSION)["run"]["run_id"], "current")

    def test_task_complete_extends_observed_coverage(self):
        self.add(9, "last", "note")
        self.write()
        self.rollout(end=10)
        file = next((self.home / "sessions").glob("*.jsonl"))
        rows = [json.loads(line) for line in file.read_text().splitlines()]
        rows[-1].update(type="event_msg", payload={"type": "task_complete"})
        file.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.assertTrue(self.invoke(SESSION)["leader"]["complete"])
