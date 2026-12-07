"""Assess an operator-selected LCOV report without running a coverage tool."""

import json
import re
import subprocess
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path


class EvidenceError(Exception):
    pass


def _fail(reason):
    raise EvidenceError(reason)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _fail("descriptor-invalid")
        result[key] = value
    return result


def _path(root, value, missing="path-invalid"):
    if not isinstance(value, str) or not value or "\x00" in value:
        _fail("path-invalid")
    path = Path(value)
    if path.is_absolute() or path.drive or ".." in path.parts:
        _fail("path-invalid")
    try:
        resolved = (root / path).resolve()
        resolved.relative_to(root)
        if not resolved.is_file():
            _fail(missing)
        return resolved
    except (OSError, RuntimeError, ValueError):
        _fail("path-invalid")


def _read(path, limit, reason):
    try:
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            _fail(reason)
        return raw.decode("utf-8")
    except (OSError, UnicodeError):
        _fail(reason)


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 1024


def _count(value):
    if len(value) > 19 or int(value) > 9223372036854775807:
        _fail("report-malformed")
    return int(value)


def _descriptor(root, descriptor_path):
    path = _path(root, str(descriptor_path), "descriptor-unavailable")
    try:
        value = json.loads(
            _read(path, 131072, "descriptor-invalid"),
            object_pairs_hook=_unique_pairs,
            parse_float=Decimal,
            parse_constant=lambda _: _fail("descriptor-invalid"),
        )
    except (InvalidOperation, ValueError, RecursionError):
        _fail("descriptor-invalid")
    fields = {"schemaVersion", "report", "tool", "revision", "sources",
              "exclusions", "policy"}
    if not isinstance(value, dict) or set(value) != fields:
        _fail("descriptor-invalid")
    if type(value["schemaVersion"]) is not int or value["schemaVersion"] != 1:
        _fail("descriptor-invalid")
    if not _text(value["tool"]) or not isinstance(value["revision"], str):
        _fail("descriptor-invalid")
    if value["tool"] not in {"Node.js", "Node.js built-in test coverage"}:
        _fail("tool-unsupported")
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value["revision"]):
        _fail("descriptor-invalid")
    if (not isinstance(value["sources"], list) or not value["sources"]
            or len(value["sources"]) > 10000):
        _fail("descriptor-invalid")
    if (not isinstance(value["exclusions"], list)
            or len(value["exclusions"]) > 10000
            or not all(_text(item) for item in value["exclusions"])):
        _fail("descriptor-invalid")
    policy = value["policy"]
    if policy is None:
        _fail("policy-missing")
    if not isinstance(policy, dict) or set(policy) != {"source", "minimumLinePercent"}:
        _fail("descriptor-invalid")
    threshold = policy["minimumLinePercent"]
    if (not _text(policy["source"]) or type(threshold) not in (int, Decimal)
            or not 0 <= threshold <= 100
            or (isinstance(threshold, Decimal)
                and not -18 <= threshold.as_tuple().exponent <= 18)):
        _fail("descriptor-invalid")
    sources = [_path(root, path) for path in value["sources"]]
    if len(set(sources)) != len(sources):
        _fail("descriptor-invalid")
    return value, sources, _path(root, value["report"], "report-unavailable")


def _git(root, *arguments):
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "-c", "core.fsmonitor=false",
             *arguments],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        _fail("git-unavailable")
    if result.returncode:
        _fail("git-unavailable")
    return result.stdout


def _check_revision(root, revision):
    try:
        top = Path(_git(root, "rev-parse", "--show-toplevel").decode("utf-8").strip())
        if top.resolve(strict=True) != root:
            _fail("git-root-mismatch")
        head = _git(root, "rev-parse", "--verify", "HEAD").decode("ascii").strip()
    except (UnicodeError, OSError):
        _fail("git-unavailable")
    if head != revision:
        _fail("revision-mismatch")
    if _git(root, "status", "--porcelain=v1", "--untracked-files=all"):
        _fail("working-tree-dirty")


