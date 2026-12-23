"""Produce a short-lived, single-operation handoff after the leader's explicit decision."""

import difflib
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from constraints import canonical, digest, oid, require, text_field
from media import PlayerInspection, attachment_links, match_body, stage_media, verify_links
from operations import fingerprints
from publish import changed_paths, matching_prs
from stack import github_api

FIELDS = {
    "commit": {"message"},
    "fetch": {"head", "source"},
    "push": {"head"},
    "create": {"head", "title", "body", "media"},
    "edit": {"head", "number", "body", "previous", "media"},
}


def permit(state, cycle, spec, inspect_stack, record):
    action = spec["action"]
    require(action in FIELDS, "Unsupported publication action")
    require(
        set(spec) <= FIELDS[action] | {"action", "actor", "location", "authorization", "repo"},
        "Scope, parent and tree come only from the accepted record",
    )
    require(Path(text_field(spec, "repo")).is_absolute(), "Expected an absolute repository path")
    for field in FIELDS[action] - {"head", "media", "number"}:
        text_field(spec, field)
    if action == "edit":
        require(
            type(spec["number"]) is int
            and spec["number"] > 0
            and re.fullmatch("[0-9a-f]{64}", spec["previous"]),
            "Missing PR or previous body digest",
        )
    if "media" in spec:
        require(isinstance(spec["media"], dict), "Use named media slots")
        for entry in spec["media"].values():
            require(
                Path(text_field(entry, "path")).is_absolute()
                and re.fullmatch("[0-9a-f]{64}", entry["sha256"]),
                "Review the media path and digest",
            )
    grant = state.grants[spec["authorization"]]
    require(
        all(grant[k] == spec[k] for k in ("actor", "location")) and action in grant["actions"],
        "No active authorization for this action and actor",
    )
    if spec.get("media"):
        require("attach" in grant["actions"], "No media authorization")
    if action == "commit":
        require(spec["location"] == "vm", "Only a VM publisher may commit")
    if action == "fetch":
        require(
            spec["location"] == "leader" and grant.get("source") == text_field(spec, "source"),
            "Use the approved private VM source",
        )
    require(not state.pending_writes, "Reconcile outstanding actions before requesting another permit")
    require(
        all(
            t["status"] == "released" or t["phase"] == "publish" and t["cycle"] == cycle
            for t in state.tasks.values()
        ),
        "Release other workers before publishing",
    )
    previous_steps = state.publication.get(cycle, {})
    if action == "edit" and cycle not in state.prs:
        require(
            "create" in previous_steps and previous_steps["create"]["number"] == spec["number"],
            "Only edit an identified publication",
        )
    upstream = None
    if action == "edit" and cycle in state.prs:
        published = state.prs[cycle]
        require(
            (spec["number"], spec["head"]) == (published["number"], published["head"]),
            "Edit only the recorded PR",
        )
        proof = state.events[state.verified[cycle]]
        base = published["base"]
    else:
        proof = state.gate(cycle)
        base = state.branch(state.active[-1]) if state.active else state.run["branch"]
        stack = inspect_stack(state)
        require(
            not stack["upstream_moved"] or stack["reviewed_upstream"],
            "Inspect moved upstream against this tip first",
        )
        upstream = stack["upstream"]
        for pr in stack["prs"]:
            repair = (
                pr["failure_token"]
                and state.review_holds.get(pr["failure_token"]) == proof["item"]
                and pr["errors"] == ["check needs attention"]
            )
            require(
                not pr["unseen"] and (not pr["errors"] or repair),
                "Inspect the live stack and link any CI repair first",
            )
    if action != "commit":
        oid(spec["head"])
    if action in ("fetch", "push", "create", "edit") and cycle not in state.prs:
        require(
            previous_steps.get("commit", {}).get("head") == spec["head"], "Verify the commit receipt first"
        )
        if action in ("create", "edit"):
            require(
                previous_steps.get("push", {}).get("head") == spec["head"], "Verify the push receipt first"
            )
        if action == "push" and spec["location"] == "leader":
            require(
                previous_steps.get("fetch", {}).get("head") == spec["head"], "Verify the private fetch first"
            )
    frozen = state.evidence.frozen[cycle]
    media = spec.get("media", {})
    excluded = []
    retained = {}
    if proof["user_perceptible"]:
        digests = proof["comparison"]["digests"]
        excluded = [digests[k] for k in ("before", "after")]
        require(
            len(set(excluded)) == 2 and all(len(h) == 64 for h in excluded),
            "Supply the approved capture digests",
        )
    if action == "create" and proof["user_perceptible"]:
        require(set(media) == {"before", "after"}, "Use the two reviewed media slots")
        for side, artifact in media.items():
            require(
                artifact["path"] == proof["comparison"][side] and artifact["sha256"] == digests[side],
                "Use approved capture paths",
            )
    elif action == "edit":
        require(set(media) <= {"before", "after", "counterexample"}, "Unexpected evidence slot")
        require(
            proof["user_perceptible"] or not media.keys() & {"before", "after"},
            "Review the user impact before adding a comparison",
        )
        if proof["user_perceptible"]:
            previous = state.events[state.media[cycle]] if cycle in state.media else previous_steps["create"]
            for side in ("before", "after"):
                if side in media:
                    require(media[side]["sha256"] == digests[side], "Reattach only the reviewed bytes")
                else:
                    key = side + "_url"
                    require(spec["body"].count(previous[key]) == 1, "Preserve existing comparison")
                    retained[side] = dict(
                        url=previous[key], path=proof["comparison"][side], sha256=digests[side]
                    )
    else:
        require(not media, "No media assigned")
    now = datetime.now(timezone.utc)
    deadline = state.discovery.deadline
    require(state.discovery.start <= now < deadline, "Run not active")
    ref = f"{cycle}-write-{len(state.events)}"
    handoff = dict(
        intent=ref,
        cycle=cycle,
        request=spec,
        branch=state.branch(cycle),
        base=base,
        target={k: state.run[k] for k in ("run_id", "repo", "host", "repo_id", "branch")},
        upstream=upstream,
        parent=proof["parent"],
        tree=proof["verified"],
        paths=frozen["paths"],
        modes=frozen.get("modes", {}),
        gitlinks=frozen.get("gitlinks", {}),
        digest=frozen["digest"],
        index=frozen["index"],
        excluded_digests=excluded + [m["sha256"] for m in media.values()],
        comparison=proof.get("comparison", {}).get("kind"),
        retained=retained,
        committer=grant.get("committer"),
        redirect_hosts=grant.get("redirect_hosts", []),
        tools=fingerprints(),
        expires=min(deadline, now + timedelta(minutes=2)).isoformat(),
    )
    key = digest(canonical(handoff))
    record(
        ref,
        dict(
            kind="intent",
            cycle=cycle,
            action=action,
            authorization=spec["authorization"],
            fingerprint=key,
            expires=handoff["expires"],
            verification=state.verified[cycle],
            base=base,
            **{k: spec[k] for k in ("head", "number") if k in spec},
        ),
    )
    return dict(handoff, fingerprint=key)


