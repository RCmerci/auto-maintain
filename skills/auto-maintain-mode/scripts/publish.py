#!/usr/bin/env python3
"""Apply VM commit permits directly. Leader publication requires the local journal."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from constraints import (
    canonical,
    digest,
    instant,
    maintenance_root,
    oid,
    read_input,
    require,
    ssh_source,
    text_field,
)
from media import read_media, stage_media
from operations import (
    TOOLS,
    api,
    audit,
    changed,
    fingerprints,
    git,
    inspect,
    leader_identity,
    raw,
    ref,
    remotes,
    require_leaf,
    require_lock,
)


def fresh(ticket):
    require(
        datetime.now(timezone.utc) < instant(ticket["expires"]), "Expired handoff. Reconcile before retry"
    )


GH_GIT_OPTIONS = (
    "-c",
    "credential.helper=",
    "-c",
    "credential.helper=!gh auth git-credential",
    "-c",
    "credential.interactive=false",
    "-c",
    "http.extraHeader=",
)


def branch_tip(ticket, branch):
    spec = ticket["request"]
    options = GH_GIT_OPTIONS if spec["location"] == "leader" else ()
    refs = ref(spec["repo"], *options, "ls-remote", "--refs", "origin", "refs/heads/" + branch)
    if not refs:
        return None
    head, name = refs.split()
    require(name == "refs/heads/" + branch, "Ambiguous branch")
    return oid(head)


def remote_base(ticket):
    if ticket["base"] == ticket["target"]["branch"] and ticket["upstream"]:
        return ticket["upstream"]
    return ticket.get("repair", {}).get("base_parent", ticket["parent"])


def pr_paths(ticket):
    if "repair" in ticket:
        return sorted(changed(ticket["request"]["repo"], ticket["repair"]["base_parent"], ticket["tree"]))
    return sorted(ticket["paths"])


def before_write(ticket):
    repo = ticket["request"]["repo"]
    if ticket["request"]["location"] == "vm":
        require_lock(Path(repo), ticket["target"])
    remotes(repo, ticket["target"])
    require(branch_tip(ticket, ticket["base"]) == remote_base(ticket), "Remote base moved")
    if ticket["upstream"] and ticket["target"]["branch"] != ticket["base"]:
        require(branch_tip(ticket, ticket["target"]["branch"]) == ticket["upstream"], "Upstream changed")
    fresh(ticket)


def verify_diff(ticket):
    repo = ticket["request"]["repo"]
    audit(dict(ticket, repo=repo))


def read_identity(repo, head, identity):
    fields = ref(repo, "show", "--no-patch", "--format=%an%x00%ae%x00%cn%x00%ce%x00%s", head).split("\0")
    require(fields[:4] == [identity["login"], identity["email"]] * 2, "Git author or committer drift")
    return fields[4]


def commit(ticket):
    spec = ticket["request"]
    repo = Path(spec["repo"])
    parent, tree, branch = ticket["parent"], ticket["tree"], ticket["branch"]
    identity = ticket["identity"]
    env = os.environ.copy()
    for role in ("AUTHOR", "COMMITTER"):
        env[f"GIT_{role}_NAME"] = identity["login"]
        env[f"GIT_{role}_EMAIL"] = identity["email"]
    require_lock(repo, ticket["target"])
    current = inspect(repo, ticket["target"])
    require(current["branch"] == branch, "Wrong publication branch")
    verify_diff(ticket)
    tool = TOOLS / "verify-candidate.sh"
    if current["head"] == parent:
        message = text_field(spec, "message")
        before_write(ticket)
        if "repair" in ticket:
            require(branch_tip(ticket, branch) == parent, "Remote PR head moved")
        raw(tool, "stage", parent, tree, tree, oid(ticket["index"]), cwd=repo)
        before_write(ticket)
        subprocess.check_output(
            ["git", "--no-replace-objects", "-C", repo, "commit", "-m", message], env=env, timeout=60
        )
    head = ref(repo, "rev-parse", "HEAD")
    raw(tool, "confirm", parent, tree, head, cwd=repo)
    subject = read_identity(repo, head, identity)
    return dict(head=head, tree=tree, parent=parent, author=identity["login"],
                committer=identity["login"], identity=identity, subject=subject)


def verify_head(ticket):
    spec = ticket["request"]
    repo = spec["repo"]
    actual = ref(repo, "show", "--no-patch", "--format=%H %P %T", oid(spec["head"])).split()
    require(actual == [spec["head"], ticket["parent"], ticket["tree"]], "Unexpected commit, parent or tree")
    read_identity(repo, spec["head"], ticket["identity"])
    verify_diff(ticket)


def fetch(ticket):
    spec = ticket["request"]
    repo, source = spec["repo"], spec["source"]
    require(ref(repo, "rev-parse", "--is-bare-repository") == "true", "Use a private bare repository")
    ssh_source(source)
    remotes(repo, ticket["target"])
    fresh(ticket)
    git(repo, "fetch", "--no-tags", source, "refs/heads/" + ticket["branch"])
    require(ref(repo, "rev-parse", "FETCH_HEAD") == spec["head"], "VM branch moved")
    verify_head(ticket)
    return dict(head=spec["head"])


def matching_prs(ticket):
    target = ticket["target"]
    slug = target["host"] + "/" + target["repo"]
    return json.loads(
        raw(
            "gh",
            "pr",
            "list",
            "--repo",
            slug,
            "--state",
            "all",
            "--head",
            ticket["branch"],
            "--json",
            "number,baseRefName,headRefOid,state",
        )
    )


def pr_differences(ticket, pr, number, head):
    fields = {
        "number": (pr["number"], number),
        "state": (pr["state"], "open"),
        "draft": (pr["draft"], False),
        "actor": (pr["user"]["login"], ticket["request"]["actor"]),
    }
    for side, branch, sha in (
        ("head", ticket["branch"], head),
        ("base", ticket["base"], remote_base(ticket)),
    ):
        fields[side] = pr[side]["sha"], sha
        fields[side + "_branch"] = pr[side]["ref"], branch
        fields[side + "_repo"] = pr[side]["repo"]["id"], ticket["target"]["repo_id"]
    return {key: dict(actual=a, expected=e) for key, (a, e) in fields.items() if a != e}


def changed_paths(read, number):
    pages = read(f"/pulls/{number}/files", "--paginate", "--slurp")
    files = [f for page in pages for f in page]
    paths = [f["filename"] for f in files]
    paths.extend(f["previous_filename"] for f in files if f.get("status") == "renamed")
    return len(files), sorted(paths)


def github(ticket):
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    spec, target = ticket["request"], ticket["target"]
    repo, head = spec["repo"], spec["head"]
    host, name = target["host"], target["repo"]
    slug = host + "/" + name
    action = spec["action"]

    def read(path="", *options):
        return api(host, "repos/" + name + path, *options)

    def identity():
        meta = read()
        require(
            meta["id"] == target["repo_id"]
            and meta["permissions"]["push"] is True
            and leader_identity(host) == ticket["identity"]
            and ticket["identity"]["login"] == spec["actor"],
            "Unexpected GitHub identity or permission",
        )
        before_write(ticket)

    repairing = action == "push" and "repair" in ticket

    def existing(expected_head=head):
        prs = matching_prs(ticket)
        require(len(prs) <= 1, "Multiple matching PRs")
        if prs:
            pr = prs[0]
            require(
                (pr["state"], pr["baseRefName"], pr["headRefOid"]) == ("OPEN", ticket["base"], expected_head),
                "Unexpected PR on target branch",
            )
            return pr["number"]
        return None

    def inspect_pr(number, *options, expected_head=head):
        pr = read(f"/pulls/{number}", *options)
        require(not pr_differences(ticket, pr, number, expected_head), "PR identity drift")
        return pr

    def readback(number):
        pr = inspect_pr(number)
        if action == "create":
            require(pr["title"] == spec["title"], "PR title changed")
        require(
            changed_paths(read, number) == (pr["changed_files"], pr_paths(ticket)),
            "Incomplete or different changed-file set",
        )
        receipt = dict(
            number=number, url=pr["html_url"], base=ticket["base"], head=head,
            parent=ticket["parent"], tree=ticket["tree"], body_digest=digest(pr["body"].encode()),
        )
        return pr, receipt

    verify_head(ticket)
    identity()
    remote = branch_tip(ticket, ticket["branch"])
    if repairing:
        number = ticket["repair"]["number"]
        require(remote in (ticket["parent"], head) and existing(remote) == number, "Unexpected repair head")
        inspect_pr(number, expected_head=remote)
    else:
        number = existing()
    if action == "push" and ((not number and not remote) or (repairing and remote != head)):
        url = ref(repo, "remote", "get-url", "--push", "--all", "origin")
        require(url.startswith("https://"), "Use an HTTPS origin for leader pushes")
        identity()
        if repairing:
            require_leaf(read, ticket["branch"])
            inspect_pr(number, expected_head=ticket["parent"])
            require(branch_tip(ticket, ticket["branch"]) == ticket["parent"], "Remote repair parent changed")
            fresh(ticket)
        git(
            repo,
            *GH_GIT_OPTIONS,
            "push",
            "--no-follow-tags",
            "--recurse-submodules=no",
            "origin",
            head + ":refs/heads/" + ticket["branch"],
        )
        remote = branch_tip(ticket, ticket["branch"])
    require(remote == head, "Unexpected remote head")
    remote_commit = read("/git/commits/" + head)
    require(
        remote_commit["tree"]["sha"] == ticket["tree"]
        and [p["sha"] for p in remote_commit["parents"]] == [ticket["parent"]],
        "Remote tree or parent drift",
    )
    for role in ("author", "committer"):
        person = remote_commit[role]
        require((person["name"], person["email"]) == (ticket["identity"]["login"], ticket["identity"]["email"]),
                "Remote commit identity differs from the leader account")
    if action == "push":
        if repairing:
            _, receipt = readback(number)
            return receipt
        return dict(head=head)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        files = stage_media(folder, spec)
        body = text_field(spec, "body")
        (folder / "body.md").write_text(body)
        if action == "edit":
            require(number and number == spec["number"], "Wrong PR to edit")
            old = inspect_pr(number)["body"]
            require(digest(old.encode()) == spec["previous"], "PR body changed before edit")
        if not number or action == "edit":
            args = ["gh", "pr", action]
            if action == "edit":
                args.append(str(number))
            else:
                args.extend(
                    [
                        "--base",
                        ticket["base"],
                        "--head",
                        ticket["branch"],
                        "--title",
                        text_field(spec, "title"),
                    ]
                )
            args.extend(["--repo", slug, "--body-file", str(folder / "body.md")])
            if files:
                require(b"--attach" in raw("gh", "pr", action, "--help"), "Missing attachment support")
                for path in files.values():
                    args.extend(["--attach", path])
            identity()
            require(
                existing() == number and branch_tip(ticket, ticket["branch"]) == head, "Concurrent publication"
            )
            if action == "edit":
                require(inspect_pr(number)["body"] == old, "Concurrent PR edit")
            fresh(ticket)
            result = subprocess.run(args, cwd=folder, stdout=subprocess.PIPE, timeout=120)
            number = existing()
            require(
                result.returncode == 0 and number,
                f"Unconfirmed {action}, matching PR {number}. Inspect remote state before retrying",
            )
        pr, receipt = readback(number)
        rendered = (
            inspect_pr(number, "-H", "Accept: application/vnd.github.html+json")["body_html"]
            if files or ticket["retained"]
            else ""
        )
        receipt.update(read_media(ticket, pr, files, rendered, folder))
        return receipt


def execute(ticket, location):
    action = ticket["request"]["action"]
    require(
        location == ticket["request"]["location"] == ("vm" if action == "commit" else "leader"),
        "Use the VM for local commits and the leader for all other publication steps",
    )
    fingerprint = ticket.pop("fingerprint")
    require(digest(canonical(ticket)) == fingerprint, "Changed handoff")
    require(ticket["tools"] == fingerprints(), "Publication helper changed")
    folder = maintenance_root() / "publications" / fingerprint
    require(folder.resolve() == folder, "Redirected publication storage")
    receipt = folder / "receipt.json"
    try:
        folder.mkdir(mode=0o700, parents=True)
    except FileExistsError:
        require(
            folder.resolve() == folder
            and folder.stat().st_uid == os.getuid()
            and receipt.is_file()
            and not receipt.is_symlink(),
            "Operation already attempted. Reconcile its actual outcome",
        )
        saved = json.loads(receipt.read_text())
        require(saved["fingerprint"] == fingerprint, "Receipt does not match this request")
        return saved
    fresh(ticket)
    operation = {"commit": commit, "fetch": fetch, "push": github, "create": github, "edit": github}[action]
    output = operation(ticket)
    result = dict(
        kind="receipt",
        cycle=ticket["cycle"],
        intent=ticket["intent"],
        fingerprint=fingerprint,
        action=action,
        evidence="Verified " + action + " readback",
        **output,
    )
    draft = folder / "draft"
    with draft.open("x") as f:
        json.dump(result, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(draft, receipt)
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", required=True)
    parser.parse_args()
    try:
        print(json.dumps(execute(read_input(), "vm"), indent=2))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"Publication stopped. Reconcile the outstanding action: {error}")
