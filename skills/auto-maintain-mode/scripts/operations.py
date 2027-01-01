#!/usr/bin/env python3
"""Read identity and environment facts and manage one private checkout."""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from constraints import (
    digest,
    file_digest,
    instant,
    label,
    oid,
    read_input,
    relative,
    require,
    text_field,
    within,
)

TOOLS = Path(__file__).resolve().parent
HELPERS = (
    "worker-guard.js",
    "vm.py",
    "verify-candidate.sh",
    "operations.py",
    "verification.py",
    "publish.py",
    "constraints.py",
    "app_evidence.py",
    "media.py",
)


def clock(started_at, duration):
    match = re.fullmatch(r"(?:(\d+)(?:hours?|h))?(?:(\d+)(?:minutes?|m))?", duration.strip())
    require(match, "Specify a positive duration like 90m or 1h30m")
    hours, minutes = match.groups("0")
    seconds = int(hours) * 3600 + int(minutes) * 60
    require(seconds, "Duration must be positive")
    start = instant(started_at)
    return dict(started_at=start.isoformat(), deadline=(start + timedelta(seconds=seconds)).isoformat())


def raw(*args, cwd=None, timeout=60):
    return subprocess.check_output(args, cwd=cwd, timeout=timeout)


def git(repo, *args):
    return raw("git", "--no-replace-objects", "-C", repo, *args)


def ref(repo, *args):
    return git(repo, *args).decode().strip()


def repo_id(url):
    match = re.fullmatch(
        r"(?:https://|ssh://git@|git@)([A-Za-z0-9][A-Za-z0-9.-]*)([:/])"
        r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/?",
        url,
    )
    require(match and (match[2] == ":") == url.startswith("git@"), "Use one SSH or HTTPS repository URL")
    name = match[4].removesuffix(".git")
    require(name not in ("", ".", "..") and match[3] not in (".", ".."), "Invalid repository")
    return match[1].lower(), match[3] + "/" + name


def use_logged_in_gh():
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        os.environ.pop(key, None)
    os.environ["GH_PROMPT_DISABLED"] = "1"


def leader_identity(host):
    use_logged_in_gh()
    account = api(host, "user")
    login, uid = text_field(account, "login"), account["id"]
    require(re.fullmatch(r"[a-zA-Z0-9_-]+", login) and type(uid) is int and uid > 0,
            "Expected a GitHub user login and numeric account ID")
    if host.lower() == "github.com":
        email = f"{uid}+{login}@users.noreply.github.com"
    else:
        email = account.get("email")
        require(isinstance(email, str) and re.fullmatch(r"[^<>@\s]+@[^<>@\s]+", email),
                "This host requires a public commit email on the logged-in profile")
    return dict(login=login, id=uid, email=email)


def api(host, path, *options):
    return json.loads(raw("gh", "api", "--hostname", host, path, *options))


def require_leaf(read, branch):
    pages = read("/pulls?state=open", "--paginate", "--slurp")
    require(
        all(pr["base"]["ref"] != branch for page in pages for pr in page),
        "An open PR still targets this branch",
    )


def remotes(repo, ctx):
    for flags in ((), ("--push",)):
        urls = ref(repo, "remote", "get-url", *flags, "--all", "origin").splitlines()
        require(len(urls) == 1, "Expected a single origin destination")
        host, name = repo_id(urls[0])
        require(
            host == ctx["host"].lower() and name.lower() == ctx["repo"].lower(),
            "Unexpected origin destination",
        )


def target(data):
    url = data["url"] if "url" in data else ref(data["repo"], "remote", "get-url", "--all", "origin")
    host, name = repo_id(url)
    root = "repos/" + name
    meta = api(host, root)
    require(meta["full_name"].lower() == name.lower(), "Repository name changed")
    branch = data.get("branch", meta["default_branch"])
    raw("git", "check-ref-format", "refs/heads/" + branch)
    head = api(host, root + "/git/ref/heads/" + quote(branch, safe="/"))
    return dict(
        repo=meta["full_name"],
        repo_id=meta["id"],
        host=host,
        branch=branch,
        base=oid(head["object"]["sha"]),
        push_permission=meta.get("permissions", {}).get("push"),
    )


