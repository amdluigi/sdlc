import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "sdlc" / "scripts" / "command_center_attach.py"


class CommandCenterAttachTests(unittest.TestCase):
    def setUp(self):
        self.project = ROOT / ".test-tmp" / "attach" / self.id().split(".")[-1]
        shutil.rmtree(self.project, ignore_errors=True)
        self.project.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.project, ignore_errors=True)

    def run_helper(self, *args):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--project-root", str(self.project), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode, json.loads(result.stdout)

    def request(self):
        path = self.project / ".git" / "sdlc" / "command-center" / "attach.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_writes_minimal_request_and_reuses_session(self):
        (self.project / ".git").mkdir()
        code, first = self.run_helper()
        self.assertEqual(code, 0)
        self.assertRegex(first["sessionId"], r"^sdlc-[0-9a-f]{16}$")
        self.assertEqual(
            set(self.request()), {"schemaVersion", "kind", "sessionId", "requestId", "createdAt"}
        )
        code, second = self.run_helper("--session-id", first["sessionId"], "--execution-id", "feature-one")
        self.assertEqual(code, 0)
        self.assertEqual(second["sessionId"], first["sessionId"])
        self.assertNotEqual(second["requestId"], first["requestId"])
        self.assertEqual(self.request()["executionId"], "feature-one")
        self.assertEqual(list((self.project / ".git" / "sdlc" / "command-center").iterdir())[0].name, "attach.json")

    def test_blocks_without_confined_git_directory(self):
        code, result = self.run_helper("--session-id", "session-a")
        self.assertEqual((code, result), (2, {"status": "blocked", "code": "attach-location-unsupported"}))
        (self.project / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
        code, result = self.run_helper("--session-id", "session-a")
        self.assertEqual(result["code"], "attach-location-unsupported")
        self.assertFalse((self.project / ".sdlc").exists())

    def test_rejects_unsafe_identifiers_without_writing(self):
        (self.project / ".git").mkdir()
        for args, code_name in (
            (("--session-id", "../escape"), "session-id-invalid"),
            (("--session-id", "a" * 200), "session-id-invalid"),
            (("--session-id", "s", "--execution-id", "Not Valid"), "execution-id-invalid"),
        ):
            code, result = self.run_helper(*args)
            self.assertEqual((code, result["code"]), (2, code_name))
        self.assertFalse((self.project / ".git" / "sdlc").exists())

    def test_new_session_clears_previous_session_plan_while_same_session_preserves_it(self):
        (self.project / ".git").mkdir()
        code, first = self.run_helper("--session-id", "session-a")
        self.assertEqual(code, 0)
        plan_path = self.project / ".git" / "sdlc" / "command-center" / "plan.json"
        plan_payload = json.dumps(
            {
                "schemaVersion": 1,
                "kind": "sdlc-command-center-plan",
                "sessionId": "session-a",
                "planId": "previous-work",
                "updatedAt": "2026-12-08T10:00:00Z",
                "tasks": [
                    {
                        "id": "task-one",
                        "title": "Previous task",
                        "status": "completed",
                        "prerequisites": [],
                    }
                ],
            }
        )
        plan_path.write_text(plan_payload, encoding="utf-8")

        # Re-attaching the same session (e.g. binding an executionId) must keep its plan.
        code, same = self.run_helper("--session-id", "session-a", "--execution-id", "exec-one")
        self.assertEqual(code, 0)
        self.assertEqual(same["sessionId"], "session-a")
        self.assertTrue(plan_path.is_file())
        self.assertEqual(plan_path.read_text(encoding="utf-8"), plan_payload)

        # Attaching a new session must clear the stale plan from the earlier session.
        code, next_session = self.run_helper("--session-id", "session-b")
        self.assertEqual(code, 0)
        self.assertEqual(next_session["sessionId"], "session-b")
        self.assertFalse(plan_path.exists())
        self.assertEqual(self.request()["sessionId"], "session-b")


if __name__ == "__main__":
    unittest.main()