def inspect_publication(state, ticket):
    """Read back one PR handoff without issuing a write or manufacturing a receipt."""

    fingerprint = ticket.pop("fingerprint")
    intent = state.events[ticket["intent"]]
    spec = ticket["request"]
    require(
        intent["kind"] == "intent"
        and spec["action"] in ("create", "edit")
        and intent["fingerprint"] == fingerprint == digest(canonical(ticket)),
        "Unbound PR handoff",
    )
    api = github_api(state.run)
    prs = matching_prs(ticket)
    if len(prs) != 1:
        return dict(matches=False, differences={"pr_count": len(prs)})
    number = prs[0]["number"]
    path = f"/pulls/{number}"
    pr = api(path, "-H", "Accept: application/vnd.github.full+json")
    commit = api("/git/commits/" + spec["head"])
    saved = state.publication[ticket["cycle"]]["commit"]
    total, files = changed_paths(api(path + "/files", "--paginate", "--slurp"))
    differences = {}

    def check(field, actual, expected):
        if actual != expected:
            differences[field] = dict(actual=actual, expected=expected)

    check("number", pr["number"], spec.get("number", number))
    check("url", pr["html_url"], f"https://{state.run['host']}/{state.run['repo']}/pull/{number}")
    check("state", pr["state"], "open")
    check("draft", pr["draft"], False)
    check("actor", pr["user"]["login"], spec["actor"])
    if spec["action"] == "create":
        check("title", pr["title"], spec["title"])
    for side, branch, sha in (
        ("head", ticket["branch"], spec["head"]),
        ("base", ticket["base"], ticket["parent"]),
    ):
        check(side, pr[side]["sha"], sha)
        check(side + "_branch", pr[side]["ref"], branch)
        check(side + "_repo", pr[side]["repo"]["id"], state.run["repo_id"])
    check("parents", [p["sha"] for p in commit["parents"]], [ticket["parent"]])
    check("tree", commit["tree"]["sha"], ticket["tree"])
    for field in ("author", "committer"):
        check(field, commit[field]["name"], saved[field])
    check("count", total, pr["changed_files"])
    check("paths", files, sorted(ticket["paths"]))
    body = pr["body"]
    badge = re.search(r"<!-- devin-review-badge-begin -->.*?<!-- devin-review-badge-end -->\s*\Z", body, re.S)
    links = {}
    players = []
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        slots = stage_media(folder, spec)
        match = match_body(ticket, body, slots)
        if not match:
            differences["body"] = "\n".join(
                difflib.unified_diff(
                    spec["body"].splitlines(), body.splitlines(), "approved", "observed", lineterm=""
                )
            )[:2048]
            plain = body[: badge.start()] if badge else body
            match = match_body(ticket, plain, slots) or match_body(ticket, plain, slots, video_links=True)
        if match:
            links = attachment_links(ticket, match.groupdict())
            parser = PlayerInspection(links)
            try:
                verify_links(ticket, links, slots, pr["body_html"], folder, parser)
                players = parser.signed
            except SystemExit as error:
                differences["media"] = str(error)
    return dict(
        matches=not differences,
        number=number,
        url=pr["html_url"],
        differences=differences,
        badge_marker=bool(badge),
        signed_players=players,
        links=links,
        body_digest=digest(body.encode()),
    )
