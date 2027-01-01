"""Run one explicit Herdr assignment and reconcile its owned session."""

import base64
import json
import os
import re
import shlex
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from constraints import (
    canonical,
    digest,
    file_digest,
    instant,
    label,
    relative,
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


def herdr(vm, *args, output=True):
    require(
        os.environ.get("HERDR_ENV") == "1" and vm.lower() not in ("local", "localhost"),
        "Use a verified Herdr VM",
    )
    result = subprocess.check_output(["herdr", "--machine", vm, *args], text=True, timeout=30)
    return json.loads(result)["result"] if output else result


def inventory(vm, name):
    return find_agent(herdr(vm, "agent", "list")["agents"], name)


def find_agent(agents, name):
    matches = [a for a in agents if a["name"] == name]
    require(len(matches) <= 1, "Ambiguous worker identity")
    return matches[0] if matches else None


def shell(vm, pane, workspace):
    proc = herdr(vm, "pane", "process-info", "--pane", pane)["process_info"]["foreground_processes"]
    require(
        len(proc) == 1 and proc[0]["name"] in ("bash", "zsh", "sh", "fish") and proc[0]["cwd"] == workspace,
        "Expected only the verified remote shell",
    )


def start(state, spec, record, root):
    prompt = brief(state, spec)
    key, vm, name = map(label, (spec["task"], spec["vm"], spec["agent"]))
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
    helper = Path(spec["helper"])
    require(
        helper.is_absolute() and helper.is_file() and file_digest(helper) == spec["helper_sha256"],
        "Use the verified Herdr helper path and digest",
    )
    args = [sys.executable, str(helper), vm]
    require(
        json.loads(subprocess.check_output(args, timeout=30))["available"] > 0 and not inventory(vm, name),
        "Worker exists or VM is full",
    )
    record(key + "-intent", dict(kind="intent", cycle=cycle, action="start", task=key, agent=name, vm=vm))
    pane = herdr(
        vm,
        "tab",
        "create",
        "--workspace",
        spec["workspace_id"],
        "--cwd",
        spec["workspace"],
        "--label",
        key,
        "--no-focus",
    )["root_pane"]["pane_id"]
    record(key, dict(task, kind="task", pane=pane, brief_sha256=digest(prompt.encode())))
    (root / (key + ".brief")).write_text(prompt)
    shell(vm, pane, spec["workspace"])
    token = base64.b64encode(canonical(policy(state, spec))).decode("ascii")
    guard = file_digest(Path(__file__).with_name("worker-guard.js"))
    marker = "am-" + digest((token + guard).encode())[:20]
    herdr(vm, "pane", "run", pane, "export AM_WORKER_POLICY=" + token, output=False)
    require(datetime.now(timezone.utc) < deadline, "Assignment expired before start")
    require(file_digest(helper) == spec["helper_sha256"], "Herdr helper changed")
    subprocess.run([*args, "--start", name, "pi", pane], check=True, timeout=45, stdout=subprocess.PIPE)
    for _ in range(20):
        agent = inventory(vm, name)
        if agent:
            require(agent.get("pane_id") == pane, "Worker started in another pane")
            screen = herdr(vm, "agent", "read", name, "--source", "visible", output=False)
            if marker in screen:
                break
            require(not re.search(r"am-[0-9a-f]{20}", screen), "Wrong worker guard")
        time.sleep(0.5)
    else:
        raise SystemExit("Unconfirmed worker guard startup")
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
    herdr(vm, "agent", "prompt", name, prompt, output=False)
    record(key + "-sent", dict(kind="receipt", cycle=cycle, intent=key + "-intent", evidence="prompt sent"))
    return dict(task=key, agent=name, pane=pane)


def consumer_exits(state, key, extra):
    consumers = set(extra)
    consumers.update(k for k, task in state.tasks.items() if key in task.get("uses", []))
    require(key not in consumers and consumers <= state.tasks.keys(), "Unknown or self-referencing consumer")
    require(all(state.tasks[k]["status"] != "running" for k in consumers), "Active consumer")
    return {k: state.tasks[k]["exited_key"] for k in sorted(consumers)}


def record_release(state, key, receipt, record):
    """Resume the two journal appends without ever repeating the VM operation."""
    task = state.tasks[key]
    require(key + "-stop" not in state.pending_writes, "Reconcile pane closure first")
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
        require(not inventory(task["vm"], task["agent"]), "Reconcile live worker")
        record(key + "-release", resource)
    record(
        key + "-released",
        dict(kind="receipt", cycle=task["cycle"], intent=intent, evidence="VM release confirmed"),
    )
    return receipt


def terminal_width(row):
    """Count printable cells, leaving complex terminal sequences for manual review."""
    if not row.isprintable():
        return None
    return sum(
        2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        for char in row
        if not unicodedata.combining(char)
    )


def transcript_lines(text):
    """Split a Herdr read into rows, ignoring one trailing command newline."""
    return text.removesuffix("\n").split("\n")


def scrollback_thumb_redrawn(before, after, width):
    """Verify scrollback differs only in scrollbar thumb cells across full-width tracks."""
    if any(terminal_width(row) != width for row in before + after):
        return False
    if any(old[:-1] != new[:-1] for old, new in zip(before, after)):
        return False
    return all({row[-1] for row in rows} == {"│", "┃"} for rows in (before, after))


def decorated_to_plain(decorated, plain, width):
    """Verify decorated rows are plain text padded to a complete thin-then-thick scrollbar."""
    if len(decorated) != len(plain) or len(decorated) < 10:
        return False
    if decorated[-6:] != plain[-6:]:
        return False
    body, plain_body = decorated[:-6], plain[:-6]
    if any(terminal_width(row) != width for row in body):
        return False
    track = "".join(row[-1] for row in body)
    if not re.fullmatch("│{2,}┃{2,}", track):
        return False
    return all(old[:-1].rstrip(" ") == new for old, new in zip(body, plain_body))


def only_scrollbar_changed(reviewed, live, vm, name):
    """Verify scrollbar-only changes, including a redrawn decorated visible viewport."""
    before, after = transcript_lines(reviewed), transcript_lines(live)
    if len(before) != len(after) or len(before) < 10 or before[-6:] != after[-6:]:
        return False
    footer = before[-6:]
    if footer[0] or footer[2]:
        return False
    if not re.fullmatch("─+", footer[1]) or footer[3] != footer[1]:
        return False
    width = len(footer[1])
    visible = transcript_lines(herdr(vm, "agent", "read", name, "--source", "visible", output=False))
    if len(visible) < 10:
        return False
    start = len(after) - len(visible)
    if start < 0:
        return False
    before_history, after_history = before[:start], after[:start]
    history_changed = before_history != after_history
    if history_changed and not scrollback_thumb_redrawn(before_history, after_history, width):
        return False
    before_visible, after_visible = before[start:], after[start:]
    if visible in (before_visible, after_visible):
        if before_visible == after_visible:
            return history_changed
        return decorated_to_plain(before_visible, after_visible, width)
    return (
        before_visible == after_visible
        and history_changed
        and decorated_to_plain(visible, before_visible, width)
    )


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
    status, path = archive_transcript(task, key, root)
    report = dict(agent_status=status, transcript=str(path))
    record(
        f"{key}-read-{len(state.events)}", dict(kind="observation", cycle=task["cycle"], task=key, **report)
    )
    return report


def archive_transcript(task, key, root):
    vm, name = task["vm"], task["agent"]
    agent = inventory(vm, name)
    require(
        agent and agent["pane_id"] == task["pane"] and task["status"] == "running", "Reconcile live worker"
    )
    transcript = read_transcript(vm, name)
    sha = digest(transcript.encode())
    path = root / f"{key}-{sha}.txt"
    if path.exists():
        require(not path.is_symlink() and file_digest(path) == sha, "Worker archive changed")
    else:
        with path.open("x") as stream:
            stream.write(transcript)
    return agent["agent_status"], path


def stop_reviewed(state, key, previous, record, root):
    task = state.tasks[key]
    vm, name, pane, cycle = task["vm"], task["agent"], task["pane"], task["cycle"]
    require(previous.parent == root and not previous.is_symlink(), "Invalid worker archive")
    content = previous.read_bytes()
    require(previous == root / f"{key}-{digest(content)}.txt", "Worker archive changed")
    status, path = archive_transcript(task, key, root)
    require(status in ("done", "idle"), "Active or uncertain worker")
    if previous != path and not only_scrollbar_changed(content.decode(), path.read_text(), vm, name):
        change = dict(
            status="review_required", transcript=str(path), sha256=file_digest(path), previous=str(previous)
        )
        print(json.dumps(change))
        raise SystemExit("Worker output changed. Review the archived change before closing")
    intent = key + "-stop"
    require(intent not in state.events, "Exit already requested. Reconcile worker state")
    record(intent, dict(kind="intent", cycle=cycle, action="stop", task=key, agent=name, pane=pane))
    herdr(vm, "agent", "send-keys", name, "ctrl+d", output=False)
    for _ in range(20):
        if not inventory(vm, name):
            break
        time.sleep(0.5)
    else:
        raise SystemExit("Reconcile exit before retrying")
    shell(vm, pane, task["workspace"])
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
    herdr(vm, "pane", "close", pane, output=False)
    record(
        key + "-closed",
        dict(kind="receipt", cycle=cycle, intent=intent, evidence="Verified worker exit and pane closure"),
    )
    return dict(task=key, status="exited")


def read_transcript(vm, name):
    return herdr(vm, "agent", "read", name, "--source", "recent-unwrapped", "--lines", "200", output=False)


def observe(state, selected, changes_only, deploy):
    """Return live facts without updating the last archived observation."""
    tasks = {selected: state.tasks[selected]} if selected else state.tasks
    running = {key: t for key, t in tasks.items() if t["status"] == "running"}
    require(not selected or selected in running, "Select a running worker")
    machines = {task["vm"] for task in running.values()}
    agents = {vm: herdr(vm, "agent", "list")["agents"] for vm in machines}
    details = {}
    if deploy and running:
        require(len(machines) == 1, "Select workers from a single verified VM")
        target = json.loads(deploy.read_text())
        remote_tools(target, False)
        command = shlex.join([str(Path(target["directory"]) / "vm.py"), "observe"])
        details = json.loads(
            subprocess.check_output(
                ["ssh", "-o", "BatchMode=yes", "--", target["vm"], command],
                input=json.dumps({key: t["directory"] for key, t in running.items()}),
                text=True,
                timeout=30,
            )
        )
        require(details.keys() == running.keys(), "Incomplete VM observations")
    result = {}
    for key, task in running.items():
        vm, name = task["vm"], task["agent"]
        agent = find_agent(agents[vm], name)
        require(agent and agent["pane_id"] == task["pane"], "Reconcile live worker " + key)
        text = read_transcript(vm, name)
        status = agent["agent_status"]
        previous = task.get("observation", {})
        unchanged = (
            previous.get("agent_status") == status
            and Path(previous.get("transcript", "")).name == key + "-" + digest(text.encode()) + ".txt"
        )
        if changes_only and unchanged and not deploy:
            continue
        now = datetime.now(timezone.utc)
        result[key] = dict(
            agent_status=status,
            tail="" if unchanged and changes_only else text[-600:],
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
        require(previous and previous["agent_status"] in ("done", "idle"), "Archive and review final status")
        reviewed = previous["transcript"]
        if reviewed_sha256 is not None:
            require(re.fullmatch("[a-f0-9]{64}", reviewed_sha256), "Invalid review digest")
            reviewed = str(root / f"{key}-{reviewed_sha256}.txt")
        result = stop_reviewed(state, key, Path(reviewed), record, root)
        if not services_empty:
            return result
    require(services_empty, "Confirm services and consumers before cleanup")
    require(
        task["status"] == "exited" and not inventory(task["vm"], task["agent"]), "Reconcile worker exit first"
    )
    intent = key + "-cleanup"
    clearance = dict(
        task=task["directory"], intent=intent, exit=task["exited_key"], services=[], consumers=exits
    )
    record(intent, dict(kind="intent", cycle=task["cycle"], action="release", task=key, clearance=clearance))
    return clearance
