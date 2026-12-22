"""Prepare approved PR body slots and verify GitHub attachment readback."""

import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from app_evidence import ComparisonHTML
from constraints import file_digest, require


def check_format(path):
    with path.open("rb") as stream:
        prefix = stream.read(16)
    signatures = {
        ".png": (b"\x89PNG\r\n\x1a\n",),
        ".jpeg": (b"\xff\xd8\xff",),
        ".jpg": (b"\xff\xd8\xff",),
        ".gif": (b"GIF87a", b"GIF89a"),
        ".webm": (b"\x1aE\xdf\xa3",),
    }
    if path.suffix in (".mov", ".mp4"):
        require(prefix[4:8] == b"ftyp", "Expected a media container")
    else:
        require(
            path.suffix in signatures and prefix.startswith(signatures[path.suffix]),
            "Capture bytes differ from the declared format",
        )


def download(url, allowed, expected, folder):
    headers = folder / "headers"
    content = folder / "download"
    for _ in range(6):
        parsed = urlsplit(url)
        require(
            parsed.scheme == "https" and parsed.netloc in allowed,
            "Unexpected attachment redirect. Inspect the reviewer access path",
        )
        result = subprocess.run(
            [
                "curl",
                "--disable",
                "--silent",
                "--proto",
                "=https",
                "--max-time",
                "40",
                "--max-filesize",
                str(expected.stat().st_size),
                "--dump-header",
                str(headers),
                "--output",
                str(content),
                "--write-out",
                "%{response_code}",
                url,
            ],
            timeout=45,
            capture_output=True,
            text=True,
        )
        require(result.returncode == 0, "Attachment read failed")
        if result.stdout.strip() == "200":
            require(
                content.stat().st_size == expected.stat().st_size
                and file_digest(content) == file_digest(expected),
                "Downloaded bytes differ from the approved attachment",
            )
            return
        locations = re.findall(r"(?im)^location:[ \t]*(.+)$", headers.read_text("latin1"))
        require(
            result.stdout.strip() in ("301", "302", "303", "307", "308") and len(locations) == 1,
            "Unverified response from attachment host",
        )
        url = urljoin(url, locations[0].strip())
    raise SystemExit("Too many redirects while verifying an attachment")


def stage_media(folder, spec):
    files = {}
    for side, media in spec.get("media", {}).items():
        require(side in ("before", "after", "counterexample"), "Unsupported attachment slot")
        src = Path(media["path"])
        require(
            src.is_absolute() and src.resolve() == src and src.is_file() and src.stat().st_size > 0,
            "Use a nonempty approved capture",
        )
        require(
            Path(spec["repo"]).resolve() not in src.parents
            and not any((root / ".git").exists() for root in src.parents),
            "Capture inside checkout",
        )
        suffix = src.suffix.lower()
        require(suffix in (".jpg", ".jpeg", ".png", ".gif", ".mp4", ".mov", ".webm"), "Unknown media type")
        dest = folder / (side + suffix)
        shutil.copyfile(src, dest)
        require(file_digest(dest) == media["sha256"], "Attachment differs from approval")
        check_format(dest)
        path = "./" + dest.name
        require(spec["body"].count(path) == 1, "Each slot must appear once in the reviewed template")
        files[side] = path
    if {"before", "after"} <= files.keys():
        require(
            spec["body"].index(files["before"]) < spec["body"].index(files["after"]),
            "Place Before and After in their approved order",
        )
    return files


def read_media(ticket, pr, files, rendered, folder):
    spec = ticket["request"]
    host = re.escape(ticket["target"]["host"])
    body = spec["body"].strip()
    pattern = re.escape(body)
    for side, path in files.items():
        pattern = pattern.replace(
            re.escape(path),
            f"(?P<{side}>https://{host}/user-attachments/assets/[a-zA-Z0-9-]+(?:[?]raw=true)?)",
        )
    match = re.fullmatch(pattern, pr["body"].strip())
    require(match, "PR body differs or attachment upload was incomplete. Inspect before retrying")
    links = dict(ticket["retained"])
    for side, url in match.groupdict().items():
        allowed = {ticket["target"]["host"], *ticket["redirect_hosts"]}
        download(url, allowed, folder / files[side], folder)
        links[side + "_url"] = url
    if links:
        parser = ComparisonHTML()
        parser.feed(rendered)
        parser.close()
        for side, path in files.items():
            media = parser.recordings if path.endswith((".mp4", ".mov", ".webm")) else parser.screenshots
            require(links[side + "_url"] in media, "Missing rendered attachment")
        if {"before_url", "after_url"} <= links.keys():
            require(
                links["before_url"] != links["after_url"] and not parser.errors(ticket["comparison"], links),
                "Check rendered comparison slots",
            )
    return links
