"""Run one explicit Herdr assignment and reconcile its owned session."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from constraints import (
    digest,
    file_digest,
    instant,
    label,
    relative,
    require,
    text_field,
)
from decisions import claim
from operations import window
from run_state import MODES


def brief(state, spec):
    role = spec["phase"]
    mode = spec.get("mode")
    require(role in ("baseline", "investigate", "implement", "verify", "publish"), "Unknown role")
    require(
        (mode in MODES if role in ("investigate", "implement", "verify") else mode is None),
        "Expected one specialist for this role",
    )
    roots = spec.get("paths", [])
    require((role == "implement") == bool(roots), "Only implementers have explicit product write paths")
    for path in roots:
        relative(path)
    for key in ("workspace", "repo", "directory", "poteto"):
        require(Path(spec[key]).is_absolute(), "Use absolute VM paths")
    p = spec["poteto"]
    lines = [
        f"Read {p}/worker.md before anything else.",
        f"Use $poteto-mode from {p}/SKILL.md for this task.",
    ]
    if mode:
        pin = state.run["skills_sha"]
        path = Path(spec["workspace"])
        require(path.name == pin, "Use the pinned specialist workspace")
        lines.append(
            f"Read {path}/.pi/skills/auto-maintain-{mode}-mode/SKILL.md. Follow the {role} section only."
        )
    capture = spec.get("capture", "none")
    require(
        capture in ("none", "screenshots", "recordings")
        and (capture == "none" or role in ("investigate", "baseline", "verify") and spec.get("app")),
        "Conflicting capture assignment",
    )
    if role == "publish":
        require(not spec.get("app"), "No app operations in a publisher brief")
    lines.extend(
        [
            f"Role: {role}. Task: {label(spec['task'])}. Hard stop: {spec['deadline']}.",
            f"Read applicable project rules at {spec['repo']}. Parent: {state.tip}.",
            "Goal: " + text_field(spec, "goal"),
            "Scope: " + text_field(spec, "scope"),
            "Use private work and evidence under " + spec["directory"] + ". Leave release to the leader.",
            "Product edits: " + (", ".join(roots) if roots else "none") + ".",
            "Operate only on this VM. Do not spawn or delegate. Never change permissions, governing skills, "
            "deadlines, scope, acceptance criteria or memory. No destructive actions or shared process control.",
            "Only the explicitly authorized publication step with a current permit is allowed."
            if role == "publish"
            else "No commits, external writes, uploads or publication.",
        ]
    )
    if spec.get("app"):
        lines.extend(
            [
                "Assigned app operation: " + text_field(spec, "app"),
                "Observe the actual build and stated fixture. Inspect persisted changes after reopening. "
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
    matches = [a for a in herdr(vm, "agent", "list")["agents"] if a["name"] == name]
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
        cycle in state.pages and key not in state.events and key + "-intent" not in state.events,
        "Bind a page and reconcile any prior dispatch",
    )
    require(not state.pending_writes, "Reconcile outstanding external actions")
    clock = window(state.run["started_at"], state.run["deadline"])
    deadline = instant(spec["deadline"])
    require(
        instant(clock["started_at"]) <= datetime.now(timezone.utc) < deadline <= instant(clock["wrap_up"]),
        "Task deadline crosses the work window",
    )
    require(Path(spec["directory"]).parts[-2:] == ("tasks", key), "Wrong managed task directory")
    require(not state.holds or spec.get("item") and state.allowed(spec["item"]), "Unrelated dispatch on hold")
    if spec["phase"] == "investigate":
        item = state.items[spec["item"]]
        require(
            item["mode"] == spec["mode"] and item["revision"] == state.tip and item in state.eligible_items(),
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
            require(
                cycle not in state.verified and spec["mode"] == state.items[spec["item"]]["mode"],
                "Invalid implementation assignment",
            )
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
            "directory",
            "deadline",
            "leases",
            "paths",
            "mode",
            "item",
            "uses",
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
    require(datetime.now(timezone.utc) < deadline, "Assignment expired before start")
    require(file_digest(helper) == spec["helper_sha256"], "Herdr helper changed")
    subprocess.run([*args, "--start", name, "pi", pane], check=True, timeout=45, stdout=subprocess.PIPE)
    for _ in range(20):
        agent = inventory(vm, name)
        if agent:
            require(agent.get("pane_id") == pane, "Worker started in another pane")
            break
        time.sleep(0.5)
    else:
        raise SystemExit("Unconfirmed worker startup")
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


def execute(state, action, spec, record, root):
    if action == "brief":
        return dict(brief=brief(state, spec))
    if action == "start":
        return start(state, spec, record, root)
    key = label(spec["task"])
    task = state.tasks[key]
    for field in ("cycle", "vm", "agent", "directory", "workspace"):
        require(task[field] == spec[field], "Worker identity changed")
    vm, name, pane, cycle = task["vm"], task["agent"], task["pane"], task["cycle"]
    agent = inventory(vm, name)
    if action in ("cleanup", "release"):
        intent = key + "-cleanup"
        require(task["status"] == "exited" and not agent, "Reconcile worker exit first")
        if action == "cleanup":
            require(spec["services"] == [], "Inspect active services")
            consumers = set(spec.get("consumers", []))
            consumers.update(k for k, t in state.tasks.items() if key in t.get("uses", []))
            require(all(state.tasks[c]["status"] != "running" for c in consumers), "Active consumer")
            clearance = dict(
                task=task["directory"],
                intent=intent,
                exit=task["exited_key"],
                services=[],
                consumers={k: state.tasks[k]["exited_key"] for k in sorted(consumers)},
            )
            record(intent, dict(kind="intent", cycle=cycle, action="release", task=key, clearance=clearance))
            return clearance
        require(
            intent in state.pending_writes
            and spec["receipt"] == dict(task=task["directory"], released=True, intent=intent),
            "Verify task release",
        )
        record(
            key + "-release",
            dict(kind="resource", task=key, cycle=cycle, status="released", receipt=spec["receipt"]),
        )
        record(
            key + "-released",
            dict(kind="receipt", cycle=cycle, intent=intent, evidence="VM release confirmed"),
        )
        return spec["receipt"]
    require(agent and agent["pane_id"] == pane and task["status"] == "running", "Reconcile live worker")
    transcript = herdr(
        vm, "agent", "read", name, "--source", "recent-unwrapped", "--lines", "200", output=False
    )
    path = root / (key + "-" + digest(transcript.encode()) + ".txt")
    path.write_text(transcript)
    if action == "status":
        report = dict(agent_status=agent["agent_status"], transcript=str(path))
        record(f"{key}-read-{len(state.events)}", dict(kind="observation", cycle=cycle, task=key, **report))
        return report
    require(agent["agent_status"] in ("done", "idle"), "Active or uncertain worker")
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
