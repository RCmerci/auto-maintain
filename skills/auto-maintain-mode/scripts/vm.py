#!/usr/bin/env python3
"""VM-local scratch, Logseq test process and frozen tree replay commands."""

import argparse
import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from constraints import (
    canonical,
    digest,
    file_digest,
    instant,
    parse_object,
    read_input,
    require,
    text_field,
    within,
)
from verification import measure


def label(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise argparse.ArgumentTypeError("Expected a single task or case name")
    return value


def private(path):
    if (
        not path.is_absolute()
        or path.resolve() != path
        or not path.is_dir()
        or path.stat().st_uid != os.getuid()
        or path.stat().st_mode & 0o077
    ):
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


def observe(args):
    facts = {}
    for key, directory in read_input().items():
        task = Path(directory)
        require(task.name == key, "Wrong task identity")
        work = checked_work(task)
        evidence = task / "evidence"
        files = sorted(evidence.iterdir(), key=lambda p: p.lstat().st_mtime_ns, reverse=True)
        facts[key] = dict(
            free_bytes=shutil.disk_usage(work).free,
            latest_evidence=[p.name for p in files[:8]],
            unconfirmed=sorted(p.parent.name for p in work.glob("case-*/unconfirmed")),
        )
    print(json.dumps(facts))


def release_check(task, receipt):
    require(
        receipt["task"] == str(task)
        and receipt["intent"] == task.name + "-cleanup"
        and receipt["exit"] == task.name + "-exited"
        and receipt["services"] == []
        and isinstance(receipt["consumers"], dict)
        and all(v == k + "-exited" for k, v in receipt["consumers"].items()),
        "Use the exit and consumer records for this task",
    )
    work = checked_work(task)
    require(not any(work.glob("case-*/unconfirmed")), "Confirm every isolated server inventory")
    return work


def release(args):
    clearance = read_input()
    work = release_check(args.task, clearance)
    if not shutil.rmtree.avoids_symlink_attacks:
        raise SystemExit("Safe recursive cleanup unavailable")
    shutil.rmtree(work)
    require(not work.exists() and (args.task / "evidence").is_dir(), "Incomplete release")
    print(json.dumps(dict(task=str(args.task), released=True, intent=clearance["intent"])))


def cache_owner(path):
    return dict(inode=path.stat().st_ino, device=path.stat().st_dev)


def register_cache(task, path):
    record = task / ("cache-" + path.name + ".json")
    with record.open("x") as f:
        json.dump(cache_owner(path), f)


def new_cache(args):
    require(args.name != "repo" and not args.name.startswith(("case-", "replay-")), "Reserved task directory")
    path = checked_work(args.task) / args.name
    path.mkdir()
    register_cache(args.task, path)
    print(path)


def caches(args):
    spec = read_input()
    task = Path(spec["task"])
    work = release_check(task, spec["clearance"])
    require(shutil.rmtree.avoids_symlink_attacks and spec["paths"], "Missing disposable caches")
    records = {}
    for name in spec["paths"]:
        path = within(work, name)
        require(
            path.is_dir()
            and path.parent == work
            and not name.startswith(("case-", "replay-"))
            and path.stat().st_uid == os.getuid()
            and name != "repo"
            and name not in records,
            "Use separate disposable cache directories directly under work",
        )
        owner = within(task, "cache-" + name + ".json")
        require(json.loads(owner.read_text()) == cache_owner(path), "Unexpected cache identity")
        records[name] = dict(cache_owner(path), digest=cache_id(path))
    result = dict(
        task=str(task),
        paths=spec["paths"],
        inventory=records,
        work=identity(task),
        clearance=spec["clearance"],
    )
    if args.remove:
        require(spec == result, "Cache inventory changed")
        for name in records:
            path = within(work, name)
            require(dict(cache_owner(path), digest=cache_id(path)) == records[name], "Cache changed")
            shutil.rmtree(path)
            require(not path.exists(), "Unconfirmed cache removal")
        result["released"] = True
    print(json.dumps(result))


def clone(args):
    target = checked_work(args.task) / "repo"
    if not args.source.is_absolute() or not args.source.is_dir() or target.exists():
        raise SystemExit("Use a local source and a fresh destination")
    subprocess.run(
        ["git", "clone", "--no-local", "--no-checkout", "--no-tags", str(args.source), str(target)],
        check=True,
    )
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


def cache_key(cache):
    inputs = read_input()
    for name in ("source", "lock", "toolchain", "platform", "configuration"):
        text_field(inputs, name)
    files = cache_id(cache)
    return dict(key=digest(canonical([inputs, files])), files=files)


def seed(args):
    target = checked_work(args.task) / args.name
    if (
        args.name == "repo"
        or target.exists()
        or args.cache in target.parents
        or args.name.startswith(("case-", "replay-"))
    ):
        raise SystemExit("Use a fresh, separate cache destination")
    key = cache_key(args.cache)
    if key["key"] != args.key:
        raise SystemExit("Cache changed before copy")
    shutil.copytree(args.cache, target, symlinks=True)
    if cache_id(target) != key["files"]:
        raise SystemExit("Cache copy differs. Discard this task.")
    register_cache(args.task, target)
    print(target)


def environment(case):
    case.mkdir(exist_ok=True)
    private(case)
    for name in ("home", "root", "tmp"):
        path = case / name
        path.mkdir(exist_ok=True)
        private(path)
    env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TZ") if k in os.environ}
    env.update(HOME=str(case / "home"), LOGSEQ_CLI_ROOT_DIR=str(case / "root"), TMPDIR=str(case / "tmp"))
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
    require(math.isfinite(args.timeout) and args.timeout > 0, "Supply a positive replay timeout")
    work = checked_work(args.task)
    if work not in Path.cwd().parents:
        raise SystemExit("Run only from this task's disposable checkout")
    recipes = args.recipes
    if any(not p.is_absolute() or not p.is_file() or not os.access(p, os.X_OK) for p in recipes):
        raise SystemExit("Use absolute paths to executable replay scripts")
    approved = read_input()
    require(
        len(set(recipes)) == len(recipes)
        and set(approved) == {str(p) for p in recipes}
        and all(p.resolve() == p and approved[str(p)] == file_digest(p) for p in recipes),
        "Check the complete approved recipe list before replay",
    )
    check = [Path(__file__).resolve().with_name("verify-candidate.sh"), "check", args.parent, args.tree]
    subprocess.run(check, check=True)
    logs = args.task / "evidence/replay"
    logs.mkdir()
    results = []
    end = time.monotonic() + args.timeout
    for number, recipe in enumerate(recipes, 1):
        checksum = approved[str(recipe)]
        require(file_digest(recipe) == checksum, "Recipe changed before execution")
        env = environment(work / f"replay-{number}")
        env.update(REPO=os.getcwd(), TASK=str(args.task), VM_TOOL=str(Path(__file__).resolve()))
        with (logs / f"{number:02d}.log").open("xb") as log:
            remaining = end - time.monotonic()
            require(remaining > 0, "Replay budget exhausted")
            result = measure([recipe], Path.cwd(), env, log, subprocess.STDOUT, remaining)
        intact = subprocess.run(check).returncode == 0 and file_digest(recipe) == checksum
        results.append(
            dict(
                recipe=str(recipe),
                sha256=checksum,
                parent=args.parent,
                tree=args.tree,
                intact=intact,
                **result,
            )
        )
        (logs / "results.json").write_text(json.dumps(results, indent=2))
        if not intact:
            raise SystemExit("Tree or recipe changed during replay")
        if result["timed_out"] or result["exit"] is None:
            raise SystemExit(f"Incomplete replay. See {logs}")
    if any(r["exit"] != 0 for r in results):
        raise SystemExit(f"Replay failed. See {logs}")


def worker_command(args):
    policy = parse_object(base64.b64decode(os.environ["AM_WORKER_POLICY"], validate=True).decode())
    task = Path(policy["directory"])
    work = checked_work(task)
    evidence = task / "evidence"
    repo = Path(policy["repo"])
    role, name = policy["phase"], args.name
    require(task.name == policy["task"] and repo.resolve() == repo and repo.is_dir(), "Assignment moved")
    require(name in policy["commands"], "Command not assigned")
    remaining = (instant(policy["deadline"]) - datetime.now(timezone.utc)).total_seconds()
    require(remaining > 0, "Assignment expired")
    tools = Path(__file__).resolve().parent
    if name == "commit":
        require(role == "publish", "Publisher required")
        permit = within(evidence, "permit.json")
        require(permit.is_file() and permit.stat().st_nlink == 1, "Missing private permit")
        data = permit.read_bytes()
        ticket = parse_object(data.decode())
        request = ticket["request"]
        require(
            request["action"] == "commit" and request["location"] == "vm"
            and request["repo"] == str(repo) and ticket["parent"] == policy["parent"]
            and ticket["cycle"] == policy["cycle"], "Permit outside assignment",
        )
        with (evidence / "receipt.json").open("xb") as receipt:
            subprocess.run([tools / "publish.py", "--apply"], input=data, stdout=receipt,
                           timeout=remaining, check=True)
    elif name == "freeze":
        require(role == "implement", "Implementer required")
        subprocess.run([tools / "verify-candidate.sh", "freeze", policy["parent"], evidence / "freeze"],
                       cwd=repo, timeout=remaining, check=True)
    else:
        require(role in ("baseline", "investigate", "implement", "verify"), "No publisher recipes")
        recipe = within(task.parent.parent / "recipes", name)
        require(recipe.is_file() and recipe.stat().st_nlink == 1
                and file_digest(recipe) == policy["recipes"][name], "Unapproved recipe")
        env = environment(work / "recipe-env")
        env.update(TASK=str(task), REPO=str(repo), VM_TOOL=str(tools / "vm.py"))
        subprocess.run([recipe], env=env, cwd=work, timeout=remaining, check=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    worker = commands.add_parser("worker-command")
    worker.add_argument("name", type=label)
    worker.set_defaults(action=worker_command)
    commands.add_parser("observe").set_defaults(action=observe)
    for action in ("cache-preview", "cache-release"):
        commands.add_parser(action).set_defaults(action=caches, remove=action == "cache-release")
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
    fingerprint = commands.add_parser("cache-key")
    fingerprint.add_argument("cache", type=Path)
    fingerprint.set_defaults(action=lambda a: print(json.dumps(cache_key(a.cache))))
    copy = scratch.add_parser("seed")
    copy.add_argument("task", type=Path)
    copy.add_argument("cache", type=Path)
    copy.add_argument("key")
    copy.add_argument("name", type=label)
    copy.set_defaults(action=seed)
    drop = scratch.add_parser("release")
    drop.add_argument("task", type=Path)
    cache = scratch.add_parser("cache")
    cache.add_argument("task", type=Path)
    cache.add_argument("name", type=label)
    cache.set_defaults(action=new_cache)
    drop.set_defaults(action=release)
    run = commands.add_parser("run-isolated")
    run.add_argument("--node", help="Node executable for a JS entry point")
    run.add_argument("task", type=Path)
    run.add_argument("case", type=label)
    run.add_argument("cli", type=Path)
    run.add_argument("options", nargs=argparse.REMAINDER)
    run.set_defaults(action=isolated)
    tests = commands.add_parser("replay-regressions")
    tests.add_argument(
        "--timeout", type=float, required=True, help="Total seconds available to run the recipes"
    )
    tests.add_argument("task", type=Path)
    tests.add_argument("parent")
    tests.add_argument("tree")
    tests.add_argument("recipes", nargs="+", type=Path)
    tests.set_defaults(action=replay)
    args = parser.parse_args()
    if "AM_WORKER_POLICY" in os.environ:
        require(args.action is worker_command, "Worker must use an assigned command")
    args.action(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
