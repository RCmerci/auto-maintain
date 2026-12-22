"""Allocate owned Logseq pages and compare supplied notes with live blocks."""

import fcntl
import json
import re
import subprocess
from pathlib import Path

from constraints import digest, instant, require
from run_state import note_text


def cli(state, *args):
    result = json.loads(
        subprocess.check_output(
            ["logseq", *args, "--graph", state.run["graph"], "--output", "json"], timeout=60, text=True
        )
    )
    require(result["status"] == "ok", "Logseq command failed")
    return result.get("data")


def read(state, name):
    require(re.fullmatch(r"maintain-cycle-[0-9]{4,}", name), "Invalid cycle page name")
    root = cli(state, "show", "--page", name, "--linked-references", "false")["root"]
    require(root["block/name"] == name, "Unexpected page")
    return root


def owned(state, cycle):
    name, page_id = state.pages[cycle]
    root = read(state, name)
    owners = [
        c["block/title"]
        for b in root["block/children"]
        if b["block/title"] == "运行上下文"
        for c in b.get("block/children", [])
        if c["block/title"].startswith("run_id ")
    ]
    require(
        root["db/id"] == page_id
        and len(owners) == 1
        and owners[0].split("，", 1)[0] == "run_id " + state.run["run_id"],
        "Missing or conflicting page owner",
    )
    return root


def present(root, key, event):
    title, lines = note_text(key, event)
    matches = [b for b in root["block/children"] if b["block/title"].endswith(f"（{key}）")]
    if matches:
        require(
            len(matches) == 1
            and matches[0]["block/title"] == title
            and [c["block/title"] for c in matches[0].get("block/children", [])] == lines,
            "Existing entry differs. Reconcile before retrying.",
        )
    return bool(matches)


def markdown(title, lines):
    return "- " + title + "".join("\n  - " + line for line in lines)


def append(state, page_id, body):
    cli(state, "upsert", "block", "--target-id", str(page_id), "--pos", "last-child", "--blocks", body)


def write_cycle(state, key, apply):
    event = state.events[key]
    require(event["kind"] == "note", "Expected a note event")
    root = owned(state, event["cycle"])
    body = markdown(*note_text(key, event))
    if not present(root, key, event) and apply:
        append(state, root["db/id"], body)
        require(present(owned(state, event["cycle"]), key, event), "Note readback failed")
    print(body)


def context_lines(state, cycle, lines):
    run = state.run
    require(
        isinstance(lines, list)
        and lines
        and all(
            isinstance(line, str) and line.strip() == line and len(line.splitlines()) == 1 and "#" not in line
            for line in lines
        ),
        "Supply plain context lines",
    )
    return [
        f"run_id {run['run_id']}，第 {cycle} 轮",
        f"仓库 {run['host']}/{run['repo']}，repo_id {run['repo_id']}",
        f"原始分支 {run['branch']}，初始版本 {run['base']}，本轮基线 {state.tip}",
        f"开始 {run['started_at']}，截止 {run['deadline']}",
        f"skills_sha {run['skills_sha']}",
        *lines,
    ]


def allocate(state, data, record):
    cycle = data["cycle"]
    require(re.fullmatch(r"[0-9]+", cycle), "Invalid cycle")
    graph_id = digest(state.run["graph"].casefold().encode())
    lock = Path.home() / ".local/state/auto-maintain" / (graph_id + ".alloc.lock")
    lock.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with lock.open("a") as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        key = cycle + "-allocation"
        if key in state.events:
            intent = state.events[key]
            require(intent["lines"][5:] == data["lines"], "Context changed during retry")
        else:
            require(cycle not in state.pages, "Cycle is already bound")
            query = '[:find ?id ?n :where [?id :block/name ?n] [(clojure.string/starts-with? ?n "maintain-cycle-")]]'
            pairs = cli(state, "query", "--query", query)["result"]
            numbers = [int(n[15:]) for _, n in pairs if re.fullmatch(r"maintain-cycle-[0-9]+", n)]
            name = f"maintain-cycle-{max(numbers, default=0) + 1:04d}"
            intent = dict(
                kind="allocation", cycle=cycle, page=name, lines=context_lines(state, cycle, data["lines"])
            )
            record(key, intent)
            cli(state, "upsert", "page", "--page", name)
            root = read(state, name)
            require(not root["block/children"], "Page collision")
            append(state, root["db/id"], markdown("运行上下文", intent["lines"]))
        name = intent["page"]
        root = read(state, name)
        headings = [b for b in root["block/children"] if b["block/title"] == "运行上下文"]
        require(
            len(headings) == 1
            and [c["block/title"] for c in headings[0]["block/children"]] == intent["lines"],
            "Page context differs. Reconcile the reserved page before retrying.",
        )
        event = dict(kind="page", cycle=cycle, page=name, page_id=root["db/id"])
        record(cycle + "-page", event)
        owned(state, cycle)
        return event


def history(state, data):
    pages = []
    unclassified = []
    names = data["pages"]
    require(isinstance(names, list) and len(names) == len(set(names)), "Supply unique cycle pages")
    since = instant(data["since"]) if "since" in data else None
    until = instant(data["until"]) if "until" in data else None
    require(not since or not until or since < until, "Invalid history interval")
    run = state.run
    for name in names:
        root = read(state, name)
        try:
            (context,) = [b for b in root["block/children"] if b["block/title"] == "运行上下文"]
            lines = [b["block/title"] for b in context["block/children"]]
            (owner,) = [line for line in lines if line.startswith("run_id ")]
            (repo,) = [line for line in lines if line.startswith("仓库 ")]
            (branch,) = [line for line in lines if line.startswith("原始分支 ")]
            (start,) = [line for line in lines if line.startswith("开始 ")]
            if not re.fullmatch(r"run_id [A-Za-z0-9_-]+，第 [0-9]+ 轮", owner):
                raise ValueError("Unknown owner")
            stamp = start[3:].split("，")[0]
            if not re.search(r"(?:Z|[+-][0-9]{2}:[0-9]{2})$", stamp):
                raise ValueError("Unknown timestamp")
            observed = instant(stamp)
        except (KeyError, ValueError, TypeError):
            unclassified.append(name)
            continue
        if (
            repo == f"仓库 {run['host']}/{run['repo']}，repo_id {run['repo_id']}"
            and branch.startswith(f"原始分支 {run['branch']}，")
            and (not since or since <= observed)
            and (not until or observed < until)
        ):
            pages.append(root)
    return dict(matches=pages, unclassified=unclassified)


def execute(state, action, data, record):
    require("graph" not in data, "Only the original run selects the graph")
    if action == "open":
        return allocate(state, data, record)
    if action == "history":
        return history(state, data)
    roots = {c: owned(state, c) for c in state.pages}
    missing = []
    for key, e in state.events.items():
        if e["kind"] == "note" and not present(roots[e["cycle"]], key, e):
            missing.append(key)
        if e["kind"] == "allocation":
            root = roots.get(e["cycle"])
            if not root:
                missing.append(key)
            else:
                contexts = [
                    [c["block/title"] for c in b["block/children"]]
                    for b in root["block/children"]
                    if b["block/title"] == "运行上下文"
                ]
                require(
                    e["page"] == root["block/name"] and contexts == [e["lines"]], "Allocation context changed"
                )
    require(not missing, f"Missing entries: {missing}")
    return dict(pages=len(roots), missing=missing)
