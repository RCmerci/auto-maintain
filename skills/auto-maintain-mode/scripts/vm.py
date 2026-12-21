#!/usr/bin/env python3
"""VM-local scratch, Logseq test process and frozen tree replay commands."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path


def label(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise argparse.ArgumentTypeError("Expected a single task or case name")
    return value


def private(path):
    if (not path.is_absolute() or path.resolve() != path or not path.is_dir()
            or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077):
        raise SystemExit(f"Expected a private, owned, canonical directory: {path}")
    return path


def identity(task):
    work = private(task / "work").stat()
    return {"task": str(task), "device": work.st_dev, "inode": work.st_ino}


def create(args):
    root = private(args.root)
    tasks = root / "tasks"
    tasks.mkdir(exist_ok=True)
    task = private(tasks) / args.name
    task.mkdir()
    (task / "work").mkdir()
    (task / "evidence").mkdir()
    (task / "owner.json").write_text(json.dumps(identity(task)))
    print(task)


def checked_work(task):
    if task.parent.name != "tasks":
        raise SystemExit("Unmanaged task")
    for path in (task.parent.parent, task.parent, task, task / "evidence"):
        private(path)
    if identity(task) != json.loads((task / "owner.json").read_text()):
        raise SystemExit("Scratch ownership changed")
    return task / "work"


def release(args):
    work = checked_work(args.task)
    if any(work.glob("case-*/unconfirmed")):
        raise SystemExit("Confirm each case with server list --output json before cleanup")
    if not shutil.rmtree.avoids_symlink_attacks:
        raise SystemExit("Safe recursive cleanup unavailable")
    shutil.rmtree(work)


def clone(args):
    target = checked_work(args.task) / "repo"
    if not args.source.is_absolute() or not args.source.is_dir() or target.exists():
        raise SystemExit("Use a local source and a fresh destination")
    subprocess.run(["git", "clone", "--no-local", "--no-checkout", "--no-tags",
                    str(args.source), str(target)], check=True)
    head = subprocess.check_output(["git", "-C", target, "rev-parse", "HEAD"], text=True)
    if head.strip() != args.parent:
        raise SystemExit("Unexpected parent. Preserve the clone for inspection.")
    print(target)


def cache_id(root):
    if not root.is_absolute() or root.resolve() != root or not root.is_dir():
        raise SystemExit("Use a canonical absolute cache directory")
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise SystemExit(f"Unsupported cache entry: {path}")
        info = path.stat()
        entry = [str(path.relative_to(root)), info.st_mode, info.st_size if path.is_file() else 0]
        digest.update(json.dumps(entry).encode())
        if path.is_file():
            with path.open("rb") as source:
                for data in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(data)
    return digest.hexdigest()


def seed(args):
    target = checked_work(args.task) / args.name
    if target.exists() or args.cache in target.parents or args.name.startswith(("case-", "replay-")):
        raise SystemExit("Use a fresh, separate cache destination")
    if cache_id(args.cache) != args.digest:
        raise SystemExit("Cache changed before copy")
    shutil.copytree(args.cache, target, symlinks=True)
    if cache_id(target) != args.digest:
        raise SystemExit("Cache copy differs. Discard this task.")
    print(target)


def environment(case):
    case.mkdir(exist_ok=True)
    private(case)
    for name in ("home", "root", "tmp"):
        path = case / name
        path.mkdir(exist_ok=True)
        private(path)
    env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TZ") if k in os.environ}
    env.update(HOME=str(case / "home"), LOGSEQ_CLI_ROOT_DIR=str(case / "root"),
               TMPDIR=str(case / "tmp"))
    return env


def isolated(args):
    case = checked_work(args.task) / ("case-" + args.case)
    env = environment(case)
    if not args.cli.is_absolute() or not args.cli.is_file():
        raise SystemExit("Specify an absolute Logseq CLI path")
    for flag in args.options:
        if flag.split("=", 1)[0] in ("--root-dir", "--config", "--"):
            raise SystemExit("The wrapper owns the CLI root and configuration")
    command = [str(args.cli), "--root-dir", str(case / "root"), *args.options]
    if args.node:
        command.insert(0, args.node)
    marker = case / "unconfirmed"
    marker.touch(exist_ok=True)
    if args.options == ["server", "list", "--output", "json"]:
        raw = subprocess.check_output(command, env=env)
        print(raw.decode().strip())
        result = json.loads(raw)
        if result["status"] == "ok" and result["data"]["servers"] == []:
            marker.unlink()
        return
    os.execvpe(command[0], command, env)


def replay(args):
    work = checked_work(args.task)
    if work not in Path.cwd().parents:
        raise SystemExit("Run only from this task's disposable checkout")
    recipes = args.recipes
    if any(not p.is_absolute() or not p.is_file() or not os.access(p, os.X_OK) for p in recipes):
        raise SystemExit("Use absolute paths to executable replay scripts")
    check = [Path(__file__).resolve().with_name("verify-candidate.sh"), "check",
             args.parent, args.tree]
    subprocess.run(check, check=True)
    logs = args.task / "evidence/replay"
    logs.mkdir()
    results = []
    for number, recipe in enumerate(recipes, 1):
        digest = hashlib.sha256(recipe.read_bytes()).hexdigest()
        env = environment(work / f"replay-{number}")
        env.update(REPO=os.getcwd(), TASK=str(args.task), VM_TOOL=str(Path(__file__).resolve()))
        with (logs / f"{number:02d}.log").open("xb") as log:
            result = subprocess.run([recipe], stdout=log, stderr=subprocess.STDOUT,
                                    env=env)
        intact = subprocess.run(check).returncode == 0
        results.append(dict(recipe=str(recipe), sha256=digest, parent=args.parent,
                            tree=args.tree, exit=result.returncode, intact=intact))
        (logs / "results.json").write_text(json.dumps(results, indent=2))
        if not intact:
            raise SystemExit("Tree changed during replay")
    if any(r["exit"] for r in results):
        raise SystemExit(f"Replay failed. See {logs}")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    scratch = commands.add_parser("scratch-manager").add_subparsers(required=True)
    new = scratch.add_parser("create")
    new.add_argument("root", type=Path)
    new.add_argument("name", type=label)
    new.set_defaults(action=create)
    checkout = scratch.add_parser("clone")
    checkout.add_argument("task", type=Path)
    checkout.add_argument("source", type=Path)
    checkout.add_argument("parent")
    checkout.set_defaults(action=clone)
    fingerprint = scratch.add_parser("cache-id")
    fingerprint.add_argument("cache", type=Path)
    fingerprint.set_defaults(action=lambda a: print(cache_id(a.cache)))
    copy = scratch.add_parser("seed")
    copy.add_argument("task", type=Path)
    copy.add_argument("cache", type=Path)
    copy.add_argument("digest")
    copy.add_argument("name", type=label)
    copy.set_defaults(action=seed)
    drop = scratch.add_parser("release")
    drop.add_argument("task", type=Path)
    drop.add_argument("--workers-stopped", action="store_true", required=True)
    drop.set_defaults(action=release)
    run = commands.add_parser("run-isolated")
    run.add_argument("--node", help="Node executable for a JS entry point")
    run.add_argument("task", type=Path)
    run.add_argument("case", type=label)
    run.add_argument("cli", type=Path)
    run.add_argument("options", nargs=argparse.REMAINDER)
    run.set_defaults(action=isolated)
    tests = commands.add_parser("replay-regressions")
    tests.add_argument("task", type=Path)
    tests.add_argument("parent")
    tests.add_argument("tree")
    tests.add_argument("recipes", nargs="+", type=Path)
    tests.set_defaults(action=replay)
    args = parser.parse_args()
    args.action(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
