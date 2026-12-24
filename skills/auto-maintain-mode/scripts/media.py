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
from fractions import Fraction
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


def stage_capture(folder, repo, side, media):
    require(side in ("before", "after", "counterexample"), "Unsupported attachment slot")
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
    require(suffix in (".jpg", ".jpeg", ".png", ".gif", ".mp4", ".mov", ".webm"), "Unknown media type")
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
    if {"before", "after"} <= files.keys():
        require(
            spec["body"].index(files["before"]) < spec["body"].index(files["after"]),
            "Place Before and After in their approved order",
        )
    return files


def match_body(ticket, body_text, files, video_links=False):
    spec = ticket["request"]
    host = re.escape(ticket["target"]["host"])
    body = spec["body"].strip()
    pattern = re.escape(body)
    for side, path in files.items():
        slot = f"![]({path})" if video_links and path.endswith((".mov", ".webm", ".mp4")) else path
        if slot not in body:
            return None
        pattern = pattern.replace(
            re.escape(slot),
            f"(?P<{side}>https://{host}/user-attachments/assets/[a-zA-Z0-9-]+(?:[?]raw=true)?)",
        )
    return re.fullmatch(pattern, body_text.strip())


def attachment_links(ticket, urls):
    links = {side + "_url": retained["url"] for side, retained in ticket["retained"].items()}
    for side, url in urls.items():
        require(side not in ticket["retained"], "Conflicting retained and new attachment")
        links[side + "_url"] = url
    return links


def read_media(ticket, pr, files, rendered, folder):
    match = match_body(ticket, pr["body"], files)
    require(match, "PR body differs or attachment upload was incomplete. Inspect before retrying")
    links = attachment_links(ticket, match.groupdict())
    verify_links(ticket, links, files, rendered, folder, ComparisonHTML())
    return links


class PlayerInspection(ComparisonHTML):
    """Compare GitHub player asset IDs without retaining or fetching signed URLs."""

    def __init__(self, links):
        super().__init__()
        self.links = links
        self.signed = []

    def capture(self, kind, url):
        if url and kind == "recordings" and self.in_video:
            source = urlsplit(url)
            if source.scheme == "https" and source.netloc == "private-user-images.githubusercontent.com":
                for key, link in self.links.items():
                    asset = urlsplit(link).path.split("/")[-1]
                    if re.fullmatch(r"/[0-9]+/[0-9]+-" + re.escape(asset) + r"\.(mp4|mov|webm)", source.path):
                        self.signed.append(key.removesuffix("_url"))
                        url = link
                        break
        super().capture(kind, url)


def verify_links(ticket, links, files, rendered, folder, parser):
    captures = {side: folder / path for side, path in files.items()}
    for side, retained in ticket["retained"].items():
        captures[side] = stage_capture(folder, ticket["request"]["repo"], side, retained)
    allowed = {ticket["target"]["host"], *ticket["redirect_hosts"]}
    for side, capture in captures.items():
        download(links[side + "_url"], allowed, capture, folder)
    if links:
        parser.feed(rendered)
        parser.close()
        for side, path in captures.items():
            media = parser.recordings if path.suffix in (".mp4", ".mov", ".webm") else parser.screenshots
            require(links[side + "_url"] in media, "Missing rendered attachment")
        if {"before_url", "after_url"} <= links.keys():
            require(
                links["before_url"] != links["after_url"] and not parser.errors(ticket["comparison"], links),
                "Check rendered comparison slots",
            )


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


def clip_video(source, output, start, end, fps):
    require(0 <= start < end and math.isfinite(end), "Invalid clip bounds")
    require(output.suffix == ".mp4" and not output.exists() and not output.is_symlink(), "Use a new MP4")
    info = probe_video(source)
    stream = info["streams"][0]
    require("duration" in info["format"], "Clipping requires a known source duration")
    require(
        end <= float(info["format"]["duration"])
        and ("duration" not in stream or end <= float(stream["duration"])),
        "Clip exceeds source duration",
    )
    if fps is None:
        # Preserve a uniform source rate. Sparse simulator recordings need a presentation grid.
        uniform = stream["r_frame_rate"] == stream["avg_frame_rate"]
        require(
            not uniform or stream["r_frame_rate"] != "0/0", "Supply a presentation rate for untimed video"
        )
        fps = Fraction(stream["r_frame_rate"]) if uniform else 30
    require(1 <= fps <= 120, "Use a presentation rate between 1 and 120 fps")
    length = end - start
    require(length >= 1 / fps, "Clip is shorter than one presentation frame")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        clip = Path(tmp) / "clip.mp4"
        # Sample before trimming so a still frame held across the start boundary survives.
        subprocess.run(
            video_input(source)
            + [
                "-vf",
                f"fps={fps}:start_time=0:round=up",
                "-ss",
                str(start),
                "-t",
                str(length),
                "-map",
                "0:v:0",
                "-map",
                "0:a?",
                "-fps_mode",
                "passthrough",
                "-c:v",
                "libx264",
                "-crf",
                "16",
                "-c:a",
                "aac",
                str(clip),
            ],
            check=True,
            timeout=300,
        )
        result = inspect_video(clip)
        tolerance = float(1 / fps) + 0.001
        require(
            result["duration"] is not None
            and abs(result["duration"] - length) <= tolerance
            and abs(result["frames"] / fps - length) <= tolerance,
            "Clip duration differs from requested window",
        )
        os.link(clip, output)
        return result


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
    if args.action == "clip":
        return clip_video(source, output, args.start, args.end, args.fps)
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
    for action in ("inspect", "frames", "clip", "verify-upload"):
        sub = commands.add_parser(action)
        sub.add_argument("source", type=Path)
        if action in ("frames", "clip"):
            sub.add_argument("output", type=Path)
        if action == "clip":
            sub.add_argument("--fps", type=int, help="Sample sparse recordings at this presentation rate")
            sub.add_argument("--start", type=float, required=True)
            sub.add_argument("--end", type=float, required=True)
        if action == "frames":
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
