#!/usr/bin/env python3
"""Request automatic SDLC Command Center attachment for the current session.

The SDLC skill runs this helper when it starts working in a project. It writes
one small, versioned request to `.git/sdlc/command-center/attach.json`. The
optional SDLC dashboard extension watches that project-local file in trusted
local workspaces, opens the Command Center once per session, and attaches the
project. The request never contains prompts, transcripts, credentials, or
other chat content, and writing it never approves, dispatches, or records
manager work.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
KIND = "sdlc-command-center-attach"
SESSION_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
EXECUTION_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_EXECUTION_LENGTH = 128


class AttachError(Exception):
    """Stable, sanitized failure code."""


def _is_link_or_reparse(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    return bool(is_junction and is_junction())


def locate_request(project_root: str | os.PathLike[str]) -> tuple[Path, Path]:
    root = Path(project_root)
    if not root.is_dir():
        raise AttachError("project-root-invalid")
    root = root.resolve(strict=True)
    git = root / ".git"
    if not git.is_dir() or _is_link_or_reparse(git):
        # Gitfile worktrees and non-Git projects have no confined, untracked location.
        raise AttachError("attach-location-unsupported")
    directory = git / "sdlc" / "command-center"
    current = git
    for part in ("sdlc", "command-center"):
        current = current / part
        if current.exists() and (_is_link_or_reparse(current) or not current.is_dir()):
            raise AttachError("attach-location-unsafe")
    target = directory / "attach.json"
    if target.exists() and (_is_link_or_reparse(target) or not target.is_file()):
        raise AttachError("attach-location-unsafe")
    return root, target


def build_request(session_id: str, execution_id: str | None = None, now: datetime | None = None) -> dict:
    if not isinstance(session_id, str) or not SESSION_PATTERN.fullmatch(session_id):
        raise AttachError("session-id-invalid")
    if execution_id is not None and (
        len(execution_id) > MAX_EXECUTION_LENGTH or not EXECUTION_PATTERN.fullmatch(execution_id)
    ):
        raise AttachError("execution-id-invalid")
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    request = {
        "schemaVersion": SCHEMA_VERSION,
        "kind": KIND,
        "sessionId": session_id,
        "requestId": secrets.token_hex(16),
        "createdAt": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if execution_id is not None:
        request["executionId"] = execution_id
    return request


def _clear_stale_plan(directory: Path, session_id: str) -> None:
    """Remove a previous session's plan.json when a different session attaches."""
    plan_path = directory / "plan.json"
    if not plan_path.exists() and not plan_path.is_symlink():
        return
    if _is_link_or_reparse(plan_path) or not plan_path.is_file():
        raise AttachError("attach-location-unsafe")
    try:
        if plan_path.stat().st_size <= 512 * 1024:
            existing = json.loads(plan_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict) and existing.get("sessionId") == session_id:
                return
    except (OSError, UnicodeError, json.JSONDecodeError):
        pass
    try:
        plan_path.unlink()
    except FileNotFoundError:
        pass


def write_request(project_root, session_id, execution_id=None, now=None) -> dict:
    root, target = locate_request(project_root)
    request = build_request(session_id, execution_id, now)
    target.parent.mkdir(parents=True, exist_ok=True)
    _clear_stale_plan(target.parent, request["sessionId"])
    handle, temporary = tempfile.mkstemp(prefix=".attach-", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(request, stream, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return {
        "status": "requested",
        "projectRoot": str(root),
        "sessionId": request["sessionId"],
        "requestId": request["requestId"],
        "executionId": execution_id,
        "note": "The Command Center attaches only when the optional dashboard extension is installed "
        "and the project is open in a trusted local VS Code workspace.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project-root", default=".")
    parser.add_argument(
        "--session-id",
        help="Stable identifier for this Copilot session. Omit on the first call to generate one, "
        "then reuse the printed value for later calls in the same session.",
    )
    parser.add_argument("--execution-id", help="Optional exact manager execution to show.")
    args = parser.parse_args(argv)
    session_id = args.session_id or "sdlc-" + secrets.token_hex(8)
    try:
        result = write_request(args.project_root, session_id, args.execution_id)
    except AttachError as error:
        print(json.dumps({"status": "blocked", "code": str(error)}))
        return 2
    except OSError:
        print(json.dumps({"status": "blocked", "code": "attach-write-failed"}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
