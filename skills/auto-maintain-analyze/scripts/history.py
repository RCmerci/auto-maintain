"""Save private run measurements and compare like worker tasks."""

import json
import os
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from statistics import median

from constraints import instant, require
from report import concurrency


def leader(data, start, stop, intervals, windows):
    first, last, usage, sleeps, pending = data
    require(first <= start <= last, "Run start outside the supplied session")
    counts = Counter()
    requests = []
    output_samples = 0
    for at, record in usage:
        if not start <= at <= stop:
            continue
        if "compactions" in record:
            counts.update(record)
            continue
        counts["requests"] += 1
        counts.update(record)
        output_samples += int("output_tokens" in record)
        if "input_tokens" in record and "cached_input_tokens" in record:
            requests.append((at, record["input_tokens"] - record["cached_input_tokens"]))
    if output_samples != counts["requests"]:
        counts.pop("output_tokens", None)
    if requests and len(requests) == counts["requests"]:
        counts["uncached_input_tokens"] = sum(n for _, n in requests)
    for gap in windows:
        left, right = instant(gap["start"]), instant(gap["stop"])
        gap["sleep_seconds"] = concurrency(
            (max(a, left), min(b, right)) for a, b in sleeps if a < right and b > left
        )["wall_seconds"]
        gap["usage_records"] = sum(left <= at < right and "compactions" not in r for at, r in usage)
        gap["observed_uncached_input_tokens"] = sum(n for at, n in requests if left <= at < right)
    waits = [(max(a, start), min(b, stop)) for a, b in sleeps if a < stop and b > start]
    combined = concurrency(intervals + waits)["wall_seconds"]
    return {
        "usage": dict(counts) or None,
        "output_samples": output_samples,
        "complete": last >= stop,
        "pending_sleep": any(at < stop for at in pending),
        "requests_with_cache_data": len(requests),
        "largest_uncached_inputs": [
            {"at": at.isoformat(), "tokens": n} for at, n in sorted(requests, key=lambda r: -r[1])[:5]
        ],
        "last_session_record": last.isoformat(),
        "sleep_seconds": concurrency(waits)["wall_seconds"],
        "sleep_without_workers_seconds": max(0, round(combined - concurrency(intervals)["wall_seconds"], 6)),
    }


def samples_by_group(completed):
    groups = defaultdict(list)
    for task in completed:
        groups[(task["phase"], task["mode"])].append(task)
    samples = []
    for (phase, mode), tasks in groups.items():
        ready = [t["after_ready"] for t in tasks if "after_ready" in t]
        meters = [t["estimated_tokens"] for t in tasks if t["estimated_tokens"] is not None]
        sample = {
            "phase": phase,
            "mode": mode,
            "tasks": len(tasks),
            "meters": len(meters),
            "ready_samples": len(ready),
            "median_seconds": median(t["seconds"] for t in tasks),
        }
        if ready:
            sample["median_ready_to_exit_seconds"] = median(t["ready_to_exit_seconds"] for t in ready)
            sample["unchanged_rereads_per_ready"] = sum(r["rereads"] - r["changed"] for r in ready) / len(
                ready
            )
        if len(meters) == len(tasks):
            for field in ("input", "output", "cache_read"):
                sample[f"median_estimated_{field}"] = median(m[field] for m in meters)
        samples.append(sample)
    return samples


def profile(report, context, session_id, rollout):
    start, stop = instant(report["run"]["started_at"]), instant(report["through"])
    tasks = []
    for task in report["tasks"].values():
        row = {k: task[k] for k in ("phase", "mode", "started_at", "seconds", "partial", "estimated_tokens")}
        if "after_ready" in task:
            row["after_ready"] = {
                k: task["after_ready"][k] for k in ("ready_to_exit_seconds", "rereads", "changed")
            }
        tasks.append(row)
    timeline = {"tasks": tasks}
    if rollout:
        _, last, usage, sleeps, pending = rollout
        fields = {
            "input_tokens",
            "cached_input_tokens",
            "output_tokens",
            "compactions",
            "cache_write_input_tokens",
            "reasoning_output_tokens",
            "total_tokens",
        }
        timeline.update(
            usage=[
                [at.isoformat(), {k: v for k, v in record.items() if k in fields}]
                for at, record in usage
                if start <= at <= stop
            ],
            sleeps=[[a.isoformat(), b.isoformat()] for a, b in sleeps if a < stop and b > start],
            pending=[at.isoformat() for at in pending if at < stop],
            last=last.isoformat(),
        )
    result = {
        **report["run"],
        "session_id": session_id,
        "through": report["through"],
        "scope": [context[k] for k in ("host", "repo_id", "branch")],
        "tools": report["tools"],
        "elapsed_seconds": report["elapsed_seconds"],
        "timeline": timeline,
    }
    result.update(window(result, report["elapsed_seconds"]))
    return result


