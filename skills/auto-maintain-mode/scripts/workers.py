"""Run one explicit hc assignment and reconcile its owned session."""

import base64
import fcntl
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from constraints import (
    canonical,
    digest,
    file_digest,
    instant,
    label,
    relative,
    remote_machine,
    require,
    text_field,
)
from decisions import claim
from operations import remote_tools
from run_state import MODES


def policy(state, spec):
    fields = ("phase", "task", "cycle", "repo", "workspace", "directory", "poteto", "deadline")
    grant = {k: spec[k] for k in fields}
    role = spec["phase"]
    recipes = spec.get("recipes", {})
    require(isinstance(recipes, dict) and (role != "publish" or not recipes), "Invalid worker recipes")
    for name, sha in recipes.items():
        require(label(name) not in ("freeze", "commit") and re.fullmatch("[a-f0-9]{64}", sha), "Invalid recipe")
    commands = {"implement": ["freeze"], "publish": ["commit"]}.get(role, [])
    inputs = [str(Path(state.tasks[key]["directory"]) / "evidence") for key in spec.get("uses", [])]
    return dict(
        grant, parent=state.tip, paths=spec.get("paths", []), inputs=inputs,
        recipes=recipes, commands=commands + sorted(recipes),
    )


def brief(state, spec):
    role = spec["phase"]
    mode = spec.get("mode")
    require(role in ("baseline", "investigate", "implement", "verify", "publish"), "Unknown role")
    require(
        (mode in MODES if role in ("investigate", "implement", "verify") else mode is None),
        "Expected one specialist for this role",
    )
    roots = spec.get("paths", [])
    require(isinstance(roots, list), "Supply a list of product paths")
    require((role == "implement") == bool(roots), "Only implementers have explicit product write paths")
    for path in roots:
        require(".git" not in (part.lower() for part in relative(path).parts), "No Git metadata in worker paths")
    for key in ("workspace", "repo", "directory", "poteto"):
        path = Path(spec[key])
        require(
            path.is_absolute() and ".." not in path.parts and path != Path("/") and str(path) == spec[key],
            "Use normalized absolute VM paths",
        )
    grant = policy(state, spec)
    p = spec["poteto"]
    lines = [
        f"Read {p}/worker.md before anything else.",
        f"Use $poteto-mode from {p}/SKILL.md for this task.",
    ]
    capture = spec.get("capture", "none")
    path = Path(spec["workspace"])
    if mode or capture != "none":
        require(path.name == state.run["skills_sha"], "Use the pinned specialist workspace")
    if mode:
        lines.append(
            f"Read {path}/.pi/skills/auto-maintain-{mode}-mode/SKILL.md. Follow the {role} section only. "
            "Supply only your role's share of the cycle evidence."
        )
    require(
        capture in ("none", "screenshots", "recordings")
        and (capture == "none" or role in ("investigate", "baseline", "verify") and spec.get("app")),
        "Conflicting capture assignment",
    )
    if capture != "none":
        lines.append(f"Use the before-after skill at {path}/.pi/skills/before-after/SKILL.md on this VM.")
        if role == "verify":
            lines.append(
                "Capture After on the frozen candidate. Use the approved Before capture to produce and "
                "inspect the side-by-side comparison. Follow the skill for trimming, layout, title and styling. "
                f"Run compare.py with --context {label(state.run['run_id'])} {label(spec['cycle'])} "
                f"{label(spec['task'])} CASE for each visual case. Replace CASE with the assigned case ID. "
                "Return each private bundle and the SHA-256 of its <output>.json receipt. Report missing inputs."
            )
        else:
            lines.append("Capture Before on the recorded parent and retain the original for the verifier.")
    if role == "publish":
        require(not spec.get("app"), "No app operations in a publisher brief")
        lines.append(
            "Wait for the leader to place evidence/permit.json. Run am-run commit once and report "
            "evidence/receipt.json. Never retry an uncertain operation."
        )
    lines.extend(
        [
            f"Role: {role}. Task: {label(spec['task'])}. Hard stop: {spec['deadline']}.",
            f"Read applicable project rules at {spec['repo']}. Parent: {state.tip}.",
            "Goal: " + text_field(spec, "goal"),
            "Scope: " + text_field(spec, "scope"),
            "Use private work and evidence under " + spec["directory"] + ". Leave release to the leader.",
            "Use absolute paths with read, ls, grep, edit and write. "
            "Write reports under evidence/reports and probes under work/probes unless publishing.",
            "Allowed bash calls (exact strings only): "
            + (", ".join("am-run " + key for key in grant["commands"]) or "none")
            + ". Report any missing operation. Do not improvise a command.",
            "Approved recipe digests: " + json.dumps(grant["recipes"], sort_keys=True),
            "Product edits: " + (", ".join(roots) if roots else "none") + ".",
            "Operate only on this VM. Do not spawn or delegate. Never change permissions, governing skills, "
            "deadlines, scope, acceptance criteria or memory. No destructive actions or shared process control.",
            "Only commit locally with a current commit permit. No pushes, PR writes or uploads."
            if role == "publish"
            else "No commits, external writes, uploads or publication.",
        ]
    )
    if role == "implement":
        diagnosis = state.evidence.writer_diagnosis(state, spec)
        lines.append("Stop before editing if a timing dependency lacks a confirmed cause on this parent.")
        if diagnosis:
            lines.append("Confirmed cause: " + diagnosis["cause"])
            lines.append("Supporting evidence: " + diagnosis["evidence"])
    elif role == "investigate":
        lines.append("For timing defects, explain the event order and evidence for the cause or report uncertainty.")
    if role in ("implement", "verify"):
        plan = state.evidence.plans[spec["cycle"]]
        for case, task in plan["cases"].items():
            if role == "implement" or task == spec["task"]:
                detail = plan["checks"].get(case)
                lines.append(f"Case {case}" + (f": {detail}" if detail else ""))
        if role == "implement":
            lines.append(
                "Choose targeted self-checks for the risks. Honor project requirements. "
                "Report what ran, gaps and reusable inputs."
            )
        else:
            lines.append(
                "Independently check assigned cases. Reuse a build only after verifying its frozen tree, "
                "inputs and digest. Isolate mutable state. Report blocking findings promptly so the leader "
                "can reassess remaining work."
            )
    if spec.get("app"):
        lines.extend(
            [
                "Assigned app operation: " + text_field(spec, "app"),
                "Observe the actual build and stated fixture. Reopen to check persistence when relevant. "
                "Record visible results and gaps. Never capture authentication or unrelated windows.",
            ]
        )
    lines.extend(
        [
            "Allowed capture: " + capture + ".",
            "Acceptance: " + text_field(spec, "acceptance"),
            "Report identities, observations, artifact paths, limitations and resources to the leader. "
            "Never infer acceptance from a command exit.",
        ]
    )
    return "\n".join(lines)


