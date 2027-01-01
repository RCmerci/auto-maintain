"""Validate app observations, frozen prose scopes and rendered GitHub comparisons."""

import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from constraints import GUI_PLATFORMS, NON_GUI_PLATFORMS, file_digest, label, parse_object, platform_key, remote_machine, require, text_field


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
        cmd = ["hc", "exec", "--on", remote_machine(vm), "--", *cmd]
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


def check_format(path):
    with path.open("rb") as stream:
        prefix = stream.read(21)
    signatures = {
        ".png": (b"\x89PNG\r\n\x1a\n",),
        ".jpeg": (b"\xff\xd8\xff",),
        ".jpg": (b"\xff\xd8\xff",),
        ".gif": (b"GIF87a", b"GIF89a"),
        ".webm": (b"\x1aE\xdf\xa3",),
    }
    if path.suffix == ".webp":
        require(
            len(prefix) == 21 and prefix.startswith(b"RIFF") and prefix[8:16] == b"WEBPVP8X"
            and prefix[20] & 2,
            "Expected animated WebP checkpoints",
        )
    elif path.suffix in (".mov", ".mp4"):
        require(prefix[4:8] == b"ftyp", "Expected a media container")
    else:
        require(
            path.suffix in signatures and prefix.startswith(signatures[path.suffix]),
            "Capture bytes differ from the declared format",
        )


def output_file(item):
    output = item["receipt"]["output"]
    return dict(path=str(Path(item["directory"]) / output["name"]), sha256=output["sha256"])


def check_comparisons(state, proof):
    cycle = proof["cycle"]
    cases = state.evidence.plans[cycle]["cases"]
    results = {case: state.events[state.evidence.results[cycle, case]] for case in cases}
    expected = {case for case, task in cases.items() if state.events[task].get("capture", "none") != "none"}
    require(expected == {case for case, result in results.items() if "comparison_sha256" in result},
            "Match every visual case to a verifier receipt")
    comparisons = proof.get("comparisons", {})
    require(isinstance(comparisons, dict) and comparisons.keys() == expected,
            "Review every comparison from the assigned verifier results")
    require(len({name.casefold() for name in expected}) == len(expected), "Ambiguous case filenames")
    renderer = Path(__file__).resolve().parents[2] / "before-after/scripts/compare.py"
    outputs, sources = set(), set()
    for case, item in comparisons.items():
        require(label(case).casefold() != "counterexample", "Reserved case name")
        record = item["receipt"]
        task = cases[case]
        require(
            (record["run_id"], record["cycle"], record["task"], record["case"])
            == (state.run["run_id"], cycle, task, case)
            and record["kind"] == state.events[task].get("capture"),
            "Comparison does not belong to this verifier assignment",
        )
        root = Path(text_field(item, "directory"))
        require(
            root.is_absolute() and root.resolve() == root and root.is_dir()
            and not any((p / ".git").exists() for p in (root, *root.parents)),
            "Stage the private comparison directory outside Git",
        )
        name = text_field(record["output"], "name")
        require(Path(name).name == name, "Use a local output filename")
        sidecar = root / (name + ".json")
        require(
            sidecar.is_file() and not sidecar.is_symlink()
            and file_digest(sidecar) == results[case]["comparison_sha256"]
            and parse_object(sidecar.read_bytes()) == record,
            "Comparison receipt differs from the verifier result",
        )
        verified = subprocess.check_output(
            ["uv", "run", "--no-project", renderer, "--verify", sidecar], timeout=900
        )
        require(parse_object(verified) == record, "Before-after verification failed")
        outputs.add(record["output"]["sha256"])
        sources.update(x["sha256"] for x in record["inputs"])
    require(len(outputs) == len(expected) and not outputs & sources,
            "Use distinct comparison outputs and keep every original private")


