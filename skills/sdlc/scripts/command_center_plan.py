#!/usr/bin/env python3
"""Publish a validated, local SDLC plan snapshot for the Command Center."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

from command_center_attach import AttachError, _is_link_or_reparse, locate_request  # noqa: E402

SCHEMA_VERSION = 1
KIND = "sdlc-command-center-plan"
MAX_BYTES = 512 * 1024
MAX_TASKS = 256
SESSION_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
PLAN_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
TASK_PATTERN = re.compile(r"[a-z0-9][a-z0-9._:-]{0,127}")
TIMESTAMP_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
REQUEST_PATTERN = re.compile(r"[0-9a-f]{32}")
ATTACHMENT_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
EXECUTION_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
STATUSES = {"not_started", "in_progress", "blocked", "completed", "failed", "cancelled"}
SNAPSHOT_FIELDS = {"schemaVersion", "kind", "sessionId", "planId", "updatedAt", "tasks"}
TASK_FIELDS = {"id", "title", "status", "prerequisites"}
ATTACH_FIELDS = {"schemaVersion", "kind", "sessionId", "requestId", "createdAt"}
ATTACH_OPTIONAL_FIELDS = {"executionId"}
MAX_ATTACH_AGE = timedelta(hours=12)
MAX_ATTACH_SKEW = timedelta(minutes=5)


class PlanError(Exception):
    """A stable, sanitized plan snapshot failure code."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PlanError("plan-snapshot-invalid")
        result[key] = value
    return result


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not TIMESTAMP_PATTERN.fullmatch(value):
        return False
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ) == value
    except ValueError:
        return False


def validate_snapshot(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != SNAPSHOT_FIELDS:
        raise PlanError("plan-snapshot-invalid")
    if type(value["schemaVersion"]) is not int or value["schemaVersion"] != SCHEMA_VERSION:
        raise PlanError("plan-snapshot-invalid")
    if value["kind"] != KIND:
        raise PlanError("plan-snapshot-invalid")
    if not isinstance(value["sessionId"], str) or not SESSION_PATTERN.fullmatch(value["sessionId"]):
        raise PlanError("plan-snapshot-invalid")
    if not isinstance(value["planId"], str) or len(value["planId"]) > 128 or not PLAN_PATTERN.fullmatch(value["planId"]):
        raise PlanError("plan-snapshot-invalid")
    if not _valid_timestamp(value["updatedAt"]):
        raise PlanError("plan-snapshot-invalid")

    tasks = value["tasks"]
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= MAX_TASKS:
        raise PlanError("plan-snapshot-invalid")
    ids: set[str] = set()
    for task in tasks:
        if not isinstance(task, dict) or set(task) != TASK_FIELDS:
            raise PlanError("plan-snapshot-invalid")
        if not isinstance(task["id"], str) or not TASK_PATTERN.fullmatch(task["id"]):
            raise PlanError("plan-snapshot-invalid")
        if task["id"] in ids:
            raise PlanError("plan-snapshot-invalid")
        ids.add(task["id"])
        title = task["title"]
        if (not isinstance(title, str) or not title.strip() or len(title) > 512 or
                any(not character.isprintable() for character in title)):
            raise PlanError("plan-snapshot-invalid")
        if not isinstance(task["status"], str) or task["status"] not in STATUSES:
            raise PlanError("plan-snapshot-invalid")
        prerequisites = task["prerequisites"]
        if (not isinstance(prerequisites, list) or len(prerequisites) > MAX_TASKS or
                any(not isinstance(item, str) or not TASK_PATTERN.fullmatch(item)
                    for item in prerequisites) or len(set(prerequisites)) != len(prerequisites)):
            raise PlanError("plan-snapshot-invalid")

    graph: dict[str, list[str]] = {}
    for task in tasks:
        prerequisites = task["prerequisites"]
        if any(item == task["id"] or item not in ids for item in prerequisites):
            raise PlanError("plan-snapshot-invalid")
        graph[task["id"]] = prerequisites

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(task_id: str) -> None:
        if task_id in visiting:
            raise PlanError("plan-snapshot-invalid")
        if task_id in visited:
            return
        visiting.add(task_id)
        for prerequisite in graph[task_id]:
            visit(prerequisite)
        visiting.remove(task_id)
        visited.add(task_id)

    for task_id in graph:
        visit(task_id)
    return value


def _attach_session(attach_path: Path) -> str:
    try:
        metadata = attach_path.lstat()
        if _is_link_or_reparse(attach_path) or not attach_path.is_file() or metadata.st_size > 4096:
            raise PlanError("plan-attach-invalid")
        request = json.loads(attach_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except PlanError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise PlanError("plan-attach-unreadable") from None
    if (not isinstance(request, dict) or
            not ATTACH_FIELDS.issubset(request) or
            request.keys() - ATTACH_FIELDS - ATTACH_OPTIONAL_FIELDS or
            type(request["schemaVersion"]) is not int or request["schemaVersion"] != 1 or
            request["kind"] != "sdlc-command-center-attach" or
            not isinstance(request["sessionId"], str) or
            not SESSION_PATTERN.fullmatch(request["sessionId"]) or
            not isinstance(request["requestId"], str) or
            not REQUEST_PATTERN.fullmatch(request["requestId"]) or
            not isinstance(request["createdAt"], str) or
            not ATTACHMENT_PATTERN.fullmatch(request["createdAt"])):
        raise PlanError("plan-attach-invalid")
    try:
        created = datetime.strptime(request["createdAt"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        raise PlanError("plan-attach-invalid") from None
    current = datetime.now(timezone.utc)
    if created > current + MAX_ATTACH_SKEW:
        raise PlanError("plan-attach-invalid")
    if current - created > MAX_ATTACH_AGE:
        raise PlanError("plan-attach-stale")
    if "executionId" in request and (
        not isinstance(request["executionId"], str) or len(request["executionId"]) > 128 or
        not EXECUTION_PATTERN.fullmatch(request["executionId"])
    ):
        raise PlanError("plan-attach-invalid")
    return request["sessionId"]


def publish_snapshot(project_root: str | os.PathLike[str], snapshot: Any) -> dict[str, int | str]:
    value = validate_snapshot(snapshot)
    try:
        _, attach_path = locate_request(project_root)
    except AttachError:
        raise PlanError("plan-location-unsupported") from None
    if not attach_path.exists():
        raise PlanError("plan-session-not-attached")
    if _attach_session(attach_path) != value["sessionId"]:
        raise PlanError("plan-session-mismatch")

    target = attach_path.parent / "plan.json"
    if target.exists() and (_is_link_or_reparse(target) or not target.is_file()):
        raise PlanError("plan-location-unsafe")
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    if len(content.encode("utf-8")) > MAX_BYTES:
        raise PlanError("plan-snapshot-invalid")
    handle, temporary = tempfile.mkstemp(prefix=".plan-", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return {"status": "published", "taskCount": len(value["tasks"])}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project-root", default=".")
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise PlanError("plan-snapshot-invalid")
        snapshot = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        result = publish_snapshot(args.project_root, snapshot)
    except PlanError as error:
        print(json.dumps({"status": "blocked", "code": str(error)}))
        return 2
    except (UnicodeError, json.JSONDecodeError):
        print(json.dumps({"status": "blocked", "code": "plan-snapshot-invalid"}))
        return 2
    except OSError:
        print(json.dumps({"status": "blocked", "code": "plan-write-failed"}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
