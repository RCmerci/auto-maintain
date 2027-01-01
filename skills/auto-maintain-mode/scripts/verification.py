#!/usr/bin/env python3
"""Measure explicit controls, run trusted argument vectors and preserve raw facts."""

import argparse
import fnmatch
import json
import math
import os
import re
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from constraints import (
    canonical,
    digest,
    file_digest,
    label,
    oid,
    read_input,
    relative,
    require,
    text_field,
    within,
)


def compare(spec):
    expected, observed = spec["expected"], spec["observed"]
    if "fields" in spec:
        keys = spec["fields"]
        require(
            isinstance(keys, list) and keys and all(k in expected and k in observed for k in keys),
            "A required comparison field is missing",
        )
        expected, observed = ({k: v[k] for k in keys} for v in (expected, observed))
    equal = canonical(expected) == canonical(observed)
    result = dict(equal=equal)
    if isinstance(expected, dict) and isinstance(observed, dict):
        result.update(
            added=sorted(observed.keys() - expected.keys()),
            removed=sorted(expected.keys() - observed.keys()),
            changed=sorted(
                k
                for k in expected.keys() & observed.keys()
                if canonical(expected[k]) != canonical(observed[k])
            ),
        )
    return result, equal


def control(spec):
    wanted = sorted(spec["expected_failures"])
    require(wanted and len(spec["diff"]) == 64, "Identify the mutation and the expected negative control")
    actual = sorted(spec["mutant"])
    matched = spec["baseline"] == [] and actual == wanted and spec["diff"] == spec["expected_diff"]
    return dict(baseline=spec["baseline"], failures=actual, diff=spec["diff"]), matched


def paths(spec):
    root = Path(spec["root"])
    require(root.resolve() == root and root.is_dir(), "Use a canonical root")
    names = spec.get("paths", [])
    require(isinstance(names, list) and len(set(names)) == len(names), "Supply unique filenames")
    if "globs" in spec:
        require(not names and spec["globs"], "Use either tracked globs or literal paths")
        tracked = subprocess.check_output(["git", "-C", root, "ls-files", "-z", "--"], timeout=30)
        files = [entry.decode() for entry in tracked.split(b"\0") if entry]
        selected = set()
        for pattern in spec["globs"]:
            matches = fnmatch.filter(files, pattern)
            require(matches, "Unmatched tracked pattern: " + pattern)
            selected.update(matches)
        names = sorted(selected)
    require(names, "Supply a file list")
    for name in names:
        path = within(root, name)
        require(path.is_file(), "Expected a regular file")
        yield name, path


def files(spec):
    records = {name: dict(bytes=p.stat().st_size, sha256=file_digest(p)) for name, p in paths(spec)}
    if "identity" in spec:
        identity = spec["identity"]
        label(identity["case"])
        text_field(identity, "role")
        oid(identity["parent"])
        oid(identity["tree"])
        require(type(identity["attempt"]) is int and identity["attempt"] > 0, "Invalid artifact attempt")
        records = dict(identity=identity, files=records)
    return records, "expected" not in spec or canonical(records) == canonical(spec["expected"])


def validate_manifest(manifest):
    oid(manifest["parent"])
    oid(manifest["tree"])
    inputs = manifest["inputs"]
    for name in ("platform", "target", "command"):
        text_field(inputs, name)
    hashes = [manifest["build"], manifest["source"]]
    hashes.extend(inputs[k] for k in ("dependencies", "toolchain", "configuration", "environment"))
    tests, files = manifest["tests"], manifest["non_build"]
    require(
        isinstance(tests, dict) and tests and isinstance(files, dict) and not tests.keys() & files.keys(),
        "Supply distinct test inputs and reviewed non-build paths",
    )
    for name, fingerprint in tests.items():
        label(name)
        hashes.append(fingerprint)
    require(all(re.fullmatch("[0-9a-f]{64}", value) for value in hashes), "Missing SHA-256 fingerprint")
    for name, entry in files.items():
        relative(name)
        require(
            entry["kind"] in ("docs", "test") and entry["mode"] in ("100644", "100755"),
            "Exclude only reviewed documentation or test files",
        )
        oid(entry["blob"])


def build_delta(previous, current):
    validate_manifest(previous)
    validate_manifest(current)
    for key in ("parent", "source", "inputs", "build"):
        require(previous[key] == current[key], "Rebuild after a change to " + key)
    before, after = previous["non_build"], current["non_build"]
    require(
        before.keys() == after.keys()
        and all((before[k]["kind"], before[k]["mode"]) == (after[k]["kind"], after[k]["mode"]) for k in before),
        "The reviewed exclusion list or file modes changed",
    )
    changed = {k for k in after if before[k]["blob"] != after[k]["blob"]}
    require(bool(changed) == (previous["tree"] != current["tree"]), "Unexplained tree change")
    old, new = previous["tests"], current["tests"]
    require(old.keys() == new.keys(), "Keep the same named test inputs")
    return sorted(changed | {k for k in new if old[k] != new[k]})