def probe(data):
    def available(*args):
        try:
            return raw(*args, timeout=10).decode().strip()
        except (OSError, subprocess.SubprocessError):
            return None

    commands = {}
    for name in data["commands"]:
        path = shutil.which(name)
        commands[name] = (
            dict(path=path, version=available(path, "--version"), sha256=file_digest(Path(path)))
            if path
            else None
        )
    repo = data["repo"]
    free = shutil.disk_usage(repo).free
    identity = available("git", "-C", repo, "var", "GIT_COMMITTER_IDENT")
    result = dict(
        committer=identity.rsplit(" <", 1)[0] if identity else None,
        commands=commands,
        free_bytes=free,
        space_ok=free >= data.get("min_bytes", 0),
        readable={p: os.access(p, os.R_OK) for p in data["paths"]},
        signing=available("git", "-C", repo, "config", "--get", "commit.gpgsign"),
        identity_configured=available("git", "-C", repo, "var", "GIT_AUTHOR_IDENT") is not None
        and identity is not None,
        attachments={
            op: "--attach" in (available("gh", "pr", op, "--help") or "") for op in ("create", "edit")
        },
    )
    if "context" in data:
        ctx = data["context"]
        remotes(repo, ctx)
        result["can_read_ref"] = (
            available("git", "-C", repo, "ls-remote", "--exit-code", "origin", "refs/heads/" + ctx["branch"])
            is not None
        )
        for key, path in (("repo", ""), ("rules", "/rules/branches/" + quote(ctx["branch"], safe=""))):
            try:
                info = api(ctx["host"], "repos/" + ctx["repo"] + path)
            except (OSError, subprocess.SubprocessError):
                info = None
            if key == "repo":
                require(info is None or info["id"] == ctx["repo_id"], "Repository identity changed")
                result["permissions"] = (info or {}).get("permissions")
            else:
                result["rule_types"] = [rule["type"] for rule in info] if info is not None else None
    return result


def fingerprints(directory=TOOLS, names=HELPERS):
    result = {}
    for name in names:
        path = within(directory, name)
        executable = name.endswith(".sh") or name in (
            "leader.py",
            "vm.py",
            "operations.py",
            "verification.py",
            "publish.py",
        )
        require(path.is_file() and os.access(path, os.X_OK) == executable, "Missing helper or mode: " + name)
        result[name] = file_digest(path)
    return result


def installation(data, create):
    folder = Path(data["directory"])
    require(folder.is_absolute() and folder.resolve() == folder, "Use a canonical absolute helper directory")
    if create:
        folder.mkdir(mode=0o700)
        for name in HELPERS:
            shutil.copy2(TOOLS / name, folder / name)
    require(
        folder.stat().st_uid == os.getuid() and not folder.stat().st_mode & 0o077,
        "Private helper directory required",
    )
    files = fingerprints(folder)
    require(files == (fingerprints() if create else data["expected"]), "VM tools differ")
    return dict(files=files)


def remote_tools(data, create):
    """Install or recheck a closed set of files without running an existing remote helper."""
    vm = text_field(data, "vm")
    directory = text_field(data, "directory")
    require(vm.strip() == vm and not vm.startswith("-"), "Invalid SSH destination")
    files = fingerprints()
    bundle = {
        name: dict(
            content=(TOOLS / name).read_text() if create else None,
            executable=os.access(TOOLS / name, os.X_OK),
        )
        for name in HELPERS
    }
    bootstrap = """
import hashlib,json,os,sys
from pathlib import Path
os.umask(0o077)
path=Path(sys.argv[1])
if path.resolve()!=path:
    sys.exit('Noncanonical destination')
if sys.argv[2]=='create':
    if path.exists():
        sys.exit('Refuse to overwrite existing tools')
    path.mkdir(mode=0o700)
if path.stat().st_uid!=os.getuid() or path.stat().st_mode & 0o077:
    sys.exit('Use a private directory')
out={}
for name,spec in json.load(sys.stdin).items():
    dest=path/name
    if dest.resolve()!=dest or dest.parent!=path:
        sys.exit('Unexpected destination')
    if spec['content'] is not None:
        with dest.open('x') as f:
            f.write(spec['content'])
        dest.chmod(0o700 if spec['executable'] else 0o600)
    if os.access(dest,os.X_OK)!=spec['executable']:
        sys.exit('File mode changed')
    out[name]=hashlib.sha256(dest.read_bytes()).hexdigest()
print(json.dumps(out))
"""
    command = shlex.join(["python3", "-I", "-c", bootstrap, directory, "create" if create else "check"])
    result = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "--", vm, command],
        input=json.dumps(bundle),
        text=True,
        timeout=60,
        capture_output=True,
        check=False,
    )
    require(result.returncode == 0, "Helper transfer or inspection failed. Check the private VM destination")
    require(files == json.loads(result.stdout), "Remote helper mismatch")
    return dict(files=files, directory=directory)