def check_app_evidence(state, event, repo, vm):
    """Check new decisions against the recorded verifier report."""
    if event["kind"] == "verification":
        proof = event
        require("comparison" not in proof, "Use comparisons keyed by case")
        check_comparisons(state, proof)
    elif event["kind"] == "pr" or (event["kind"] == "opportunity" and event["status"] == "improved"):
        ref = state.verified.get(event["cycle"])
        require(ref is not None, "Record independent verification before publication")
        proof = state.events[ref]
    else:
        return

    require(type(proof.get("user_perceptible")) is bool, "Classify user impact in every mode")
    if not proof["user_perceptible"]:
        text_field(proof, "impact_reason")
        require("comparisons" not in proof, "Resolve conflicting user impact and comparison")

    cycle = proof["cycle"]
    observed = {
        result.get("platform")
        for result in state.events.values()
        if result["kind"] == "result" and result["cycle"] == cycle and result["verdict"] == "pass"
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
            platform = platform_key(check)
            require(check.get("data") in ("real", "sanitized", "synthetic"), "Identify test data")
            if platform in NON_GUI_PLATFORMS or check["data"] == "synthetic":
                text_field(check, "reason")
            for field in ("steps", "expected", "observed", "evidence"):
                text_field(check, field)
        platforms = {check["platform"] for check in checks}
        require(gui <= platforms, "Include each verified GUI platform in the proof")
        if proof["user_perceptible"] and platforms.intersection(GUI_PLATFORMS):
            require(proof.get("comparisons"), "Supply the finished before-after comparison for visible app changes")

    if event["kind"] == "pr":
        check_urls(event, state.run["host"], proof.get("comparisons", {}))


def check_urls(event, host, comparisons):
    urls = event.get("comparison_urls", {})
    require(isinstance(urls, dict) and urls.keys() == comparisons.keys(), "Match every comparison URL")
    assets = set()
    for value in urls.values():
        url = urlsplit(value)
        require(
            url.scheme == "https" and url.netloc == host and url.query in ("", "raw=true")
            and not url.fragment and re.fullmatch(r"/user-attachments/assets/[a-zA-Z0-9-]+", url.path)
            and url.path not in assets, "Use distinct reviewer links on the target host",
        )
        assets.add(url.path)


class ComparisonHTML(HTMLParser):
    """Collect visible labels and actual media references from GitHub's rendered HTML."""

    def __init__(self, links):
        super().__init__()
        self.links = links
        self.signed = []
        self.events = []
        self.table = 0
        self.row = self.column = 0
        self.cell = None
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
        if not url:
            return
        source = urlsplit(url)
        if source.scheme == "https" and source.netloc == "private-user-images.githubusercontent.com":
            if kind == "screenshots":
                extensions = r"png|webp|jpe?g|gif"
            elif self.in_video:
                extensions = r"mp4|mov|webm"
            else:
                return
            for case, link in self.links.items():
                asset = re.escape(urlsplit(link).path.split("/")[-1])
                if re.fullmatch(rf"/[0-9]+/[0-9]+-{asset}\.(?:{extensions})", source.path):
                    if kind == "recordings":
                        self.signed.append(case)
                    url = link
                    break
            else:
                return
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
                heading, _, detail = line.casefold().partition(":")
                label = heading.strip()
                if label == "comparison":
                    cases = [k for k in self.links if k != "counterexample"]
                    label = cases[0].casefold() if len(cases) == 1 else detail.strip()
                    if label == "counterexample":
                        label = ""
                elif label != "counterexample":
                    continue
                self.events.append(("label", label, self.cell))
            self.capture_link()

    def errors(self, kinds):
        errors = []
        for side, kind in kinds.items():
            url = self.links[side]
            slots = [
                (i, cell) for i, (tag, value, cell) in enumerate(self.events)
                if tag == kind and value == url
            ]
            if len(slots) != 1:
                return [f"Missing or ambiguous {side} attachment in the PR body"]
            index, cell = slots[0]
            preceding = [(value, pos) for tag, value, pos in self.events[:index] if tag == "label"]
            if cell:
                table, row, col = cell
                valid = any(
                    name.casefold() == side.casefold()
                    and pos
                    and pos[0] == table
                    and (pos == cell or pos[1] < row and pos[2] == col)
                    for name, pos in preceding
                )
            else:
                label = preceding[-1][0] if preceding else None
                valid = label == side.casefold()
            if not valid:
                errors.append(f"Missing or mismatched {side} label")
        return errors