def window(row, seconds):
    start = instant(row["started_at"])
    stop = start + timedelta(seconds=seconds)
    timeline = row["timeline"]
    intervals, completed = [], []
    for task in timeline["tasks"]:
        a = instant(task["started_at"])
        if a > stop:
            continue
        b = a + timedelta(seconds=task["seconds"])
        intervals.append((a, min(b, stop)))
        if b <= stop and not task["partial"]:
            completed.append(task)
    rates = {}
    if seconds:
        rates["worker_gap_fraction"] = round(seconds - concurrency(intervals)["wall_seconds"], 6) / seconds
    stats = {
        "samples": samples_by_group(completed),
        "open_tasks": len(intervals) - len(completed),
        "rates": rates,
        "leader_usage": {},
        "leader_complete": False,
        "leader_through": None,
        "output_samples": 0,
        "requests_with_cache_data": 0,
    }
    if "last" not in timeline:
        return stats
    last = instant(timeline["last"])
    data = (
        start,
        last,
        [(instant(t), r) for t, r in timeline["usage"]],
        [(instant(a), instant(b)) for a, b in timeline["sleeps"]],
        [instant(t) for t in timeline["pending"]],
    )
    observed = leader(data, start, stop, intervals, [])
    usage = observed["usage"] or {}
    stats.update(
        leader_usage=usage,
        leader_complete=observed["complete"],
        leader_through=min(last, stop).isoformat(),
        output_samples=observed["output_samples"],
        requests_with_cache_data=observed["requests_with_cache_data"],
    )
    if observed["complete"]:
        requests = usage.get("requests", 0)
        if requests and "uncached_input_tokens" in usage:
            rates["uncached_input_tokens_per_request"] = usage["uncached_input_tokens"] / requests
        if requests and observed["output_samples"] == requests:
            rates["output_tokens_per_request"] = usage["output_tokens"] / requests
        if seconds and not observed["pending_sleep"]:
            rates["sleep_without_workers_fraction"] = observed["sleep_without_workers_seconds"] / seconds
    return stats


def changes(old, new):
    result = {}
    for key in sorted(old.keys() & new.keys()):
        before, after = old[key], new[key]
        row = {"before": before, "after": after, "delta": after - before}
        if before:
            row["percent"] = round(100 * (after - before) / before, 2)
        result[key] = row
    return result


def compare(old, new):
    require(old["scope"] == new["scope"], "Baseline host, repository or branch differs")
    require(
        instant(old["through"]) <= instant(new["started_at"]) and old["run_id"] != new["run_id"],
        "Baseline must precede the selected run",
    )
    seconds = min(old["elapsed_seconds"], new["elapsed_seconds"])
    require(
        "timeline" in old and "timeline" in new, "Reanalyze both source runs to compare timed measurements"
    )
    before, after = [window(p, seconds) for p in (old, new)]
    groups = {(s["phase"], s["mode"]): s for s in before["samples"]}
    paired = []
    for sample in after["samples"]:
        prior = groups.get((sample["phase"], sample["mode"]))
        if prior is None:
            continue

        def metrics(row):
            return {k: v for k, v in row.items() if k.startswith(("median_", "unchanged_"))}

        paired.append(
            {
                "phase": sample["phase"],
                "mode": sample["mode"],
                "counts": {k: [prior[k], sample[k]] for k in ("tasks", "meters", "ready_samples")},
                "changes": changes(metrics(prior), metrics(sample)),
            }
        )
    return {
        "current": new["run_id"],
        "current_through": new["through"],
        "current_skills_sha": new["skills_sha"],
        "scope": new["scope"],
        "baseline": old["run_id"],
        "baseline_session": old["session_id"],
        "through": old["through"],
        "baseline_skills_sha": old["skills_sha"],
        "changed_tools": sorted(
            k for k in old["tools"].keys() | new["tools"].keys() if old["tools"].get(k) != new["tools"].get(k)
        ),
        "window_seconds": seconds,
        "window_ends": [
            (instant(p["started_at"]) + timedelta(seconds=seconds)).isoformat() for p in (old, new)
        ],
        "coverage": [
            {
                k: p[k]
                for k in ("leader_complete", "leader_through", "output_samples", "requests_with_cache_data")
            }
            for p in (before, after)
        ],
        "open_tasks": [before["open_tasks"], after["open_tasks"]],
        "requests": [
            p["leader_usage"].get("requests") if p["leader_complete"] else None for p in (before, after)
        ],
        "completed_tasks": [sum(group["tasks"] for group in p["samples"]) for p in (before, after)],
        "token_totals": changes(
            *(
                {
                    field: p["leader_usage"][field]
                    for field in ("uncached_input_tokens", "output_tokens")
                    if p["leader_complete"] and field in p["leader_usage"]
                }
                for p in (before, after)
            )
        ),
        "descriptive_rates": changes(before["rates"], after["rates"]),
        "matched_groups": paired,
    }


