#!/usr/bin/env python3
"""Plan maintenance, journal decisions, inspect GitHub and verify Logseq notes."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

from run_state import RunState, context, note_text, require, text_field


def save(path, state):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        json.dump(state, tmp, ensure_ascii=False, indent=2)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def output(*args):
    return json.loads(subprocess.check_output(args, text=True, timeout=60))


def check_app_evidence(state, event):
    """Gate new acceptance and publication decisions on the verifier's app report."""
    if event["kind"] == "verification":
        proof = event
    elif event["kind"] == "pr" or (event["kind"] == "opportunity" and event["status"] == "improved"):
        ref = state.verified.get(event["cycle"])
        require(ref is not None, "Record independent verification before publication")
        proof = state.events[ref]
    else:
        return

    if state.items[proof["item"]]["mode"] == "bugfix" or "user_perceptible" in proof:
        require(type(proof.get("user_perceptible")) is bool, "Classify the bug's user impact")
    if proof.get("user_perceptible"):
        pair = proof.get("comparison")
        require(isinstance(pair, dict) and pair.get("kind") in ("screenshots", "recordings"),
                "Supply paired app screenshots or recordings")
        require(text_field(pair, "before").strip() != text_field(pair, "after").strip(),
                "Use distinct Before and After captures")
        if event["kind"] == "pr":
            urls = [urlsplit(text_field(event, side)) for side in ("before_url", "after_url")]
            require(all(u.scheme == "https" and u.hostname and not u.username for u in urls)
                    and urls[0] != urls[1], "Provide distinct reviewer links for both captures")

    elif event["kind"] == "pr":
        require("before_url" not in event and "after_url" not in event,
                "Classify the comparison before publication")

    if "prose_only" in proof:
        require("app_checks" not in proof, "Choose one evidence scope")
        text_field(proof, "prose_only")
        return
    checks = proof.get("app_checks")
    require(isinstance(checks, list) and checks, "Missing app checks for the frozen tree")
    for check in checks:
        require(isinstance(check, dict) and check.get("verdict") == "pass",
                "Every affected app operation must pass")
        require(check.get("platform") in ("web", "desktop", "simulator", "device"),
                "Identify the running app platform")
        require(check.get("data") in ("real", "sanitized", "synthetic"), "Identify test data")
        if check["data"] == "synthetic":
            text_field(check, "reason")
        for field in ("steps", "expected", "observed", "evidence"):
            text_field(check, field)


def write_cycle(state, key, apply):
    event = state.events[key]
    require(event["kind"] == "note", "Expected a note event")
    page, expected_id = state.pages[event["cycle"]]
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
        require(root["db/id"] == expected_id and root["block/name"] == page and len(owners) == 1
                and owners[0].split("，", 1)[0] == "run_id " + state.run["run_id"],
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


def inspect_stack(state, resume=None):
    run = state.run
    repo = run["host"] + "/" + run["repo"]

    def api(path="", *options):
        return output("gh", "api", "--hostname", run["host"], "repos/" + run["repo"] + path,
                      *options)

    require(api()["id"] == run["repo_id"], "GitHub repository identity changed")
    live = api("/git/ref/heads/" + quote(run["branch"], safe="/"))["object"]["sha"]
    blocked = state.holds
    report = {"upstream": live, "prs": [], "blocking": blocked, "tested_base": state.baseline,
              "upstream_moved": live != state.baseline}
    fields = ("number,baseRefName,baseRefOid,headRefName,headRefOid,state,isDraft,"
              "isCrossRepository,mergeable,statusCheckRollup")
    for cycle, event in state.prs.items():
        number = event["number"]
        branch = state.branch(cycle)
        base, parent = event["base"], event["parent"]
        if "before_url" in event:
            fields += ",body"
        pr = output("gh", "pr", "view", str(number), "--repo", repo, "--json", fields)
        commit = api("/git/commits/" + event["head"])
        errors = []
        if "before_url" in event:
            body = pr.get("body") or ""
            labels = re.sub(r"https?://[^\s)]+", "", body)
            for side in ("before", "after"):
                if not re.search(rf"\b{side}\b", labels, re.I) or event[side + "_url"] not in body:
                    errors.append(f"Missing {side} app comparison in the PR body")
        for field, expected, actual in [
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
        expected_state = "OPEN" if cycle in state.active else "MERGED"
        if pr["state"] != expected_state:
            errors.append("merged tip needs reconciliation" if pr["state"] == "MERGED"
                          else "reconcile PR state")
        elif expected_state == "OPEN":
            if pr["mergeable"] == "CONFLICTING":
                errors.append("merge conflict")
            if base != run["branch"] and pr["baseRefOid"] != parent:
                errors.append("stack parent moved")
        if resume and resume["number"] == number:
            require(pr["state"] == "MERGED" and live == resume["base"],
                    "Resume requires a merged tip and the current target")
            refs = api("/git/matching-refs/heads/" + quote(branch, safe="/"))
            require(all(ref["ref"] != "refs/heads/" + branch for ref in refs),
                    "Merged source branch still exists")
        checks = [c.get("conclusion") or c.get("state") or c["status"]
                  for c in pr["statusCheckRollup"]]
        if any(c in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED",
                     "STARTUP_FAILURE", "STALE") for c in checks):
            errors.append("check needs attention")
        unseen = unseen_reviews(api, number, state.decisions)
        if errors or unseen:
            blocked.append(number)
        report["prs"].append(dict(number=number, state=pr["state"], checks=checks,
                                  mergeable=pr["mergeable"], unseen=unseen, errors=errors))
    if report["upstream_moved"] and not state.active:
        blocked.append("refresh baseline before starting a new stack")
    return report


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
    commands.add_parser("plan", help="Rank opportunities and report coverage").add_argument("run", type=Path)
    commands.add_parser("check-stack").add_argument("run", type=Path)
    write = commands.add_parser("write-cycle")
    write.add_argument("run", type=Path)
    write.add_argument("key")
    write.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = args.run
    op = getattr(args, "operation", None)
    if op == "init":
        journal = context(json.load(sys.stdin))
        RunState(journal)
        root.mkdir()
    require(root.is_dir() and not root.is_symlink() and root.stat().st_uid == os.getuid()
            and not root.stat().st_mode & 0o077, "Use a private, owned run directory")
    path = root / "run.json"
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if op == "init":
            save(path, journal)
            return
        journal = json.loads(path.read_text())
        if op == "show":
            print(json.dumps(journal, ensure_ascii=False, indent=2))
            return
        state = RunState(journal)
        if op == "record":
            event = json.load(sys.stdin)
            if not state.apply(args.key, event):
                return
            check_app_evidence(state, event)
            if event["kind"] == "resume":
                report = inspect_stack(state, resume=event)
                require(not report["blocking"], f"Reconcile before resume: {report}")
            journal["events"][args.key] = event
            save(path, journal)
        elif args.command == "plan":
            print(json.dumps(state.plan(datetime.now(timezone.utc)), ensure_ascii=False, indent=2))
        elif args.command == "write-cycle":
            write_cycle(state, args.key, args.apply)
        else:
            report = inspect_stack(state)
            print(json.dumps(report, indent=2))
            return int(bool(report["blocking"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Leader command failed: {error}")
