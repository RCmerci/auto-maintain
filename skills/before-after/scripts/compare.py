# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10.1"]
# ///
"""Compose matched UI captures into a PNG, silent MP4 or animated WebP."""

import argparse
import hashlib
import json
import sys
import math
import os
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont, ImageOps

NAVY = "#112131"
MINT = "#83E5CF"
WHITE = "#F5FAFF"
MUTED = "#ABC0D1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def label(draw, xy, text, size, width, color, bold=False, anchor="lm"):
    family = "Arial Bold" if bold else "Arial"
    candidates = [
        os.getenv("COMPARE_FONT"),
        f"/System/Library/Fonts/Supplemental/{family}.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "arialbd.ttf" if bold else "arial.ttf",
    ]
    for name in filter(None, candidates):
        try:
            font = ImageFont.truetype(name, size)
            break
        except OSError:
            if name == os.getenv("COMPARE_FONT"):
                raise
    else:
        font = ImageFont.load_default(size=size)
    require("\n" not in text and draw.textlength(text, font=font) <= width,
            f"Shorten this label to fit: {text}")
    draw.text(xy, text, fill=color, font=font, anchor=anchor)


def layout(w, h):
    unit = max(14, round(w / 36))
    gap = 2 * max(1, unit // 8)
    top, bottom = 4 * unit, 2 * unit
    width = 2 * w + gap
    return width, top + h + bottom, top, gap, unit


def frame(args, w, h, caption):
    width, height, top, gap, unit = layout(w, h)
    image = Image.new("RGBA", (width, height), NAVY)
    draw = ImageDraw.Draw(image)
    label(draw, (unit, unit), args.title, round(unit * 1.2), width - 2 * unit, WHITE, True)
    for i, (name, color, revision) in enumerate(zip(("Before", "After"), ("#FFD69C", MINT), args.refs)):
        x = i * (w + gap)
        label(draw, (x + unit, 3 * unit), name, unit, w // 2, color, True)
        label(draw, (x + w - unit, 3 * unit), revision, round(unit * .76), w // 2, MUTED, anchor="rm")
        draw.rectangle((x, top, x + w - 1, top + h - 1), fill=(0, 0, 0, 0))
    label(draw, (width // 2, top + h + unit), caption, unit, width - 2 * unit, WHITE, anchor="mm")
    return image, top, gap


def still(args, out):
    pictures = []
    for path in args.inputs:
        with Image.open(path) as source:
            require(not getattr(source, "is_animated", False), "Use a single frame per screenshot.")
            pictures.append(ImageOps.exif_transpose(source).convert("RGBA"))
    left, right = pictures
    require(left.size == right.size, "Match screenshot dimensions and crop first.")
    w, h = left.size
    image, top, gap = frame(args, w, h, args.caption)
    for i, picture in enumerate(pictures):
        image.paste(WHITE, (i * (w + gap), top, i * (w + gap) + w, top + h))
        image.alpha_composite(picture, (i * (w + gap), top))
    image.convert("RGB").save(out)


def probe(path):
    info = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
        "-of", "json", str(path.resolve())
    ])
    streams = json.loads(info)["streams"]
    require(streams, f"No video stream in {path}")
    stream = streams[0]
    w, h = stream["width"], stream["height"]
    for data in stream.get("side_data_list", []):
        if data.get("rotation", 0) % 180:
            w, h = h, w
    return w, h, float(stream.get("duration", 0))


def video_marker(context, hashes, start, duration):
    payload = [sha(Path(__file__)), context, hashes, start, duration]
    return "before-after/" + hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def movie(args, out):
    sizes = [probe(p) for p in args.inputs]
    w, h, _ = sizes[0]
    require((w, h) == sizes[1][:2], "Match video dimensions and crop first.")
    require(all(math.isfinite(t) and t >= 0 for t in args.start), "Invalid start time.")
    duration = min(s[2] - start for s, start in zip(sizes, args.start))
    if args.duration is not None:
        require(0 < args.duration <= duration, "Duration exceeds the common recording interval.")
        duration = args.duration
    require(duration >= .1, "Use clips with known durations and overlapping content.")
    cues = [(0, args.caption)]
    for timestamp, caption in args.cue:
        at = float(timestamp)
        require(cues[-1][0] < at < duration, "Cues must increase within the output duration.")
        cues.append((at, caption))
    w += w % 2
    h += h % 2
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-nostdin"]
    graph = []
    for i, (path, start) in enumerate(zip(args.inputs, args.start)):
        cmd += ["-ss", str(start), "-i", str(path.resolve())]
        graph.append(f"[{i}:v]setpts=PTS-STARTPTS,fps=30,pad={w}:{h},setsar=1[p{i}]")
    for i, (at, caption) in enumerate(cues):
        overlay, top, gap = frame(args, w, h, caption)
        png = out.parent / f"label-{i}.png"
        overlay.save(png)
        cmd += ["-i", str(png)]
        if i == 0:
            graph += [
                f"[p0]pad={w + gap}:{h}[left]",
                f"[left][p1]hstack=shortest=1,pad={overlay.width}:{overlay.height}:0:{top}[v0]",
            ]
        graph.append(f"[v{i}][{i+2}:v]overlay=enable='gte(t,{at})'[v{i+1}]")
    if args.context:
        marker = video_marker(args.context, [sha(p) for p in args.inputs], args.start, duration)
        cmd += ["-metadata", "comment=" + marker]
    cmd += ["-filter_complex", ";".join(graph), "-map", f"[v{len(cues)}]", "-an",
            "-t", str(duration), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    require(abs(probe(out)[2] - duration) < .1, "Unexpected output duration. Check input timestamps.")
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out), "-f", "null", "-"], check=True)


def animate(args, out):
    require(len(args.inputs) >= 2 and args.hold > 0, "Supply at least two frames and a positive hold.")
    frames = []
    for path in args.inputs:
        with Image.open(path) as im:
            require(im.format == "PNG" and not getattr(im, "is_animated", False), "Expected static PNGs.")
            require(not frames or im.size == frames[0].size, "Match frame sizes first.")
            frames.append(im.convert("RGB"))
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=args.hold, loop=0, lossless=True)
    with Image.open(out) as result:
        require(result.n_frames == len(frames), "Repeated frames were merged. Check the input sequence.")
        for i in range(result.n_frames):
            result.seek(i)
            result.load()


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect(path, video):
    require(path.is_file() and path.resolve() == path, "Expected a regular local media file.")
    entry = dict(name=path.name, sha256=sha(path))
    if video:
        require(path.suffix.lower() in (".mp4", ".mov", ".webm"), "Expected a video source.")
        w, h, duration = probe(path)
        require(duration > 0 and math.isfinite(duration), "Invalid recording duration.")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
                        "-map", "0:v:0", "-abort_on", "empty_output", "-f", "null", "-"],
                       check=True, timeout=300)
        entry.update(width=w, height=h, duration=duration, format=path.suffix.lower()[1:])
    else:
        with Image.open(path) as im:
            count = getattr(im, "n_frames", 1)
            elapsed = 0
            for i in range(count):
                im.seek(i)
                im.load()
                elapsed += im.info.get("duration", 0)
            entry.update(width=im.width, height=im.height, format=im.format.lower(),
                         frames=count, duration=elapsed / 1000)
    return entry


