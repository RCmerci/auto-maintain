"""Project a private maintenance journal and optional Codex session into recorded facts."""

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "auto-maintain-mode/scripts"))
from constraints import instant, label, require
from history import compare, history, leader, profile, select
from report import concurrency, meter


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key")
    return obj


def private(path):
    info = path.stat()
    require(
        path.resolve() == path and info.st_uid == os.getuid() and not info.st_mode & 0o077,
        "Expected a private, owned, non-redirected journal",
    )


def session(session_id):
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    files = [
        p
        for folder in ("sessions", "archived_sessions")
        for p in (home / folder).rglob(f"*-{session_id}.jsonl")
    ]
    require(len(files) == 1, "Expected one local Codex session for this ID")
    root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "auto-maintain"
    runs = {p.name: p for p in root.iterdir() if (p / "run.json").is_file()}
    matches, calls, sleeps, usage = {}, {}, [], []
    stored_id = None
    with files[0].open("rb") as stream:
        meta = json.loads(next(stream))
        require(
            meta["type"] == "session_meta" and meta["payload"]["id"] == session_id,
            "Session identity mismatch",
        )
        at = instant(meta["timestamp"])
        require(meta.get("ordinal") == 0, "Missing initial session ordinal")
        for ordinal, line in enumerate(stream, 1):
            if not line.endswith(b"\n"):
                break
            row = json.loads(line)
            require(row.get("ordinal") == ordinal, "Missing or out-of-order session records")
            at = instant(row["timestamp"])
            kind = row["type"]
            if kind not in ("response_item", "token_usage_record", "compacted"):
                continue
            p = row.get("payload", {})
            if kind == "token_usage_record":
                usage.append((at, p["usage"]))
            elif kind == "compacted":
                usage.append((at, {"compactions": 1}))
            elif p.get("type") in ("function_call", "custom_tool_call"):
                if p["name"] == "sleep":
                    calls[p["call_id"]] = at
                    continue
                body = p.get("input", p.get("arguments", ""))
                if p["type"] == "function_call":
                    try:
                        body = json.loads(body).get("cmd", body)
                    except (ValueError, AttributeError):
                        continue
                assigned = re.match(
                    r"""\s*store\(\s*['"](?:id|run_id)['"]\s*,\s*['"]([\w-]+)['"]\s*\)""", body
                )
                if assigned:
                    stored_id = assigned[1]
                init = (
                    r"""(?:leader|["']?\$leader["']?|(?:/|\./)[\w./-]+/leader\.py)\s+run-manifest\s+init\s+"""
                )
                direct = re.match(
                    r"""\s*(?:run_id=["'][\w-]+["']\s+)?""" + init + r"""["']?([^\s"']+)""", body
                )
                linked = (
                    p["type"] == "custom_tool_call"
                    and p["name"] == "exec"
                    and re.match(r"""\s*store\(""", body)
                    and re.search(r"""JSON\.stringify\(load\(['"]ctx['"]\)\)""", body)
                    and re.search(r"""run_id\s*:\s*load\(['"](?:id|run_id)['"]\)""", body)
                    and re.search(
                        r"""^await eval\(load\(['"][\w-]+['"]\)\)\(`(?:echo [^`\n]+\|)?\s*"""
                        + init
                        + r"""["']?\$run(?:["']|\s|$)""",
                        body,
                        re.MULTILINE,
                    )
                )
                if not (direct or linked):
                    continue
                for name, directory in runs.items():
                    if not ((direct and direct[1] == str(directory)) or (linked and name == stored_id)):
                        continue
                    data = snapshot(directory)
                    ctx = data["context"]
                    if all(
                        re.search(
                            r"""['"]?""" + key + r"""['"]?\s*:\s*['"]""" + re.escape(ctx[key]) + r"""['"]""",
                            body,
                        )
                        for key in ("started_at", "repo")
                    ):
                        matches[name] = data
            elif p.get("type") == "function_call_output" and p["call_id"] in calls:
                sleeps.append((calls.pop(p["call_id"]), at))
    first = instant(meta["timestamp"])
    candidates = []
    for name, data in matches.items():
        if first <= instant(data["context"]["started_at"]) <= at:
            candidates.append((runs[name], data))
    require(len(candidates) == 1, "Cannot identify one run from tool calls. Supply its local run directory.")
    return (*candidates[0], (first, at, usage, sleeps, list(calls.values())))


