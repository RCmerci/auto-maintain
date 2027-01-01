"""Shared validators for explicit task inputs. No commands are evaluated here."""

import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


GUI_PLATFORMS = ("web", "desktop", "simulator", "device")
NON_GUI_PLATFORMS = ("cli", "api", "service", "library", "build", "test")


def platform_key(record):
    value = record.get("platform")
    require(value in GUI_PLATFORMS + NON_GUI_PLATFORMS, "Identify the affected entry point")
    return value


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def label(name):
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name), "Invalid identifier")
    return name


def remote_machine(vm):
    require(label(vm).lower() not in ("local", "localhost"), "Use a remote hc machine")
    return vm


def state_home():
    configured = Path(os.environ.get("XDG_STATE_HOME", ""))
    return configured if configured.is_absolute() else Path.home() / ".local/state"


def maintenance_root():
    return state_home() / "auto-maintain"


def runs_dir():
    return maintenance_root() / "runs"


def check_run_path(path, run_id):
    expected = within(runs_dir(), label(run_id))
    require(path == expected, f"Expected run directory: {expected}")


def oid(value):
    require(
        isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value), "Expected a full GitHub object ID"
    )
    return value


def instant(value):
    require(isinstance(value, str), "Expected an ISO timestamp")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.tzinfo, "Use an absolute timestamp with a time zone")
    return stamp.astimezone(timezone.utc)


def text_field(event, field):
    value = event[field]
    require(isinstance(value, str) and value.strip(), f"Missing {field}")
    return value


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def relative(name):
    p = Path(name)
    require(
        not p.is_absolute() and p.parts and ".." not in p.parts and str(p) == name,
        f"Expected a normalized relative path: {name!r}",
    )
    return p


def within(root, name):
    p = root / relative(name)
    require(p.resolve() == p, f"Redirected path: {name}")
    return p


def parse_object(source):
    def unique(pairs):
        values = dict(pairs)
        require(len(values) == len(pairs), "Repeated JSON field")
        return values

    def finite(value):
        number = float(value)
        require(math.isfinite(number), "Invalid JSON number")
        return number

    data = json.loads(source, object_pairs_hook=unique, parse_constant=finite, parse_float=finite)
    require(isinstance(data, dict), "Supply a JSON object")
    return data


def read_input():
    return parse_object(sys.stdin.read())


def ssh_source(value):
    require(
        isinstance(value, str)
        and re.fullmatch(
            r"ssh://(?:[A-Za-z0-9_.-]+@)?[A-Za-z0-9][A-Za-z0-9.-]*(?::[0-9]+)?/[A-Za-z0-9._/-]+", value
        )
        and not set(value.split("/", 3)[3].split("/")).intersection({"", ".", ".."}),
        "Use a canonical SSH source without credentials",
    )
    return value
