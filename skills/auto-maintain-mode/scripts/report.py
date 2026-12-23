"""Read-only projections of observed maintenance facts."""

from collections import Counter
from datetime import datetime, timezone

from constraints import instant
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
        upstream=state.baseline,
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