def build_inputs(spec):
    """Inspect a frozen checkout and the exact artifact used for this replay."""
    root = Path(spec["root"])
    require(root.is_dir() and root.resolve() == root, "Use a canonical checkout root")
    parent, tree = oid(spec["parent"]), oid(spec["tree"])
    check = Path(__file__).resolve().with_name("verify-candidate.sh")
    subprocess.run([check, "check", parent, tree], check=True, cwd=root, timeout=120)
    entries = subprocess.check_output(
        ["git", "ls-tree", "-rz", "--full-tree", tree, "--"], cwd=root, timeout=60
    )
    excluded = spec["non_build"]
    require(isinstance(excluded, dict), "List reviewed paths by name")
    source, files = [], {}
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        header, raw = entry.split(b"\t", 1)
        name = raw.decode()
        if name in excluded:
            mode, _, blob = header.decode().split()
            files[name] = dict(kind=excluded[name], mode=mode, blob=blob)
        else:
            source.append(entry)
    require(source and files.keys() == excluded.keys(), "Review exact tracked files and retain build inputs")

    def fingerprint(name):
        path = Path(name)
        require(path.is_file() and path.resolve() == path, "Supply canonical input and artifact files")
        return file_digest(path)

    require(isinstance(spec["tests"], dict), "Supply named test inputs")
    manifest = dict(
        parent=parent, tree=tree, inputs=spec["inputs"], source=digest(b"\0".join(source)),
        build=fingerprint(spec["artifact"]), non_build=files,
        tests={key: fingerprint(path) for key, path in spec["tests"].items()},
    )
    report = dict(build_manifest=manifest)
    if "previous" in spec:
        report["recheck"] = build_delta(spec["previous"], manifest)
    else:
        validate_manifest(manifest)
    return report, True


def scan(spec):
    required, forbidden = spec.get("required", []), spec.get("forbidden", [])
    hits = {s: [] for s in required + forbidden}
    flags = {flag: [] for flag in spec.get("flags", [])}
    links = spec.get("links", [])
    require((hits or links or flags) and all(hits) and all(flags), "Supply literal rules")
    present = []
    for name, path in paths(spec):
        text = path.read_text()
        for n, line in enumerate(text.splitlines(), 1):
            for literal, locations in hits.items():
                if literal in line:
                    locations.append([name, n])
            for flag, locations in flags.items():
                if re.search(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", line):
                    locations.append([name, n])
        for link in links:
            if link["source"] != name:
                continue
            target = text_field(link, "target")
            filename, fragment, anchor = target.partition("#")
            root = Path(spec["root"])
            dest = path.parent / filename if filename else path
            require(
                not Path(filename).is_absolute()
                and dest.resolve().is_relative_to(root)
                and not dest.is_symlink()
                and dest.is_file(),
                "Missing or external target",
            )
            if f"]({target})" in text and (
                not fragment or anchor and text_field(link, "anchor") in dest.read_text().splitlines()
            ):
                present.append(target)
    ok = all(hits[k] for k in required) and not any(hits[k] for k in forbidden)
    return dict(hits=hits, flags=flags, links=present), ok and all(flags.values()) and len(present) == len(
        links
    )


def trace(spec):
    sequences = spec["required"]
    attempts = spec["attempts"]
    require(
        attempts
        and sequences
        and all(
            isinstance(a, list) and all(isinstance(x, str) and x for x in a) for a in sequences + attempts
        )
        and all(sequences),
        "Use arrays of named events",
    )

    def matches(events, sequence):
        remaining = iter(events)
        return all(step in remaining for step in sequence)

    counts = [sum(matches(events, s) for events in attempts) for s in sequences]
    return dict(attempts=len(attempts), required=sequences, hits=counts), all(counts)


def samples(spec):
    unit = text_field(spec, "unit")
    skip = spec["warmup"]
    series = spec["series"]
    require(
        type(skip) is int and skip >= 0 and set(series) == {"parent", "candidate"},
        "Specify both series and warmup",
    )
    sizes = {len(points) for points in series.values()}
    require(len(sizes) == 1 and sizes.pop() > skip, "Unmatched or missing samples")
    stats = {}
    for name, points in series.items():
        require(
            all(type(p) in (float, int) and math.isfinite(p) and p >= 0 for p in points), "Invalid sample"
        )
        values = sorted(points[skip:])
        stats[name] = dict(
            samples=len(values),
            median=statistics.median(values),
            p95=values[math.ceil(0.95 * len(values)) - 1],
            minimum=values[0],
            maximum=values[-1],
        )
    base = stats["parent"]["median"]
    delta = stats["candidate"]["median"] - base
    scale = max(row["median"] for row in stats.values())
    plot = {name: "=" * round(40 * row["median"] / scale) if scale else "" for name, row in stats.items()}
    return dict(
        series=stats,
        unit=unit,
        median_delta=delta,
        percent=100 * delta / base if base else None,
        plot=plot,
        warmup=skip,
    ), True


def check_inputs(inputs):
    for name, expected in inputs.items():
        p = Path(name)
        require(
            p.is_absolute() and p.is_file() and file_digest(p) == expected, "Missing or changed trusted input"
        )


def measure(argv, cwd, env, out, err, timeout):
    """Run one explicit attempt and retain failures and elapsed time."""
    started = time.monotonic()
    result = dict(started_at=datetime.now(timezone.utc).isoformat(), timed_out=False, exit=None)
    try:
        child = subprocess.Popen(
            argv,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            env=env,
            start_new_session=True,
        )
    except OSError as error:
        result["error"] = str(error)
    else:
        try:
            child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            result["timed_out"] = True
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
        result["exit"] = child.returncode
    result["seconds"] = time.monotonic() - started
    return result


def run(spec):
    argv, inputs = spec["argv"], spec["inputs"]
    require(
        isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv) and argv[0] in inputs,
        "Specify a trusted executable and literal arguments",
    )
    cwd, folder = Path(spec["cwd"]), Path(spec["output"])
    require(
        cwd.resolve() == cwd and cwd.is_dir() and folder.resolve() == folder and cwd not in folder.parents,
        "Use a fresh external output directory",
    )
    timeout = spec["timeout"]
    require(
        type(timeout) in (float, int) and math.isfinite(timeout) and timeout > 0, "Supply a positive timeout"
    )
    limits = spec.get("counts", {})
    require(all(type(v) is int and v > 0 for v in limits.values()), "Counts require positive minima")
    expected = spec.get("expect", {})
    require(isinstance(expected, dict), "Supply expected JSON fields")
    check_inputs(inputs)
    folder.mkdir(mode=0o700)
    for name in ("home", "tmp"):
        (folder / name).mkdir(mode=0o700)
    env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TZ") if k in os.environ}
    env.update(HOME=str(folder / "home"), TMPDIR=str(folder / "tmp"))
    with (folder / "stdout").open("xb") as out, (folder / "stderr").open("xb") as err:
        result = measure(argv, cwd, env, out, err, timeout)
    result.update(inputs=inputs, request_digest=digest(canonical(spec)))
    if limits or expected:
        try:
            values = json.loads((folder / "stdout").read_bytes())
            if not isinstance(values, dict):
                raise ValueError("Expected a JSON object")
        except ValueError:
            values = {}
            result["output_error"] = "Expected one JSON object on stdout"
        result["counts"] = {k: values[k] for k in limits if type(values.get(k)) is int}
        result["mismatches"] = sorted(
            k for k, v in expected.items() if k not in values or canonical(values[k]) != canonical(v)
        )
    result["outputs"] = {n: file_digest(folder / n) for n in ("stdout", "stderr")}
    result["inputs_intact"] = all(Path(p).is_file() and file_digest(Path(p)) == h for p, h in inputs.items())
    (folder / "result.json").write_text(json.dumps(result, indent=2))
    return result, result["exit"] == 0 and not result["timed_out"] and result[
        "inputs_intact"
    ] and not result.get("mismatches") and all(
        result["counts"].get(k, 0) >= minimum for k, minimum in limits.items()
    )


