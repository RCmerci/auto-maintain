"""Prepare approved PR body slots and verify GitHub attachment readback."""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from app_evidence import ComparisonHTML, check_format
from constraints import file_digest, label, require


GITHUB_ASSET_HOST = "github-production-user-asset-6210df.s3.amazonaws.com"


def download(url, allowed, expected, folder):
    headers = folder / "headers"
    content = folder / "download"
    from_github_asset = False
    for _ in range(6):
        parsed = urlsplit(url)
        require(
            parsed.scheme == "https"
            and (
                parsed.netloc in allowed
                or (from_github_asset and parsed.netloc == GITHUB_ASSET_HOST)
            ),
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
        from_github_asset = parsed.netloc == "github.com" and re.fullmatch(
            r"/user-attachments/assets/[a-zA-Z0-9-]+", parsed.path
        ) is not None
        url = urljoin(url, locations[0].strip())
    raise SystemExit("Too many redirects while verifying an attachment")


def stage_capture(folder, repo, side, media):
    label(side)
    src = Path(media["path"])
    require(
        src.is_absolute() and src.resolve() == src and src.is_file() and src.stat().st_size > 0,
        "Use a nonempty approved capture",
    )
    require(
        Path(repo).resolve() not in src.parents and not any((root / ".git").exists() for root in src.parents),
        "Capture inside checkout",
    )
    suffix = src.suffix.lower()
    require(suffix in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".mov", ".webm"), "Unknown media type")
    dest = folder / (side + suffix)
    shutil.copyfile(src, dest)
    require(file_digest(dest) == media["sha256"], "Attachment differs from approval")
    check_format(dest)
    return dest


def stage_media(folder, spec):
    files = {}
    for side, media in spec.get("media", {}).items():
        dest = stage_capture(folder, spec["repo"], side, media)
        path = "./" + dest.name
        require(spec["body"].count(path) == 1, "Each slot must appear once in the reviewed template")
        files[side] = path
    return files


def match_body(ticket, body_text, files):
    spec = ticket["request"]
    host = re.escape(ticket["target"]["host"])
    body = spec["body"].strip()
    pattern = re.escape(body)
    asset = f"https://{host}/user-attachments/assets/[a-zA-Z0-9-]+(?:[?]raw=true)?"
    for path in files.values():
        video = f"![]({path})"
        if path.endswith((".mov", ".webm", ".mp4")) and video in body:
            # gh can replace the entire video image tag with a bare attachment URL.
            slot = video
            replacement = rf"(?:!\[\]\(({asset})\)|({asset}))"
        else:
            slot = path
            replacement = f"({asset})"
        pattern = pattern.replace(re.escape(slot), replacement)
    return re.fullmatch(pattern, body_text.strip())


def attachment_links(ticket, urls):
    links = {side: retained["url"] for side, retained in ticket["retained"].items()}
    for side, url in urls.items():
        require(side not in ticket["retained"], "Conflicting retained and new attachment")
        links[side] = url
    return links


def read_media(ticket, pr, files, rendered, folder):
    match = match_body(ticket, pr["body"], files)
    require(match, "PR body differs or attachment upload was incomplete. Inspect before retrying")
    links = attachment_links(ticket, uploaded_links(ticket, files, match))
    verify_links(ticket, links, files, rendered, folder, ComparisonHTML(links))
    receipt = {}
    if "counterexample" in links:
        receipt["counterexample_url"] = links.pop("counterexample")
    if links:
        receipt["comparison_urls"] = links
    return receipt


def uploaded_links(ticket, files, match):
    body = ticket["request"]["body"]
    urls = (url for url in match.groups() if url is not None)
    return dict(zip(sorted(files, key=lambda key: body.index(files[key])), urls))


def verify_links(ticket, links, files, rendered, folder, parser):
    captures = {side: folder / path for side, path in files.items()}
    for side, retained in ticket["retained"].items():
        captures[side] = stage_capture(folder, ticket["request"]["repo"], side, retained)
    allowed = {ticket["target"]["host"], *ticket["redirect_hosts"]}
    for side, capture in captures.items():
        download(links[side], allowed, capture, folder)
    if links:
        parser.feed(rendered)
        parser.close()
        kinds = {case: "recordings" if p.suffix in (".mp4", ".mov", ".webm") else "screenshots"
                 for case, p in captures.items()}
        require(len({urlsplit(url).path for url in links.values()}) == len(links)
                and not parser.errors(kinds), "Check rendered attachments and their labels")


def video_input(source):
    return [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-xerror",
        "-n",
        "-fflags",
        "+igndts",
        "-i",
        str(source.resolve(strict=True)),
    ]