def inspect(repo, ctx):
    require(
        repo.is_absolute()
        and repo.resolve() == repo
        and ref(repo, "rev-parse", "--show-toplevel") == str(repo),
        "Run at the canonical checkout root",
    )
    remotes(repo, ctx)
    return dict(
        checkout_identity=checkout_identity(repo),
        head=ref(repo, "rev-parse", "HEAD"),
        branch=ref(repo, "branch", "--show-current"),
        index=ref(repo, "write-tree"),
        dirty=bool(git(repo, "status", "--porcelain", "--untracked-files=all")),
    )


def checkout_identity(repo):
    info = repo.stat()
    return dict(checkout=str(repo), inode=info.st_ino, device=info.st_dev)


def lock_owner(repo, ctx):
    return dict(run_id=label(ctx["run_id"]), repo_id=ctx["repo_id"], **checkout_identity(repo))


def require_lock(repo, ctx):
    lock = repo.with_name(repo.name + ".lock")
    owner = lock / "owner.json"
    require(
        lock.resolve() == lock
        and owner.resolve() == owner
        and lock.stat().st_uid == os.getuid()
        and not lock.stat().st_mode & 0o077
        and json.loads(owner.read_text()) == lock_owner(repo, ctx),
        "Unexpected checkout owner",
    )


def checkout(action, data):
    repo, ctx = Path(data["repo"]), data["context"]
    facts = inspect(repo, ctx)
    if action == "inspect":
        return facts
    require(
        facts["head"] == oid(data["head"])
        and facts["branch"] == text_field(data, "branch")
        and not facts["dirty"],
        "Checkout branch, commit or contents changed",
    )
    lock = repo.with_name(repo.name + ".lock")
    owner = lock / "owner.json"
    if action == "lock":
        lock.mkdir(mode=0o700)
        owner.write_text(json.dumps(lock_owner(repo, ctx)))
    require_lock(repo, ctx)
    if action == "unlock":
        receipt = data["release"]
        require(
            receipt["head"] == facts["head"]
            and receipt["run_id"] == ctx["run_id"]
            and receipt["repo_id"] == ctx["repo_id"]
            and receipt["outstanding"] == []
            and facts["index"] == oid(data["tree"])
            and list(lock.iterdir()) == [owner],
            "Reconcile the checkout and outstanding resources first",
        )
        owner.unlink()
        lock.rmdir()
        require(not lock.exists(), "Lock still present")
    if action == "begin":
        cycle = data["cycle"]
        require(re.fullmatch(r"[0-9]+", cycle), "Invalid cycle")
        branch = f"auto-maintain/{ctx['run_id']}/{cycle}"
        checkpoint(data)
        require(inspect(repo, ctx) == facts, "Checkout moved")
        git(repo, "switch", "-c", branch, facts["head"])
        facts = inspect(repo, ctx)
        require(facts["branch"] == branch and facts["head"] == data["head"], "Branch mismatch")
    return dict(facts, lock=str(lock))


DIFF = (
    "diff",
    "--no-ext-diff",
    "--no-textconv",
    "--ignore-submodules=none",
    "--submodule=short",
    "--full-index",
    "--binary",
)


def names(repo, *args):
    return [p.decode() for p in git(repo, *args).split(b"\0") if p]


def changed(repo, parent, tree):
    return names(
        repo,
        "diff",
        "--no-renames",
        "--ignore-submodules=none",
        "--name-only",
        "-z",
        oid(parent),
        oid(tree),
        "--",
    )


