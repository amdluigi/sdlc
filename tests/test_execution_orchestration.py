import copy
import hashlib
import importlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_execution_contracts import SCRIPTS, plan, task, brief, result
from tests.test_execution_management import policy
from tests.test_execution_controls import autonomous_controls_policy, batch_controls_policy
from artifact_contracts import ContractIssue


LIMITS = {
    "maxCalls": 8, "maxToolCalls": 16, "maxWallMs": 60000,
    "maxInputBytes": 65536, "maxOutputBytes": 65536,
}
ATTEMPT_LIMITS = {
    "maxIterations": 4, "maxToolCalls": 8, "maxInputBytes": 32768,
    "maxOutputBytes": 32768, "maxWallMs": 30000,
}
PROMPT_COMPONENTS = (
    "executionProtocol", "taskBrief", "selectedRole", "sharedContext", "specialistContext",
    "requirements", "securityConstraints", "permittedTools", "history",
)


def prompt_component_bytes(prompt):
    sizes = {name: 0 for name in PROMPT_COMPONENTS}
    sizes["executionProtocol"] = len(prompt.encode("utf-8"))
    return sizes


def batch(value, *, tasks=None):
    task_brief = brief(value)
    task_brief["allowedActions"] = ["read", "search", "edit"]
    task_items = tasks or [{
        "taskId": "implement", "role": "developer",
        "attempts": [
            {"attemptId": "attempt-one", "modelId": "model-one", "limits": ATTEMPT_LIMITS,
             "brief": task_brief},
            {"attemptId": "attempt-two", "modelId": "model-two", "limits": ATTEMPT_LIMITS,
             "brief": {**task_brief, "attemptId": "attempt-two"}},
        ],
    }]
    return {
        "schemaVersion": 1, "batchId": "review-batch",
        "executionId": value["executionId"], "planRevision": value["revision"],
        "tasks": task_items, "limits": LIMITS, "maxSpendMinor": None,
    }


def isolated_edit_batch(plan_value):
    other = task("other")
    plan_value["tasks"][0]["produces"] = []
    other["produces"] = []
    plan_value["tasks"][0]["execution"] = {"mode": "parallel", "group": "edits"}
    plan_value["tasks"][0]["ownership"] = ["src/feature.py"]
    other["execution"] = {"mode": "parallel", "group": "edits"}
    other["ownership"] = ["src/other.py"]
    plan_value["tasks"].append(other)

    first_brief = brief(plan_value)
    first_brief.update(allowedActions=["read", "search", "edit"], ownership=["src/feature.py"])
    second_brief = brief(plan_value)
    second_brief.update(
        taskId="other", attemptId="attempt-two",
        allowedActions=["read", "search", "edit"], ownership=["src/other.py"],
    )
    limits = {
        "maxIterations": 2, "maxToolCalls": 4, "maxInputBytes": 16000,
        "maxOutputBytes": 16000, "maxWallMs": 18000,
    }
    return {
        "schemaVersion": 3, "batchId": "edit-batch", "executionId": "feature-one",
        "planRevision": plan_value["revision"], "limits": LIMITS, "maxSpendMinor": None,
        "executionMode": "isolated-edit-parallel",
        "capabilityConstraints": {
            "schemaVersion": 2, "kind": "sdlc-model-capability-constraints",
            "registryDigest": "sha256:" + "a" * 64,
            "models": [{"id": "model-one", "providerId": "provider-one",
                        "vendor": "vendor-one", "capabilities": ["chat"]}],
            "tasks": [{"id": "implement", "requiredCapabilities": ["chat"]},
                      {"id": "other", "requiredCapabilities": ["chat"]}],
        },
        "tasks": [
            {"taskId": "implement", "role": "developer", "attempts": [
                {"attemptId": "attempt-one", "modelId": "model-one",
                 "limits": limits, "brief": first_brief}]},
            {"taskId": "other", "role": "developer", "attempts": [
                {"attemptId": "attempt-two", "modelId": "model-one",
                 "limits": limits, "brief": second_brief}]},
        ],
    }


class ExecutionOrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((SCRIPTS / "execution_orchestration.py").is_file(),
                        "AC-6: finite local batch orchestration is not provided")
        self.api = importlib.import_module("execution_orchestration")
        self.manager = importlib.import_module("execution_manager")
        self.controls = importlib.import_module("execution_controls")
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.plan = plan()
        source = self.root / self.plan["sourcePlan"]["path"]
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Approved orchestration fixture\n")
        self.plan["sourcePlan"]["digest"] = "sha256:" + hashlib.sha256(source.read_bytes()).hexdigest()
        guidance = self.root / "skills" / "sdlc-testing" / "SKILL.md"
        guidance.parent.mkdir(parents=True)
        guidance.write_text("# Synthetic approved guidance\n", encoding="utf-8")
        owned = self.root / "src" / "feature.py"
        owned.parent.mkdir(parents=True)
        owned.write_text("before\n", encoding="utf-8")
        self.runtime = importlib.import_module("bounded_runtime")

    def activate(self):
        self.manager.configure_policy(self.root, policy())
        self.manager.import_plan(self.root, self.plan)
        current = self.manager.inspect_execution(self.root, "feature-one")
        self.manager.approve_plan(self.root, "feature-one", current["planDigest"], current["policyDigest"])
        self.controls.configure_controls(self.root, batch_controls_policy())
        current = self.manager.inspect_execution(self.root, "feature-one")
        controls = self.controls.inspect_controls(self.root)
        self.controls.approve_controls(
            self.root, "feature-one", current["planDigest"], current["policyDigest"],
            controls["controlsDigest"],
        )

    def activate_autonomous(self):
        self.manager.configure_policy(self.root, policy())
        self.manager.import_plan(self.root, self.plan)
        current = self.manager.inspect_execution(self.root, "feature-one")
        self.manager.approve_plan(self.root, "feature-one", current["planDigest"], current["policyDigest"])
        self.controls.configure_controls(self.root, autonomous_controls_policy())
        controls = self.controls.inspect_controls(self.root)
        self.controls.approve_controls(
            self.root, "feature-one", current["planDigest"], current["policyDigest"],
            controls["controlsDigest"],
        )

    def prepare_isolated_batch(self):
        supplied = isolated_edit_batch(self.plan)
        (self.root / ".gitignore").write_text(".sdlc/\n", encoding="utf-8")
        subprocess.run(["git", "config", "user.name", "SDLC test"], cwd=self.root, check=True)
        subprocess.run(
            ["git", "config", "user.email", "sdlc-test@example.invalid"], cwd=self.root, check=True,
        )
        subprocess.run(["git", "add", "--all"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "source fixture"], cwd=self.root, check=True)
        self.activate()
        return supplied

    def assert_issue(self, callback, code):
        with self.assertRaises(ContractIssue) as caught:
            callback()
        self.assertEqual(code, caught.exception.code)

    def test_version3_isolated_edit_batch_requires_two_owned_edit_tasks(self):
        supplied = isolated_edit_batch(self.plan)

        self.assertEqual(supplied, self.api.validate_batch_contract(supplied))
        self.assert_issue(
            lambda: self.api.next_attempt(self.root, supplied, "sha256:" + "f" * 64),
            "E_ORCHESTRATION_UNSUPPORTED",
        )
        schema = json.loads(
            (SCRIPTS.parent / "contracts" / "execution-batch-v3.schema.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(set(supplied), set(schema["required"]))
        for mutate, code in (
            (lambda value: value["tasks"].pop(), "E_ORCHESTRATION_MODE"),
            (lambda value: value["tasks"][1]["attempts"][0]["brief"].update(ownership=[]),
             "E_ORCHESTRATION_UNSUPPORTED"),
            (lambda value: value["tasks"][1]["attempts"][0]["brief"]["allowedActions"].append("execute"),
             "E_ORCHESTRATION_UNSUPPORTED"),
            (lambda value: value["tasks"][1]["attempts"][0]["brief"].update(
                ownership=["src/feature.py"]), "E_ORCHESTRATION_OWNERSHIP"),
        ):
            invalid = copy.deepcopy(supplied)
            mutate(invalid)
            self.assert_issue(lambda: self.api.validate_batch_contract(invalid), code)
        retried = copy.deepcopy(supplied)
        retry = copy.deepcopy(retried["tasks"][0]["attempts"][0])
        retry["attemptId"] = retry["brief"]["attemptId"] = "attempt-retry"
        retried["tasks"][0]["attempts"].append(retry)
        self.assert_issue(
            lambda: self.api.validate_batch_contract(retried), "E_ORCHESTRATION_UNSUPPORTED",
        )
        caller_bound = copy.deepcopy(supplied)
        caller_bound["sourceBinding"] = {"sourceCommit": "d" * 40}
        self.assert_issue(
            lambda: self.api.validate_batch_contract(caller_bound), "E_SCHEMA_UNKNOWN",
        )

    def test_version3_preview_returns_manager_derived_source_binding(self):
        supplied = self.prepare_isolated_batch()
        preview = self.api.preview_batch_with_capabilities(
            self.root, supplied, supplied["capabilityConstraints"],
        )
        self.assertIn("sourceBinding", preview)
        decisions = preview["schedulingProposal"]["decisions"]
        self.assertTrue(all(item["executionMode"] == "parallel" for item in decisions))
        self.assertTrue(all(item["reasonCodes"] == ["isolated-edit-parallel"] for item in decisions))
        self.assertFalse(preview["schedulingProposal"]["dispatch"])
        source_binding = preview["sourceBinding"]
        self.assertEqual(1, source_binding["schemaVersion"])
        self.assertEqual(
            subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=self.root, check=True, capture_output=True, text=True,
            ).stdout.strip(),
            source_binding["sourceCommit"],
        )
        self.assertEqual(
            subprocess.run(
                ["git", "rev-parse", "HEAD^{tree}"], cwd=self.root, check=True,
                capture_output=True, text=True,
            ).stdout.strip(),
            source_binding["sourceTree"],
        )
        workspaces = source_binding["workspaces"]
        self.assertEqual(["implement", "other"], [item["taskId"] for item in workspaces])
        self.assertEqual(["attempt-one", "attempt-two"], [item["attemptId"] for item in workspaces])
        self.assertTrue(all(
            item["workspaceId"].startswith("ws-") and len(item["workspaceId"]) == 67
            for item in workspaces
        ))
        self.assertNotEqual(workspaces[0]["workspaceId"], workspaces[1]["workspaceId"])
        self.assertEqual(
            preview["batchDigest"],
            self.api.preview_batch_with_capabilities(
                self.root, supplied, supplied["capabilityConstraints"],
            )["batchDigest"],
        )

    def test_isolated_edit_reservation_persists_before_provisioning(self):
        supplied = self.prepare_isolated_batch()
        preview = self.api.preview_batch_with_capabilities(
            self.root, supplied, supplied["capabilityConstraints"],
        )
        self.api.approve_batch(self.root, supplied, preview["batchDigest"])
        reserve = getattr(self.api, "reserve_isolated_wave", None)
        self.assertTrue(callable(reserve), "manager-owned isolated wave reservation is missing")

        reserved = reserve(
            self.root, supplied, preview["batchDigest"],
            [{"taskId": "implement", "attemptId": "attempt-one"},
             {"taskId": "other", "attemptId": "attempt-two"}],
        )

        self.assertEqual("reserved", reserved["status"])
        self.assertEqual(2, reserved["activeReservations"])
        self.assertEqual(2, len(reserved["reservations"]))
        state = importlib.import_module("execution_state")
        revision = self.manager._load(self.root, "feature-one")["revisions"][-1]
        events = [
            event for event in revision["events"]
            if event["type"] == "ISOLATED_EDIT_ATTEMPT_RESERVED"
        ]
        self.assertEqual(2, len(events))
        self.assertTrue(all(event["schemaVersion"] == 7 for event in events))
        self.assertEqual(2, len(state.parallel_reservations(revision["events"])))
        inspection = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        self.assertFalse(inspection["dispatch"])
        for event in events:
            path = self.api.workspaces.validate_workspace(self.root, event["payload"])
            self.assertTrue(path.is_dir())
            self.assertEqual(preview["sourceBinding"]["sourceCommit"], event["payload"]["sourceCommit"])
            self.assertEqual(preview["sourceBinding"]["sourceTree"], event["payload"]["sourceTree"])
            inspected = next(
                item for item in inspection["reservations"] if item["taskId"] == event["taskId"]
            )
            self.assertEqual("present", inspected.get("workspaceStatus"))
            self.assertEqual(event["payload"]["workspaceId"], inspected.get("workspaceId"))
            self.assertEqual(event["payload"]["sourceCommit"], inspected.get("sourceCommit"))
            self.assertNotIn("workspacePath", inspected)

    def test_isolated_edit_reservation_refuses_competing_processes(self):
        supplied = self.prepare_isolated_batch()
        preview = self.api.preview_batch_with_capabilities(
            self.root, supplied, supplied["capabilityConstraints"],
        )
        self.api.approve_batch(self.root, supplied, preview["batchDigest"])
        attempts = [
            {"taskId": "implement", "attemptId": "attempt-one"},
            {"taskId": "other", "attemptId": "attempt-two"},
        ]
        with tempfile.TemporaryDirectory() as temporary:
            control = Path(temporary)
            request_path = control / "request.json"
            request_path.write_text(json.dumps({
                "batch": supplied, "batchDigest": preview["batchDigest"], "attempts": attempts,
            }), encoding="utf-8")
            start = control / "start"
            ready = [control / f"ready-{index}" for index in range(2)]
            child = (
                "import json,pathlib,sys,time\n"
                "sys.path.insert(0,sys.argv[1])\n"
                "from artifact_contracts import ContractIssue\n"
                "import execution_orchestration as orchestration\n"
                "root=pathlib.Path(sys.argv[2])\n"
                "request=json.loads(pathlib.Path(sys.argv[3]).read_text())\n"
                "ready,start=pathlib.Path(sys.argv[4]),pathlib.Path(sys.argv[5])\n"
                "ready.write_text('ready')\n"
                "deadline=time.monotonic()+60\n"
                "while not start.exists():\n"
                "    if time.monotonic()>deadline: raise TimeoutError('test synchronization')\n"
                "    time.sleep(0.01)\n"
                "try:\n"
                "    result=orchestration.reserve_isolated_wave(\n"
                "        root,request['batch'],request['batchDigest'],request['attempts'])\n"
                "    print(json.dumps({'status':result['status']}))\n"
                "except ContractIssue as error:\n"
                "    print(json.dumps({'error':error.code}))\n"
            )
            processes = []
            try:
                for ready_path in ready:
                    processes.append(subprocess.Popen(
                        [sys.executable, "-B", "-c", child, str(SCRIPTS), str(self.root),
                         str(request_path), str(ready_path), str(start)],
                        cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    ))
                deadline = time.monotonic() + 60
                while not all(path.exists() for path in ready):
                    if any(process.poll() is not None for process in processes):
                        self.fail("a competing reservation process exited before the barrier")
                    if time.monotonic() > deadline:
                        self.fail("competing reservation processes did not reach the barrier")
                    time.sleep(0.01)
                start.touch()
                outcomes = []
                for process in processes:
                    stdout, stderr = process.communicate(timeout=120)
                    self.assertEqual(0, process.returncode, stderr)
                    outcomes.append(json.loads(stdout))
            finally:
                start.touch()
                for process in processes:
                    if process.poll() is None:
                        process.terminate()
                        process.communicate(timeout=10)

        self.assertEqual(1, sum(outcome.get("status") == "reserved" for outcome in outcomes))
        self.assertEqual(1, sum(
            outcome.get("error") in ("E_EXECUTION_BUSY", "E_ORCHESTRATION_RESERVATION")
            for outcome in outcomes
        ))
        revision = self.manager._load(self.root, "feature-one")["revisions"][-1]
        reservations = [
            event for event in revision["events"]
            if event["type"] == "ISOLATED_EDIT_ATTEMPT_RESERVED"
        ]
        self.assertEqual(2, len(reservations))
        self.assertEqual(2, len({event["payload"]["workspaceId"] for event in reservations}))
        for event in reservations:
            self.api.workspaces.validate_workspace(self.root, event["payload"])

    def test_interrupted_isolated_reservation_is_inspectable_and_not_reused(self):
        supplied = self.prepare_isolated_batch()
        preview = self.api.preview_batch_with_capabilities(
            self.root, supplied, supplied["capabilityConstraints"],
        )
        self.api.approve_batch(self.root, supplied, preview["batchDigest"])
        workspace_id = preview["sourceBinding"]["workspaces"][0]["workspaceId"]
        orphan = self.api.workspaces.workspace_path(self.root, workspace_id)
        orphan.parent.mkdir(parents=True, exist_ok=True)
        orphan.mkdir()

        self.assert_issue(
            lambda: self.api.reserve_isolated_wave(
                self.root, supplied, preview["batchDigest"],
                [{"taskId": "implement", "attemptId": "attempt-one"},
                 {"taskId": "other", "attemptId": "attempt-two"}],
            ),
            "E_ORCHESTRATION_WORKSPACE",
        )
        inspection = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        self.assertFalse(inspection["dispatch"])
        self.assertIn("invalid", {item["workspaceStatus"] for item in inspection["reservations"]})
        self.assertIn("missing", {item["workspaceStatus"] for item in inspection["reservations"]})
        self.assertTrue(orphan.is_dir())
        self.assert_issue(
            lambda: self.api.reserve_isolated_wave(
                self.root, supplied, preview["batchDigest"],
                [{"taskId": "implement", "attemptId": "attempt-one"},
                 {"taskId": "other", "attemptId": "attempt-two"}],
            ),
            "E_ORCHESTRATION_RESERVATION",
        )
        self.assertTrue(orphan.is_dir())

    def test_isolated_integration_waits_for_all_reports_and_records_exact_tree(self):
        state = importlib.import_module("execution_state")
        supplied = self.prepare_isolated_batch()
        preview = self.api.preview_batch_with_capabilities(
            self.root, supplied, supplied["capabilityConstraints"],
        )
        self.api.approve_batch(self.root, supplied, preview["batchDigest"])
        reserved = self.api.reserve_isolated_wave(
            self.root, supplied, preview["batchDigest"],
            [{"taskId": "implement", "attemptId": "attempt-one"},
             {"taskId": "other", "attemptId": "attempt-two"}],
        )
        record_integration = getattr(self.api, "record_isolated_integration", None)
        self.assertTrue(callable(record_integration), "manager integration recording is missing")

        reports = []
        for task_id, attempt_id, relative_path, result_id in (
            ("implement", "attempt-one", "src/feature.py", "result-one"),
            ("other", "attempt-two", "src/other.py", "result-two"),
        ):
            reservation = next(
                item for item in reserved["reservations"] if item["taskId"] == task_id
            )
            workspace = self.api.workspaces.validate_workspace(self.root, reservation)
            (workspace / Path(*relative_path.split("/"))).write_text(
                f"worker {task_id}\n", encoding="utf-8",
            )
            snapshot = self.api.workspaces.capture_result(
                self.root, reservation, [relative_path],
            )
            task_brief = next(
                attempt["brief"] for item in supplied["tasks"] if item["taskId"] == task_id
                for attempt in item["attempts"]
            )
            worker_result = {
                **result(self.plan), "schemaVersion": 3, "contextUpdate": None,
                "taskId": task_id, "attemptId": attempt_id, "artifacts": [relative_path],
                "workspaceId": reservation["workspaceId"],
                "sourceCommit": reservation["sourceCommit"],
                "sourceTree": reservation["sourceTree"], **snapshot,
            }
            with self.manager._transaction(self.root, "feature-one") as (
                root, record, revision,
            ):
                self.manager._append(revision, "TASK_READY", task_id)
                self.manager._append(revision, "TASK_STARTED", task_id, attempt_id)
                revision["receipts"][result_id] = {
                    "briefDigest": state.digest(task_brief),
                    "resultScope": {
                        "allowedActions": task_brief["allowedActions"],
                        "ownership": task_brief["ownership"],
                        "acceptanceCriteria": task_brief["acceptanceCriteria"],
                    },
                    "result": worker_result,
                }
                self.manager._append(
                    revision, "TASK_RESULT_RECEIVED", task_id, attempt_id,
                    {"resultId": result_id},
                )
            reports.append((task_id, attempt_id, relative_path, result_id, reservation))

        self.assert_issue(
            lambda: record_integration(
                self.root, supplied, preview["batchDigest"],
                "implement", "attempt-one", "result-one",
            ),
            "E_ORCHESTRATION_INTEGRATION",
        )
        task_id, attempt_id, relative_path, _, reservation = reports[0]
        worker = self.api.workspaces.validate_workspace(
            self.root, reservation, require_primary_match=False,
        )
        source = worker / Path(*relative_path.split("/"))
        destination = self.root / Path(*relative_path.split("/"))
        destination.write_bytes(source.read_bytes())

        task_id, attempt_id, _, result_id, _ = reports[0]
        outcome = record_integration(
            self.root, supplied, preview["batchDigest"],
            task_id, attempt_id, result_id,
        )
        self.assertEqual("recorded", outcome["status"])
        self.assertFalse(outcome["dispatch"])
        self.assert_issue(
            lambda: record_integration(
                self.root, supplied, preview["batchDigest"],
                task_id, attempt_id, result_id,
            ),
            "E_ORCHESTRATION_INTEGRATION",
        )
        first_record = self.manager._load(self.root, "feature-one")
        self.assertEqual(
            1,
            sum(event["type"] == "ISOLATED_EDIT_INTEGRATION_RECORDED"
                for event in first_record["revisions"][-1]["events"]),
        )
        first_result = first_record["revisions"][-1]["receipts"][result_id]["result"]
        acceptance = {
            "schemaVersion": 2, "taskId": task_id, "attemptId": attempt_id,
            "resultId": result_id, "resultDigest": state.digest(first_result),
            "acceptanceCriteria": ["AC-1"], "revision": "reviewed revision",
            "command": "python -B -m unittest", "summary": "Independent validation",
        }
        integrated_path = self.root / "src" / "feature.py"
        integrated_bytes = integrated_path.read_bytes()
        integrated_path.write_bytes(b"changed after integration\n")
        try:
            with self.assertRaises(ContractIssue) as caught:
                self.manager.accept_task(self.root, "feature-one", acceptance)
            self.assertEqual("E_ORCHESTRATION_INTEGRATION", caught.exception.code)
        finally:
            integrated_path.write_bytes(integrated_bytes)
        self.manager.accept_task(self.root, "feature-one", acceptance)
        task_id, attempt_id, _, result_id, _ = reports[1]
        reservation = reports[1][4]
        worker = self.api.workspaces.validate_workspace(
            self.root, reservation, require_primary_match=False,
        )
        relative_path = reports[1][2]
        source = worker / Path(*relative_path.split("/"))
        destination = self.root / Path(*relative_path.split("/"))
        destination.write_bytes(source.read_bytes())
        outcome = record_integration(
            self.root, supplied, preview["batchDigest"],
            task_id, attempt_id, result_id,
        )
        self.assertEqual("recorded", outcome["status"])
        self.assertFalse(outcome["dispatch"])

        revision = self.manager._load(self.root, "feature-one")["revisions"][-1]
        events = [
            event for event in revision["events"]
            if event["type"] == "ISOLATED_EDIT_INTEGRATION_RECORDED"
        ]
        self.assertEqual(2, len(events))
        self.assertTrue(all(event["schemaVersion"] == 7 for event in events))
        self.assertFalse(state.parallel_reservations(revision["events"]))

    def test_version3_preview_refuses_a_dirty_primary_checkout(self):
        supplied = self.prepare_isolated_batch()
        source_file = self.root / "src" / "feature.py"
        subprocess.run(
            ["git", "update-index", "--assume-unchanged", "--", "src/feature.py"],
            cwd=self.root, check=True,
        )
        source_file.write_text("uncommitted source change\n", encoding="utf-8")
        self.assert_issue(
            lambda: self.api.preview_batch_with_capabilities(
                self.root, supplied, supplied["capabilityConstraints"],
            ),
            "E_ORCHESTRATION_SOURCE",
        )

    def test_version3_source_binding_drift_invalidates_old_batch_digest(self):
        supplied = self.prepare_isolated_batch()
        preview = self.api.preview_batch_with_capabilities(
            self.root, supplied, supplied["capabilityConstraints"],
        )
        source_file = self.root / "src" / "feature.py"
        source_file.write_text("changed source\n", encoding="utf-8")
        subprocess.run(["git", "add", "--all"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "change source"], cwd=self.root, check=True)
        changed_preview = self.api.preview_batch_with_capabilities(
            self.root, supplied, supplied["capabilityConstraints"],
        )
        self.assertNotEqual(preview["batchDigest"], changed_preview["batchDigest"])
        self.assert_issue(
            lambda: self.api.approve_batch(self.root, supplied, preview["batchDigest"]),
            "E_ORCHESTRATION_APPROVAL",
        )

    def test_version7_edit_reservation_requires_record_v5_and_exact_bindings(self):
        self.plan["tasks"][0]["execution"] = {"mode": "parallel", "group": "edits"}
        self.activate()
        state = importlib.import_module("execution_state")
        record = self.manager._load(self.root, "feature-one")
        revision = record["revisions"][-1]
        payload = {
            "batchId": "edit-batch", "batchDigest": "sha256:" + "a" * 64,
            "briefDigest": "sha256:" + "b" * 64, "modelId": "model-one",
            "limits": ATTEMPT_LIMITS, "wave": 0,
            "workspaceId": "ws-" + "c" * 64,
            "sourceCommit": "d" * 40, "sourceTree": "e" * 40,
            "ownershipDigest": state.digest(["src/feature.py"]),
        }
        self.manager._append_controller(
            record, revision, "ISOLATED_EDIT_ATTEMPT_RESERVED", "implement", "attempt-one",
            payload, version=7,
        )
        event = revision["events"][-1]

        validated = state.validate_record(record)
        self.assertEqual(record, validated)
        self.assertEqual(
            "waiting", self.manager._projection(revision)["tasks"]["implement"]["status"],
        )
        reserved_start = copy.deepcopy(record)
        reserved_revision = reserved_start["revisions"][-1]
        self.manager._append(reserved_revision, "TASK_READY", "implement")
        self.manager._append(reserved_revision, "TASK_STARTED", "implement", "attempt-one")
        self.assertEqual(
            "running",
            self.manager._projection(reserved_revision)["tasks"]["implement"]["status"],
        )
        unreserved_start = copy.deepcopy(record)
        unreserved_revision = unreserved_start["revisions"][-1]
        self.manager._append(unreserved_revision, "TASK_READY", "implement")
        self.manager._append(
            unreserved_revision, "TASK_STARTED", "implement", "different-attempt",
        )
        self.assert_issue(
            lambda: state.validate_record(unreserved_start), "E_EXECUTION_CONFLICT",
        )
        schema = json.loads(
            (SCRIPTS.parent / "contracts" / "execution-event-v7.schema.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(set(event), set(schema["required"]))
        self.assertEqual(set(event["payload"]), set(schema["$defs"]["reservation"]["required"]))
        self.assertEqual(1, len(state.parallel_reservations(revision["events"])))
        contracts = importlib.import_module("execution_contracts")
        unknown = copy.deepcopy(event)
        unknown["payload"]["worktreePath"] = str(self.root / ".git")
        self.assert_issue(
            lambda: contracts.validate_controller_event(unknown, self.plan), "E_SCHEMA_UNKNOWN",
        )
        mismatch = copy.deepcopy(event)
        mismatch["type"] = "ISOLATED_EDIT_INTEGRATION_RECORDED"
        mismatch["payload"] = {
            "batchId": "edit-batch", "batchDigest": "sha256:" + "a" * 64,
            "resultId": "result-one", "workspaceId": "ws-" + "c" * 64,
            "sourceCommit": "d" * 40, "sourceTree": "e" * 40,
            "resultTree": "f" * 40, "integratedTree": "not-a-tree",
            "changedPathsDigest": "sha256:" + "1" * 64,
            "patchDigest": "sha256:" + "2" * 64,
        }
        self.assert_issue(
            lambda: contracts.validate_controller_event(mismatch, self.plan), "E_EXECUTION_BINDING",
        )
        old_record = copy.deepcopy(record)
        old_record["schemaVersion"] = 4
        self.assert_issue(lambda: state.validate_record(old_record), "E_EXECUTION_VERSION")

    def test_isolated_result_requires_exact_integration_before_acceptance(self):
        state = importlib.import_module("execution_state")
        self.plan["tasks"][0]["execution"] = {"mode": "parallel", "group": "edits"}
        self.activate()
        record = self.manager._load(self.root, "feature-one")
        revision = record["revisions"][-1]
        record["context"] = state.empty_context()
        supplied_brief = brief(self.plan)
        workspace_id = "ws-" + "c" * 64
        source_commit, source_tree, result_tree = "d" * 40, "e" * 40, "f" * 40
        batch_digest = "sha256:" + "a" * 64
        patch_digest = "sha256:" + "2" * 64
        reservation = {
            "batchId": "edit-batch", "batchDigest": batch_digest,
            "briefDigest": state.digest(supplied_brief), "modelId": "model-one",
            "limits": ATTEMPT_LIMITS, "wave": 0, "workspaceId": workspace_id,
            "sourceCommit": source_commit, "sourceTree": source_tree,
            "ownershipDigest": state.digest(["src/feature.py"]),
        }
        self.manager._append_controller(
            record, revision, "ISOLATED_EDIT_ATTEMPT_RESERVED", "implement", "attempt-one",
            reservation, version=7,
        )
        self.manager._append(revision, "TASK_READY", "implement")
        self.manager._append(revision, "TASK_STARTED", "implement", "attempt-one")
        worker_result = {
            **result(self.plan), "schemaVersion": 3, "contextUpdate": None,
            "workspaceId": workspace_id, "sourceCommit": source_commit,
            "sourceTree": source_tree, "resultTree": result_tree,
            "changedPaths": ["src/feature.py"], "patchDigest": patch_digest,
        }
        revision["receipts"]["result-one"] = {
            "brief": supplied_brief, "result": worker_result,
        }
        self.manager._append(
            revision, "TASK_RESULT_RECEIVED", "implement", "attempt-one",
            {"resultId": "result-one"},
        )

        unintegrated = copy.deepcopy(record)
        acceptance_event = self.manager._append(
            unintegrated["revisions"][-1], "VALIDATION_PASSED", "implement", "attempt-one",
            {"acceptanceCriteria": ["AC-1"]},
        )
        unintegrated["revisions"][-1]["acceptances"][acceptance_event] = {
            "schemaVersion": 1, "taskId": "implement", "attemptId": "attempt-one",
            "resultId": "result-one", "acceptanceCriteria": ["AC-1"],
            "revision": "baseline", "command": "python -m unittest",
            "summary": "Independent validation",
        }
        self.assert_issue(
            lambda: state.validate_record(unintegrated), "E_EXECUTION_INTEGRATION",
        )

        integration = {
            "batchId": "edit-batch", "batchDigest": batch_digest,
            "resultId": "result-one", "workspaceId": workspace_id,
            "sourceCommit": source_commit, "sourceTree": source_tree,
            "resultTree": result_tree, "integratedTree": "0" * 40,
            "changedPathsDigest": state.digest(["src/feature.py"]),
            "patchDigest": patch_digest,
        }
        conflicting_record = copy.deepcopy(record)
        conflicting_integration = {
            **integration, "integratedTree": result_tree,
            "changedPathsDigest": state.digest([]),
        }
        self.manager._append_controller(
            conflicting_record, conflicting_record["revisions"][-1],
            "ISOLATED_EDIT_INTEGRATION_RECORDED", "implement", "attempt-one",
            conflicting_integration, version=7,
        )
        self.assert_issue(
            lambda: state.validate_record(conflicting_record), "E_EXECUTION_INTEGRATION",
        )
        self.manager._append_controller(
            record, revision, "ISOLATED_EDIT_INTEGRATION_RECORDED", "implement", "attempt-one",
            integration, version=7,
        )
        validated = state.validate_record(record)
        self.assertEqual(
            "reported",
            state.replay_record_revision(validated["schemaVersion"], validated["revisions"][-1])[
                "tasks"
            ]["implement"]["status"],
        )
        self.assertEqual((), state.parallel_reservations(revision["events"]))
        accepted_record = copy.deepcopy(record)
        accepted_revision = accepted_record["revisions"][-1]
        acceptance_event = self.manager._append(
            accepted_revision, "VALIDATION_PASSED", "implement", "attempt-one",
            {"acceptanceCriteria": ["AC-1"]},
        )
        accepted_revision["acceptances"][acceptance_event] = {
            "schemaVersion": 1, "taskId": "implement", "attemptId": "attempt-one",
            "resultId": "result-one", "acceptanceCriteria": ["AC-1"],
            "revision": "baseline", "command": "python -m unittest",
            "summary": "Independent validation",
        }
        accepted_record = state.validate_record(accepted_record)
        self.assertEqual(
            "accepted",
            state.replay_record_revision(
                accepted_record["schemaVersion"], accepted_record["revisions"][-1],
            )["tasks"]["implement"]["status"],
        )

    def test_version2_readonly_parallel_batch_binds_mode_and_registry_snapshot(self):
        other = task("other")
        other["produces"] = []
        third = task("third")
        third["produces"] = []
        self.plan["tasks"][0]["produces"] = []
        self.plan["tasks"].extend((other, third))
        for planned in (self.plan["tasks"][0], other, third):
            planned.update(ownership=[], execution={"mode": "parallel", "group": "research"})
        first = brief(self.plan)
        first.update(allowedActions=["read", "search"], ownership=[])
        second = brief(self.plan)
        second.update(taskId="other", attemptId="other-attempt",
                      allowedActions=["read", "search"], ownership=[])
        third_brief = brief(self.plan)
        third_brief.update(taskId="third", attemptId="third-attempt",
                           allowedActions=["read", "search"], ownership=[])
        limits = {
            "maxIterations": 2, "maxToolCalls": 4, "maxInputBytes": 16000,
            "maxOutputBytes": 16000, "maxWallMs": 18000,
        }
        request = {
            "schemaVersion": 2, "batchId": "review-batch", "executionId": "feature-one",
            "planRevision": self.plan["revision"], "limits": LIMITS, "maxSpendMinor": None,
            "executionMode": "read-only-parallel",
            "capabilityConstraints": {
                "schemaVersion": 2, "kind": "sdlc-model-capability-constraints",
                "registryDigest": "sha256:" + "a" * 64,
                "models": [{"id": "model-one", "providerId": "provider-one",
                            "vendor": "vendor-one", "capabilities": ["chat"]}],
                "tasks": [{"id": "implement", "requiredCapabilities": ["chat"]},
                          {"id": "other", "requiredCapabilities": ["chat"]},
                          {"id": "third", "requiredCapabilities": ["chat"]}],
            },
            "tasks": [
                {"taskId": "implement", "role": "developer", "attempts": [
                    {"attemptId": "attempt-one", "modelId": "model-one", "limits": limits, "brief": first}]},
                {"taskId": "other", "role": "developer", "attempts": [
                    {"attemptId": "other-attempt", "modelId": "model-one", "limits": limits, "brief": second}]},
                {"taskId": "third", "role": "developer", "attempts": [
                    {"attemptId": "third-attempt", "modelId": "model-one", "limits": limits,
                     "brief": third_brief}]},
            ],
        }
        validated = self.api.validate_batch_contract(request)
        self.assertEqual(request, validated)
        batch_schema = json.loads(
            (SCRIPTS.parent / "contracts" / "execution-batch-v2.schema.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(set(request), set(batch_schema["required"]))
        self.activate()
        _, prepared, _, _ = self.api._prepared_batch(self.root, request)
        self.assertEqual(request, prepared)
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        wave = self.api.next_parallel_wave(self.root, request, preview["batchDigest"])
        self.assertEqual(
            {("implement", "attempt-one"), ("other", "other-attempt")},
            {(item["taskId"], item["attemptId"]) for item in wave["attempts"]},
        )
        self.assertEqual(0, wave["wave"])
        self.assert_issue(
            lambda: self.api.reserve_parallel_wave(
                self.root, request, preview["batchDigest"],
                [{"taskId": "implement", "attemptId": "attempt-one"}],
            ),
            "E_ORCHESTRATION_TRANSITION",
        )
        self.assertEqual(0, len(importlib.import_module("execution_state").parallel_reservations(
            self.manager._load(self.root, "feature-one")["revisions"][-1]["events"],
        )))
        import concurrent.futures
        gate = threading.Barrier(2)

        def reserve_wave():
            gate.wait()
            try:
                return self.api.reserve_parallel_wave(
                    self.root, request, preview["batchDigest"], [
                        {"taskId": "implement", "attemptId": "attempt-one"},
                        {"taskId": "other", "attemptId": "other-attempt"},
                    ],
                )
            except ContractIssue as error:
                return error

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: reserve_wave(), range(2)))
        successes = [item for item in results if isinstance(item, dict)]
        failures = [item for item in results if isinstance(item, ContractIssue)]
        self.assertEqual(1, len(successes))
        self.assertEqual(1, len(failures))
        self.assertIn(failures[0].code, ("E_EXECUTION_BUSY", "E_ORCHESTRATION_RESERVATION"))
        reserved = successes[0]
        self.assertEqual("reserved", reserved["status"])
        self.assertEqual(2, reserved["activeReservations"])
        prestart = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        self.assertFalse(prestart["dispatch"])
        self.assertEqual(
            {("implement", "attempt-one", "unstarted-no-runtime"),
             ("other", "other-attempt", "unstarted-no-runtime")},
            {(item["taskId"], item["attemptId"], item["recoveryStatus"])
             for item in prestart["reservations"]},
        )
        current = self.manager.inspect_execution(self.root, "feature-one")
        with patch.object(self.manager, "inspect_execution",
                          return_value={**current, "writerLockPresent": True}):
            self.assert_issue(
                lambda: self.controls.inspect_parallel_reservations(self.root, "feature-one"),
                "E_EXECUTION_BUSY",
            )
        inconsistent_manager = copy.deepcopy(current)
        inconsistent_manager["state"]["tasks"]["implement"]["status"] = "running"
        with patch.object(self.manager, "inspect_execution", return_value=inconsistent_manager):
            manager_mismatch = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        self.assertEqual("manager-attempt-mismatch", next(
            item["recoveryStatus"] for item in manager_mismatch["reservations"]
            if item["taskId"] == "implement"
        ))
        blocked_manager = copy.deepcopy(current)
        blocked_manager["state"]["tasks"]["implement"]["status"] = "blocked"
        with patch.object(self.manager, "inspect_execution", return_value=blocked_manager):
            blocked_inspection = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        self.assertEqual("manager-blocked", next(
            item["recoveryStatus"] for item in blocked_inspection["reservations"]
            if item["taskId"] == "implement"
        ))
        inspection_schema = json.loads(
            (SCRIPTS.parent / "contracts" /
             "execution-parallel-recovery-inspection.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(set(inspection_schema["required"]), set(prestart))
        reservation_schema = inspection_schema["properties"]["reservations"]["items"]
        self.assertTrue(all(set(reservation_schema["required"]) == set(item)
                            for item in prestart["reservations"]))
        unsigned_prestart = dict(prestart)
        del unsigned_prestart["reportDigest"]
        self.assertEqual(self.api.state.digest(unsigned_prestart), prestart["reportDigest"])
        cli = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / "manage_controls.py"), "inspect-parallel",
             "--project-root", str(self.root), "--execution-id", "feature-one"],
            check=True, capture_output=True, text=True, cwd=self.root,
        )
        self.assertEqual(prestart, json.loads(cli.stdout))
        self.assert_issue(
            lambda: self.api.reserve_parallel_wave(
                self.root, request, preview["batchDigest"], [
                    {"taskId": "implement", "attemptId": "attempt-one"},
                    {"taskId": "third", "attemptId": "third-attempt"},
                ],
            ),
            "E_ORCHESTRATION_RESERVATION",
        )
        stored = self.manager._load(self.root, "feature-one")["revisions"][-1]
        self.assertEqual(2, len(importlib.import_module("execution_state").parallel_reservations(
            stored["events"],
        )))
        self.assertTrue(all(event["schemaVersion"] == 6 for event in stored["events"]
                            if event["type"] == "PARALLEL_ATTEMPT_RESERVED"))
        reservation_schema = json.loads(
            (SCRIPTS.parent / "contracts" / "execution-event-v6.schema.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            {"schemaVersion", "eventId", "binding", "sequence", "occurredAt", "recordedAt",
             "actor", "type", "taskId", "attemptId", "payload"},
            set(reservation_schema["required"]),
        )
        self.assertTrue(all(
            set(event) == set(reservation_schema["required"])
            and set(event["payload"]) == set(reservation_schema["properties"]["payload"]["required"])
            for event in stored["events"] if event["type"] == "PARALLEL_ATTEMPT_RESERVED"
        ))
        resume = self.api.next_parallel_wave(self.root, request, preview["batchDigest"])
        self.assertEqual("resume-required", resume["status"])
        self.assertFalse(resume["dispatch"])
        self.assertTrue(resume["requiresConfirmation"])
        self.assertEqual(
            {("implement", "attempt-one"), ("other", "other-attempt")},
            {(item["taskId"], item["attemptId"]) for item in resume["attempts"]},
        )
        confirmed_resume = self.api.resume_parallel_wave(
            self.root, request, preview["batchDigest"],
            [{"taskId": item["taskId"], "attemptId": item["attemptId"]} for item in resume["attempts"]],
        )
        self.assertEqual("ready", confirmed_resume["status"])
        self.assertTrue(confirmed_resume["dispatch"])
        self.assert_issue(
            lambda: self.api.resume_parallel_wave(
                self.root, request, preview["batchDigest"], [{"taskId": "implement", "attemptId": "attempt-one"}],
            ),
            "E_ORCHESTRATION_RESERVATION",
        )
        self.manager.record_task(self.root, "feature-one", "third", "ready")
        self.assert_issue(
            lambda: self.manager.record_task(
                self.root, "feature-one", "third", "start", "third-attempt",
            ),
            "E_EXECUTION_CONFLICT",
        )
        execution_state = importlib.import_module("execution_state")
        with self.assertRaises(ContractIssue) as legacy_replay:
            execution_state.replay_execution(
                self.plan, stored["events"], stored["receipts"], execution_state.digest(stored["consent"]),
                stored["acceptances"], stored["approvals"],
            )
        self.assertEqual("E_EXECUTION_VERSION", legacy_replay.exception.code)
        peer = copy.deepcopy(self.plan)
        peer["executionId"] = "peer"
        self.manager.import_plan(self.root, peer)
        self.assertTrue(self.manager._other_execution_unresolved(self.root, "peer"))
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)
        self.assertFalse(any(
            self.controls._unknown_native_attempts(self.manager._load(self.root, identifier))
            for identifier in self.manager._record_ids(self.root)
        ))
        envelopes = []
        for task_id, attempt_id in (("implement", "attempt-one"), ("other", "other-attempt")):
            selected = next(item for item in request["tasks"] if item["taskId"] == task_id)["attempts"][0]
            model = {"id": selected["modelId"], "vendor": "synthetic", "family": "test", "version": "1"}
            envelope = self.runtime.prepare_batch(
                self.root, request, preview["batchDigest"], task_id, attempt_id,
                selected["brief"], "developer", model, selected["limits"],
            )
            envelopes.append(envelope)
        for envelope in envelopes:
            self.runtime.start(
                self.root, envelope, execution_state.digest(envelope),
                execution_state.digest(envelope["request"]),
            )
        self.assert_issue(
            lambda: self.api.next_parallel_wave(self.root, request, preview["batchDigest"]),
            "E_ORCHESTRATION_RESERVATION",
        )
        third_attempt = request["tasks"][2]["attempts"][0]
        third_envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "third", "third-attempt",
            third_attempt["brief"], "developer",
            {"id": third_attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
            third_attempt["limits"],
        )
        self.assert_issue(
            lambda: self.runtime.start(
                self.root, third_envelope, execution_state.digest(third_envelope),
                execution_state.digest(third_envelope["request"]),
            ),
            "E_ORCHESTRATION_RESERVATION",
        )
        paths = [self.runtime._store_path(self.root, envelope) for envelope in envelopes]
        self.assertNotEqual(paths[0], paths[1])
        self.assertEqual(["active", "active"], [
            self.runtime.inspect_attempt(self.root, envelope)["status"] for envelope in envelopes
        ])
        manager_record_path = self.manager.execution_path(self.root, "feature-one")
        manager_record_before_inspection = manager_record_path.read_bytes()
        runtime_records_before_inspection = [path.read_bytes() for path in paths]
        inspection = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        self.assertEqual("sdlc-parallel-recovery-inspection", inspection["kind"])
        self.assertFalse(inspection["dispatch"])
        self.assertEqual(
            {("implement", "attempt-one", "started-unknown", "active", "matches"),
             ("other", "other-attempt", "started-unknown", "active", "matches")},
            {
                (item["taskId"], item["attemptId"], item["recoveryStatus"],
                 item["runtimeStatus"], item["runtimeBinding"])
                for item in inspection["reservations"]
            },
        )
        self.assertEqual(manager_record_before_inspection, manager_record_path.read_bytes())
        self.assertEqual(runtime_records_before_inspection, [path.read_bytes() for path in paths])
        self.assertTrue(all(item["runtimeStoreDigest"].startswith("sha256:")
                            for item in inspection["reservations"]))
        mismatched_runtime = json.loads(paths[0].read_text(encoding="utf-8"))
        mismatched_runtime["modelId"] = "model-two"
        paths[0].write_text(json.dumps(mismatched_runtime), encoding="utf-8")
        mismatch_inspection = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        mismatched = next(item for item in mismatch_inspection["reservations"]
                          if item["taskId"] == "implement")
        self.assertEqual("mismatch", mismatched["runtimeBinding"])
        self.assertEqual("runtime-mismatch", mismatched["recoveryStatus"])
        self.assertEqual(manager_record_before_inspection, manager_record_path.read_bytes())
        paths[0].write_text('{"schemaVersion": 99}', encoding="utf-8")
        invalid_inspection = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        invalid = next(item for item in invalid_inspection["reservations"]
                       if item["taskId"] == "implement")
        self.assertEqual("invalid", invalid["runtimeStatus"])
        self.assertEqual("runtime-invalid", invalid["recoveryStatus"])
        self.assertIsNotNone(invalid["runtimeIssueCode"])
        paths[0].write_bytes(runtime_records_before_inspection[0])
        blocked_task = copy.deepcopy(self.manager.inspect_execution(self.root, "feature-one"))
        blocked_task["state"]["tasks"]["implement"]["status"] = "blocked"
        with patch.object(self.manager, "inspect_execution", return_value=blocked_task):
            blocked_inspection = self.controls.inspect_parallel_reservations(self.root, "feature-one")
        blocked_attempt = next(item for item in blocked_inspection["reservations"]
                               if item["taskId"] == "implement")
        self.assertTrue(blocked_attempt["managerStarted"])
        self.assertEqual("manager-blocked", blocked_attempt["recoveryStatus"])
        first_snapshot = self.manager.inspect_execution(self.root, "feature-one")
        second_record = copy.deepcopy(first_snapshot["record"])
        second_record["inspectionProbe"] = True
        with patch.object(self.manager, "inspect_execution", side_effect=[
            first_snapshot, {**first_snapshot, "record": second_record},
        ]):
            self.assert_issue(
                lambda: self.controls.inspect_parallel_reservations(self.root, "feature-one"),
                "E_CONTROLS_STALE_INSPECTION",
            )
        self.assertEqual(
            {"running"}, {
                self.manager.inspect_execution(self.root, "feature-one")["state"]["tasks"][task_id]["status"]
                for task_id in ("implement", "other")
            },
        )
        for task_id, envelope in zip(("implement", "other"), envelopes):
            self.complete_runtime_request(envelope, "synthetic prompt", "synthetic response")
            report = result(self.plan)
            report.update(taskId=task_id, attemptId=envelope["request"]["brief"]["attemptId"])
            report["artifacts"] = []
            report["verification"][0].update(
                command=None, revision=None, result="not-run", summary="not-run",
            )
            self.runtime.receive(self.root, envelope, report)
        final_revision = self.manager._load(self.root, "feature-one")["revisions"][-1]
        self.assertEqual(0, len(execution_state.parallel_reservations(final_revision["events"])))
        digest = self.api.batch_digest(
            request, "sha256:" + "b" * 64, "sha256:" + "c" * 64, "sha256:" + "d" * 64
        )
        changed = copy.deepcopy(request)
        changed["capabilityConstraints"]["registryDigest"] = "sha256:" + "e" * 64
        self.assertNotEqual(digest, self.api.batch_digest(
            changed, "sha256:" + "b" * 64, "sha256:" + "c" * 64, "sha256:" + "d" * 64
        ))
        for mutation in (
            lambda value: value["tasks"][1]["attempts"][0]["brief"].update(allowedActions=["read", "edit"]),
            lambda value: value["tasks"][0]["attempts"][0]["brief"].update(ownership=["src/feature.py"]),
        ):
            invalid = copy.deepcopy(request)
            mutation(invalid)
            self.assert_issue(lambda invalid=invalid: self.api.validate_batch_contract(invalid),
                              "E_ORCHESTRATION_UNSUPPORTED")
        invalid = copy.deepcopy(request)
        invalid["executionMode"] = "parallel-edit"
        self.assert_issue(lambda: self.api.validate_batch_contract(invalid), "E_EXECUTION_ENUM")

    def complete_runtime_request(self, envelope, prompt, response):
        prepared = self.runtime.step(
            self.root, envelope, prompt, prompt_component_bytes(prompt),
        )
        self.runtime.dispatch(self.root, envelope, prepared["requestId"], "dispatched")
        self.runtime.settle(
            self.root, envelope, prepared["requestId"],
            len(response.encode("utf-8")), "completed",
        )

    def failed_batch_for_retry(self, *, exhausted=False, unverified=False, parallel=False):
        import execution_profiles
        import execution_state
        if parallel:
            other = task("other")
            other.update(ownership=[], consumes=[], produces=["other-result"])
            self.plan["tasks"].append(other)
            for planned in self.plan["tasks"]:
                planned["ownership"] = []
                planned["execution"] = {"mode": "parallel", "group": "research"}
        if parallel:
            self.activate_autonomous()
        else:
            self.activate()
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        if exhausted:
            request["tasks"][0]["attempts"].pop()
        if parallel:
            for attempt in request["tasks"][0]["attempts"]:
                attempt["brief"].update(allowedActions=["read", "search"], ownership=[])
                attempt["limits"] = {
                    "maxIterations": 2, "maxToolCalls": 4, "maxInputBytes": 16000,
                    "maxOutputBytes": 16000, "maxWallMs": 18000,
                }
            other_brief = brief(self.plan)
            other_brief.update(taskId="other", attemptId="other-attempt",
                               allowedActions=["read", "search"], ownership=[])
            request["tasks"].append({
                "taskId": "other", "role": "developer",
                "attempts": [{"attemptId": "other-attempt", "modelId": "model-one",
                              "limits": request["tasks"][0]["attempts"][0]["limits"], "brief": other_brief}],
            })
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)
        attempt = request["tasks"][0]["attempts"][0]
        model = {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"}
        envelope = self.runtime.prepare_batch(
            self.root, request, digest, "implement", attempt["attemptId"],
            attempt["brief"], "developer", model, attempt["limits"],
        )
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"]),
        )
        self.complete_runtime_request(envelope, "synthetic prompt", "synthetic response")
        failed = result(self.plan)
        failed["attemptId"] = attempt["attemptId"]
        failed["status"] = "failed"
        if parallel:
            failed["artifacts"] = []
        failed["verification"][0].update(result="failed", command=None, revision=None, summary="failed")
        if unverified:
            failed["verification"][0].update(result="not-run", summary="not-run")
        self.runtime.receive(self.root, envelope, failed)
        return request, digest

    def test_retry_preview_blocks_exhausted_attempts(self):
        request, digest = self.failed_batch_for_retry(exhausted=True)
        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertFalse(decision["eligible"])
        self.assertEqual(["attempts-exhausted"], decision["reasonCodes"])
        self.assertEqual("attempts-exhausted", self.api.next_attempt(self.root, request, digest)["status"])

    def test_retry_preview_blocks_unverified_failure(self):
        request, digest = self.failed_batch_for_retry(unverified=True)
        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertFalse(decision["eligible"])
        self.assertEqual(["not-retryable"], decision["reasonCodes"])
        self.assertEqual("not-retryable", self.api.next_attempt(self.root, request, digest)["status"])

    def test_retry_preview_keeps_parallel_group_serial(self):
        request, digest = self.failed_batch_for_retry(parallel=True)
        decisions = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"]
        self.assertEqual("model-two", decisions[0]["requestedModel"])
        self.assertEqual(["preapproved-retry"], decisions[0]["reasonCodes"])
        self.assertEqual(["parallel-group-blocked"], decisions[1]["reasonCodes"])
        self.assertTrue(all(item["executionMode"] == "serial" for item in decisions))
        advancement = self.api.next_attempt(self.root, request, digest)
        self.assertEqual(("attempt-two", True), (advancement["attemptId"], advancement["dispatch"]))

    def test_retry_rechecks_pause_and_cancellation_under_writer(self):
        for barrier in ("paused", "cancellation-pending"):
            with self.subTest(barrier=barrier), tempfile.TemporaryDirectory() as directory:
                self.root = Path(directory)
                subprocess.run(["git", "init", "-q", str(self.root)], check=True)
                source = self.root / self.plan["sourcePlan"]["path"]
                source.parent.mkdir(parents=True)
                source.write_bytes(b"Approved orchestration fixture\n")
                guidance = self.root / "skills" / "sdlc-testing" / "SKILL.md"
                guidance.parent.mkdir(parents=True)
                guidance.write_text("# Synthetic approved guidance\n", encoding="utf-8")
                owned = self.root / "src" / "feature.py"
                owned.parent.mkdir(parents=True)
                owned.write_text("before\n", encoding="utf-8")
                request, digest = self.failed_batch_for_retry()
                reached = threading.Event()
                resume = threading.Event()
                output = []
                original_open = self.manager.os.open
                worker = None

                def synchronized_open(path, flags, *args, **kwargs):
                    if threading.current_thread() is worker and Path(path) == self.manager.lock_path(self.root):
                        reached.set()
                        if not resume.wait(10):
                            raise TimeoutError("retry writer was not released")
                    return original_open(path, flags, *args, **kwargs)

                def advance():
                    try:
                        output.append(self.api.next_attempt(self.root, request, digest))
                    except Exception as error:
                        output.append(error)

                worker = threading.Thread(target=advance)
                with patch.object(self.manager.os, "open", side_effect=synchronized_open):
                    worker.start()
                    try:
                        self.assertTrue(reached.wait(10), "retry did not reach the writer lock")
                        if barrier == "paused":
                            self.controls.set_pause(self.root, True, "Pause before retry")
                        else:
                            self.controls.request_cancel(
                                self.root, "feature-one", "implement", "Stop before retry",
                            )
                    finally:
                        resume.set()
                        worker.join(10)
                self.assertFalse(worker.is_alive())
                self.assertEqual(1, len(output))
                if isinstance(output[0], Exception):
                    raise output[0]
                self.assertEqual((barrier, False), (output[0]["status"], output[0]["dispatch"]))
                events = self.manager.inspect_execution(self.root, "feature-one")["events"]
                self.assertNotIn("TASK_RETRY_READY", [event["type"] for event in events])

    def test_preview_is_disabled_read_only_and_spend_cap_fails_before_dispatch(self):
        request = batch(self.plan)
        before = set(self.root.rglob("*"))
        self.assert_issue(lambda: self.api.preview_batch(self.root, request), "E_EXECUTION_DISABLED")
        self.assertEqual(before, set(self.root.rglob("*")))

        self.activate()
        request["maxSpendMinor"] = 1
        before = self.manager.inspect_execution(self.root, "feature-one")
        self.assert_issue(lambda: self.api.preview_batch(self.root, request),
                          "E_ORCHESTRATION_SPEND_UNAVAILABLE")
        self.assertEqual(before, self.manager.inspect_execution(self.root, "feature-one"))

    def test_capability_preview_is_read_only_bound_and_blocks_missing_declarations(self):
        import execution_state
        self.activate()
        request = batch(self.plan)
        constraints = {
            "schemaVersion": 2, "kind": "sdlc-model-capability-constraints",
            "registryDigest": "sha256:" + "a" * 64,
            "models": [
                {"id": "model-one", "providerId": "provider-one", "vendor": "vendor-one",
                 "capabilities": ["chat"]},
                {"id": "model-two", "providerId": "provider-two", "vendor": "vendor-two",
                 "capabilities": ["chat", "tool-use"]},
            ],
            "tasks": [{"id": "implement", "requiredCapabilities": ["chat", "tool-use"]}],
        }
        before = self.manager.inspect_execution(self.root, "feature-one")
        controls_before = self.controls.controls_path(self.root).read_bytes()
        preview = self.api.preview_batch_with_capabilities(self.root, request, constraints)
        proposal = preview["schedulingProposal"]
        decision = proposal["decisions"][0]
        self.assertEqual(2, proposal["schemaVersion"])
        self.assertFalse(proposal["dispatch"])
        self.assertEqual(execution_state.digest(constraints), proposal["capabilityConstraintsDigest"])
        self.assertEqual("registry-declared-unverified", proposal["capabilityEvidence"])
        self.assertEqual(constraints["registryDigest"], proposal["registryDigest"])
        self.assertEqual(("provider-one", "vendor-one"), (decision["providerId"], decision["vendor"]))
        self.assertEqual(["tool-use"], decision["missingCapabilities"])
        self.assertFalse(decision["eligible"])
        self.assertEqual(["capability-declaration-missing"], decision["reasonCodes"])
        self.assertEqual(preview, self.api.preview_batch_with_capabilities(self.root, request, constraints))
        constraints["models"][0]["capabilities"].append("tool-use")
        changed = self.api.preview_batch_with_capabilities(self.root, request, constraints)
        self.assertTrue(changed["schedulingProposal"]["decisions"][0]["eligible"])
        self.assertNotEqual(proposal["capabilityConstraintsDigest"],
                            changed["schedulingProposal"]["capabilityConstraintsDigest"])
        self.assertEqual(preview["batchDigest"], changed["batchDigest"])
        self.assertEqual(before, self.manager.inspect_execution(self.root, "feature-one"))
        self.assertEqual(controls_before, self.controls.controls_path(self.root).read_bytes())
        self.assertEqual(1, self.api.preview_batch(self.root, request)["schedulingProposal"]["schemaVersion"])

    def test_capability_preview_rejects_missing_or_malformed_declarations(self):
        self.activate()
        request = batch(self.plan)
        constraints = {
            "schemaVersion": 1, "kind": "sdlc-model-capability-constraints",
            "models": [{"id": "model-one", "capabilities": ["chat"]},
                       {"id": "model-two", "capabilities": ["chat"]}],
            "tasks": [{"id": "implement", "requiredCapabilities": ["chat"]}],
        }
        variants = [
            (None, "E_SCHEMA_TYPE"),
            ({**constraints, "models": constraints["models"][:1]}, "E_ROUTING_CAPABILITY"),
            ({**constraints, "tasks": []}, "E_ROUTING_CAPABILITY"),
            ({**constraints, "models": constraints["models"] + [constraints["models"][0]]},
             "E_ROUTING_DUPLICATE"),
            ({**constraints, "tasks": [{"id": "implement", "requiredCapabilities": ["workspace-edit"]}]},
             "E_EXECUTION_ENUM"),
            ({**constraints, "extra": True}, "E_SCHEMA_UNKNOWN"),
        ]
        for value, code in variants:
            with self.subTest(value=value):
                self.assert_issue(lambda: self.api.preview_batch_with_capabilities(self.root, request, value), code)

    def test_capability_preview_uses_next_retry_model(self):
        request, _ = self.failed_batch_for_retry()
        constraints = {
            "schemaVersion": 1, "kind": "sdlc-model-capability-constraints",
            "models": [{"id": "model-one", "capabilities": ["chat"]},
                       {"id": "model-two", "capabilities": ["chat", "tool-use"]}],
            "tasks": [{"id": "implement", "requiredCapabilities": ["tool-use"]}],
        }
        proposal = self.api.preview_batch_with_capabilities(self.root, request, constraints)["schedulingProposal"]
        self.assertEqual("operator-supplied-unverified", proposal["capabilityEvidence"])
        self.assertEqual("model-two", proposal["decisions"][0]["requestedModel"])
        self.assertTrue(proposal["decisions"][0]["eligible"])
        self.assertEqual([], proposal["decisions"][0]["missingCapabilities"])
        constraints["models"][1]["capabilities"].remove("tool-use")
        decision = self.api.preview_batch_with_capabilities(
            self.root, request, constraints,
        )["schedulingProposal"]["decisions"][0]
        self.assertFalse(decision["eligible"])
        self.assertEqual(["capability-declaration-missing"], decision["reasonCodes"])

    def test_capability_preview_does_not_group_blocked_task_in_parallel_wave(self):
        self.plan["tasks"] = [task("research-one"), task("research-two")]
        for planned in self.plan["tasks"]:
            planned.update(execution={"mode": "parallel", "group": "research"},
                           ownership=[], consumes=[], produces=[planned["id"] + "-result"])
        self.activate()
        entries = []
        for planned in self.plan["tasks"]:
            attempt_id = "attempt-" + planned["id"]
            task_brief = brief(self.plan)
            task_brief.update(taskId=planned["id"], attemptId=attempt_id,
                              allowedActions=["read", "search"], ownership=[])
            entries.append({"taskId": planned["id"], "role": "developer", "attempts": [{
                "attemptId": attempt_id, "modelId": "model-one",
                "limits": ATTEMPT_LIMITS, "brief": task_brief,
            }]})
        constraints = {
            "schemaVersion": 1, "kind": "sdlc-model-capability-constraints",
            "models": [{"id": "model-one", "capabilities": ["chat"]}],
            "tasks": [{"id": "research-one", "requiredCapabilities": ["chat"]},
                      {"id": "research-two", "requiredCapabilities": ["tool-use"]}],
        }
        decisions = self.api.preview_batch_with_capabilities(
            self.root, batch(self.plan, tasks=entries), constraints,
        )["schedulingProposal"]["decisions"]
        self.assertEqual(("serial", ["parallel-group-blocked"]),
                         (decisions[0]["executionMode"], decisions[0]["reasonCodes"]))
        self.assertEqual(("blocked", ["capability-declaration-missing"]),
                         (decisions[1]["executionMode"], decisions[1]["reasonCodes"]))

    def test_capability_preview_fixed_cli_accepts_explicit_input(self):
        self.activate()
        request = batch(self.plan)
        constraints = {
            "schemaVersion": 1, "kind": "sdlc-model-capability-constraints",
            "models": [{"id": "model-one", "capabilities": ["chat"]},
                       {"id": "model-two", "capabilities": ["chat"]}],
            "tasks": [{"id": "implement", "requiredCapabilities": ["chat"]}],
        }
        command = [sys.executable, "-I", "-S", str(SCRIPTS / "manage_runtime.py"),
                   "preview_batch_capabilities", "--project-root", str(self.root)]
        result = subprocess.run(command, input=json.dumps({
            "batch": request, "capabilities": constraints,
        }), text=True, capture_output=True, check=True)
        preview = json.loads(result.stdout)
        self.assertEqual(2, preview["schedulingProposal"]["schemaVersion"])
        self.assertEqual("operator-supplied-unverified",
                         preview["schedulingProposal"]["capabilityEvidence"])
        self.assertEqual("not-started", preview["dispatch"])
        bad = subprocess.run(command, input=json.dumps({
            "batch": request, "capabilities": None,
        }), text=True, capture_output=True)
        self.assertNotEqual(0, bad.returncode)
        self.assertEqual("", bad.stdout)
        self.assertIn("E_SCHEMA_TYPE", bad.stderr)

    def test_schedule_preview_proposes_deterministic_read_only_pairs_without_dispatch(self):
        self.plan["tasks"] = [task("research-one"), task("research-two")]
        for planned in self.plan["tasks"]:
            planned["execution"] = {"mode": "parallel", "group": "research"}
            planned["ownership"] = []
            planned["consumes"] = []
            planned["produces"] = [planned["id"] + "-result"]
        self.activate()

        entries = []
        for planned in self.plan["tasks"]:
            attempt_id = "attempt-" + planned["id"]
            task_brief = brief(self.plan)
            task_brief.update({
                "taskId": planned["id"], "attemptId": attempt_id,
                "allowedActions": ["read", "search"], "ownership": [],
            })
            entries.append({
                "taskId": planned["id"], "role": "developer",
                "attempts": [{
                    "attemptId": attempt_id, "modelId": "model-one",
                    "limits": ATTEMPT_LIMITS, "brief": task_brief,
                }],
            })

        request = batch(self.plan, tasks=entries)
        before = self.manager.inspect_execution(self.root, "feature-one")
        controls_path = self.controls.controls_path(self.root)
        controls_before = controls_path.read_bytes()
        first = self.api.preview_batch(self.root, request)["schedulingProposal"]
        second = self.api.preview_batch(self.root, request)["schedulingProposal"]

        self.assertEqual(first, second)
        self.assertEqual(before, self.manager.inspect_execution(self.root, "feature-one"))
        self.assertEqual(controls_before, controls_path.read_bytes())
        self.assertEqual(1, first["schemaVersion"])
        self.assertEqual("proposal-only", first["mode"])
        self.assertFalse(first["dispatch"])
        self.assertEqual(2, first["maxConcurrentWorkers"])
        self.assertEqual(
            [("research-one", True, "parallel", 0), ("research-two", True, "parallel", 0)],
            [(item["taskId"], item["eligible"], item["executionMode"], item["wave"])
             for item in first["decisions"]],
        )
        self.assertEqual("not-approved", first["decisions"][0]["approvalState"])
        self.assertTrue(first["decisions"][0]["requiresApproval"])
        self.assertEqual({
            "batch": LIMITS,
            "attempts": [{"attemptId": "attempt-research-one", "limits": ATTEMPT_LIMITS}],
        }, first["decisions"][0]["resourceLimits"])
        self.assertTrue(all(item["requiresApproval"] for item in first["decisions"]))
        self.assertTrue(all(item["requestedModel"] == "model-one" for item in first["decisions"]))
        self.api.approve_batch(self.root, request, self.api.preview_batch(
            self.root, request,
        )["batchDigest"])
        approved = self.api.preview_batch(self.root, request)["schedulingProposal"]
        self.assertTrue(all(item["approvalState"] == "approved" for item in approved["decisions"]))
        self.assertFalse(any(item["requiresApproval"] for item in approved["decisions"]))

    def test_schedule_preview_keeps_parallel_edits_serial_without_qualified_isolation(self):
        self.plan["tasks"] = [task("edit-one"), task("edit-two")]
        for index, planned in enumerate(self.plan["tasks"]):
            planned["execution"] = {"mode": "parallel", "group": "edits"}
            planned["ownership"] = [f"src/file-{index}.py"]
            planned["consumes"] = []
            planned["produces"] = [planned["id"] + "-result"]
        self.activate()

        entries = []
        for index, planned in enumerate(self.plan["tasks"]):
            attempt_id = "attempt-" + planned["id"]
            task_brief = brief(self.plan)
            task_brief.update({
                "taskId": planned["id"], "attemptId": attempt_id,
                "allowedActions": ["read", "search", "edit"],
                "ownership": planned["ownership"],
            })
            entries.append({
                "taskId": planned["id"], "role": "developer",
                "attempts": [{
                    "attemptId": attempt_id, "modelId": "model-one",
                    "limits": ATTEMPT_LIMITS, "brief": task_brief,
                }],
            })

        proposal = self.api.preview_batch(
            self.root, batch(self.plan, tasks=entries),
        )["schedulingProposal"]

        self.assertTrue(all(item["eligible"] for item in proposal["decisions"]))
        self.assertEqual(["serial", "serial"],
                         [item["executionMode"] for item in proposal["decisions"]])
        self.assertEqual(["claimed", "claimed"],
                         [item["ownershipState"] for item in proposal["decisions"]])
        self.assertEqual([["isolation-unqualified"]] * 2,
                         [item["reasonCodes"] for item in proposal["decisions"]])

    def test_schedule_preview_never_proposes_more_than_two_workers(self):
        self.plan["tasks"] = [task(f"read-{index}") for index in range(3)]
        for planned in self.plan["tasks"]:
            planned["execution"] = {"mode": "parallel", "group": "research"}
            planned["ownership"] = []
            planned["consumes"] = []
            planned["produces"] = [planned["id"] + "-result"]
        self.activate()

        limits = {
            "maxIterations": 2, "maxToolCalls": 2, "maxInputBytes": 1000,
            "maxOutputBytes": 1000, "maxWallMs": 10000,
        }
        entries = []
        for planned in self.plan["tasks"]:
            attempt_id = "attempt-" + planned["id"]
            task_brief = brief(self.plan)
            task_brief.update({
                "taskId": planned["id"], "attemptId": attempt_id,
                "allowedActions": ["read", "search"], "ownership": [],
            })
            entries.append({
                "taskId": planned["id"], "role": "developer",
                "attempts": [{
                    "attemptId": attempt_id, "modelId": "model-one",
                    "limits": limits, "brief": task_brief,
                }],
            })

        proposal = self.api.preview_batch(
            self.root, batch(self.plan, tasks=entries),
        )["schedulingProposal"]

        self.assertEqual(2, sum(item["executionMode"] == "parallel"
                                for item in proposal["decisions"]))
        self.assertEqual(1, proposal["decisions"][2]["wave"])
        self.assertEqual(["concurrency-limit"], proposal["decisions"][2]["reasonCodes"])

    def test_schedule_preview_blocks_unaccepted_prerequisites(self):
        self.plan["tasks"] = [task("parent"), task("child")]
        self.plan["tasks"][0]["ownership"] = []
        self.plan["tasks"][0]["consumes"] = []
        self.plan["tasks"][0]["produces"] = ["parent-result"]
        self.plan["tasks"][1]["ownership"] = []
        self.plan["tasks"][1]["prerequisites"] = ["parent"]
        self.plan["tasks"][1]["consumes"] = ["parent-result"]
        self.plan["tasks"][1]["produces"] = ["child-result"]
        self.activate()

        entries = []
        for planned in self.plan["tasks"]:
            attempt_id = "attempt-" + planned["id"]
            task_brief = brief(self.plan)
            task_brief.update({
                "taskId": planned["id"], "attemptId": attempt_id,
                "allowedActions": ["read", "search"], "ownership": [],
            })
            entries.append({
                "taskId": planned["id"], "role": "developer",
                "attempts": [{
                    "attemptId": attempt_id, "modelId": "model-one",
                    "limits": {
                        "maxIterations": 2, "maxToolCalls": 2, "maxInputBytes": 1000,
                        "maxOutputBytes": 1000, "maxWallMs": 10000,
                    },
                    "brief": task_brief,
                }],
            })

        proposal = self.api.preview_batch(
            self.root, batch(self.plan, tasks=entries),
        )["schedulingProposal"]

        self.assertTrue(proposal["decisions"][0]["eligible"])
        self.assertFalse(proposal["decisions"][1]["eligible"])
        self.assertEqual("blocked", proposal["decisions"][1]["executionMode"])
        self.assertEqual(["prerequisite-unaccepted"], proposal["decisions"][1]["reasonCodes"])

    def test_schedule_preview_blocks_tasks_with_unknown_inflight_work(self):
        self.activate()
        import execution_profiles
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        attempt = request["tasks"][0]["attempts"][0]
        import execution_state
        envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "implement", attempt["attemptId"],
            attempt["brief"], "developer",
            {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
            attempt["limits"],
        )
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope),
            execution_state.digest(envelope["request"]),
        )

        proposal = self.api.preview_batch(self.root, request)["schedulingProposal"]

        decision = proposal["decisions"][0]
        self.assertFalse(decision["eligible"])
        self.assertEqual("blocked", decision["executionMode"])
        self.assertEqual(["unknown-outcome"], decision["reasonCodes"])
        self.assertEqual("approved", decision["approvalState"])

    def test_schedule_preview_blocks_for_pending_cancellation_in_another_execution(self):
        self.activate()
        request = batch(self.plan)
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)

        peer = copy.deepcopy(self.plan)
        peer["executionId"] = "peer"
        self.manager.import_plan(self.root, peer)
        current = self.manager.inspect_execution(self.root, "peer")
        self.manager.approve_plan(self.root, "peer", current["planDigest"], current["policyDigest"])
        controls = self.controls.inspect_controls(self.root)
        self.controls.approve_controls(
            self.root, "peer", current["planDigest"], current["policyDigest"], controls["controlsDigest"],
        )
        self.manager.record_task(self.root, "peer", "implement", "ready")
        self.manager.record_task(self.root, "peer", "implement", "start", "peer-attempt")
        self.controls.request_cancel(self.root, "peer", "implement", "Stop requested")
        self.manager.record_task(self.root, "peer", "implement", "cancel", reason="Manual work stopped")

        before = self.manager.inspect_execution(self.root, "feature-one")
        controls_before = self.controls.controls_path(self.root).read_bytes()
        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertFalse(decision["eligible"])
        self.assertEqual("blocked", decision["executionMode"])
        self.assertEqual(["cancellation-pending"], decision["reasonCodes"])
        advancement = self.api.next_attempt(self.root, request, digest)
        self.assertFalse(advancement["dispatch"])
        self.assertEqual("cancellation-pending", advancement["status"])
        self.assertEqual(before, self.manager.inspect_execution(self.root, "feature-one"))
        self.assertEqual(controls_before, self.controls.controls_path(self.root).read_bytes())

        self.controls.resolve_manual_cancel(self.root, "peer", "implement", "Manual stop verified")
        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertTrue(decision["eligible"])
        self.assertNotIn("cancellation-pending", decision["reasonCodes"])

    def test_schedule_preview_blocks_unresolved_work_in_another_execution(self):
        self.activate_autonomous()
        request = batch(self.plan)
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)
        self.manager.record_task(self.root, "feature-one", "implement", "ready")

        peer = copy.deepcopy(self.plan)
        peer["executionId"] = "peer"
        self.manager.import_plan(self.root, peer)
        current = self.manager.inspect_execution(self.root, "peer")
        self.manager.approve_plan(self.root, "peer", current["planDigest"], current["policyDigest"])
        controls = self.controls.inspect_controls(self.root)
        self.controls.approve_controls(
            self.root, "peer", current["planDigest"], current["policyDigest"], controls["controlsDigest"],
        )
        self.manager.record_task(self.root, "peer", "implement", "ready")
        self.manager.record_task(self.root, "peer", "implement", "start", "peer-attempt")

        for state in ("running", "blocked"):
            with self.subTest(state=state):
                if state == "blocked":
                    self.manager.record_task(self.root, "peer", "implement", "block", reason="Waiting")
                before = self.manager.inspect_execution(self.root, "feature-one")
                controls_before = self.controls.controls_path(self.root).read_bytes()
                decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
                self.assertFalse(decision["eligible"])
                self.assertEqual("blocked", decision["executionMode"])
                self.assertEqual(["other-execution-unresolved"], decision["reasonCodes"])
                advancement = self.api.next_attempt(self.root, request, digest)
                self.assertFalse(advancement["dispatch"])
                self.assertEqual("other-execution-unresolved", advancement["status"])
                self.assert_issue(
                    lambda: self.manager.record_task(self.root, "feature-one", "implement", "start", "attempt-one"),
                    "E_EXECUTION_CONFLICT",
                )
                self.assertEqual(before, self.manager.inspect_execution(self.root, "feature-one"))
                self.assertEqual(controls_before, self.controls.controls_path(self.root).read_bytes())

        self.manager.record_task(self.root, "peer", "implement", "unblock", reason="Ready to stop")
        peer_brief = brief(peer)
        peer_result = result(peer)
        peer_brief["attemptId"] = peer_result["attemptId"] = "peer-attempt"
        self.manager.receive_result(self.root, "peer", "peer-result", peer_brief, peer_result)
        self.assertEqual("reported", self.manager.inspect_execution(self.root, "peer")["state"]["tasks"][
            "implement"]["status"])
        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertFalse(decision["eligible"])
        self.assertEqual(["other-execution-unresolved"], decision["reasonCodes"])
        self.assertFalse(self.api.next_attempt(self.root, request, digest)["dispatch"])
        self.manager.record_task(self.root, "peer", "implement", "reject", "peer-attempt", "Review failed")
        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertTrue(decision["eligible"])
        self.assertNotIn("other-execution-unresolved", decision["reasonCodes"])
        self.assertTrue(self.api.next_attempt(self.root, request, digest)["dispatch"])

    def test_schedule_preview_blocks_other_active_task_in_autonomous_execution(self):
        other = task("other")
        other["ownership"] = []
        other["consumes"] = []
        other["produces"] = ["other-result"]
        self.plan["tasks"].append(other)
        self.activate_autonomous()
        other_brief = brief(self.plan)
        other_brief.update({
            "taskId": "other", "attemptId": "other-attempt",
            "allowedActions": ["read", "search"], "ownership": [],
        })
        request = batch(self.plan, tasks=[{
            "taskId": "other", "role": "developer",
            "attempts": [{
                "attemptId": "other-attempt", "modelId": "model-one",
                "limits": ATTEMPT_LIMITS, "brief": other_brief,
            }],
        }])
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)
        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.manager.record_task(self.root, "feature-one", "implement", "start", "first-attempt")

        for state in ("running", "blocked"):
            with self.subTest(state=state):
                if state == "blocked":
                    self.manager.record_task(self.root, "feature-one", "implement", "block", reason="Waiting")
                decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
                self.assertFalse(decision["eligible"])
                self.assertEqual("blocked", decision["executionMode"])
                self.assertEqual(["other-task-unresolved"], decision["reasonCodes"])
                self.assertEqual("unknown-barrier", self.api.next_attempt(self.root, request, digest)["status"])

    def test_batch_preview_and_advancement_block_other_unresolved_task(self):
        other = task("other")
        other.update(ownership=[], consumes=[], produces=["other-result"])
        self.plan["tasks"].append(other)
        self.activate()
        other_brief = brief(self.plan)
        other_brief.update(taskId="other", attemptId="other-attempt",
                           allowedActions=["read", "search"], ownership=[])
        request = batch(self.plan, tasks=[{
            "taskId": "other", "role": "developer",
            "attempts": [{"attemptId": "other-attempt", "modelId": "model-one",
                          "limits": ATTEMPT_LIMITS, "brief": other_brief}],
        }])
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)
        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.manager.record_task(self.root, "feature-one", "implement", "start", "first-attempt")

        for status in ("running", "blocked", "reported"):
            with self.subTest(status=status):
                if status == "blocked":
                    self.manager.record_task(self.root, "feature-one", "implement", "block", reason="Waiting")
                elif status == "reported":
                    self.manager.record_task(self.root, "feature-one", "implement", "unblock", reason="Resumed")
                    first_brief, first_result = brief(self.plan), result(self.plan)
                    first_brief["attemptId"] = first_result["attemptId"] = "first-attempt"
                    self.manager.receive_result(self.root, "feature-one", "first-result", first_brief, first_result)
                decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
                self.assertFalse(decision["eligible"])
                self.assertEqual(["other-task-unresolved"], decision["reasonCodes"])
                advancement = self.api.next_attempt(self.root, request, digest)
                self.assertFalse(advancement["dispatch"])
                self.assertEqual("unknown-barrier", advancement["status"])

    def test_rejected_batch_start_does_not_create_active_runtime(self):
        import execution_profiles
        import execution_state
        other = task("other")
        other.update(ownership=[], consumes=[], produces=["other-result"])
        self.plan["tasks"].append(other)
        self.activate()
        execution_profiles.install_profiles(self.root, dry_run=False)
        other_brief = brief(self.plan)
        other_brief.update(taskId="other", attemptId="other-attempt",
                           allowedActions=["read", "search"], ownership=[])
        request = batch(self.plan, tasks=[{
            "taskId": "other", "role": "developer",
            "attempts": [{"attemptId": "other-attempt", "modelId": "model-one",
                          "limits": ATTEMPT_LIMITS, "brief": other_brief}],
        }])
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)
        model = {"id": "model-one", "vendor": "synthetic", "family": "test", "version": "1"}
        envelope = self.runtime.prepare_batch(
            self.root, request, digest, "other", "other-attempt", other_brief,
            "developer", model, ATTEMPT_LIMITS,
        )
        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.manager.record_task(self.root, "feature-one", "implement", "start", "first-attempt")
        before = self.manager.inspect_execution(self.root, "feature-one")
        self.assert_issue(
            lambda: self.runtime.start(
                self.root, envelope, execution_state.digest(envelope),
                execution_state.digest(envelope["request"]),
            ), "E_EXECUTION_CONFLICT",
        )
        self.assertEqual(before, self.manager.inspect_execution(self.root, "feature-one"))
        self.assertFalse((self.root / ".git" / "sdlc" / "bounded-runtime.json").exists())

    def test_completed_batch_still_reports_complete_when_peer_work_is_unresolved(self):
        self.activate_autonomous()
        request = batch(self.plan)
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)
        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.manager.record_task(self.root, "feature-one", "implement", "start", "attempt-one")
        self.manager.receive_result(self.root, "feature-one", "result-one", brief(self.plan), result(self.plan))
        self.manager.accept_task(self.root, "feature-one", {
            "schemaVersion": 1, "taskId": "implement", "attemptId": "attempt-one",
            "resultId": "result-one", "acceptanceCriteria": ["AC-1"],
            "revision": "baseline", "command": "python -m unittest",
            "summary": "Independent controller checked the evidence",
        })

        peer = copy.deepcopy(self.plan)
        peer["executionId"] = "peer"
        self.manager.import_plan(self.root, peer)
        current = self.manager.inspect_execution(self.root, "peer")
        self.manager.approve_plan(self.root, "peer", current["planDigest"], current["policyDigest"])
        controls = self.controls.inspect_controls(self.root)
        self.controls.approve_controls(
            self.root, "peer", current["planDigest"], current["policyDigest"], controls["controlsDigest"],
        )
        self.manager.record_task(self.root, "peer", "implement", "ready")
        self.manager.record_task(self.root, "peer", "implement", "start", "peer-attempt")

        advancement = self.api.next_attempt(self.root, request, digest)
        self.assertFalse(advancement["dispatch"])
        self.assertEqual("complete", advancement["status"])

    def test_batch_advancement_blocks_when_project_is_paused(self):
        self.activate()
        request = batch(self.plan)
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)
        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.controls.set_pause(self.root, True, "Paused by operator")
        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertFalse(decision["eligible"])
        advancement = self.api.next_attempt(self.root, request, digest)
        self.assertFalse(advancement["dispatch"])
        self.assertEqual("paused", advancement["status"])
        self.controls.set_pause(self.root, False, "Resumed by operator")
        self.assertTrue(self.api.next_attempt(self.root, request, digest)["dispatch"])

    def test_batch_blocks_unconfirmed_native_attempt_in_an_earlier_revision(self):
        import execution_profiles
        import execution_state
        import native_execution
        from tests.test_native_execution import HOST

        self.manager.configure_policy(self.root, policy())
        self.manager.import_plan(self.root, self.plan)
        current = self.manager.inspect_execution(self.root, "feature-one")
        self.manager.approve_plan(self.root, "feature-one", current["planDigest"], current["policyDigest"])
        execution_profiles.install_profiles(self.root, dry_run=False)
        native_brief = brief(self.plan)
        native_brief["guidance"] = []
        native_request = native_execution.prepare_request(
            self.root, "feature-one", native_brief, "developer", HOST,
        )
        native_execution.start_request(self.root, native_request, execution_state.digest(native_request))
        self.manager.record_task(self.root, "feature-one", "implement", "cancel", reason="Legacy manual stop")

        self.plan = copy.deepcopy(self.plan)
        self.plan["revision"] += 1
        self.manager.import_plan(self.root, self.plan)
        current = self.manager.inspect_execution(self.root, "feature-one")
        self.manager.approve_plan(self.root, "feature-one", current["planDigest"], current["policyDigest"])
        self.controls.configure_controls(self.root, batch_controls_policy())
        controls = self.controls.inspect_controls(self.root)
        self.controls.approve_controls(
            self.root, "feature-one", current["planDigest"], current["policyDigest"], controls["controlsDigest"],
        )
        request = batch(self.plan)
        for index, attempt in enumerate(request["tasks"][0]["attempts"]):
            attempt["attemptId"] = attempt["brief"]["attemptId"] = f"new-attempt-{index}"
        digest = self.api.preview_batch(self.root, request)["batchDigest"]
        self.api.approve_batch(self.root, request, digest)
        self.manager.record_task(self.root, "feature-one", "implement", "ready")

        before = self.manager.inspect_execution(self.root, "feature-one")
        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertFalse(decision["eligible"])
        self.assertEqual(["unconfirmed-native-work"], decision["reasonCodes"])
        advancement = self.api.next_attempt(self.root, request, digest)
        self.assertFalse(advancement["dispatch"])
        self.assertEqual("unconfirmed-native-work", advancement["status"])
        self.assert_issue(
            lambda: self.manager.record_task(self.root, "feature-one", "implement", "start", "new-attempt-0"),
            "E_CONTROLS_CANCELLATION",
        )
        self.assertEqual(before, self.manager.inspect_execution(self.root, "feature-one"))

    def fill_waiting_history(self, event_count):
        with self.manager._transaction(self.root, "feature-one") as (_, _, revision):
            while len(revision["events"]) < event_count:
                self.manager._append(revision, "TASK_BLOCKED", "implement", payload={"reason": "Fixture barrier"})
                self.manager._append(revision, "TASK_UNBLOCKED", "implement")

    def test_batch_admission_rejects_valid_near_capacity_history_before_dispatch(self):
        self.activate()
        request = batch(self.plan)
        request["tasks"][0]["attempts"] = request["tasks"][0]["attempts"][:1]
        self.fill_waiting_history(250)
        before = self.manager.execution_path(self.root, "feature-one").read_bytes()
        self.assert_issue(lambda: self.api.preview_batch(self.root, request), "E_ORCHESTRATION_CAPACITY")
        self.assertEqual(before, self.manager.execution_path(self.root, "feature-one").read_bytes())

    def test_start_rechecks_capacity_after_approval_without_writing_runtime(self):
        self.activate()
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        request["tasks"][0]["attempts"] = request["tasks"][0]["attempts"][:1]
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        attempt = request["tasks"][0]["attempts"][0]
        envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "implement", attempt["attemptId"],
            attempt["brief"], "developer",
            {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
            attempt["limits"],
        )
        self.fill_waiting_history(250)
        before = self.manager.execution_path(self.root, "feature-one").read_bytes()
        self.assert_issue(lambda: self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
        ), "E_ORCHESTRATION_CAPACITY")
        self.assertEqual(before, self.manager.execution_path(self.root, "feature-one").read_bytes())
        self.assertFalse((self.root / ".git" / "sdlc" / "bounded-runtime.json").exists())

    def test_inflight_batch_reserves_receipt_accounting_and_judgment_capacity(self):
        self.activate()
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        request["tasks"][0]["attempts"] = request["tasks"][0]["attempts"][:1]
        self.fill_waiting_history(248)
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        attempt = request["tasks"][0]["attempts"][0]
        envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "implement", attempt["attemptId"],
            attempt["brief"], "developer",
            {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
            attempt["limits"],
        )
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
        )
        self.assert_issue(lambda: self.manager.record_task(
            self.root, "feature-one", "implement", "progress", attempt["attemptId"], "Extra progress"
        ), "E_ORCHESTRATION_CAPACITY")
        self.complete_runtime_request(envelope, "synthetic prompt", "synthetic response")
        failed = result(self.plan)
        failed["status"] = "failed"
        failed["verification"][0].update(result="failed", command=None, revision=None, summary="failed")
        self.runtime.receive(self.root, envelope, failed)
        self.assertEqual(255, len(self.manager.inspect_execution(self.root, "feature-one")["events"]))
        self.manager.record_task(
            self.root, "feature-one", "implement", "reject", attempt["attemptId"], "Independent rejection"
        )
        self.assertEqual(256, len(self.manager.inspect_execution(self.root, "feature-one")["events"]))

    def test_interrupted_batch_attempt_has_exact_unknown_accounting_without_receipt(self):
        self.activate()
        current = self.manager.inspect_execution(self.root, "feature-one")
        self.manager.update_context(
            self.root, "feature-one", "shared", None, "Approved context",
            current["planDigest"], current["context"]["revision"],
        )
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        request["tasks"][0]["attempts"] = request["tasks"][0]["attempts"][:1]
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        attempt = request["tasks"][0]["attempts"][0]
        envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "implement", attempt["attemptId"],
            attempt["brief"], "developer",
            {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
            attempt["limits"],
        )
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
        )
        prepared = self.runtime.step(
            self.root, envelope, "synthetic prompt", prompt_component_bytes("synthetic prompt"),
        )
        self.runtime.dispatch(self.root, envelope, prepared["requestId"], "dispatched")
        store = self.runtime.inspect(self.root)
        store["startedNs"] = 0
        self.manager._write(self.root, self.runtime._store_path(self.root), store)
        self.runtime.stop(self.root, envelope)

        inspected = self.manager.inspect_execution(self.root, "feature-one")
        unknown = [event for event in inspected["events"]
                   if event["type"] == "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN"]
        self.assertEqual(1, len(unknown))
        event = unknown[0]
        self.assertEqual(5, event["schemaVersion"])
        schema = json.loads((SCRIPTS.parent / "contracts" / "execution-event-v5.schema.json").read_text(
            encoding="utf-8"))
        self.assertEqual(schema["properties"]["schemaVersion"]["const"], event["schemaVersion"])
        record_schema = json.loads((SCRIPTS.parent / "contracts" /
            f"execution-record-v{inspected['record']['schemaVersion']}.schema.json").read_text(
                encoding="utf-8"))
        event_schemas = record_schema["properties"]["revisions"]["items"]["properties"]["events"]["items"]["oneOf"]
        self.assertIn(
            {"$ref": f"urn:sdlc:execution-event:{event['schemaVersion']}"},
            event_schemas,
        )
        self.assertEqual("attempt-one", event["attemptId"])
        self.assertEqual("review-batch", event["payload"]["batchId"])
        self.assertEqual(preview["batchDigest"], event["payload"]["batchDigest"])
        self.assertEqual(1, event["payload"]["modelCalls"])
        self.assertEqual(1, event["payload"]["requestAccounting"]["dispatched"])
        self.assertGreater(event["payload"]["elapsedMs"], attempt["limits"]["maxWallMs"])
        self.assertNotIn("resultId", event["payload"])
        self.assertEqual({}, inspected["record"]["revisions"][-1]["receipts"])
        self.assertEqual("unknown-barrier", self.api.next_attempt(
            self.root, request, preview["batchDigest"],
        )["status"])

    def test_unknown_accounting_survives_pause_and_records_observed_output_overshoot(self):
        self.activate()
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        attempt = request["tasks"][0]["attempts"][0]
        envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "implement", attempt["attemptId"],
            attempt["brief"], "developer",
            {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
            attempt["limits"],
        )
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
        )
        prepared = self.runtime.step(
            self.root, envelope, "prompt", prompt_component_bytes("prompt"),
        )
        self.controls.set_pause(self.root, True, "Stop further work")
        self.controls.configure_controls(self.root, batch_controls_policy())
        self.assertEqual({}, self.controls.inspect_controls(self.root)["store"]["batchApprovals"])
        self.runtime.dispatch(self.root, envelope, prepared["requestId"], "dispatched")
        observed = attempt["limits"]["maxOutputBytes"] + 7
        self.runtime.settle(self.root, envelope, prepared["requestId"], observed, "unknown")
        self.runtime.stop(self.root, envelope)
        inspected = self.manager.inspect_execution(self.root, "feature-one")
        events = [event for event in inspected["events"]
                  if event["type"] == "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN"]
        self.assertEqual(1, len(events))
        self.assertEqual(preview["batchDigest"], events[0]["payload"]["batchDigest"])
        self.assertEqual(observed, events[0]["payload"]["outputBytes"])
        self.assertNotIn("resultId", events[0]["payload"])
        self.assertEqual({}, inspected["record"]["revisions"][-1]["receipts"])
        self.assert_issue(
            lambda: self.runtime.step(self.root, envelope, "prompt", prompt_component_bytes("prompt")),
            "E_RUNTIME_CONTROLS",
        )

    def test_pending_retry_reserves_capacity_until_real_second_start(self):
        other = task("other")
        other.update(ownership=["src/other.py"], produces=["other-output"])
        self.plan["tasks"].append(other)
        self.activate()
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        self.fill_waiting_history(240)
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])

        def prepare(attempt):
            return self.runtime.prepare_batch(
                self.root, request, preview["batchDigest"], "implement", attempt["attemptId"],
                attempt["brief"], "developer",
                {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
                attempt["limits"],
            )

        envelope = prepare(request["tasks"][0]["attempts"][0])
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
        )
        self.complete_runtime_request(envelope, "synthetic prompt", "synthetic response")
        failed = result(self.plan)
        failed["status"] = "failed"
        failed["verification"][0].update(result="failed", command=None, revision=None, summary="failed")
        self.runtime.receive(self.root, envelope, failed)
        self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(248, len(self.manager.inspect_execution(self.root, "feature-one")["events"]))
        self.assert_issue(lambda: self.manager.record_task(
            self.root, "feature-one", "other", "block", reason="Unrelated waiting task"
        ), "E_ORCHESTRATION_CAPACITY")
        envelope = prepare(request["tasks"][0]["attempts"][1])
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
        )
        self.complete_runtime_request(envelope, "synthetic retry prompt", "synthetic retry response")
        failed["attemptId"] = "attempt-two"
        self.runtime.receive(self.root, envelope, failed)
        self.manager.record_task(
            self.root, "feature-one", "implement", "reject", "attempt-two", "Independent rejection"
        )
        inspected = self.manager.inspect_execution(self.root, "feature-one")
        self.assertEqual(255, len(inspected["events"]))
        self.assertEqual("failed", inspected["state"]["tasks"]["implement"]["status"])

    def test_pending_retry_reservation_survives_barriers_and_releases_on_cancellation(self):
        events = [
            {"type": "TASK_RETRY_READY", "taskId": "implement", "attemptId": "attempt-one",
             "payload": {"nextAttemptId": "attempt-two"}},
            {"type": "TASK_BLOCKED", "taskId": "implement", "attemptId": None, "payload": {}},
            {"type": "TASK_UNBLOCKED", "taskId": "implement", "attemptId": None, "payload": {}},
        ]
        self.assertEqual(8, self.api.terminal_reservations(events))
        events.append({"type": "TASK_CANCELLED", "taskId": "implement", "attemptId": None, "payload": {}})
        self.assertEqual(0, self.api.terminal_reservations(events))

    def test_controller_schemas_are_closed_and_all_references_resolve(self):
        schemas = {}
        for path in (SCRIPTS.parent / "contracts").glob("*.schema.json"):
            schema = json.loads(path.read_text(encoding="utf-8"))
            if "$id" in schema:
                schemas[schema["$id"]] = schema

        def verify(node, root):
            if isinstance(node, dict):
                if "$ref" in node:
                    base, _, pointer = node["$ref"].partition("#")
                    target = schemas[base] if base else root
                    for part in pointer.lstrip("/").split("/") if pointer else ():
                        part = part.replace("~1", "/").replace("~0", "~")
                        target = target[int(part)] if isinstance(target, list) else target[part]
                for child in node.values():
                    verify(child, root)
            elif isinstance(node, list):
                for child in node:
                    verify(child, root)

        expected = {
            "urn:sdlc:execution-batch:1",
            "urn:sdlc:execution-batch:2",
            "urn:sdlc:execution-capability-constraints:2",
            "urn:sdlc:execution-controls-policy:3",
            "urn:sdlc:execution-controls-record:3",
            "urn:sdlc:execution-event:2",
            "urn:sdlc:execution-event:4",
            "urn:sdlc:execution-event:5",
            "urn:sdlc:execution-event:6",
            "urn:sdlc:execution-record:3",
            "urn:sdlc:execution-record:2",
            "urn:sdlc:execution-record:4",
        }
        self.assertTrue(expected <= set(schemas))
        for name in expected:
            schema = schemas[name]
            self.assertFalse(schema["additionalProperties"], name)
            verify(schema, schema)

    def test_batch_receipt_rejects_worker_free_text_before_manager_persistence(self):
        self.activate()
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        request["tasks"][0]["attempts"] = request["tasks"][0]["attempts"][:1]
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        attempt = request["tasks"][0]["attempts"][0]
        model = {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"}
        envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "implement", attempt["attemptId"],
            attempt["brief"], "developer", model, attempt["limits"],
        )
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
        )
        self.complete_runtime_request(envelope, "synthetic prompt", "synthetic response")
        reported = result(self.plan)
        reported["attemptId"] = attempt["attemptId"]
        reported["findings"] = ["RAW_WORKER_TEXT_MUST_NOT_BE_PERSISTED"]
        self.assert_issue(
            lambda: self.runtime.receive(self.root, envelope, reported), "E_RUNTIME_PROTOCOL"
        )
        self.runtime.stop(self.root, envelope)
        stored = self.manager.inspect_execution(self.root, "feature-one")
        self.assertEqual({}, stored["record"]["revisions"][-1]["receipts"])

    def test_failed_batch_receipt_is_digest_only_and_permits_only_prebound_retry(self):
        self.activate()
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)
        request = batch(self.plan)
        request["tasks"][0]["attempts"][0]["brief"]["verification"] = "RAW_BATCH_PROMPT_MUST_NOT_PERSIST"
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        first = request["tasks"][0]["attempts"][0]
        model = {"id": first["modelId"], "vendor": "synthetic", "family": "test", "version": "1"}
        envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "implement", first["attemptId"],
            first["brief"], "developer", model, first["limits"],
        )
        self.runtime.start(
            self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
        )
        raw_prompt = "RAW_MODEL_PROMPT_MUST_NOT_PERSIST"
        self.complete_runtime_request(
            envelope, raw_prompt, "RAW_PROVIDER_TRANSCRIPT_MUST_NOT_PERSIST",
        )
        failed = result(self.plan)
        failed["attemptId"] = first["attemptId"]
        failed["status"] = "failed"
        failed["verification"][0].update(
            result="failed", command=None, revision=None, summary="failed"
        )
        receipt = self.runtime.receive(self.root, envelope, failed)
        self.assertEqual("not-assessed", receipt["semanticApproval"])

        inspected = self.manager.inspect_execution(self.root, "feature-one")
        runtime_store = json.loads(
            (self.root / ".git" / "sdlc" / "bounded-runtime.json").read_text(encoding="utf-8")
        )
        saved = inspected["record"]["revisions"][-1]["receipts"][runtime_store["callId"]]
        self.assertEqual({"briefDigest", "resultScope", "result"}, set(saved))
        self.assertEqual(execution_state.digest(first["brief"]), saved["briefDigest"])
        serialized = (self.manager.execution_path(self.root, "feature-one")).read_bytes()
        self.assertNotIn(b"RAW_BATCH_PROMPT_MUST_NOT_PERSIST", serialized)
        self.assertNotIn(b"RAW_MODEL_PROMPT_MUST_NOT_PERSIST", serialized)
        self.assertNotIn(b"RAW_PROVIDER_TRANSCRIPT_MUST_NOT_PERSIST", serialized)

        decision = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertTrue(decision["eligible"])
        self.assertEqual("serial", decision["executionMode"])
        self.assertEqual("model-two", decision["requestedModel"])
        self.assertEqual(["preapproved-retry"], decision["reasonCodes"])
        next_attempt = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("attempt-two", "model-two", True), (
            next_attempt["attemptId"], next_attempt["modelId"], next_attempt["dispatch"]
        ))
        after = self.manager.inspect_execution(self.root, "feature-one")
        self.assertEqual("ready", after["state"]["tasks"]["implement"]["status"])
        self.assertEqual("attempt-two", after["state"]["tasks"]["implement"]["pendingAttemptId"])
        pending = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertEqual("model-two", pending["requestedModel"])
        self.assertEqual(["preapproved-retry"], pending["reasonCodes"])
        self.controls.set_pause(self.root, True, "Pause pending retry")
        paused = self.api.preview_batch(self.root, request)["schedulingProposal"]["decisions"][0]
        self.assertFalse(paused["eligible"])
        self.assertEqual(["execution-paused"], paused["reasonCodes"])
        self.assertEqual("model-two", paused["requestedModel"])
        self.controls.set_pause(self.root, False, "Resume pending retry")
        accounting = [
            event for event in after["events"]
            if event["type"] == "BATCH_ATTEMPT_ACCOUNTED"
        ]
        self.assertEqual([5], [event["schemaVersion"] for event in accounting])
        first_usage = accounting[0]["payload"]
        self.assertEqual(1, first_usage["modelCalls"])
        self.assertEqual(0, first_usage["toolCalls"])
        self.assertEqual(0, first_usage["retries"])
        self.assertEqual(len(raw_prompt.encode("utf-8")), first_usage["totalInputBytes"])
        self.assertEqual(first_usage["totalInputBytes"], sum(first_usage["promptComponents"].values()))
        self.assertEqual("model-one", first_usage["modelId"])
        self.assertEqual("synthetic", first_usage["providerId"])
        for field in (
            "providerInputTokens", "providerOutputTokens", "cachedInputTokens",
            "billableInputTokens", "billableOutputTokens", "authoritativeCost",
        ):
            self.assertIsNone(first_usage[field])

        retry = self.api.next_attempt(self.root, request, preview["batchDigest"])
        second = request["tasks"][0]["attempts"][1]
        retry_envelope = self.runtime.prepare_batch(
            self.root, request, preview["batchDigest"], "implement", second["attemptId"],
            second["brief"], "developer",
            {"id": second["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
            second["limits"],
        )
        self.runtime.start(
            self.root, retry_envelope, execution_state.digest(retry_envelope),
            execution_state.digest(retry_envelope["request"]),
        )
        self.complete_runtime_request(retry_envelope, "retry prompt", "retry response")
        completed = result(self.plan)
        completed["attemptId"] = retry["attemptId"]
        completed["status"] = "failed"
        completed["verification"][0].update(
            result="failed", command=None, revision=None, summary="failed",
        )
        self.runtime.receive(self.root, retry_envelope, completed)
        retried = self.manager.inspect_execution(self.root, "feature-one")
        retry_usage = [
            event["payload"] for event in retried["events"]
            if event["type"] == "BATCH_ATTEMPT_ACCOUNTED"
        ]
        self.assertEqual([0, 1], [event["retries"] for event in retry_usage])
        self.assertEqual(["model-one", "model-two"], [event["modelId"] for event in retry_usage])
        cumulative_prompt_components = {
            component: sum(item["promptComponents"][component] for item in retry_usage)
            for component in PROMPT_COMPONENTS
        }
        self.assertEqual(2, sum(item["modelCalls"] for item in retry_usage))
        self.assertEqual(1, sum(item["retries"] for item in retry_usage))
        self.assertEqual(
            sum(item["totalInputBytes"] for item in retry_usage),
            sum(cumulative_prompt_components.values()),
        )

    def test_batch_approval_binds_exact_digest_and_current_policy(self):
        self.activate()
        request = batch(self.plan)
        marker = "RAW_BATCH_PROMPT_MUST_NOT_BE_PERSISTED"
        request["tasks"][0]["attempts"][0]["brief"]["verification"] = marker
        preview = self.api.preview_batch(self.root, request)
        approved = self.api.approve_batch(self.root, request, preview["batchDigest"])
        self.assertEqual(preview["batchDigest"], approved["batchDigest"])
        controls_path = self.controls.controls_path(self.root)
        self.assertNotIn(marker.encode(), controls_path.read_bytes())

        changed = copy.deepcopy(request)
        changed["tasks"][0]["attempts"][0]["modelId"] = "model-two"
        self.assert_issue(
            lambda: self.api.next_attempt(self.root, changed, preview["batchDigest"]),
            "E_ORCHESTRATION_APPROVAL",
        )

    def test_strict_cli_preview_preserves_batch_digest_and_rejects_duplicate_input_keys(self):
        self.activate()
        request = batch(self.plan)
        command = [sys.executable, "-I", "-S", str(SCRIPTS / "manage_runtime.py"),
                   "preview_batch_json", "--project-root", str(self.root)]
        raw = json.dumps(request, indent=2)
        duplicate = raw.replace(
            '"batchId": "review-batch"', '"batchId": "review-batch",\n      "batchId": "shadow"', 1
        )
        refused = subprocess.run(
            command, input=json.dumps({"batchJson": duplicate}), capture_output=True, text=True
        )
        self.assertNotEqual(0, refused.returncode)
        self.assertIn("E_JSON_DUPLICATE", refused.stderr)

        completed = subprocess.run(
            command, input=json.dumps({"batchJson": raw}), capture_output=True, text=True
        )
        self.assertEqual(0, completed.returncode, completed.stderr)
        preview = json.loads(completed.stdout)
        self.assertEqual(request, preview["batch"])
        self.assertEqual(self.api.preview_batch(self.root, request)["batchDigest"], preview["batchDigest"])

    def test_dependency_waits_for_independent_acceptance(self):
        child = task("verify")
        child.update(prerequisites=["implement"], consumes=["implementation"],
                     produces=["verified"], ownership=["tests/feature.py"])
        self.plan["tasks"].append(child)
        self.activate()
        request = batch(self.plan, tasks=[
            {"taskId": identifier, "role": "developer",
             "attempts": [{"attemptId": identifier + "-first", "modelId": "model-one",
                           "limits": ATTEMPT_LIMITS,
                           "brief": {
                               **batch(self.plan)["tasks"][0]["attempts"][0]["brief"],
                               "taskId": identifier, "attemptId": identifier + "-first",
                               "ownership": ["src/feature.py" if identifier == "implement"
                                             else "tests/feature.py"],
                           }}]}
            for identifier in ("implement", "verify")
        ])
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])
        first = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("implement", "implement-first"),
                         (first["taskId"], first["attemptId"]))

        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.manager.record_task(self.root, "feature-one", "implement", "start", "implement-first")
        first_brief = request["tasks"][0]["attempts"][0]["brief"]
        first_result = result(self.plan)
        first_result["attemptId"] = "implement-first"
        first_result["verification"][0]["revision"] = "checked-revision"
        self.manager.receive_result(self.root, "feature-one", "result-one", first_brief, first_result)
        waiting = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual("waiting-for-acceptance", waiting["status"])

        self.manager.accept_task(self.root, "feature-one", {
            "schemaVersion": 1, "taskId": "implement", "attemptId": "implement-first",
            "resultId": "result-one", "acceptanceCriteria": ["AC-1"],
            "revision": "checked-revision", "command": "python -B -m unittest",
            "summary": "Independent manager judgment",
        })
        next_task = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("verify", "verify-first"),
                         (next_task["taskId"], next_task["attemptId"]))

    def autonomous_three_task_batch(self):
        independent = task("independent")
        independent.update(
            title="Independent task", prdRefs=["FR-2", "AC-2"], produces=["independent-output"],
            ownership=["src/independent.py"], acceptanceCriteria=["AC-2"],
        )
        dependent = task("verify")
        dependent.update(
            title="Dependent task", prdRefs=["FR-3", "AC-3"], prerequisites=["implement"],
            consumes=["implementation"], produces=["verified-output"], ownership=["tests/verify.py"],
            acceptanceCriteria=["AC-3"],
        )
        self.plan["tasks"].extend([independent, dependent])
        self.activate_autonomous()
        import execution_profiles
        import execution_state
        execution_profiles.install_profiles(self.root, dry_run=False)

        request = batch(self.plan)
        request["tasks"] = []
        request["limits"] = {
            **LIMITS, "maxCalls": 12, "maxToolCalls": 24, "maxWallMs": 90000,
            "maxInputBytes": 131072, "maxOutputBytes": 131072,
        }
        for planned in self.plan["tasks"]:
            attempt_id = "attempt-" + planned["id"]
            task_brief = brief(self.plan)
            task_brief.update(
                taskId=planned["id"], attemptId=attempt_id, ownership=planned["ownership"],
                acceptanceCriteria=planned["acceptanceCriteria"], verification=planned["verification"],
                allowedActions=["read", "search", "edit"],
            )
            request["tasks"].append({
                "taskId": planned["id"], "role": "developer",
                "attempts": [{
                    "attemptId": attempt_id, "modelId": "model-one",
                    "limits": ATTEMPT_LIMITS, "brief": task_brief,
                }],
            })
        preview = self.api.preview_batch(self.root, request)
        self.api.approve_batch(self.root, request, preview["batchDigest"])

        def run_reported_attempt(task_id):
            item = next(entry for entry in request["tasks"] if entry["taskId"] == task_id)
            attempt = item["attempts"][0]
            envelope = self.runtime.prepare_batch(
                self.root, request, preview["batchDigest"], task_id, attempt["attemptId"],
                attempt["brief"], "developer",
                {"id": attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
                attempt["limits"],
            )
            self.runtime.start(
                self.root, envelope, execution_state.digest(envelope), execution_state.digest(envelope["request"])
            )
            self.complete_runtime_request(envelope, "synthetic prompt", "synthetic response")
            reported = result(self.plan)
            reported.update(taskId=task_id, attemptId=attempt["attemptId"], artifacts=[item_path
                for item_path in next(entry for entry in self.plan["tasks"] if entry["id"] == task_id)["ownership"]])
            criterion = next(entry for entry in self.plan["tasks"] if entry["id"] == task_id)["acceptanceCriteria"][0]
            reported["verification"] = [{
                "acceptanceCriterion": criterion, "command": None, "result": "not-run",
                "revision": None, "summary": "not-run",
            }]
            self.runtime.receive(self.root, envelope, reported)

        return request, preview, run_reported_attempt

    def test_autonomous_batch_continues_independent_tasks_but_waits_at_unaccepted_dependency(self):
        request, preview, run_reported_attempt = self.autonomous_three_task_batch()
        import execution_state
        first = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("implement", True), (first["taskId"], first["dispatch"]))
        run_reported_attempt("implement")
        next_task = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("independent", True), (next_task["taskId"], next_task["dispatch"]))
        run_reported_attempt("independent")

        waiting = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("waiting-for-acceptance", False), (waiting["status"], waiting["dispatch"]))
        blocked_item = request["tasks"][2]
        blocked_attempt = blocked_item["attempts"][0]
        with self.assertRaises(ContractIssue) as caught:
            self.runtime.prepare_batch(
                self.root, request, preview["batchDigest"], blocked_item["taskId"],
                blocked_attempt["attemptId"], blocked_attempt["brief"], blocked_item["role"],
                {"id": blocked_attempt["modelId"], "vendor": "synthetic", "family": "test", "version": "1"},
                blocked_attempt["limits"],
            )
        self.assertEqual("E_ORCHESTRATION_DEPENDENCY", caught.exception.code)
        current = self.manager.inspect_execution(self.root, "feature-one")
        self.assertEqual(3, current["record"]["schemaVersion"])
        self.assertEqual("reported", current["state"]["tasks"]["implement"]["status"])
        self.assertEqual("reported", current["state"]["tasks"]["independent"]["status"])
        self.assertEqual("waiting", current["state"]["tasks"]["verify"]["status"])
        with self.assertRaises(ContractIssue) as caught:
            execution_state.replay_execution_v2(
                current["plan"], current["events"], current["receipts"], current["recordedPolicyDigest"],
                current["acceptances"], current["approvals"],
            )
        self.assertEqual("E_EXECUTION_VERSION", caught.exception.code)
        self.controls.set_pause(self.root, True, "Stop autonomous dispatch")
        paused = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("paused", False), (paused["status"], paused["dispatch"]))

    def test_autonomous_report_accepts_bound_independent_validation_then_dispatches_dependent(self):
        request, preview, run_reported_attempt = self.autonomous_three_task_batch()
        import execution_state
        spec = importlib.util.spec_from_file_location(
            "orchestration_dashboard_bridge",
            SCRIPTS.parents[2] / "packages" / "sdlc-dashboard" / "manager_bridge.py",
        )
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)

        for task_id in ("implement", "independent"):
            dispatched = self.api.next_attempt(self.root, request, preview["batchDigest"])
            self.assertEqual((task_id, True), (dispatched["taskId"], dispatched["dispatch"]))
            run_reported_attempt(task_id)
        waiting = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("waiting-for-acceptance", False), (waiting["status"], waiting["dispatch"]))

        current = self.manager.inspect_execution(self.root, "feature-one")
        result_id = current["state"]["tasks"]["implement"]["resultId"]
        reported = current["receipts"][result_id]["result"]
        self.assertEqual({"not-run"}, {item["result"] for item in reported["verification"]})
        view = bridge.live_view(self.root, "feature-one")
        shown = next(item for item in view["tasks"] if item["id"] == "implement")
        self.assertEqual((2, execution_state.digest(reported)),
                         (shown["acceptanceSchemaVersion"], shown["resultDigest"]))
        judgment = {
            "taskId": "implement", "attemptId": "attempt-implement", "resultId": result_id,
            "acceptanceCriteria": ["AC-1"], "revision": "independently-checked-revision",
            "command": "python -B -m unittest tests.test_feature",
            "summary": "Operator independently ran the declared verification and it passed",
        }
        self.assert_issue(lambda: self.manager.accept_task(
            self.root, "feature-one", {"schemaVersion": 1, **judgment}), "E_EXECUTION_EVIDENCE")
        self.assert_issue(lambda: self.manager.accept_task(self.root, "feature-one", {
            "schemaVersion": 2, **judgment, "resultDigest": "sha256:" + "0" * 64,
        }), "E_EXECUTION_EVIDENCE")
        self.assertEqual("reported",
                         self.manager.inspect_execution(self.root, "feature-one")["state"]["tasks"]["implement"]["status"])

        expected = {
            "executionId": "feature-one", "planRevision": view["binding"]["planRevision"],
            "planDigest": view["planDigest"], "policyDigest": view["policyDigest"],
            "controlsDigest": view["controlsDigest"], "controlsStateDigest": view["controlsStateDigest"],
        }
        acceptance = {"schemaVersion": 2, **judgment, "resultDigest": shown["resultDigest"]}
        accepted = bridge.run({
            "operation": "accept", "projectRoot": str(self.root), "executionId": "feature-one",
            "expectedBinding": expected, "acceptance": acceptance,
            "confirmationDigest": execution_state.digest(
                {"operation": "accept", "expectedBinding": expected, "acceptance": acceptance}
            ),
        })["view"]
        self.assertEqual(["accepted", "reported", "waiting"], [item["status"] for item in accepted["tasks"]])
        self.assertIsNone(next(item for item in accepted["tasks"] if item["id"] == "implement")
                          ["acceptanceSchemaVersion"])

        dependent = self.api.next_attempt(self.root, request, preview["batchDigest"])
        self.assertEqual(("verify", "attempt-verify", True),
                         (dependent["taskId"], dependent["attemptId"], dependent["dispatch"]))
        run_reported_attempt("verify")
        current = self.manager.inspect_execution(self.root, "feature-one")
        self.assertEqual(3, current["record"]["schemaVersion"])
        self.assertEqual("reported", current["state"]["tasks"]["verify"]["status"])
        self.assertEqual(acceptance, current["state"]["tasks"]["implement"]["acceptance"])
        self.assertEqual("reported", current["state"]["tasks"]["independent"]["status"])

        tampered = copy.deepcopy(current)
        tampered_result = tampered["receipts"][result_id]["result"]
        tampered_result["verification"][0].update(result="failed", summary="failed")
        for stored in tampered["acceptances"].values():
            stored["resultDigest"] = execution_state.digest(tampered_result)
        self.assert_issue(lambda: execution_state.replay_execution_v3(
            tampered["plan"], tampered["events"], tampered["receipts"], tampered["recordedPolicyDigest"],
            tampered["acceptances"], tampered["approvals"],
        ), "E_EXECUTION_EVIDENCE")

    def test_accepted_autonomous_result_keeps_independent_validation_provenance_in_every_view(self):
        request, preview, run_reported_attempt = self.autonomous_three_task_batch()
        import execution_insights
        import execution_renderers
        import execution_state
        spec = importlib.util.spec_from_file_location(
            "provenance_dashboard_bridge",
            SCRIPTS.parents[2] / "packages" / "sdlc-dashboard" / "manager_bridge.py",
        )
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        for task_id in ("implement", "independent"):
            self.api.next_attempt(self.root, request, preview["batchDigest"])
            run_reported_attempt(task_id)
        current = self.manager.inspect_execution(self.root, "feature-one")
        result_id = current["state"]["tasks"]["implement"]["resultId"]
        result_digest = execution_state.digest(current["receipts"][result_id]["result"])
        self.manager.accept_task(self.root, "feature-one", {
            "schemaVersion": 2, "taskId": "implement", "attemptId": "attempt-implement", "resultId": result_id,
            "resultDigest": result_digest, "acceptanceCriteria": ["AC-1"],
            "revision": "operator-checked-revision", "command": "python -B -m unittest tests.test_feature",
            "summary": "Operator validated the feature independently",
        })
        inspected = self.manager.inspect_execution(self.root, "feature-one")
        self.assertEqual(3, inspected["record"]["schemaVersion"])

        report = execution_renderers.render_execution(inspected)
        self.assertIn("| implement | Implement a bounded change | accepted |", report)
        self.assertIn(
            "- Independent operator validation (acceptance schema 2): Operator validated the feature independently;"
            " checked revision operator-checked-revision; operator command python -B -m unittest"
            " tests.test&#95;feature; bound result digest " + result_digest
            + "; worker verification is not treated as passed", report)
        self.assertNotIn("controller command", report)
        self.assertNotIn("manual metadata recording only", report)
        self.assertIn("- AC-1: not-run; revision unavailable; not-run", report)

        snapshot = execution_insights.build_snapshot(self.root, "feature-one")
        self.assertEqual(2, snapshot["schemaVersion"])
        self.assertEqual({"implement": "independent-operator-validation", "independent": None, "verify": None},
                         {task["id"]: task["acceptanceBasis"] for task in snapshot["tasks"]})
        self.assertEqual(snapshot, execution_insights.build_snapshot(self.root, "feature-one"))
        quality = execution_insights.accepted_task_quality_report(self.root, "feature-one")
        self.assertEqual(["implement"], [task["taskId"] for task in quality["tasks"]])
        self.assertEqual("independent-operator-validation", quality["tasks"][0]["acceptanceBasis"])
        self.assertEqual(result_digest, quality["tasks"][0]["resultDigest"])
        self.assertEqual(quality, execution_insights.verify_accepted_task_quality_report(self.root, quality))
        contracts = SCRIPTS.parent / "contracts"
        snapshot_schema = json.loads((contracts / "execution-snapshot-v2.schema.json").read_text(encoding="utf-8"))
        self.assertEqual("urn:sdlc:execution-snapshot:2", snapshot_schema["$id"])
        self.assertEqual(set(snapshot), set(snapshot_schema["required"]))
        task_schema = snapshot_schema["$defs"]["task"]
        self.assertEqual(set(snapshot["tasks"][0]), set(task_schema["required"]))
        self.assertEqual(set(snapshot["tasks"][0]), set(task_schema["properties"]))

        view = bridge.live_view(self.root, "feature-one")
        self.assertEqual({"implement": "independent-operator-validation", "independent": None, "verify": None},
                         {task["id"]: task["acceptanceBasis"] for task in view["tasks"]})
        live_task = json.loads((contracts / "execution-live-view.schema.json").read_text(
            encoding="utf-8"))["properties"]["tasks"]["items"]
        self.assertEqual(set(view["tasks"][0]), set(live_task["required"]))

        analysis = execution_insights.analyze_executions(self.root, ["feature-one"])
        self.assertEqual(1, analysis["summary"]["acceptedCount"])
        self.assertEqual(inspected["record"], analysis["sources"][0]["record"])
        schema = json.loads((SCRIPTS.parent / "contracts" / "execution-analysis.schema.json").read_text(
            encoding="utf-8"))
        record_refs = {item["$ref"] for item in
                       schema["properties"]["sources"]["items"]["properties"]["record"]["oneOf"]}
        self.assertIn("urn:sdlc:execution-record:3", record_refs)

    def test_independent_validation_acceptance_is_limited_to_batch_receipts_and_new_records(self):
        self.activate()
        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.manager.record_task(self.root, "feature-one", "implement", "start", "attempt-one")
        reported = result(self.plan)
        self.manager.receive_result(self.root, "feature-one", "result-one", brief(self.plan), reported)
        acceptance = {
            "schemaVersion": 2, "taskId": "implement", "attemptId": "attempt-one", "resultId": "result-one",
            "resultDigest": self.api.state.digest(reported), "acceptanceCriteria": ["AC-1"],
            "revision": "checked-revision", "command": "python -B -m unittest",
            "summary": "Independent operator validation",
        }
        before = self.manager.inspect_execution(self.root, "feature-one")
        self.assert_issue(lambda: self.manager.accept_task(self.root, "feature-one", acceptance),
                          "E_EXECUTION_EVIDENCE")
        self.assertEqual(before, self.manager.inspect_execution(self.root, "feature-one"))
        self.assert_issue(lambda: self.api.state.validate_acceptance({**acceptance, "schemaVersion": 3}),
                          "E_EXECUTION_VERSION")
        self.assert_issue(lambda: self.api.state.validate_acceptance(
            {key: value for key, value in acceptance.items() if key != "resultDigest"}), "E_SCHEMA_REQUIRED")

    def test_version_two_retry_event_preserves_version_one_replay_failure(self):
        self.activate()
        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.manager.record_task(self.root, "feature-one", "implement", "start", "attempt-one")
        failed = result(self.plan)
        failed["status"] = "failed"
        failed["verification"][0]["result"] = "failed"
        self.manager.receive_result(self.root, "feature-one", "result-one", brief(self.plan), failed)

        with self.assertRaises(ContractIssue) as missing_accounting:
            with self.manager._transaction(self.root, "feature-one") as (_, record, revision):
                self.manager._append_controller(record, revision, "TASK_RETRY_READY", "implement", "attempt-one", {
                    "batchId": "review-batch", "batchDigest": "sha256:" + "a" * 64,
                    "resultId": "result-one", "nextAttemptId": "attempt-two", "modelId": "model-two",
                })
        self.assertEqual("E_EXECUTION_TRANSITION", missing_accounting.exception.code)

        with self.manager._transaction(self.root, "feature-one") as (_, record, revision):
            batch_digest = "sha256:" + "a" * 64
            self.manager._append_controller(record, revision, "BATCH_ATTEMPT_ACCOUNTED", "implement", "attempt-one", {
                "batchId": "review-batch", "batchDigest": batch_digest, "resultId": "result-one",
                "briefDigest": self.api.state.digest(revision["receipts"]["result-one"]["brief"]),
                "modelCalls": 1, "toolCalls": 0, "elapsedMs": 1, "inputBytes": 1, "outputBytes": 1,
            })
            self.manager._append_controller(record, revision, "TASK_RETRY_READY", "implement", "attempt-one", {
                "batchId": "review-batch", "batchDigest": batch_digest,
                "resultId": "result-one", "nextAttemptId": "attempt-two", "modelId": "model-two",
            })

        inspected = self.manager.inspect_execution(self.root, "feature-one")
        self.assertEqual(2, inspected["record"]["schemaVersion"])
        self.assertEqual("ready", inspected["state"]["tasks"]["implement"]["status"])
        self.assertNotIn("attempt-two", inspected["state"]["attemptIds"])
        with self.assertRaises(ContractIssue) as caught:
            self.api.state.replay_execution(
                inspected["plan"], inspected["events"], inspected["receipts"],
                inspected["recordedPolicyDigest"], inspected["acceptances"], inspected["approvals"],
            )
        self.assertEqual("E_EXECUTION_VERSION", caught.exception.code)

        self.manager.record_task(self.root, "feature-one", "implement", "start", "attempt-two")
        self.assertEqual(["attempt-one", "attempt-two"],
                         self.manager.inspect_execution(self.root, "feature-one")["state"]["attemptIds"])

    def test_retry_replay_rejects_nonfailed_or_mismatched_receipt(self):
        self.activate()
        self.manager.record_task(self.root, "feature-one", "implement", "ready")
        self.manager.record_task(self.root, "feature-one", "implement", "start", "attempt-one")
        self.manager.receive_result(self.root, "feature-one", "result-one", brief(self.plan), result(self.plan))
        with self.assertRaises(ContractIssue) as caught:
            with self.manager._transaction(self.root, "feature-one") as (_, record, revision):
                self.manager._append_controller(record, revision, "TASK_RETRY_READY", "implement", "attempt-one", {
                    "batchId": "review-batch", "batchDigest": "sha256:" + "a" * 64,
                    "resultId": "result-one", "nextAttemptId": "attempt-two", "modelId": "model-two",
                })
        self.assertEqual("E_EXECUTION_TRANSITION", caught.exception.code)