def _check_sources(root, sources):
    tracked = set(_git(root, "ls-files", "--cached", "-z").split(b"\0"))
    try:
        expected = {path.relative_to(root).as_posix().encode("utf-8") for path in sources}
    except UnicodeError:
        _fail("source-not-tracked")
    if not expected.issubset(tracked):
        _fail("source-not-tracked")


def _parse_report(root, report):
    text = _read(report, 8 * 1024 * 1024, "report-unavailable")
    if not text.strip():
        _fail("report-empty")
    entries = {}
    current = None
    for line in text.splitlines():
        if line.startswith("SF:"):
            if current is not None:
                _fail("report-malformed")
            source = _path(root, line[3:])
            if source in entries:
                _fail("report-malformed")
            current = {"source": source, "lines": {}, "found": None, "hit": None}
        elif line.startswith("DA:"):
            if current is None:
                _fail("report-malformed")
            match = re.fullmatch(r"DA:([1-9][0-9]*),([0-9]+)(?:,[^,\r\n]+)?", line)
            if not match:
                _fail("report-malformed")
            number, count = map(_count, match.groups())
            if number in current["lines"]:
                _fail("report-malformed")
            current["lines"][number] = count
        elif line.startswith(("LF:", "LH:")):
            if current is None or not re.fullmatch(r"(?:LF|LH):[0-9]+", line):
                _fail("report-malformed")
            key = "found" if line.startswith("LF:") else "hit"
            if current[key] is not None:
                _fail("report-malformed")
            current[key] = _count(line[3:])
        elif line == "end_of_record":
            if current is None:
                _fail("report-malformed")
            found = len(current["lines"])
            hit = sum(count > 0 for count in current["lines"].values())
            if current["found"] != found or current["hit"] != hit:
                _fail("report-malformed")
            entries[current["source"]] = (found, hit)
            current = None
        elif line.startswith(("TN:", "FN:", "FNDA:", "FNF:", "FNH:",
                              "BRDA:", "BRF:", "BRH:", "VER:")):
            continue
        else:
            _fail("report-malformed")
    if current is not None or not entries:
        _fail("report-malformed")
    return entries


def assess(project_root, descriptor_path):
    result = {
        "kind": "code-coverage",
        "metric": "line",
        "provenance": "operator-declared",
        "limitations": (
            "LCOV does not independently prove revision, freshness, complete "
            "project scope, exclusions, or test quality."
        ),
        "status": "unavailable",
    }
    try:
        root = Path(project_root).resolve(strict=True)
        if not root.is_dir():
            _fail("path-invalid")
        descriptor, sources, report = _descriptor(root, descriptor_path)
        result.update(
            tool=descriptor["tool"], revision=descriptor["revision"],
            sources=descriptor["sources"], exclusions=descriptor["exclusions"],
            policy={
                "source": descriptor["policy"]["source"],
                "minimumLinePercent": str(descriptor["policy"]["minimumLinePercent"]),
            },
            report=descriptor["report"],
            descriptor=str(descriptor_path),
        )
        _check_revision(root, descriptor["revision"])
        _check_sources(root, sources)
        entries = _parse_report(root, report)
        if set(entries) != set(sources):
            _fail("scope-incomplete")
        found = sum(pair[0] for pair in entries.values())
        hit = sum(pair[1] for pair in entries.values())
        if not found:
            _fail("zero-denominator")
        percent = hit * 100 / found
        threshold = Fraction(str(descriptor["policy"]["minimumLinePercent"]))
        meets = hit * 100 * threshold.denominator >= found * threshold.numerator
        result.update(
            linesFound=found, linesHit=hit, percentage=percent,
            status="meets-policy" if meets else "below-policy",
        )
    except EvidenceError as error:
        result["reason"] = str(error)
    except (OSError, RuntimeError):
        result["reason"] = "path-invalid"
    return result
