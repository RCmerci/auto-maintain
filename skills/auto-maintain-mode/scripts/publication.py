"""Produce a short-lived, single-operation handoff after the leader's explicit decision."""

import difflib
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from constraints import canonical, digest, oid, require, text_field
from app_evidence import ComparisonHTML, output_file
from media import attachment_links, match_body, stage_media, uploaded_links, verify_links
from operations import fingerprints, leader_identity, require_leaf
from publish import changed_paths, matching_prs, pr_differences, pr_paths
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
    previous_steps = state.publication.get(cycle, {})
    require(cycle not in state.retired, "Use the current repair cycle for edits")
    repair = state.repairs.get(cycle)
    if repair:
        require(action != "create", "Push the verified repair to the existing PR")
    if action == "edit" and cycle not in state.prs:
        require(
            "create" in previous_steps and previous_steps["create"]["number"] == spec["number"],
            "Only edit an identified publication",
        )
    upstream = None
    if action == "edit" and cycle in state.prs:
        state.check_publication_access(cycle)
        published = state.prs[cycle]
        require(
            (spec["number"], spec["head"]) == (published["number"], published["head"]),
            "Edit only the recorded PR",
        )
        proof = state.events[state.verified[cycle]]
        base = published["base"]
        if base == state.run["branch"]:
            upstream = state.reviewed_upstream
    else:
        proof = state.gate(cycle)
        base = state.branch(state.active[-1]) if state.active else state.run["branch"]
        if repair:
            base = state.prs[repair["previous"]]["base"]
            require_leaf(github_api(state.run), repair["branch"])
        stack = inspect_stack(state)
        require(
            not stack["upstream_moved"] or stack["reviewed_upstream"],
            "Inspect moved upstream against this tip first",
        )
        upstream = stack["upstream"]
        for pr in stack["prs"]:
            require(
                not pr["unseen"] and not pr["errors"],
                "Reconcile the live stack and triage new reviews first",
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
        if action == "push":
            require(
                previous_steps.get("fetch", {}).get("head") == spec["head"], "Verify the private fetch first"
            )
    identity = leader_identity(state.run["host"])
    expected = grant["committer"] if action == "commit" else spec["actor"]
    require(identity["login"] == expected, "Leader GitHub login differs from the approved account")
    if action != "commit":
        require(previous_steps["commit"]["identity"] == identity, "Leader GitHub account changed")
    frozen = state.evidence.frozen[cycle]
    media = spec.get("media", {})
    comparisons = proof.get("comparisons", {})
    excluded = [
        file["sha256"] for item in comparisons.values()
        for file in [*item["receipt"]["inputs"], item["receipt"]["output"]]
    ]
    retained = {}
    if action == "create":
        require(media.keys() == comparisons.keys(), "Attach every approved comparison")
    elif action == "edit":
        require(media.keys() <= comparisons.keys() | {"counterexample"}, "Unexpected evidence slot")
        if "counterexample" in media:
            require(media["counterexample"]["sha256"] not in excluded, "Keep private sources out of the PR")
        for case in comparisons.keys() - media.keys():
            previous = state.events[state.media[cycle]] if cycle in state.media else previous_steps["create"]
            url = previous["comparison_urls"][case]
            require(spec["body"].count(url) == 1, "Preserve the approved comparison")
            retained[case] = dict(url=url, **output_file(comparisons[case]))
    else:
        require(not media, "No media assigned")
    for case in comparisons.keys() & media.keys():
        require(media[case] == output_file(comparisons[case]), "Attach the approved before-after output")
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
        retained=retained,
        identity=identity,
        redirect_hosts=grant.get("redirect_hosts", []),
        tools=fingerprints(),
        expires=min(deadline, now + timedelta(minutes=2)).isoformat(),
    )
    if repair:
        handoff["repair"] = repair
    key = digest(canonical(handoff))
    record(
        ref,
        dict(
            kind="intent",
            cycle=cycle,
            action=action,
            authorization=spec["authorization"],
            fingerprint=key,
            identity=identity,
            expires=handoff["expires"],
            verification=state.verified[cycle],
            base=base,
            **{k: spec[k] for k in ("head", "number") if k in spec},
            **({"number": repair["number"]} if repair and action == "push" else {}),
        ),
    )
    return dict(handoff, fingerprint=key)


def inspect_publication(state, ticket):
    """Read back one PR handoff without issuing a write or manufacturing a receipt."""

    fingerprint = ticket.pop("fingerprint")
    intent = state.events[ticket["intent"]]
    spec = ticket["request"]
    repair_push = "repair" in ticket and spec["action"] == "push"
    require(
        intent["kind"] == "intent"
        and (spec["action"] in ("create", "edit") or repair_push)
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
    total, files = changed_paths(api, number)
    expected_number = ticket["repair"]["number"] if repair_push else spec.get("number", number)
    differences = pr_differences(ticket, pr, expected_number, spec["head"])

    def check(field, actual, expected):
        if actual != expected:
            differences[field] = dict(actual=actual, expected=expected)

    check("url", pr["html_url"], f"https://{state.run['host']}/{state.run['repo']}/pull/{number}")
    if spec["action"] == "create":
        check("title", pr["title"], spec["title"])
    check("parents", [p["sha"] for p in commit["parents"]], [ticket["parent"]])
    check("tree", commit["tree"]["sha"], ticket["tree"])
    for field in ("author", "committer"):
        check(field, commit[field]["name"], saved[field])
        check(field + "_email", commit[field]["email"], saved["identity"]["email"])
    check("count", total, pr["changed_files"])
    check("paths", files, pr_paths(ticket))
    body = pr["body"]
    if repair_push:
        return dict(
            matches=not differences, number=number, url=pr["html_url"], differences=differences,
            body_digest=digest(body.encode()),
        )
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
            if badge:
                match = match_body(ticket, body[: badge.start()], slots)
        if match:
            links = attachment_links(ticket, uploaded_links(ticket, slots, match))
            parser = ComparisonHTML(links)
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
