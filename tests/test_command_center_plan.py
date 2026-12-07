import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
ATTACH_HELPER = ROOT / "skills" / "sdlc" / "scripts" / "command_center_attach.py"
PLAN_HELPER = ROOT / "skills" / "sdlc" / "scripts" / "command_center_plan.py"
SCRIPT_DIR = str(PLAN_HELPER.parent)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
command_center_plan = importlib.import_module("command_center_plan")


class CommandCenterPlanPublisherTests(unittest.TestCase):
    def test_publishes_session_bound_plan_without_non_plan_content(self):
        with tempfile.TemporaryDirectory(prefix="sdlc-plan-") as directory:
            project = Path(directory)
            (project / ".git").mkdir()
            attach = subprocess.run(
                [
                    sys.executable,
                    str(ATTACH_HELPER),
                    "--project-root",
                    str(project),
                    "--session-id",
                    "session-a",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(json.loads(attach.stdout)["status"], "requested")

            snapshot = {
                "schemaVersion": 1,
                "kind": "sdlc-command-center-plan",
                "sessionId": "session-a",
                "planId": "feature-work",
                "updatedAt": "2026-11-24T17:35:00Z",
                "tasks": [
                    {
                        "id": "write-contract",
                        "title": "Write the plan contract",
                        "status": "not_started",
                        "prerequisites": [],
                    },
                    {
                        "id": "implement-board",
                        "title": "Implement the board",
                        "status": "in_progress",
                        "prerequisites": ["write-contract"],
                    },
                ],
            }
            published = subprocess.run(
                [
                    sys.executable,
                    str(PLAN_HELPER),
                    "--project-root",
                    str(project),
                ],
                input=json.dumps(snapshot),
                capture_output=True,
                text=True,
            )

            self.assertEqual(published.returncode, 0, published.stderr)
            self.assertEqual(
                json.loads(published.stdout),
                {"status": "published", "taskCount": 2},
            )
            target = project / ".git" / "sdlc" / "command-center" / "plan.json"
            stored = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(stored, snapshot)
            self.assertEqual(set(stored), {
                "schemaVersion", "kind", "sessionId", "planId", "updatedAt", "tasks"
            })

    def test_invalid_status_type_returns_sanitized_validation_error(self):
        snapshot = {
            "schemaVersion": 1,
            "kind": "sdlc-command-center-plan",
            "sessionId": "session-a",
            "planId": "feature-work",
            "updatedAt": "2026-11-24T17:35:00Z",
            "tasks": [
                {
                    "id": "write-contract",
                    "title": "Write the plan contract",
                    "status": [],
                    "prerequisites": [],
                }
            ],
        }
        with tempfile.TemporaryDirectory(prefix="sdlc-plan-") as directory:
            result = subprocess.run(
                [
                    sys.executable,
                    str(PLAN_HELPER),
                    "--project-root",
                    directory,
                ],
                input=json.dumps(snapshot),
                capture_output=True,
                text=True,
            )

        self.assertEqual(result.returncode, 2)
        self.assertEqual(
            json.loads(result.stdout),
            {"status": "blocked", "code": "plan-snapshot-invalid"},
        )
        self.assertEqual(result.stderr, "")

    def test_refuses_malformed_attach_request(self):
        with tempfile.TemporaryDirectory(prefix="sdlc-plan-") as directory:
            project = Path(directory)
            attach = project / ".git" / "sdlc" / "command-center" / "attach.json"
            attach.parent.mkdir(parents=True)
            attach.write_text(json.dumps({
                "schemaVersion": 1,
                "kind": "sdlc-command-center-attach",
                "sessionId": "session-a",
                "requestId": "invalid",
                "createdAt": "not-a-time",
            }), encoding="utf-8")
            snapshot = {
                "schemaVersion": 1,
                "kind": "sdlc-command-center-plan",
                "sessionId": "session-a",
                "planId": "feature-work",
                "updatedAt": "2026-11-24T17:35:00Z",
                "tasks": [
                    {
                        "id": "write-contract",
                        "title": "Write the plan contract",
                        "status": "not_started",
                        "prerequisites": [],
                    }
                ],
            }
            result = subprocess.run(
                [
                    sys.executable,
                    str(PLAN_HELPER),
                    "--project-root",
                    str(project),
                ],
                input=json.dumps(snapshot),
                capture_output=True,
                text=True,
            )
            target = project / ".git" / "sdlc" / "command-center" / "plan.json"
            self.assertFalse(target.exists())

        self.assertEqual(result.returncode, 2)
        self.assertEqual(
            json.loads(result.stdout),
            {"status": "blocked", "code": "plan-attach-invalid"},
        )
        self.assertEqual(result.stderr, "")

    def test_refuses_plan_from_a_different_attached_session(self):
        with tempfile.TemporaryDirectory(prefix="sdlc-plan-") as directory:
            project = Path(directory)
            (project / ".git").mkdir()
            subprocess.run(
                [
                    sys.executable,
                    str(ATTACH_HELPER),
                    "--project-root",
                    str(project),
                    "--session-id",
                    "session-a",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            snapshot = {
                "schemaVersion": 1,
                "kind": "sdlc-command-center-plan",
                "sessionId": "session-b",
                "planId": "feature-work",
                "updatedAt": "2026-11-24T17:35:00Z",
                "tasks": [
                    {
                        "id": "write-contract",
                        "title": "Write the plan contract",
                        "status": "not_started",
                        "prerequisites": [],
                    }
                ],
            }
            result = subprocess.run(
                [
                    sys.executable,
                    str(PLAN_HELPER),
                    "--project-root",
                    str(project),
                ],
                input=json.dumps(snapshot),
                capture_output=True,
                text=True,
            )
            target = project / ".git" / "sdlc" / "command-center" / "plan.json"
            self.assertFalse(target.exists())

        self.assertEqual(result.returncode, 2)
        self.assertEqual(
            json.loads(result.stdout),
            {"status": "blocked", "code": "plan-session-mismatch"},
        )
        self.assertEqual(result.stderr, "")

    def test_atomic_update_preserves_previous_snapshot_when_replace_fails(self):
        with tempfile.TemporaryDirectory(prefix="sdlc-plan-") as directory:
            project = Path(directory)
            (project / ".git").mkdir()
            subprocess.run(
                [
                    sys.executable,
                    str(ATTACH_HELPER),
                    "--project-root",
                    str(project),
                    "--session-id",
                    "session-a",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            updated_at = datetime.now(timezone.utc).replace(microsecond=0).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            original = {
                "schemaVersion": 1,
                "kind": "sdlc-command-center-plan",
                "sessionId": "session-a",
                "planId": "feature-work",
                "updatedAt": updated_at,
                "tasks": [
                    {
                        "id": "write-contract",
                        "title": "Write the plan contract",
                        "status": "in_progress",
                        "prerequisites": [],
                    }
                ],
            }
            command_center_plan.publish_snapshot(project, original)
            target = project / ".git" / "sdlc" / "command-center" / "plan.json"
            replacement = {
                **original,
                "tasks": [{**original["tasks"][0], "status": "completed"}],
            }
            with mock.patch.object(command_center_plan.os, "replace", side_effect=OSError("replace failed")):
                with self.assertRaisesRegex(OSError, "replace failed"):
                    command_center_plan.publish_snapshot(project, replacement)

            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), original)
            self.assertEqual(list(target.parent.glob(".plan-*.tmp")), [])
            command_center_plan.publish_snapshot(project, replacement)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), replacement)

    def test_running_publisher_does_not_write_bytecode_into_bundle(self):
        with tempfile.TemporaryDirectory(prefix="sdlc-plan-bundle-") as directory:
            scripts = Path(directory)
            for helper in (ATTACH_HELPER, PLAN_HELPER):
                (scripts / helper.name).write_bytes(helper.read_bytes())
            env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
            result = subprocess.run(
                [sys.executable, str(scripts / PLAN_HELPER.name), "--help"],
                capture_output=True,
                text=True,
                env=env,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((scripts / "__pycache__").exists())

    def test_sdlc_skill_describes_plan_publication_and_status_updates(self):
        skill = (ROOT / "skills" / "sdlc" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("## Command Center plan activity updates", skill)
        section = skill.split("## Command Center plan activity updates", 1)[1]
        self.assertIn("command_center_plan.py", section)
        self.assertIn("not_started", section)
        self.assertIn("in_progress", section)
        self.assertIn("completed", section)
        self.assertIn("never include prompts or transcripts", section.lower())


if __name__ == "__main__":
    unittest.main()
