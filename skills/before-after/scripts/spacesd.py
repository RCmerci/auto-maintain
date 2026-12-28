# /// script
# requires-python = ">=3.11"
# dependencies = ["av>=16,<19", "grpcio-tools>=1.70,<2", "websockets>=15,<18"]
# ///
"""Record the primary display inside a dedicated macOS Cua guest."""

import argparse
import fractions
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
import time

import av
import grpc
from websockets.sync.client import connect

HOST = "127.0.0.1:3211"
DAEMON = "/Applications/Cua Spacesd.app/Contents/MacOS/cua-spacesd"


def authorization():
    pid = subprocess.check_output(["lsof", "-nP", "-t", "-iTCP:3211", "-sTCP:LISTEN"], text=True).strip()
    if not pid.isdigit() or subprocess.check_output(
        ["ps", "-p", pid, "-o", "comm="], text=True
    ).strip() != DAEMON:
        raise ValueError("Expected a single local Cua Spacesd listener.")
    path = Path(os.environ.get("CUA_ENV_TOKEN_FILE") or Path.home() / ".cua/spacesd/token")
    info = path.lstat()
    if not path.is_absolute() or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Expected a private guest-owned Spacesd token file at an absolute path.")
    token = path.read_text().strip()
    if not token or not token.isascii() or not token.isprintable():
        raise ValueError("Invalid Spacesd token file.")
    return (("authorization", "Bearer " + token),)


def video_packet(message):
    header_size, size = struct.unpack_from(">II", message)
    offset = 8 + header_size
    if offset + size != len(message) or not size:
        raise ValueError("Malformed Spacesd packet.")
    header = json.loads(message[8:offset])
    if header["direction"] == "video":
        return header["message"]["capture_timestamp_us"], message[offset:]


def record(raw, seconds):
    proto, service = grpc.protos_and_services("capture.proto")
    metadata = authorization()
    duration_us = round(seconds * 1_000_000)
    stamps = []
    with grpc.insecure_channel(HOST, options=[("grpc.enable_http_proxy", 0)]) as channel:
        client = service.StreamServiceStub(channel)
        request = proto.OpenMediaRequest(
            target=proto.MediaTarget(display_id="primary"), codecs=[proto.H264],
            max_fps=30, bitrate_kbps=3500, policy=proto.VIEW_ONLY, geometry_control=proto.OBSERVE_ONLY,
        )
        session = client.OpenMedia(request, timeout=8, metadata=metadata)
        try:
            if session.wire_version != 2 or session.codec != proto.H264 or not session.ws_path.startswith("/media?"):
                raise ValueError("Expected a local wire v2 H.264 stream.")
            with connect(f"ws://{HOST}{session.ws_path}", proxy=None, open_timeout=5,
                         close_timeout=1, max_size=16 * 1024**2) as socket, raw.open("wb") as out:
                deadline = time.monotonic() + 5
                while (remaining := deadline - time.monotonic()) > 0:
                    try:
                        message = socket.recv(timeout=remaining)
                    except TimeoutError:
                        break
                    if isinstance(message, str):
                        continue
                    packet = video_packet(message)
                    if packet:
                        stamp, data = packet
                        if not stamps:
                            deadline = time.monotonic() + seconds
                            print("Recording started", flush=True)
                        elif stamp <= stamps[-1]:
                            raise ValueError("Non-increasing capture timestamps.")
                        elif stamp - stamps[0] >= duration_us:
                            break
                        stamps.append(stamp)
                        out.write(data)
        finally:
            client.CloseMedia(proto.CloseMediaRequest(media_session_id=session.media_session_id),
                              metadata=metadata, timeout=6)
    if len(stamps) < 2:
        raise ValueError("Too few video frames. Check the guest display and direct capture permission.")
    return stamps


def mux(raw, stamps, seconds, output):
    # A still desktop may stop producing packets. Preserve the final frame through the requested end.
    end = stamps[0] + round(seconds * 1_000_000)
    with av.open(str(raw), format="h264") as source, av.open(str(output), "w") as dest:
        stream = dest.add_stream_from_template(source.streams.video[0])
        packets = (packet for packet in source.demux(video=0) if packet.size)
        for packet, stamp, next_stamp in zip(packets, stamps, stamps[1:] + [end], strict=True):
            packet.time_base = fractions.Fraction(1, 1_000_000)
            packet.pts = packet.dts = stamp - stamps[0]
            packet.duration = next_stamp - stamp
            packet.stream = stream
            dest.mux(packet)
    with av.open(str(output)) as result:
        count = sum(1 for _ in result.decode(video=0))
        if count != len(stamps):
            raise ValueError(f"Decoded {count} frames from {len(stamps)} video packets.")
        if result.duration is None:
            raise ValueError(f"Missing MP4 duration. Expected {seconds:g} seconds.")
        duration = result.duration / av.time_base
        if abs(duration - seconds) > .15:
            raise ValueError(f"MP4 duration was {duration:.6f} seconds. Expected {seconds:g} seconds.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", required=True, type=float)
    args = parser.parse_args()
    if not 0.5 <= args.seconds <= 300 or args.output.suffix.lower() != ".mp4" or args.output.exists():
        parser.error("Choose a new MP4 path and a duration between 0.5 and 300 seconds.")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=args.output.parent.resolve()) as temp:
        raw, video = Path(temp) / "capture.h264", Path(temp) / "capture.mp4"
        stamps = record(raw, args.seconds)
        mux(raw, stamps, args.seconds, video)
        os.link(video, args.output)
        print(f"{args.output} ({len(stamps)} decoded frames, {args.seconds:g} seconds)")


if __name__ == "__main__":
    try:
        main()
    except grpc.RpcError as error:
        raise SystemExit(f"Spacesd RPC failed ({error.code().name}).") from None
    except Exception as error:
        # Transport errors may contain a media ticket.
        detail = str(error) if type(error) is ValueError else type(error).__name__
        raise SystemExit(f"Capture failed. {detail}") from None