def benchmark(spec):
    jobs, order = spec["jobs"], spec["schedule"]
    folder = Path(spec["output"])
    unit = text_field(spec, "unit")
    skip = spec["warmup"]
    require(
        folder.resolve() == folder
        and set(jobs) == set(order) == {"parent", "candidate"}
        and type(skip) is int
        and 0 <= skip < order.count("parent") == order.count("candidate"),
        "Specify a balanced schedule and a fresh output path",
    )
    for job in jobs.values():
        require(
            folder != Path(job["cwd"]) and Path(job["cwd"]) not in folder.parents and "output" not in job,
            "Keep benchmark evidence outside both workloads",
        )
        check_inputs(job["inputs"])
    folder.mkdir(mode=0o700)
    series = {name: [] for name in jobs}
    for i, name in enumerate(order, 1):
        path = folder / f"{i:04d}-{name}"
        _, ok = run(dict(jobs[name], output=str(path)))
        require(ok, "Inspect failed measurement: " + str(path))
        observation = json.loads((path / "stdout").read_bytes())
        require(observation["unit"] == unit, "Unmatched benchmark unit")
        series[name].append(observation["value"])
    stats, _ = samples(dict(unit=unit, series=series, warmup=skip))
    stats.update(raw=series, schedule=order)
    (folder / "summary.json").write_bytes(canonical(stats))
    return stats, True


if __name__ == "__main__":
    os.umask(0o077)
    actions = {f.__name__: f for f in (files, compare, trace, control, scan, samples, run, benchmark)}
    actions["build-inputs"] = build_inputs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    try:
        report, ok = actions[parser.parse_args().action](read_input())
        print(json.dumps(report, allow_nan=False, indent=2))
        sys.exit(int(not ok))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        OverflowError,
        subprocess.SubprocessError,
    ) as error:
        sys.exit(f"Observation failed: {error}")
