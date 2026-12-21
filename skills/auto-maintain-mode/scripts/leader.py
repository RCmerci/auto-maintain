#!/usr/bin/env python3
"""Leader-only run journal, read-only GitHub inspection and owned Logseq notes."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def label(name):
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name), "Invalid identifier")


def oid(value):
    require(re.fullmatch(r"[0-9a-f]{40}", value), "Expected a full GitHub object ID")


def context(data):
    label(data["run_id"])
    require(re.fullmatch(r"[a-zA-Z0-9.-]+", data["host"]), "Invalid GitHub host")
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", data["repo"]), "Invalid repo")
    require(isinstance(data["repo_id"], int) and data["repo_id"] > 0 and data["branch"] and data["authorization"],
            "Missing repository identity, branch or authorization record")
    for key in ["base", "skills_sha"]:
        oid(data[key])
    deadline = datetime.fromisoformat(data["deadline"].replace("Z", "+00:00"))
    require(deadline.tzinfo, "Use an absolute deadline with a time zone")
    return {"context": data, "events": {}}


def record(state, key, event):
    label(key)
    events = state["events"]
    if key in events:
        require(events[key] == event, "Conflicting event. Inspect the saved record.")
        return
    require(re.fullmatch(r"[0-9]+", event["cycle"]), "Invalid cycle number")
    kind = event["kind"]
    if kind == "pr":
        for field in ("head", "tree", "parent"):
            oid(event[field])
        require(event["base"] and isinstance(event["number"], int) and event["number"] > 0,
                "Missing PR base or number")
        for previous in events.values():
            if previous["kind"] == "pr":
                require(previous["cycle"] != event["cycle"] and previous["number"] != event["number"],
                        "PR number or cycle already recorded")
    elif kind == "triage":
        require(event["token"] and event["decision"] in ("blocking", "addressed", "deferred", "dismissed"),
                "Invalid triage decision")
    elif kind == "refresh":
        oid(event["base"])
        require(event["evidence"], "Record the new baseline evidence")
    elif kind == "resume":
        oid(event["base"])
        require(event["authorization"] and event["evidence"] and event["number"],
                "Record explicit authorization and inclusion evidence")
    elif kind == "note":
        note_text(key, event)
    else:
        require(kind in ("task", "resource", "evidence", "phase", "finding", "authorization"),
                "Unknown run event")
    events[key] = event


def save(path, state):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        json.dump(state, tmp, ensure_ascii=False, indent=2)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def output(*args):
    return json.loads(subprocess.check_output(args, text=True, timeout=60))


def note_text(key, note):
    require(re.fullmatch(r"maintain-cycle-[0-9]{4,}", note["page"]), "Invalid cycle page")
    require(isinstance(note["lines"], list) and note["lines"], "Missing note lines")
    lines = []
    for line in [note["title"], *note["lines"]]:
        require(line.strip() and len(line.splitlines()) == 1 and line == line.strip(),
                "Use one nonempty line per block")
        line = re.sub(r"(?<!\w)#([0-9]+)", r"PR \1", line)
        require("#" not in line, "Use plain PR numbers and omit inline tags")
        lines.append(line)
    return f"{lines[0]}（{key}）", lines[1:]


def write_cycle(state, key, apply):
    event = state["events"][key]
    require(event["kind"] == "note", "Expected a note event")
    page = event["page"]
    title, lines = note_text(key, event)
    markdown = "- " + title + "".join("\n  - " + line for line in lines)

    def cli(*args):
        result = output("logseq", *args, "--graph", "Lambda RTC", "--output", "json")
        require(result["status"] == "ok", "Logseq command failed")
        return result.get("data")

    def inspect_page():
        root = cli("show", "--page", page, "--linked-references", "false")["root"]
        blocks = root["block/children"]
        owners = [c["block/title"] for b in blocks if b["block/title"] == "运行上下文"
                  for c in b.get("block/children", []) if c["block/title"].startswith("run_id ")]
        require(root["block/name"] == page and len(owners) == 1
                and owners[0].split("，", 1)[0] == "run_id " + state["context"]["run_id"],
                "Missing or conflicting page owner")
        matching = [b for b in blocks if b["block/title"].endswith(f"（{key}）")]
        if matching:
            require(len(matching) == 1 and matching[0]["block/title"] == title
                    and [c["block/title"] for c in matching[0].get("block/children", [])] == lines,
                    "Existing entry differs. Reconcile before retrying.")
        return root["db/id"], bool(matching)

    page_id, present = inspect_page()
    if apply and not present:
        cli("upsert", "block", "--target-id", str(page_id), "--pos", "last-child",
            "--blocks", markdown)
        require(inspect_page() == (page_id, True), "Note readback failed. Inspect before retrying.")
    print(markdown)


def unseen_reviews(api, number, decisions):
    unseen = []
    for path in (f"pulls/{number}/comments", f"issues/{number}/comments", f"pulls/{number}/reviews"):
        for page in api("/" + path, "--paginate", "--slurp"):
            for item in page:
                version = item.get("updated_at") or item.get("submitted_at")
                content = json.dumps([item.get("state"), item.get("body")]).encode()
                digest = hashlib.sha256(content).hexdigest()[:16]
                token = f"{path}/{item['id']}@{version}-{digest}"
                if token not in decisions:
                    unseen.append(dict(token=token, url=item["html_url"]))
    return unseen


def check_stack(state):
    run = state["context"]
    repo = run["host"] + "/" + run["repo"]

    def api(path="", *options):
        return output("gh", "api", "--hostname", run["host"], "repos/" + run["repo"] + path,
                      *options)

    require(api()["id"] == run["repo_id"], "GitHub repository identity changed")
    live = api("/git/ref/heads/" + quote(run["branch"], safe="/"))["object"]["sha"]
    events = list(state["events"].values())
    decisions = {e["token"]: e["decision"] for e in events if e["kind"] == "triage"}
    blocked = [token for token, decision in decisions.items() if decision == "blocking"]
    report = {"upstream": live, "prs": [], "blocking": blocked}
    base = run["branch"]
    parent = run["base"]
    merged = None
    fields = ("number,baseRefName,baseRefOid,headRefName,headRefOid,state,isDraft,"
              "isCrossRepository,mergeable,statusCheckRollup")
    for event in events:
        if event["kind"] == "refresh":
            require(base == run["branch"] and not merged, "Only refresh an unstacked baseline")
            parent = event["base"]
        if event["kind"] == "resume":
            require(merged == event["number"], "Resume must follow the confirmed merged tip")
            base, parent, merged = run["branch"], event["base"], None
        if event["kind"] != "pr":
            continue
        number = event["number"]
        branch = f"auto-maintain/{run['run_id']}/{event['cycle']}"
        pr = output("gh", "pr", "view", str(number), "--repo", repo, "--json", fields)
        commit = api("/git/commits/" + event["head"])
        errors = []
        for field, expected, actual in [
            ("recorded base", base, event["base"]),
            ("recorded parent", parent, event["parent"]),
            ("PR number", number, pr["number"]),
            ("PR base", base, pr["baseRefName"]),
            ("PR branch", branch, pr["headRefName"]),
            ("PR head", event["head"], pr["headRefOid"]),
            ("cross-repository", False, pr["isCrossRepository"]),
            ("draft", False, pr["isDraft"]),
            ("parents", [event["parent"]], [p["sha"] for p in commit["parents"]]),
            ("tree", event["tree"], commit["tree"]["sha"]),
        ]:
            if expected != actual:
                errors.append(dict(field=field, expected=expected, actual=actual))
        if pr["state"] == "MERGED":
            merged = number
        elif pr["state"] != "OPEN" or merged or pr["mergeable"] == "CONFLICTING":
            errors.append("reconcile PR state")
        elif base != run["branch"] and pr["baseRefOid"] != parent:
            errors.append("stack parent moved")
        checks = [c.get("conclusion") or c.get("state") or c["status"]
                  for c in pr["statusCheckRollup"]]
        if any(c in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED",
                     "STARTUP_FAILURE", "STALE") for c in checks):
            errors.append("check needs attention")
        unseen = unseen_reviews(api, number, decisions)
        if errors or unseen:
            blocked.append(number)
        report["prs"].append(dict(number=number, state=pr["state"], checks=checks,
                                  mergeable=pr["mergeable"], unseen=unseen, errors=errors))
        if base == run["branch"]:
            report["tested_base"] = event["parent"]
        base, parent = branch, event["head"]
    if merged:
        blocked.append("merged tip needs reconciliation")
    if base == run["branch"]:
        report["tested_base"] = parent
    report["upstream_moved"] = live != report["tested_base"]
    if report["upstream_moved"] and base == run["branch"]:
        blocked.append("refresh baseline before starting a new stack")
    print(json.dumps(report, indent=2))
    return int(bool(blocked))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    journal = commands.add_parser("run-manifest").add_subparsers(dest="operation", required=True)
    for name in ("init", "show", "record"):
        action = journal.add_parser(name)
        action.add_argument("run", type=Path)
        if name == "record":
            action.add_argument("key")
    commands.add_parser("check-stack").add_argument("run", type=Path)
    write = commands.add_parser("write-cycle")
    write.add_argument("run", type=Path)
    write.add_argument("key")
    write.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = args.run
    op = getattr(args, "operation", None)
    if op == "init":
        state = context(json.load(sys.stdin))
        root.mkdir()
    require(root.is_dir() and not root.is_symlink() and root.stat().st_uid == os.getuid()
            and not root.stat().st_mode & 0o077, "Use a private, owned run directory")
    path = root / "run.json"
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if op == "init":
            save(path, state)
            return
        state = json.loads(path.read_text())
        if op == "record":
            record(state, args.key, json.load(sys.stdin))
            save(path, state)
        elif op == "show":
            print(json.dumps(state, ensure_ascii=False, indent=2))
        elif args.command == "write-cycle":
            write_cycle(state, args.key, args.apply)
        else:
            return check_stack(state)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Leader command failed: {error}")
