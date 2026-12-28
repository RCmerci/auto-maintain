"""Replay buffered Spacesd video packets without needing a guest desktop."""

import json
from pathlib import Path
import runpy
import struct
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/before-after/scripts/spacesd.py"


def packet(stamp, data):
    header = json.dumps({"direction": "video", "message": {"capture_timestamp_us": stamp}}).encode()
    return struct.pack(">II", len(header), len(data)) + header + data


class CaptureTiming(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raw = Path(temp.name) / "capture.h264"
        modules = {name: MagicMock() for name in ("av", "grpc", "websockets.sync.client")}
        with patch.dict(sys.modules, modules):
            self.record = runpy.run_path(str(SCRIPT))["record"]
        proto, service = MagicMock(), MagicMock()
        modules["grpc"].protos_and_services.return_value = proto, service
        self.client = service.StreamServiceStub.return_value
        session = self.client.OpenMedia.return_value
        session.wire_version, session.codec, session.ws_path = 2, proto.H264, "/media?test"
        self.socket = modules["websockets.sync.client"].connect.return_value.__enter__.return_value
        self.record.__globals__["authorization"] = lambda: ()

    def test_buffered_frames_stop_at_capture_boundary(self):
        for offset in (5_000_000, 5_350_000, 5_550_000):
            with self.subTest(offset=offset):
                self.socket.recv.side_effect = [
                    packet(9_000_000, b"a"), packet(13_999_999, b"b"),
                    packet(9_000_000 + offset, b"c"), TimeoutError(),
                ]
                stamps = self.record(self.raw, 5)
                self.assertEqual(stamps, [9_000_000, 13_999_999])
                self.assertEqual(self.raw.read_bytes(), b"ab")

    def test_idle_display_stops_on_receive_timeout(self):
        self.socket.recv.side_effect = [packet(100, b"a"), packet(500, b"b"), TimeoutError()]
        self.assertEqual(self.record(self.raw, 5), [100, 500])
        self.client.CloseMedia.assert_called_once()

    def test_duplicate_timestamps_still_fail_and_close(self):
        self.socket.recv.side_effect = [packet(100, b"a"), packet(100, b"b")]
        with self.assertRaisesRegex(ValueError, "Non-increasing"):
            self.record(self.raw, 5)
        self.client.CloseMedia.assert_called_once()
