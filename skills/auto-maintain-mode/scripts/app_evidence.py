"""Validate app observations, frozen prose scopes and rendered GitHub comparisons."""

import re
import shlex
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from constraints import require, text_field

GUI_PLATFORMS = ("web", "desktop", "simulator", "device")
NON_GUI_PLATFORMS = ("cli", "api", "service", "library", "build", "test")


def verify_prose_diff(proof, repo, vm):
    """Read only path and mode changes between the two verified Git objects."""
    require(repo and Path(repo).is_absolute(), "Supply the absolute frozen --prose-repo")
    cmd = [
        "git",
        "--no-replace-objects",
        "-C",
        repo,
        "diff-tree",
        "-r",
        "--raw",
        "-z",
        "--no-commit-id",
        "--no-renames",
        "--ignore-submodules=none",
        "--no-ext-diff",
        "--no-textconv",
        proof["parent"],
        proof["candidate"],
        "--",
    ]
    if vm:
        cmd = ["ssh", "-o", "BatchMode=yes", "--", vm, shlex.join(cmd)]
    records = subprocess.check_output(cmd, timeout=60).split(b"\0")
    require(records.pop() == b"" and records and len(records) % 2 == 0, "Missing frozen diff")
    paths = []
    for metadata, path in zip(records[::2], records[1::2]):
        modes = metadata.split()[:2]
        require(
            modes in ([b":100644", b"100644"], [b":000000", b"100644"], [b":100644", b"000000"])
            and path.lower().endswith((b".md", b".rst")),
            "Only regular, non-executable Markdown or reStructuredText qualifies",
        )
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
    if not proof["user_perceptible"]:
        text_field(proof, "impact_reason")
        require("comparison" not in proof, "Resolve conflicting user impact and comparison")

    cycle = proof["cycle"]
    observed = {
        state.events[state.evidence.results[cycle, case]].get("platform")
        for case in state.evidence.plans[cycle]["cases"]
    }
    gui = observed.intersection(GUI_PLATFORMS)
    if "prose_only" in proof:
        require(not gui, "Include the observed GUI operations in the proof")
        require(
            "app_checks" not in proof and isinstance(proof["prose_only"], list) and proof["prose_only"],
            "Supply only the reviewed prose paths",
        )
        if event["kind"] == "verification":
            verify_prose_diff(proof, repo, vm)
    else:
        checks = proof.get("app_checks")
        require(isinstance(checks, list) and checks, "Missing operation checks for the frozen tree")
        for check in checks:
            require(
                isinstance(check, dict) and check.get("verdict") == "pass",
                "Every affected operation must pass",
            )
            platform = check.get("platform")
            require(platform in GUI_PLATFORMS + NON_GUI_PLATFORMS, "Identify the affected entry point")
            require(check.get("data") in ("real", "sanitized", "synthetic"), "Identify test data")
            if platform in NON_GUI_PLATFORMS or check["data"] == "synthetic":
                text_field(check, "reason")
            for field in ("steps", "expected", "observed", "evidence"):
                text_field(check, field)
        platforms = {check["platform"] for check in checks}
        require(gui <= platforms, "Include each verified GUI platform in the proof")
        if proof["user_perceptible"] and platforms.intersection(GUI_PLATFORMS):
            require("comparison" in proof, "Supply paired media for visible app changes")

    if "comparison" in proof:
        pair = proof.get("comparison")
        require(
            isinstance(pair, dict) and pair.get("kind") in ("screenshots", "recordings"),
            "Supply paired app screenshots or recordings",
        )
        require(
            text_field(pair, "before").strip() != text_field(pair, "after").strip(),
            "Use distinct Before and After captures",
        )
        if event["kind"] == "pr":
            check_urls(event, state.run["host"])
    elif event["kind"] == "pr":
        require(
            "before_url" not in event and "after_url" not in event,
            "No comparison was approved for this change",
        )