def checkpoint(data):
    repo, folder = Path(data["repo"]), Path(data["output"])
    require(
        repo.resolve() == repo
        and folder.resolve() == folder
        and repo != folder
        and repo not in folder.parents,
        "Checkpoint outside the canonical checkout",
    )

    def snapshot():
        return dict(
            head=git(repo, "rev-parse", "HEAD"),
            branch=git(repo, "branch", "--show-current"),
            index=git(repo, "write-tree"),
            staged=git(repo, *DIFF, "--cached", "--"),
            working=git(repo, *DIFF, "--"),
            untracked=git(repo, "ls-files", "--others", "--exclude-standard", "-z"),
        )

    before = snapshot()
    untracked = [p.decode() for p in before["untracked"].split(b"\0") if p]
    included = data.get("include", [])
    require(
        set(included) == set(untracked),
        "Explicitly include all relevant untracked files or isolate the checkout",
    )
    folder.mkdir(mode=0o700)
    for key, content in before.items():
        (folder / key).write_bytes(content)
    for name in included:
        src = within(repo, name)
        dest = folder / "files" / relative(name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        require(src.is_file(), "Unexpected untracked entry")
        shutil.copy2(src, dest)
        require(file_digest(src) == file_digest(dest), "File changed during checkpoint")
    require(snapshot() == before, "Checkpoint drift")
    return dict(output=str(folder), untracked=untracked, head=before["head"].decode().strip())


def audit(data):
    repo, parent, tree = data["repo"], oid(data["parent"]), oid(data["tree"])
    paths = changed(repo, parent, tree)
    require(paths and sorted(data["paths"]) == sorted(paths), "Empty or unexpected changed path set")
    modes = {}
    gitlinks = {}
    for path in paths:
        relative(path)
        entry = git(repo, "--literal-pathspecs", "ls-tree", "-z", tree, "--", path)
        if entry and data.get("excluded_digests") and b" blob " in entry:
            blob = entry.split(b"\t", 1)[0].split()[2].decode()
            require(
                digest(git(repo, "cat-file", "blob", blob)) not in data["excluded_digests"],
                "Evidence content must remain outside Git",
            )
        modes[path] = entry.split(b" ", 1)[0].decode() if entry else "deleted"
        require(modes[path] == data.get("modes", {}).get(path, "100644"), "Unexpected path mode: " + path)
        if modes[path] == "160000":
            gitlinks[path] = oid(entry.split(b"\t", 1)[0].split()[2].decode())
    require(data.get("gitlinks", {}) == gitlinks, "Missing or changed submodule revision")
    value = digest(git(repo, *DIFF, parent, tree, "--"))
    require("digest" not in data or data["digest"] == value, "Reviewed diff changed")
    return dict(paths=paths, modes=modes, gitlinks=gitlinks, digest=value)


def upstream(data):
    repo = data["repo"]
    base, live, tip = (oid(data[k]) for k in ("base", "upstream", "tip"))
    upstream_paths, tip_paths = changed(repo, base, live), changed(repo, base, tip)
    overlap = sorted(set(upstream_paths) & set(tip_paths))
    proc = subprocess.run(
        ["git", "--no-replace-objects", "-C", repo, "merge-tree", "--write-tree", live, tip],
        capture_output=True,
        text=True,
        timeout=90,
    )
    require(proc.returncode in (0, 1), "Cannot perform merge-tree comparison")
    upstream_tree = ref(repo, "rev-parse", live + "^{tree}")
    tip_tree = ref(repo, "rev-parse", tip + "^{tree}")
    return dict(
        base=base,
        upstream=live,
        tip=tip,
        overlap=overlap,
        upstream_paths=upstream_paths,
        tip_paths=tip_paths,
        identical_tree=upstream_tree == tip_tree,
        merged_tree=oid(proc.stdout.splitlines()[0]) if proc.returncode == 0 else None,
        conflict=bool(proc.returncode),
        tip_tree=tip_tree,
        upstream_tree=upstream_tree,
    )


def main(action, data):
    if action == "leader-identity":
        return leader_identity(text_field(data, "host"))
    if action in ("deploy", "remote-check"):
        return remote_tools(data, action == "deploy")
    if action == "clock":
        return clock(data.get("started_at", datetime.now(timezone.utc).isoformat()), data["duration"])
    if action in ("lock", "unlock", "inspect", "begin"):
        return checkout(action, data)
    if action in ("install", "inspect-tools"):
        return installation(data, action == "install")
    return {"target": target, "probe": probe, "audit": audit, "checkpoint": checkpoint, "upstream": upstream}[
        action
    ](data)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "leader-identity",
            "clock",
            "target",
            "probe",
            "lock",
            "inspect",
            "begin",
            "unlock",
            "install",
            "inspect-tools",
            "deploy",
            "remote-check",
            "checkpoint",
            "audit",
            "upstream",
        ),
    )
    try:
        use_logged_in_gh()
        print(json.dumps(main(parser.parse_args().action, read_input()), indent=2))
    except (
        IndexError,
        KeyError,
        TypeError,
        ValueError,
        OSError,
        OverflowError,
        subprocess.SubprocessError,
    ) as error:
        sys.exit(f"Operation failed: {error}")
