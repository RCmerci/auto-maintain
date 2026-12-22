#!/usr/bin/env python3
"""Plan maintenance, journal decisions, inspect GitHub and verify Logseq notes."""

import argparse
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pages
from app_evidence import check_app_evidence, check_urls
from constraints import instant, read_input, require
from operations import TOOLS, fingerprints
from report import progress, reconcile
from run_state import RunState, context
from stack import comparison_errors, github_api, inspect_stack


def save(path, state):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        json.dump(state, tmp, ensure_ascii=False, indent=2)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def tool_ids():
    names = sorted(p.name for p in TOOLS.iterdir() if p.suffix in (".py", ".sh"))
    return fingerprints(TOOLS, names)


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
            action.add_argument("--prose-repo", help="Absolute path to the frozen Git checkout")
            action.add_argument("--prose-vm", help="Verified SSH destination for the checkout")
    commands.add_parser("plan", help="Rank opportunities and report coverage").add_argument("run", type=Path)
    stack = commands.add_parser("check-stack")
    stack.add_argument("run", type=Path)
    stack.add_argument("--save", help="Event key for an explicit snapshot")
    stack.add_argument("--cycle", help="Cycle of the saved snapshot")
    for command in ("progress", "finish", "reconcile", "worker", "pages", "permit"):
        sub = commands.add_parser(command)
        sub.add_argument("run", type=Path)
        if command == "worker":
            sub.add_argument("action", choices=["brief", "start", "status", "stop", "cleanup", "release"])
        if command == "pages":
            sub.add_argument("action", choices=["open", "audit", "history"])
        if command == "permit":
            sub.add_argument("cycle")
    write = commands.add_parser("write-cycle")
    write.add_argument("run", type=Path)
    write.add_argument("key")
    write.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = args.run
    op = getattr(args, "operation", None)
    if op == "init":
        journal = context(read_input())
        journal["tools"] = tool_ids()
        RunState(journal)
        root.mkdir()
    require(
        root.is_dir()
        and not root.is_symlink()
        and root.stat().st_uid == os.getuid()
        and not root.stat().st_mode & 0o077,
        "Use a private, owned run directory",
    )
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
        tools_match = journal["tools"] == tool_ids()
        if args.command not in ("plan", "progress", "reconcile", "check-stack") or getattr(
            args, "save", None
        ):
            require(tools_match, "Leader tools changed. Restore the recorded snapshot")

        def record(key, event):
            if not state.apply(key, event):
                return
            check_app_evidence(
                state, event, getattr(args, "prose_repo", None), getattr(args, "prose_vm", None)
            )
            if event["kind"] == "media_update":
                check_urls(event, state.run["host"])
                errors = comparison_errors(state, event["cycle"], github_api(state.run))
                require(not errors, f"Cannot replace media: {errors}")
            if event["kind"] == "resume":
                report = inspect_stack(state, resume=event)
                require(not report["blocking"], f"Reconcile before resume: {report}")
            stamp = datetime.now(timezone.utc)
            times = journal["timestamps"]
            require(not times or stamp >= instant(next(reversed(times.values()))), "Clock moved backwards")
            journal["events"][key] = event
            times[key] = stamp.isoformat()
            save(path, journal)

        if op == "record":
            record(args.key, read_input())
        elif args.command == "plan":
            print(json.dumps(state.plan(datetime.now(timezone.utc)), ensure_ascii=False, indent=2))
        elif args.command == "write-cycle":
            pages.write_cycle(state, args.key, args.apply)
        elif args.command == "pages":
            print(json.dumps(pages.execute(state, args.action, read_input(), record), ensure_ascii=False))
        elif args.command == "worker":
            from workers import execute

            print(json.dumps(execute(state, args.action, read_input(), record, root)))
        elif args.command == "permit":
            from publication import permit

            request = read_input()
            print(json.dumps(permit(state, args.cycle, request, inspect_stack, record)))
        elif args.command in ("progress", "finish", "reconcile"):
            facts = progress(state)
            facts["tools_match"] = tools_match
            if args.command == "reconcile":
                facts["differences"] = reconcile(state, read_input())
                if not tools_match:
                    facts["differences"].append("tools")
            print(json.dumps(facts, indent=2, ensure_ascii=False))
            if args.command == "finish":
                return int(bool(facts["outstanding"] or facts["budget"]["active"] or facts["pending_writes"]))
            return int(bool(facts.get("differences")))
        else:
            require(bool(args.save) == bool(args.cycle), "Supply both --save and --cycle for a snapshot")
            report = inspect_stack(state)
            if args.save:
                record(args.save, dict(kind="stack", cycle=args.cycle, report=report))
            print(json.dumps(report, indent=2))
            return int(bool(report["blocking"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Leader command failed: {error}")
