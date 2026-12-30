"""Read-only projections of observed maintenance facts."""

import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from constraints import digest, instant, require, within
from operations import window


def saved_stack(state):
    ref = state.stack_key
    if not ref:
        return dict(status="unknown")
    status = "recorded" if ref == next(reversed(state.events)) else "stale"
    return dict(state.events[ref]["report"], key=ref, status=status, observed_at=state.timing[ref])


def incomplete(state):
    reads = {
        "commit": "checkout and commit",
        "fetch": "private repository",
        "push": "remote ref",
        "create": "branch pair and PR body",
        "edit": "PR body and attachment slots",
    }
    result = {}
    for cycle, ref in state.verified.items():
        item = state.events[ref]["item"]
        if cycle in state.prs:
            continue
        observed = ["verification", *state.publication.get(cycle, {})]
        last = observed[-1]
        if last == "verification":
            check = "checkout and commit"
        elif last in ("commit", "fetch"):
            check = "local commit, remote ref and branch pair"
        else:
            check = "branch pair and PR body"
        result[cycle] = dict(
            item=item, current=state.current_proofs.get(item) == ref, observed=observed, inspect=check
        )
    for key, action in state.pending_writes.items():
        if action["action"] in reads:
            entry = result.setdefault(
                action["cycle"], dict(observed=list(state.publication.get(action["cycle"], {})))
            )
            entry.update(unconfirmed=key, inspect=reads[action["action"]])
    return result


def progress(state):
    now = datetime.now(timezone.utc)
    clock = window(state.run["started_at"], state.run["deadline"])
    clock["remaining_seconds"] = max(0, (instant(clock["deadline"]) - now).total_seconds())
    clock["elapsed_seconds"] = max(0, (now - instant(clock["started_at"])).total_seconds())

    def seconds(a, b):
        return (instant(state.timing[b]) - instant(state.timing[a])).total_seconds()

    phases = [key for key, e in state.events.items() if e["kind"] == "phase" and "steer" not in e]
    durations = {a: seconds(a, b) for a, b in zip(phases, phases[1:])}
    tasks = {k: seconds(k, t["exited_key"]) if "exited_key" in t else None for k, t in state.tasks.items()}
    outstanding = [k for k, t in state.tasks.items() if t["status"] != "released"]
    overdue = [
        k
        for k, t in state.tasks.items()
        if t["status"] == "running" and "deadline" in t and instant(t["deadline"]) <= now
    ]
    counts = dict(
        events=len(state.events),
        tasks=len(tasks),
        prs=len(state.prs),
        notes=sum(e["kind"] == "note" for e in state.events.values()),
        current=Counter(i["status"] for i in state.items.values()),
    )
    plan = state.plan(now)
    release = None
    if not (outstanding or plan["budget"]["active"] or state.pending_writes):
        release = dict(
            run_id=state.run["run_id"],
            repo_id=state.run["repo_id"],
            head=state.tip,
            last_event=next(reversed(state.events), None),
            outstanding=[],
        )
    return dict(
        plan,
        clock=clock,
        timestamps=state.timing,
        phase_seconds=durations,
        task_seconds=tasks,
        tasks=state.tasks,
        publication=state.publication,
        prs=list(state.prs.values()),
        pending_writes=state.pending_writes,
        incomplete=incomplete(state),
        stack=saved_stack(state),
        counts=counts,
        release=release,
        comparisons={c: state.events[k] for c, k in state.media.items()},
        open_phase=phases[-1] if phases else None,
        outstanding=outstanding,
        overdue=overdue,
    )


def reconcile(state, live):
    expected = dict(
        head=state.tip,
        run_id=state.run["run_id"],
        repo_id=state.run["repo_id"],
        lock_owner=state.run["run_id"],
        last_event=next(reversed(state.events), None),
        upstream=state.reviewed_upstream or state.baseline,
        dirty=False,
        refs={state.branch(c): state.prs[c]["head"] for c in state.active},
    )
    differences = [k for k, v in expected.items() if k not in live or live[k] != v]

    def workers(inventory):
        return sorted((t["vm"], t["agent"], t["pane"]) for t in inventory)

    active = [t for t in state.tasks.values() if t["status"] == "running"]
    if "workers" not in live or workers(active) != workers(live["workers"]):
        differences.append("workers")
    if state.pending_writes:
        differences.append("unconfirmed_writes")
    return differences