def gaps(start, stop, tasks, times):
    cursor, left = start, None
    rows = []

    def record(right, before):
        rows.append(
            {
                "after": left,
                "before": before,
                "start": cursor.isoformat(),
                "stop": right.isoformat(),
                "seconds": (right - cursor).total_seconds(),
            }
        )

    for key, task in tasks.items():
        if times[key] > cursor:
            record(times[key], key)
        end = task["exit"]
        if end is None:
            return rows
        if times[end] > cursor:
            cursor, left = times[end], end
    if stop > cursor:
        record(stop, next(reversed(times)))
    return rows


def snapshot(root):
    path = root / "run.json"
    private(root)
    private(path)
    require(path.is_file(), "Expected a regular journal file")
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def analyze(root, data, rollout=None):
    context, events = data["context"], data["events"]
    start, deadline = instant(context["started_at"]), instant(context["deadline"])
    require(start < deadline and context["run_id"] == root.name, "Invalid run identity or deadline")
    times = {key: instant(value) for key, value in data["timestamps"].items()}
    require(list(events) == list(times), "Mismatched journal keys")
    stamps = [start, *times.values()]
    require(stamps == sorted(stamps), "Unordered journal timestamps")
    stop = stamps[-1]
    tasks, reads, cycles = {}, defaultdict(list), defaultdict(dict)
    proofs = {}
    fields = {
        "phase": ("phase",),
        "opportunity": ("item", "status", "mode"),
        "freeze": ("item", "tree"),
        "result": ("tree", "case", "verdict"),
        "verification": ("item", "verified", "verdict"),
        "pr": ("number", "tree", "head"),
        "note": (),
        "resolution": ("case", "tree"),
        "checklist": ("item",),
    }
    for key, e in events.items():
        kind, cycle = e["kind"], e.get("cycle")
        if kind == "task":
            tasks[label(key)] = {
                "cycle": cycle,
                "phase": e["phase"],
                "mode": e.get("mode"),
                "item": e.get("item"),
                "exit": None,
            }
        if kind == "observation" or (kind == "resource" and e["status"] == "exited"):
            task = e["task"]
            require(
                task in tasks and tasks[task]["cycle"] == cycle and not tasks[task]["exit"],
                "Invalid task reference",
            )
            if kind == "observation":
                reads[task].append(key)
            else:
                tasks[task]["exit"] = key
        if kind not in fields or cycle is None:
            continue
        row = dict(kind=kind, **{field: e[field] for field in fields[kind] if field in e})
        cycles[cycle][key] = row
        if kind == "verification" and e["verdict"] == "pass":
            proofs[cycle, e["parent"], e["verified"]] = key
            writer = e["implementer"]
            if writer in tasks and tasks[writer]["cycle"] == cycle and tasks[writer]["item"] == e["item"]:
                row.update(
                    writer=writer, writer_to_proof_seconds=(times[key] - times[writer]).total_seconds()
                )
        if kind == "pr":
            proof = proofs.get((cycle, e["parent"], e["tree"]))
            if proof:
                row.update(proof=proof, proof_to_pr_seconds=(times[key] - times[proof]).total_seconds())

    phases, intervals, missing = defaultdict(list), [], []
    for key, task in tasks.items():
        end = task["exit"]
        interval = times[key], times[end] if end else stop
        intervals.append(interval)
        phases[task["phase"]].append(interval)
        history = reads[key]
        source = end or (history[-1] if history else None)
        transcript = events[source].get("transcript") if source else None
        tokens = meter(root, key, transcript)
        if tokens is None:
            missing.append(key)
        task.update(
            started_at=interval[0].isoformat(),
            seconds=(interval[1] - interval[0]).total_seconds(),
            partial=end is None,
            estimated_tokens=tokens,
            observations=len(history),
        )
        for index, first in enumerate(history):
            if events[first]["agent_status"] not in ("done", "idle"):
                continue
            tail = history[index:]
            names = [Path(events[k]["transcript"]).name for k in tail]
            require(
                all(re.fullmatch(re.escape(key) + r"-[a-f0-9]{64}\.txt", n) for n in names),
                "Invalid recorded transcript reference",
            )
            task["after_ready"] = {
                "first": first,
                "ready_to_exit_seconds": (times[end] - times[first]).total_seconds() if end else None,
                "last": tail[-1],
                "rereads": len(tail) - 1,
                "changed": sum(name != names[i - 1] for i, name in enumerate(names) if i),
                "recorded_versions": len(set(names)),
                "span_seconds": (times[tail[-1]] - times[first]).total_seconds(),
            }
            break
    by_phase = {}
    for phase, spans in phases.items():
        total = Counter()
        for task in tasks.values():
            if task["phase"] == phase:
                total.update(task["estimated_tokens"] or {})
        by_phase[phase] = dict(**concurrency(spans), observed_tokens=dict(total) or None)
    windows = sorted(gaps(start, stop, tasks, times), key=lambda g: -g["seconds"])
    leader_stats = leader(rollout, start, stop, intervals, windows) if rollout else None
    return {
        "run": {k: context[k] for k in ("run_id", "repo", "started_at", "deadline", "skills_sha")},
        "tools": data["tools"],
        "last_event": next(reversed(events), None),
        "through": stop.isoformat(),
        "elapsed_seconds": (stop - start).total_seconds(),
        "worker_seconds": concurrency(intervals)["wall_seconds"],
        "task_seconds": sum(t["seconds"] for t in tasks.values()),
        "missing_usage": missing,
        "by_phase": by_phase,
        "gaps": windows,
        "tasks": tasks,
        "cycles": cycles,
        "leader": leader_stats,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", nargs=2, metavar=("OLDER", "NEWER"), help="Compare stored profiles")
    parser.add_argument("--history", action="store_true", help="List saved profiles")
    parser.add_argument("--baseline", help="Saved session UUID or run ID")
    parser.add_argument("source", nargs="?", help="Codex session UUID or private run directory")
    options = parser.parse_args()
    source = options.source
    if options.compare:
        if source or options.baseline or options.history:
            parser.error("Use --compare with two saved IDs only")
        stored = history()
        print(json.dumps(compare(*(select(stored, key) for key in options.compare)), allow_nan=False))
        sys.exit()
    if options.history:
        if source or options.baseline:
            parser.error("Use --history alone")
        print(
            json.dumps(
                [{k: v for k, v in row.items() if k != "timeline"} for row in history()], allow_nan=False
            )
        )
        sys.exit()
    if not source:
        parser.error("Supply a session UUID or private run directory")
    try:
        path = Path(source).expanduser()
        args = (path.absolute(), snapshot(path.absolute())) if path.is_dir() else session(str(UUID(source)))
        report = analyze(*args)
        current = profile(
            report,
            args[1]["context"],
            str(UUID(source)) if len(args) == 3 else None,
            args[2] if len(args) == 3 else None,
        )
        report["comparison"] = history(current, options.baseline)
        print(json.dumps(report, allow_nan=False))
    except (OSError, KeyError, ValueError, TypeError, StopIteration, AttributeError) as exc:
        parser.error(f"Cannot analyze source ({type(exc).__name__}). Check session, journal and timestamps.")
