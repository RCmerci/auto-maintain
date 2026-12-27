"""Inspect the live GitHub stack. Never write or infer a review decision."""

import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from app_evidence import ComparisonHTML
from constraints import canonical, digest, oid, require


def status(checks):
    if not checks:
        return "missing"
    failed = {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE"}
    if any(value in failed for value in checks):
        return "failed"
    if all(value == "SUCCESS" for value in checks):
        return "success"
    if any(value in ("PENDING", "QUEUED", "IN_PROGRESS", "WAITING", "REQUESTED") for value in checks):
        return "pending"
    return "unknown"


def output(*args):
    return json.loads(subprocess.check_output(args, text=True, timeout=60))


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


def github_api(run):
    def api(path="", *options):
        return output("gh", "api", "--hostname", run["host"], "repos/" + run["repo"] + path, *options)

    require(api()["id"] == run["repo_id"], "GitHub repository identity changed")
    return api


def comparison_errors(state, cycle, api):
    event = state.prs[cycle]
    links = state.events[state.media[cycle]]["comparison_urls"]
    comparisons = state.events[state.verified[cycle]]["comparisons"]
    pr = api(f"/pulls/{event['number']}", "-H", "Accept: application/vnd.github.html+json")
    if pr["number"] != event["number"] or pr["head"]["sha"] != event["head"]:
        return ["Comparison belongs to a different PR or head"]
    parser = ComparisonHTML(links)
    parser.feed(pr.get("body_html") or "")
    parser.close()
    return parser.errors({case: item["receipt"]["kind"] for case, item in comparisons.items()})


def inspect_stack(state, resume=None):
    run = state.run
    repo = run["host"] + "/" + run["repo"]
    api = github_api(run)
    live = api("/git/ref/heads/" + quote(run["branch"], safe="/"))["object"]["sha"]
    oid(live)
    assessment = state.upstream
    reviewed = bool(
        assessment
        and assessment["tip"] == state.tip
        and assessment["base"] == state.baseline
        and assessment["upstream"] == live
        and assessment["decision"] == "continue"
    )
    blocked = state.holds
    affected = state.affected()
    report = {
        "reviewed_upstream": reviewed,
        "upstream": live,
        "prs": [],
        "blocking": blocked,
        "tested_base": state.baseline,
        "upstream_moved": live != state.baseline,
    }
    fields = (
        "number,baseRefName,baseRefOid,headRefName,headRefOid,state,isDraft,"
        "isCrossRepository,mergeable,statusCheckRollup"
    )

    def inspect_pr(cycle):
        event = state.prs[cycle]
        number = event["number"]
        branch = state.branch(cycle)
        base, parent = event["base"], event["parent"]
        pr = output("gh", "pr", "view", str(number), "--repo", repo, "--json", fields)
        commit = api("/git/commits/" + event["head"])
        errors = comparison_errors(state, cycle, api) if cycle in state.media else []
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
            errors.append(
                "merged tip needs reconciliation" if pr["state"] == "MERGED" else "reconcile PR state"
            )
        elif expected_state == "OPEN":
            if pr["mergeable"] == "CONFLICTING":
                errors.append("merge conflict")
            if base != run["branch"] and pr["baseRefOid"] != parent:
                errors.append("stack parent moved")
        if resume and resume["number"] == number:
            require(
                pr["state"] == "MERGED" and live == resume["base"],
                "Resume requires a merged tip and the current target",
            )
            open_prs = api("/pulls?state=open", "--paginate", "--slurp")
            require(
                all(other["base"]["ref"] != branch for page in open_prs for other in page),
                "An open PR still targets this branch",
            )
        rollup = pr["statusCheckRollup"]
        require(isinstance(rollup, list), "Missing check rollup")
        checks = [
            dict(
                name=c.get("name") or c.get("context"),
                status=c.get("conclusion") or c.get("state") or c.get("status") or "UNKNOWN",
                url=c.get("detailsUrl") or c.get("targetUrl"),
            )
            for c in rollup
        ]
        values = [c["status"] for c in checks]
        required = {
            name: status([c["status"] for c in checks if c["name"] == name])
            for name in run.get("required_checks", [])
        }
        absent = [k for k, v in required.items() if v == "missing"]
        summary = status(values)
        failure_token = None
        if pr["headRefOid"] != event["head"]:
            summary = "unknown"
            required = dict.fromkeys(required, "unknown")
        elif summary == "failed":
            version = digest(
                canonical([entry for entry, value in zip(rollup, values) if status([value]) == "failed"])
            )
            failure_token = f"checks/{number}@{event['head']}-{version[:16]}"
        elif absent:
            summary = "missing"
        unseen = unseen_reviews(api, number, state.decisions)
        return dict(
            number=number,
            state=pr["state"],
            checks=checks,
            required=required,
            failure_token=failure_token,
            mergeable=pr["mergeable"],
            unseen=unseen,
            errors=errors,
            head=pr["headRefOid"],
            check_status=summary,
            missing_checks=absent,
            affected_by=affected.get(str(number), []),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        for pr in pool.map(inspect_pr, state.prs):
            if pr["errors"] or pr["unseen"]:
                blocked.append(pr["number"])
            report["prs"].append(pr)
    if report["upstream_moved"] and not state.active:
        blocked.append("refresh baseline before starting a new stack")
    return report