def concurrency(intervals):
    """Count a half-open interval once even when several workers overlap."""
    points = Counter()
    for start, end in intervals:
        points[start] += 1
        points[end] -= 1
    active = total = single = 0
    previous = None
    for at in sorted(points):
        if active:
            elapsed = (at - previous).total_seconds()
            total += elapsed
            if active == 1:
                single += elapsed
        previous = at
        active += points[at]
    return dict(wall_seconds=total, single_worker_seconds=single)


def meter(root, task, path):
    """Read only a journal-owned, content-addressed Herdr transcript."""
    if not path:
        return None
    name = Path(path).name
    match = re.fullmatch(re.escape(task) + r"-([0-9a-f]{64})\.txt", name)
    require(match, "Unexpected transcript name")
    source = within(root.resolve(), name)
    if not source.exists():
        return None
    data = source.read_bytes()
    require(digest(data) == match[1], "Transcript changed")
    value = r"(\d+(?:\.\d+)?)([kKM]?)"
    rows = re.findall("↑" + value + r"\s+↓" + value + r"\s+R" + value, data.decode())
    if rows:
        scale = {"": 1, "k": 1000, "K": 1000, "M": 1000000}
        return {
            key: round(float(n) * scale[s])
            for key, n, s in zip(("input", "output", "cache_read"), rows[-1][::2], rows[-1][1::2])
        }


def token_counts(entry):
    """Defer validation until the run window is known."""
    payload = entry.get("payload")
    return payload.get("usage") if isinstance(payload, dict) else None


def leader_usage(usage, start, stop):
    totals, samples = Counter(), Counter()
    uncached = []
    for at, record in usage:
        if not start <= at <= stop:
            continue
        require(isinstance(record, dict), "Expected a usage object within the run window")
        record = {key: value for key, value in record.items() if value is not None}
        totals.update(record)
        if "compactions" in record:
            continue
        totals["requests"] += 1
        samples.update(record.keys())
        if "input_tokens" in record and "cached_input_tokens" in record:
            uncached.append((at, record["input_tokens"] - record["cached_input_tokens"]))
    for field, count in samples.items():
        if count != totals["requests"]:
            del totals[field]
    if uncached and len(uncached) == totals["requests"]:
        totals["uncached_input_tokens"] = sum(n for _, n in uncached)
    return dict(totals) or None, samples["output_tokens"], uncached


def rollout_usage(path):
    with path.open() as stream:
        for line in stream:
            entry = json.loads(line)
            if entry["type"] == "compacted":
                yield instant(entry["timestamp"]), {"compactions": 1}
            elif entry["type"] == "token_usage_record":
                yield instant(entry["timestamp"]), token_counts(entry)


def metrics(state, root, rollout):
    now = datetime.now(timezone.utc)
    groups = defaultdict(list)
    tasks = {}
    tokens = Counter()
    missing = []
    for key, task in state.tasks.items():
        end = task.get("exited_key")
        start = instant(state.timing[key])
        stop = instant(state.timing[end]) if end else now
        groups[task["phase"]].append((start, stop))
        transcript = (
            state.events[end].get("transcript") if end else task.get("observation", {}).get("transcript")
        )
        usage = meter(root, key, transcript)
        if usage is None:
            missing.append(key)
        else:
            tokens.update(usage)
        tasks[key] = dict(
            cycle=task["cycle"],
            phase=task["phase"],
            status=task["status"],
            seconds=(stop - start).total_seconds(),
            estimated_tokens=usage,
        )
    wall = concurrency(interval for group in groups.values() for interval in group)
    publication = {}
    for key, event in state.events.items():
        if event["kind"] == "pr":
            cycle = event["cycle"]
            proof = state.verified[cycle]
            publication[cycle] = (instant(state.timing[key]) - instant(state.timing[proof])).total_seconds()
    leader = None
    if rollout:
        leader, _, _ = leader_usage(rollout_usage(rollout), state.discovery.start, state.discovery.deadline)
    return dict(
        tasks=tasks,
        estimated_tokens=dict(tokens) if tokens else None,
        missing_usage=missing,
        worker_seconds=wall["wall_seconds"],
        single_worker_seconds=wall["single_worker_seconds"],
        task_seconds=sum(t["seconds"] for t in tasks.values()),
        by_phase={phase: concurrency(rows) for phase, rows in groups.items()},
        proof_to_pr_seconds=publication,
        leader=leader,
    )