def select(stored, identifier):
    matches = [p for p in stored if identifier in (p["run_id"], p["session_id"])]
    require(len(matches) == 1, "Analyze the session first or select a saved run ID")
    return matches[0]


def measured_tasks(snapshot):
    return Counter(
        (
            task["started_at"],
            task["phase"],
            task["mode"],
            task["seconds"],
            tuple(sorted(task["estimated_tokens"].items())),
        )
        for task in snapshot["timeline"]["tasks"]
        if not task["partial"] and task["estimated_tokens"] is not None
    )


def refresh(previous, current):
    require(
        previous["scope"] == current["scope"] and previous["started_at"] == current["started_at"],
        "Conflicting run identity",
    )
    require(instant(current["through"]) >= instant(previous["through"]), "Snapshot is older than history")
    require(
        not (measured_tasks(previous) - measured_tasks(current)),
        "Completed worker measurements are missing or changed. Saved history was retained.",
    )
    if not previous["session_id"]:
        return
    if not current["session_id"]:
        require(previous["through"] == current["through"], "Refresh using the original session ID")
        current["session_id"] = previous["session_id"]
        current["timeline"] = {**previous["timeline"], "tasks": current["timeline"]["tasks"]}
        current.update(window(current, current["elapsed_seconds"]))
        return
    require(previous["session_id"] == current["session_id"], "Run already belongs to another session")
    require(
        instant(current["leader_through"]) >= instant(previous["leader_through"]), "Leader coverage regressed"
    )
    prior = previous["timeline"]["usage"]
    require(
        current["timeline"]["usage"][: len(prior)] == prior,
        "Recorded leader usage changed. Saved history was retained.",
    )


def history(current=None, baseline=None):
    folder = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "auto-maintain-analyze"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = folder.stat()
    require(
        folder.resolve() == folder and info.st_uid == os.getuid() and not info.st_mode & 0o077,
        "Expected private analysis directory",
    )
    path = folder / "history.sqlite3"
    require(not path.is_symlink(), "Redirected analysis storage")
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, snapshot TEXT NOT NULL)")
        db.execute("BEGIN IMMEDIATE")
        stored = [json.loads(r[0]) for r in db.execute("SELECT snapshot FROM runs")]
        stored.sort(key=lambda p: instant(p["started_at"]), reverse=True)
        if current is None:
            return stored
        previous = next((p for p in stored if p["run_id"] == current["run_id"]), None)
        if previous:
            refresh(previous, current)
        if baseline:
            old = select(stored, baseline)
        else:
            old = next(
                (
                    p
                    for p in stored
                    if p["scope"] == current["scope"]
                    and not p["open_tasks"]
                    and p["run_id"] != current["run_id"]
                    and p["samples"]
                    and instant(p["through"]) <= instant(current["started_at"])
                ),
                None,
            )
        comparison = compare(old, current) if old else None
        db.execute(
            "INSERT OR REPLACE INTO runs VALUES (?,?)",
            (current["run_id"], json.dumps(current, allow_nan=False)),
        )
        return comparison