def receipt(context, inputs, output, start, duration, hold):
    run_id, cycle, task, case = context
    video = output.suffix == ".mp4"
    sequence = output.suffix == ".webp"
    require(output.suffix in (".png", ".webp", ".mp4"), "Invalid output suffix.")
    require(all(p.parent == output.parent for p in inputs), "Stage the private sources beside the output.")
    require(len(inputs) % 2 == 0 and (len(inputs) >= 4 if sequence else len(inputs) == 2),
            "Supply a Before and After source for every checkpoint.")
    sources = [inspect(p, video) for p in inputs]
    result = inspect(output, video)
    require(result["format"] == output.suffix[1:], "Wrong comparison format.")
    w, h = sources[0]["width"], sources[0]["height"]
    require(all((x["width"], x["height"]) == (w, h) for x in sources), "Mismatched sources.")
    hashes = [x["sha256"] for x in sources]
    require(result["sha256"] not in hashes and all(a != b for a, b in zip(hashes[::2], hashes[1::2])),
            "Use distinct sources and a finished comparison.")
    if video:
        details = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format_tags=comment:stream=codec_name",
            "-of", "json", str(output)
        ]))
        require([stream["codec_name"] for stream in details["streams"]] == ["h264"],
                "Expected one silent H.264 stream.")
        marker = details["format"].get("tags", {}).get("comment")
        require(marker == video_marker(context, hashes, start, duration), "Recording and receipt differ.")
        w += w % 2
        h += h % 2
        require(len(start) == 2 and all(math.isfinite(t) and t >= 0 for t in start), "Invalid video offsets.")
        limit = min(x["duration"] - offset for x, offset in zip(sources, start))
        require(.1 <= duration <= limit and abs(duration - result["duration"]) < .1, "Invalid video interval.")
    else:
        require(all(x["frames"] == 1 for x in sources), "Use static source captures.")
        require(result["frames"] == len(inputs) // 2, "Wrong checkpoint count.")
        if sequence:
            require(hold > 0 and result["duration"] == result["frames"] * hold / 1000, "Wrong hold time.")
        else:
            require(result["format"] == "png", "Use PNG for a single screenshot pair.")
    width, height, top, gap, _ = layout(w, h)
    if video:
        width += width % 2
    require((result["width"], result["height"]) == (width, height), "Wrong composite dimensions.")
    if not video:
        with Image.open(output) as composite:
            for i, path in enumerate(inputs):
                composite.seek(i // 2)
                left = (w + gap) * (i % 2)
                crop = composite.crop((left, top, left + w, top + h)).convert("RGB")
                with Image.open(path) as source:
                    expected = Image.new("RGBA", (w, h), WHITE)
                    expected.alpha_composite(ImageOps.exif_transpose(source).convert("RGBA"))
                    require(crop.tobytes() == expected.convert("RGB").tobytes(), "Source pixels differ.")
    return dict(renderer=sha(Path(__file__)), run_id=run_id, cycle=cycle, task=task, case=case,
                kind="recordings" if video else "screenshots", inputs=sources, output=result,
                start=start if video else None, duration=duration if video else None,
                hold=hold if sequence else None)


def verify(path):
    saved = json.loads(path.read_bytes())
    names = [item["name"] for item in [*saved["inputs"], saved["output"]]]
    require(all(Path(n).name == n and n not in ("", ".", "..") for n in names), "Expected local filenames.")
    *inputs, output = [path.parent / name for name in names]
    require(path.name == output.name + ".json", "Unexpected receipt name.")
    context = [saved[key] for key in ("run_id", "cycle", "task", "case")]
    observed = receipt(context, inputs, output, saved["start"], saved["duration"], saved["hold"])
    require(observed == saved, "Renderer, inputs, output or context changed.")
    print(json.dumps(observed, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if sys.argv[1:2] == ["--verify"]:
        parser.add_argument("--verify", required=True, type=Path)
        try:
            verify(parser.parse_args().verify.absolute())
        except (OSError, KeyError, TypeError, IndexError, ValueError, subprocess.SubprocessError) as error:
            parser.error(str(error))
        return
    parser.add_argument("--context", nargs=4, metavar=("RUN", "CYCLE", "TASK", "CASE"))
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path)
    parser.add_argument("--title", default="Before & after")
    parser.add_argument("--refs", nargs=2, default=("", ""))
    parser.add_argument("--caption", default="")
    parser.add_argument("--start", nargs=2, type=float, default=(0, 0))
    parser.add_argument("--duration", type=float)
    parser.add_argument("--cue", nargs=2, action="append", default=[], metavar=("SECONDS", "TEXT"))
    parser.add_argument("--hold", type=int, default=2000, help="Milliseconds per WebP frame")
    args = parser.parse_args()
    if args.context:
        os.umask(0o077)
        args.output = args.output.parent.resolve() / args.output.name
        args.inputs = [p.resolve() for p in args.inputs]
    ext = args.output.suffix.lower()
    handlers = {".png": still, ".mp4": movie, ".webp": animate}
    if ext not in handlers:
        parser.error("Choose PNG, MP4 or WebP output.")
    if ext in (".png", ".mp4") and len(args.inputs) != 2:
        parser.error("Supply exactly two sources for PNG or MP4.")
    if ext != ".mp4" and (args.cue or args.duration is not None or any(args.start)):
        parser.error("Clip timing options require MP4 output.")
    try:
        with tempfile.TemporaryDirectory(dir=args.output.parent.resolve()) as tmp:
            out = Path(tmp) / ("comparison" + ext)
            inputs = args.inputs
            if args.context and ext == ".webp":
                require(len(inputs) >= 4 and len(inputs) % 2 == 0, "Supply ordered Before and After pairs.")
                frames = []
                for i in range(0, len(inputs), 2):
                    args.inputs = inputs[i:i + 2]
                    frame_path = Path(tmp) / f"pair-{i}.png"
                    still(args, frame_path)
                    frames.append(frame_path)
                args.inputs = frames
            handlers[ext](args, out)
            os.link(out, args.output)
            if args.context:
                try:
                    length = args.duration
                    if ext == ".mp4" and length is None:
                        length = min(probe(p)[2] - t for p, t in zip(inputs, args.start))
                    record = receipt(args.context, [p.absolute() for p in inputs],
                                     args.output.absolute(), list(args.start), length, args.hold)
                    sidecar = Path(tmp) / "receipt.json"
                    sidecar.write_text(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")
                    os.link(sidecar, str(args.output) + ".json")
                except BaseException:
                    args.output.unlink()
                    raise
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))
    print(args.output)


if __name__ == "__main__":
    main()