def video_output(command, *, timeout, text=False):
    """Keep decoder diagnostics out of the review transcript while preserving failures."""
    with tempfile.NamedTemporaryFile(prefix="media-", suffix=".log", delete=False) as log:
        try:
            return subprocess.check_output(command, stderr=log, timeout=timeout, text=text)
        finally:
            log.seek(0)
            first = log.readline(300)
            if first:
                log.seek(0)
                count = sum(1 for _ in log)
                sample = first.decode(errors="replace").strip()
                print(
                    f"{command[0]}: {count} diagnostic lines, log {log.name}, first: {sample}",
                    file=sys.stderr,
                )
            else:
                Path(log.name).unlink()


def probe_video(source, *, packets=False):
    entries = "stream=width,height,codec_name,r_frame_rate,avg_frame_rate,duration:format=duration"
    if packets:
        entries += ":packet=pts_time,dts_time"
    info = json.loads(
        video_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                entries,
                "-of",
                "json",
                str(source.resolve(strict=True)),
            ],
            timeout=120,
        )
    )
    require(len(info["streams"]) == 1, "Expected a video stream")
    return info


def inspect_video(source):
    """Decode all frames and report the original packet timing separately."""
    info = probe_video(source, packets=True)
    stream = info["streams"][0]
    packets = info["packets"]
    timing = {}
    for field in ("pts_time", "dts_time"):
        values = [float(p[field]) for p in packets if field in p]
        timing[field] = dict(
            missing=len(packets) - len(values), reversals=sum(a > b for a, b in zip(values, values[1:]))
        )
    # Use sequential timestamps only for the null sink. Sparse captures can have duplicate PTS.
    progress = video_output(
        video_input(source)
        + [
            "-vf",
            "setpts=N",
            "-enc_time_base:v",
            "1:90000",
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-fps_mode",
            "passthrough",
            "-progress",
            "pipe:1",
            "-f",
            "null",
            "-",
        ],
        text=True,
        timeout=300,
    )
    counts = re.findall(r"^frame=(\d+)$", progress, re.MULTILINE)
    require(counts and int(counts[-1]), "No decoded frames")
    return dict(
        **{k: stream[k] for k in ("width", "height", "codec_name")},
        duration=float(info["format"]["duration"]) if "duration" in info["format"] else None,
        frames=int(counts[-1]),
        timing=timing,
        sha256=file_digest(source),
    )


def review(args):
    source = args.source
    if args.action == "verify-upload":
        parsed = urlsplit(args.url)
        require(
            parsed.netloc == args.host
            and re.fullmatch(r"/user-attachments/assets/[a-zA-Z0-9-]+", parsed.path)
            and parsed.query in ("", "raw=true")
            and not parsed.fragment,
            "Use an approved GitHub attachment",
        )
        require(file_digest(source) == args.sha256, "Approved capture changed")
        with tempfile.TemporaryDirectory() as tmp:
            download(args.url, {args.host, *args.redirect_host}, source, Path(tmp))
        result = dict(sha256=args.sha256, verified=True)
        if source.suffix.lower() in (".mp4", ".mov", ".webm"):
            result["video"] = inspect_video(source)
            require(result["video"]["sha256"] == args.sha256, "Approved capture changed")
        return result
    if args.action == "inspect":
        return inspect_video(source)
    output = args.output.absolute()
    cmd = video_input(source)
    require(math.isfinite(args.interval) and args.interval > 0, "Use a positive frame interval")
    output.mkdir()
    subprocess.run(
        cmd
        + [
            "-vf",
            f"fps=1/{args.interval}:start_time=0:round=up",
            "-q:v",
            "2",
            str(output / "frame-%06d.jpg"),
        ],
        check=True,
        timeout=300,
    )
    count = len(list(output.glob("frame-*.jpg")))
    require(count, "No frames extracted")
    rows = math.ceil(count / 4)
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-nostdin",
            "-n",
            "-i",
            str(output / "frame-%06d.jpg"),
            "-vf",
            f"scale=240:-1,tile=4x{rows}",
            "-frames:v",
            "1",
            "-update",
            "1",
            str(output / "sheet.jpg"),
        ],
        check=True,
        timeout=120,
    )
    return dict(frames=count, sheet=str(output / "sheet.jpg"), interval=args.interval)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Prepare private review evidence")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("inspect", "frames", "verify-upload"):
        sub = commands.add_parser(action)
        sub.add_argument("source", type=Path)
        if action == "frames":
            sub.add_argument("output", type=Path)
            sub.add_argument("--interval", type=float, required=True)
        if action == "verify-upload":
            sub.add_argument("url")
            sub.add_argument("--host", required=True)
            sub.add_argument("--sha256", required=True)
            sub.add_argument("--redirect-host", action="append", default=[])
    try:
        print(json.dumps(review(parser.parse_args())))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Evidence check failed: {error}")
