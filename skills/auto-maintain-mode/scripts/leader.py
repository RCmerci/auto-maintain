#!/usr/bin/env python3
"""Plan maintenance, journal decisions and inspect GitHub."""

import argparse
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app_evidence import check_app_evidence, check_urls
from constraints import check_run_path, file_digest, instant, parse_object, read_input, require
from operations import TOOLS, fingerprints, use_logged_in_gh
from report import metrics, progress, reconcile
from run_state import RunState, context
from stack import comparison_errors, github_api, inspect_stack


def save(path, state):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        json.dump(state, tmp, ensure_ascii=False, indent=2)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def tool_ids():
    names = sorted(p.name for p in TOOLS.iterdir() if p.suffix in (".py", ".sh", ".js"))
    ids = fingerprints(TOOLS, names)
    renderer = TOOLS.parents[1] / "before-after/scripts/compare.py"
    if renderer.is_file():
        ids["before-after/compare.py"] = file_digest(renderer)
    return ids


def main():
    os.umask(0o077)
    use_logged_in_gh()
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
    commands.add_parser("plan", help="Show eligible work, observations and coverage").add_argument("run", type=Path)
    stack = commands.add_parser("check-stack")
    stack.add_argument("run", type=Path)
    stack.add_argument("--save", help="Event key for an explicit snapshot")
    stack.add_argument("--cycle", help="Cycle of the saved snapshot")
    for command in (
        "progress",
        "finish",
        "reconcile",
        "worker",
        "permit",
        "observe",
        "metrics",
        "close-task",
        "record-release",
        "record-result",
        "record-receipt",
        "record-pr",
        "inspect-publication",
        "apply-publication",
    ):
        sub = commands.add_parser(command)
        sub.add_argument("run", type=Path)
        if command == "worker":
            sub.add_argument("action", choices=["brief", "start", "status"])
        if command == "permit":
            sub.add_argument("cycle")
        if command == "observe":
            sub.add_argument("--task")
            sub.add_argument("--changes-only", action="store_true", help="Compare with archived status")
            sub.add_argument("--deploy", type=Path, help="SSH deployment request for one VM")
        if command == "metrics":
            sub.add_argument("--rollout", type=Path, help="Private leader JSONL for this run")
        if command in ("close-task", "record-release"):
            sub.add_argument("task")
        if command == "close-task":
            sub.add_argument("--reviewed-sha256", help="Digest of a reviewed replacement transcript")
            sub.add_argument("--services-empty", action="store_true", help="Request cleanup clearance")
            sub.add_argument("--consumer", action="append", default=[])
        if command in ("record-result", "record-pr"):
            sub.add_argument("cycle")
        if command == "record-result":
            sub.add_argument("case")
            sub.add_argument("key")
    args = parser.parse_args()
    root = args.run
    op = getattr(args, "operation", None)
    if op == "init":
        journal = context(read_input())
        check_run_path(root, journal["context"]["run_id"])
        journal["tools"] = tool_ids()
        RunState(journal)
        root.mkdir(parents=True)
        (root / "tmp/helpers").mkdir(parents=True)
    else:
        check_run_path(root, root.name)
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
        journal = parse_object(path.read_text())
        require(journal["context"]["run_id"] == root.name, "Journal run ID differs from directory name")
        if op == "show":
            print(json.dumps(journal, ensure_ascii=False, indent=2))
            return
        state = RunState(journal)
        tools_match = journal["tools"] == tool_ids()
        if args.command not in (
            "plan",
            "progress",
            "reconcile",
            "check-stack",
            "metrics",
            "observe",
            "inspect-publication",
        ) or getattr(args, "save", None):
            require(tools_match, "Leader tools changed. Restore the recorded snapshot")

        def record(key, event):
            if not state.apply(key, event):
                return
            check_app_evidence(
                state, event, getattr(args, "prose_repo", None), getattr(args, "prose_vm", None)
            )
            if event["kind"] == "media_update":
                check_urls(event, state.run["host"], state.events[state.verified[event["cycle"]]]["comparisons"])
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
        elif args.command == "record-receipt":
            receipt = read_input()
            require(receipt["kind"] == "receipt" and "fingerprint" in receipt, "Expected publication receipt")
            record(receipt["intent"] + "-receipt", receipt)
        elif args.command == "record-result":
            fixed = dict(kind="result", cycle=args.cycle, case=args.case)
            observed = read_input()
            require(not fixed.keys() & observed.keys(), "Supply observations only")
            require(
                {"task", "parent", "tree"} <= observed.keys(),
                "Supply the verifier task, parent and tested tree",
            )
            record(args.key, dict(fixed, **observed))
        elif args.command == "record-pr":
            steps = state.publication[args.cycle]
            if args.cycle in state.repairs:
                readback = steps["push"]
            else:
                readback = dict(steps["create"], **steps.get("edit", {}))
            fields = ("number", "base", "parent", "tree", "head", "comparison_urls")
            record(
                args.cycle + "-pr",
                dict(kind="pr", cycle=args.cycle, **{k: readback[k] for k in fields if k in readback}),
            )
        elif args.command == "metrics":
            print(json.dumps(metrics(state, root, args.rollout)))
        elif args.command == "apply-publication":
            from publish import execute

            ticket = read_input()
            pending = state.pending_writes[ticket["intent"]]
            require(
                pending["fingerprint"] == ticket["fingerprint"]
                and pending["authorization"] in state.grants,
                "Expected a pending publication with an active grant",
            )
            print(json.dumps(execute(ticket, "leader")))
        elif args.command == "inspect-publication":
            from publication import inspect_publication

            facts = inspect_publication(state, read_input())
            print(json.dumps(facts))
            return int(not facts["matches"])
        elif args.command == "observe":
            from workers import observe

            print(json.dumps(observe(state, args.task, args.changes_only, args.deploy)))
        elif args.command in ("close-task", "record-release"):
            from workers import close_task, record_release

            if args.command == "close-task":
                result = close_task(
                    state, args.task, args.services_empty, args.consumer, record, root, args.reviewed_sha256
                )
            else:
                result = record_release(state, args.task, read_input(), record)
            print(json.dumps(result))
        elif args.command == "plan":
            print(json.dumps(state.plan(datetime.now(timezone.utc)), ensure_ascii=False, indent=2))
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
            if args.command in ("progress", "finish"):
                folder = root / "tmp/helpers"
                require(folder.resolve() == root.resolve() / "tmp/helpers", "Redirected helpers directory")
                facts["helpers"] = sorted(
                    p.name for p in folder.iterdir() if p.is_file() and not p.is_symlink()
                )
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