def check_urls(event, host):
    urls = [urlsplit(text_field(event, side))._replace(fragment="") for side in ("before_url", "after_url")]
    require(
        all(
            u.scheme == "https"
            and u.netloc == host
            and u.query in ("", "raw=true")
            and re.fullmatch(r"/user-attachments/assets/[a-zA-Z0-9-]+", u.path)
            for u in urls
        )
        and urls[0] != urls[1],
        "Provide distinct reviewer links for both captures",
    )


class ComparisonHTML(HTMLParser):
    """Collect visible labels and actual media references from GitHub's rendered HTML."""

    def __init__(self):
        super().__init__()
        self.events = []
        self.table = 0
        self.row = self.column = 0
        self.cell = None
        self.screenshots = []
        self.recordings = []
        self.skipped = []
        self.link = None
        self.in_video = False

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if (
            self.skipped
            or tag in ("pre", "code", "script", "style", "template")
            or "hidden" in attrs
            or attrs.get("aria-hidden") == "true"
        ):
            if tag not in ("br", "hr", "img", "input", "source", "wbr", "track"):
                self.skipped.append(tag)
            return
        if tag == "table":
            self.table += 1
            self.row = 0
        elif tag == "tr":
            self.row += 1
            self.column = 0
        elif tag in ("th", "td"):
            self.column += 1
            self.cell = (self.table, self.row, self.column)
        elif tag == "img" and attrs.get("src"):
            self.capture("screenshots", attrs.get("data-canonical-src", attrs["src"]))
            self.capture_link()
        elif tag == "a":
            self.link = attrs.get("href")
        elif tag == "video":
            self.in_video = True
            self.capture("recordings", attrs.get("src"))
        elif tag == "source" and self.in_video:
            self.capture("recordings", attrs.get("src"))

    def capture(self, kind, url):
        if url:
            getattr(self, kind).append(url)
            self.events.append((kind, url, self.cell))

    def capture_link(self):
        if self.link:
            self.capture("recordings", self.link)
            self.link = None

    def handle_endtag(self, tag):
        if self.skipped:
            if self.skipped[-1] == tag:
                self.skipped.pop()
        elif tag == "a":
            self.link = None
        elif tag == "video":
            self.in_video = False
        elif tag in ("th", "td"):
            self.cell = None

    def handle_data(self, data):
        if not self.skipped and data.strip():
            for line in data.splitlines():
                label = line.partition(":")[0].strip().casefold()
                if re.fullmatch(r"before\s*/\s*after", label):
                    label = "pair"
                elif label not in ("before", "after", "counterexample"):
                    continue
                self.events.append(("label", label, self.cell))
            self.capture_link()

    def errors(self, kind, links):
        sides = ["before", "after"]
        if "counterexample_url" in links:
            sides.append("counterexample")
        locations = {}
        for side in sides:
            url = links[side + "_url"]
            slots = [
                (i, cell) for i, (tag, value, cell) in enumerate(self.events) if tag == kind and value == url
            ]
            if len(slots) != 1:
                return [f"Missing or ambiguous {side} app comparison in the PR body"]
            locations[side] = slots[0]
        first, second = locations["before"][0], locations["after"][0]
        if first >= second:
            return ["Expected Before media followed by After media"]
        errors = []
        for side, (index, cell) in locations.items():
            preceding = [(value, pos) for tag, value, pos in self.events[:index] if tag == "label"]
            if cell:
                table, row, col = cell
                valid = any(
                    name == side
                    and pos
                    and pos[0] == table
                    and (pos == cell or pos[1] < row and pos[2] == col)
                    for name, pos in preceding
                )
            else:
                label = preceding[-1][0] if preceding else None
                valid = label == side or label == "pair" and side in ("before", "after")
                if not valid and side == "after" and index + 1 < len(self.events):
                    valid = self.events[index + 1][:2] == ("label", "after")
            if not valid:
                errors.append(f"Missing or mismatched {side} label")
        return errors
