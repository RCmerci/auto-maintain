"""Validate app observations, frozen prose scopes and rendered GitHub comparisons."""
import re
import shlex
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from run_state import require, text_field


def verify_prose_diff(proof, repo, vm):
    """Read only path and mode changes between the two verified Git objects."""
    require(repo and Path(repo).is_absolute(), "Supply the absolute frozen --prose-repo")
    cmd = ["git", "--no-replace-objects", "-C", repo, "diff-tree", "-r", "--raw", "-z",
           "--no-commit-id", "--no-renames", "--ignore-submodules=none", "--no-ext-diff",
           "--no-textconv", proof["parent"], proof["candidate"], "--"]
    if vm:
        cmd = ["ssh", "-o", "BatchMode=yes", "--", vm, shlex.join(cmd)]
    records = subprocess.check_output(cmd, timeout=60).split(b"\0")
    require(records.pop() == b"" and records and len(records) % 2 == 0, "Missing frozen diff")
    paths = []
    for metadata, path in zip(records[::2], records[1::2]):
        modes = metadata.split()[:2]
        require(modes in ([b":100644", b"100644"], [b":000000", b"100644"],
                          [b":100644", b"000000"]) and path.lower().endswith((b".md", b".rst")),
                "Only regular, non-executable Markdown or reStructuredText qualifies")
        paths.append(path.decode("utf-8"))
    require(sorted(paths) == sorted(proof["prose_only"]), "Prose paths differ from frozen diff")


def check_app_evidence(state, event, repo, vm):
    """Check new decisions against the recorded verifier report."""
    if event["kind"] == "verification":
        proof = event
    elif event["kind"] == "pr" or (event["kind"] == "opportunity" and event["status"] == "improved"):
        ref = state.verified.get(event["cycle"])
        require(ref is not None, "Record independent verification before publication")
        proof = state.events[ref]
    else:
        return

    require(type(proof.get("user_perceptible")) is bool, "Classify user impact in every mode")
    if proof["user_perceptible"]:
        pair = proof.get("comparison")
        require(isinstance(pair, dict) and pair.get("kind") in ("screenshots", "recordings"),
                "Supply paired app screenshots or recordings")
        require(text_field(pair, "before").strip() != text_field(pair, "after").strip(),
                "Use distinct Before and After captures")
        if event["kind"] == "pr":
            check_urls(event)
    else:
        text_field(proof, "impact_reason")
        require("comparison" not in proof, "Resolve conflicting user impact and comparison")
        if event["kind"] == "pr":
            require("before_url" not in event and "after_url" not in event,
                    "Classify the comparison before publication")

    if "prose_only" in proof:
        require("app_checks" not in proof and isinstance(proof["prose_only"], list)
                and proof["prose_only"], "Supply only the reviewed prose paths")
        if event["kind"] == "verification":
            verify_prose_diff(proof, repo, vm)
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


def check_urls(event):
    urls = [urlsplit(text_field(event, side))._replace(fragment="")
            for side in ("before_url", "after_url")]
    require(all(u.scheme == "https" and u.hostname and u.username is None for u in urls)
            and urls[0] != urls[1], "Provide distinct reviewer links for both captures")


class ComparisonHTML(HTMLParser):
    """Collect visible labels and actual media references from GitHub's rendered HTML."""

    def __init__(self):
        super().__init__()
        self.text = []
        self.screenshots = set()
        self.recordings = set()
        self.skipped = []
        self.link = None
        self.in_video = False

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if (self.skipped or tag in ("pre", "code", "script", "style", "template")
                or "hidden" in attrs or attrs.get("aria-hidden") == "true"):
            if tag not in ("br", "hr", "img", "input", "source", "wbr", "track"):
                self.skipped.append(tag)
            return
        if tag == "img" and attrs.get("src"):
            self.screenshots.add(attrs.get("data-canonical-src", attrs["src"]))
            if self.link:
                self.recordings.add(self.link)
        elif tag == "a":
            self.link = attrs.get("href")
        elif tag == "video":
            self.in_video = True
            self.recordings.add(attrs.get("src"))
        elif tag == "source" and self.in_video:
            self.recordings.add(attrs.get("src"))

    def handle_endtag(self, tag):
        if self.skipped:
            if self.skipped[-1] == tag:
                self.skipped.pop()
        elif tag == "a":
            self.link = None
        elif tag == "video":
            self.in_video = False

    def handle_data(self, data):
        if not self.skipped:
            if self.link and data.strip():
                self.recordings.add(self.link)
            self.text.append(re.sub(r"https?://\S+", "", data))

    def errors(self, kind, links):
        labels = " ".join(self.text)
        media = self.screenshots if kind == "screenshots" else self.recordings
        return [f"Missing {side} app comparison in the PR body" for side in ("before", "after")
                if not re.search(rf"\b{side}\b", labels, re.I) or links[side + "_url"] not in media]