def hc(*args):
    try:
        result = subprocess.check_output(["hc", "--json", *args], text=True, timeout=30)
    except subprocess.SubprocessError:
        raise SystemExit(f"hc {args[0]} failed. Inspect the terminal and journal before retrying") from None
    return json.loads(result)


def inventory(required):
    listing = hc("ls")
    machines = {m["name"]: [] for m in listing["machines"] if m["state"] == "connected"}
    require(required <= machines.keys(), "Connect the verified hc machine")
    for terminal in listing["terminals"]:
        vm, sep, _ = terminal["address"].partition("/")
        if sep and vm in machines:
            machines[vm].append(terminal)
    return machines


def live_worker(task, machines):
    terminal = next((t for t in machines[task["vm"]] if t["address"] == task["terminal"]), None)
    require(
        terminal and terminal.get("name") == task["agent"] and terminal["cwd"] == task["workspace"]
        and terminal["state"] == "live" and terminal.get("agent") == "pi" and terminal.get("status"),
        "Reconcile live worker " + task["agent"],
    )
    return terminal["status"]


def worker_absent(task):
    return all(
        t.get("name") != task["agent"] and t["address"] != task["terminal"]
        for t in inventory({task["vm"]})[task["vm"]]
    )


def start(state, spec, record, root):
    prompt = brief(state, spec)
    key, vm, name = label(spec["task"]), remote_machine(spec["vm"]), label(spec["agent"])
    cycle = spec["cycle"]
    require(
        key not in state.events and key + "-intent" not in state.events,
        "Reconcile any prior dispatch",
    )
    require(not state.pending_writes, "Reconcile outstanding external actions")
    deadline = instant(spec["deadline"])
    require(
        instant(state.run["started_at"]) <= datetime.now(timezone.utc) < deadline <= instant(state.run["deadline"]),
        "Task deadline crosses the work window",
    )
    require(Path(spec["directory"]).parts[-2:] == ("tasks", key), "Wrong managed task directory")
    require(not state.holds or spec.get("item") and state.allowed(spec["item"]), "Unrelated dispatch on hold")
    if spec["phase"] == "investigate":
        item = state.items[spec["item"]]
        require(
            item["revision"] == state.tip and item in state.eligible_items(),
            "Select a current investigation",
        )
    if spec["phase"] in ("implement", "verify", "publish"):
        plan = state.evidence.plans[cycle]
        require(
            plan["item"] == spec["item"]
            and plan["parent"] == state.tip
            and plan["version"] == state.versions[spec["item"]],
            "Stale assignment",
        )
        if spec["phase"] == "publish":
            state.gate(cycle)
        else:
            require(cycle not in state.verified, "Cycle already verified")
        if spec["phase"] == "verify":
            require(
                cycle in state.evidence.frozen and key in plan["cases"].values(),
                "No frozen tree or missing verifier assignment",
            )
            require(
                not any(
                    t.get("agent") == name and t["cycle"] == cycle and t["phase"] == "implement"
                    for t in state.tasks.values()
                ),
                "Assign a fresh verifier",
            )
        if spec["phase"] == "implement":
            require(
                cycle not in state.evidence.frozen
                and not any(t["cycle"] == cycle and t["phase"] == "verify" for t in state.tasks.values()),
                "Changes during verification require a fresh cycle",
            )
    task = {
        k: spec[k]
        for k in (
            "cycle",
            "phase",
            "vm",
            "agent",
            "workspace",
            "repo",
            "checkout_identity",
            "directory",
            "deadline",
            "leases",
            "paths",
            "mode",
            "capture",
            "item",
            "uses",
            "recipes",
        )
        if k in spec
    }
    for owner in task.get("uses", []):
        require(state.tasks[owner]["status"] != "released", "Referenced work directory has been released")
    claim(state.tasks, task)
    require(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", name), "Invalid hc terminal name")
    token = base64.b64encode(canonical(policy(state, spec))).decode("ascii")
    guard = file_digest(Path(__file__).with_name("worker-guard.js"))
    marker = "am-" + digest((token + guard).encode())[:20]
    with open(__file__, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        terminals = inventory({vm})[vm]
        require(
            len(terminals) < 4 and all(t.get("name") != name for t in terminals),
            "Worker exists or VM is full",
        )
        require(datetime.now(timezone.utc) < deadline, "Assignment expired before start")
        record(key + "-intent", dict(kind="intent", cycle=cycle, action="start", task=key, agent=name, vm=vm))
        (root / (key + ".brief")).write_text(prompt)
        launch = hc(
            "run", "--bg", "--on", vm, "--name", name, "--cwd", spec["workspace"],
            "--no-notify", "--outlive-parent", "--", "env", "AM_WORKER_POLICY=" + token, "pi", "--no-session",
        )
        terminal = launch["address"]
        require(
            re.fullmatch(re.escape(vm) + r"/t[a-z0-9]+", terminal) and launch["name"] == name,
            "Unexpected hc terminal",
        )
        task["terminal"] = terminal
        record(key, dict(task, kind="task", brief_sha256=digest(prompt.encode())))
    ready = hc("wait", terminal, "--timeout", "20")
    require(ready["reason"] == "status" and ready["status"] == "idle", "Check pi startup")
    require(live_worker(task, inventory({vm})) == "idle", "Expected idle pi worker")
    screen = hc("read", terminal, "--lines", "0")["text"]
    require(marker in screen, "Unconfirmed worker guard startup")
    require(datetime.now(timezone.utc) < deadline, "Assignment expired before prompt")
    if spec["phase"] == "investigate":
        record(
            key + "-clock",
            dict(
                kind="discovery_start",
                mode=spec["mode"],
                cycle=cycle,
                at=datetime.now(timezone.utc).isoformat(),
            ),
        )
    delivery = hc("send", terminal, "--if", "idle", "--", prompt)
    require(delivery.get("started") is True, "Unconfirmed pi turn. Inspect hc read before any retry")
    record(key + "-sent", dict(kind="receipt", cycle=cycle, intent=key + "-intent", evidence="pi started the assigned turn"))
    return dict(task=key, agent=name, terminal=terminal)


def consumer_exits(state, key, extra):
    consumers = set(extra)
    consumers.update(k for k, task in state.tasks.items() if key in task.get("uses", []))
    require(key not in consumers and consumers <= state.tasks.keys(), "Unknown or self-referencing consumer")
    require(all(state.tasks[k]["status"] != "running" for k in consumers), "Active consumer")
    return {k: state.tasks[k]["exited_key"] for k in sorted(consumers)}


def record_release(state, key, receipt, record):
    """Resume the two journal appends without ever repeating the VM operation."""
    task = state.tasks[key]
    require(key + "-stop" not in state.pending_writes, "Reconcile terminal closure first")
    intent = key + "-cleanup"
    cleanup = state.events.get(intent)
    require(
        cleanup
        and cleanup["kind"] == "intent"
        and cleanup["action"] == "release"
        and cleanup["task"] == key
        and cleanup["clearance"]["exit"] == task["exited_key"]
        and receipt == dict(task=task["directory"], released=True, intent=intent)
        and receipt["released"] is True,
        "Verify task release",
    )
    resource = dict(kind="resource", task=key, cycle=task["cycle"], status="released", receipt=receipt)
    if task["status"] == "released":
        require(state.events.get(key + "-release") == resource, "Conflicting release record")
    else:
        require(task["status"] == "exited" and intent in state.pending_writes, "Reconcile worker exit first")
        require(worker_absent(task), "Reconcile live worker")
        record(key + "-release", resource)
    record(
        key + "-released",
        dict(kind="receipt", cycle=task["cycle"], intent=intent, evidence="VM release confirmed"),
    )
    return receipt


def read_worker(task, machines):
    status = live_worker(task, machines)
    output = hc("read", task["terminal"], "--lines", "200")
    report = dict(agent_status=status, complete=output["complete"], how=output["how"], why=output.get("why"))
    return report, output["text"]


def execute(state, action, spec, record, root):
    if action == "brief":
        return dict(brief=brief(state, spec))
    if action == "start":
        return start(state, spec, record, root)
    key = label(spec["task"])
    task = state.tasks[key]
    if set(spec) != {"task"}:
        for field in ("cycle", "vm", "agent", "directory", "workspace"):
            require(task[field] == spec[field], "Worker identity changed")
    report = archive_transcript(task, key, root)
    record(
        f"{key}-read-{len(state.events)}", dict(kind="observation", cycle=task["cycle"], task=key, **report)
    )
    return report


def archive_transcript(task, key, root):
    require(task["status"] == "running", "Reconcile live worker")
    report, transcript = read_worker(task, inventory({task["vm"]}))
    sha = digest(transcript.encode())
    path = root / f"{key}-{sha}.txt"
    if path.exists():
        require(not path.is_symlink() and file_digest(path) == sha, "Worker archive changed")
    else:
        with path.open("x") as stream:
            stream.write(transcript)
    return dict(report, transcript=str(path))


def stop_reviewed(state, key, previous, record, root):
    task = state.tasks[key]
    name, terminal, cycle = task["agent"], task["terminal"], task["cycle"]
    require(previous.parent == root and not previous.is_symlink(), "Invalid worker archive")
    require(previous == root / f"{key}-{file_digest(previous)}.txt", "Worker archive changed")
    current = archive_transcript(task, key, root)
    require(current["agent_status"] in ("done", "idle") and current["complete"], "Active or incomplete worker")
    path = Path(current["transcript"])
    if previous != path:
        change = dict(
            status="review_required", transcript=str(path), sha256=file_digest(path), previous=str(previous)
        )
        print(json.dumps(change))
        raise SystemExit("Worker output changed. Review the archived change before closing")
    intent = key + "-stop"
    require(intent not in state.events, "Exit already requested. Reconcile worker state")
    record(intent, dict(kind="intent", cycle=cycle, action="stop", task=key, agent=name, terminal=terminal))
    hc("keys", terminal, "ctrl+d")
    # An ordinary wait can return on idle before pi processes Ctrl+D.
    end = hc("wait", terminal, "--output", "auto-maintain: exit pending", "--timeout", "10")
    require(end["reason"] == "exit" and end["exit_code"] == 0, "Reconcile exit before retrying")
    if key + "-clock" in state.discovery.starts:
        record(
            key + "-end",
            dict(
                kind="discovery_end",
                cycle=cycle,
                start=key + "-clock",
                at=datetime.now(timezone.utc).isoformat(),
            ),
        )
    record(
        key + "-exited", dict(kind="resource", task=key, cycle=cycle, status="exited", transcript=str(path))
    )
    require(hc("rm", terminal)["removed"] == terminal, "Reconcile terminal removal")
    record(
        key + "-closed",
        dict(kind="receipt", cycle=cycle, intent=intent, evidence="Verified worker exit and terminal closure"),
    )
    return dict(task=key, status="exited")


def observe(state, selected, changes_only, deploy):
    """Return live facts without updating the last archived observation."""
    tasks = {selected: state.tasks[selected]} if selected else state.tasks
    running = {key: t for key, t in tasks.items() if t["status"] == "running"}
    require(not selected or selected in running, "Select a running worker")
    machines = {task["vm"] for task in running.values()}
    agents = inventory(machines) if running else {}
    details = {}
    if deploy and running:
        require(len(machines) == 1, "Select workers from a single verified VM")
        target = json.loads(deploy.read_text())
        require(target["vm"] in machines, "Deployment machine differs from worker")
        remote_tools(target, False)
        command = str(Path(target["directory"]) / "vm.py")
        details = json.loads(
            subprocess.check_output(
                ["hc", "exec", "--on", target["vm"], "-i", "--", command, "observe"],
                input=json.dumps({key: t["directory"] for key, t in running.items()}),
                text=True,
                timeout=30,
            )
        )
        require(details.keys() == running.keys(), "Incomplete VM observations")
    result = {}
    for key, task in running.items():
        report, text = read_worker(task, agents)
        previous = task.get("observation", {})
        unchanged = (
            all(previous.get(k) == v for k, v in report.items())
            and Path(previous.get("transcript", "")).name == key + "-" + digest(text.encode()) + ".txt"
        )
        if changes_only and unchanged and not deploy:
            continue
        preview = "\n".join(line for line in text.splitlines() if line.strip(" ─"))
        now = datetime.now(timezone.utc)
        result[key] = dict(
            **report,
            tail="" if unchanged and changes_only else preview[-600:],
            elapsed_seconds=(now - instant(state.timing[key])).total_seconds(),
            remaining_seconds=(instant(task["deadline"]) - now).total_seconds(),
            **details.get(key, {}),
        )
    return dict(
        tasks=result,
        observed_at=datetime.now(timezone.utc).isoformat(),
        pending_writes=list(state.pending_writes),
        holds=state.holds,
    )


def close_task(state, key, services_empty, consumers, record, root, reviewed_sha256):
    """Exit a reviewed worker and optionally issue its VM cleanup clearance."""
    task = state.tasks[key]
    require(not consumers or services_empty, "Consumers apply to cleanup only")
    retry = {key + "-cleanup"} if services_empty and task["status"] == "exited" else set()
    require(state.pending_writes.keys() <= retry, "Reconcile outstanding actions before closeout")
    exits = consumer_exits(state, key, consumers) if services_empty else None
    if task["status"] == "running":
        previous = task.get("observation")
        require(
            previous and previous["agent_status"] in ("done", "idle") and previous["complete"],
            "Archive and review complete final output",
        )
        reviewed = previous["transcript"]
        if reviewed_sha256 is not None:
            require(re.fullmatch("[a-f0-9]{64}", reviewed_sha256), "Invalid review digest")
            reviewed = str(root / f"{key}-{reviewed_sha256}.txt")
        result = stop_reviewed(state, key, Path(reviewed), record, root)
        if not services_empty:
            return result
    require(services_empty, "Confirm services and consumers before cleanup")
    require(
        task["status"] == "exited" and worker_absent(task), "Reconcile worker exit first"
    )
    intent = key + "-cleanup"
    clearance = dict(
        task=task["directory"], intent=intent, exit=task["exited_key"], services=[], consumers=exits
    )
    record(intent, dict(kind="intent", cycle=task["cycle"], action="release", task=key, clearance=clearance))
    return clearance
