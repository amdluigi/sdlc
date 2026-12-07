import copy
import importlib
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.test_execution_contracts import ROOT, SCRIPTS, binding, brief, plan, result
from tests.test_execution_management import policy
from artifact_contracts import ContractIssue
import execution_manager as manager
import execution_state as state
import execution_controls as controls
import execution_telemetry as telemetry


class ExecutionInsightsTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((SCRIPTS / "execution_insights.py").is_file(),
                        "Selected execution snapshots, analytics and inactive proposals are unavailable")
        self.insights = importlib.import_module("execution_insights")
        self.temporary = tempfile.TemporaryDirectory(prefix=".insights-test-", dir=ROOT)
        self.addCleanup(self.cleanup_fixture)
        self.root = Path(self.temporary.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.plan = plan()
        manager.configure_policy(self.root, policy())
        manager.import_plan(self.root, self.plan)

    def cleanup_fixture(self):
        for attempt in range(6):
            try:
                self.temporary.cleanup()
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.1 * (attempt + 1))

    def approve(self):
        current = manager.inspect_execution(self.root, "feature-one")
        manager.approve_plan(self.root, "feature-one", current["planDigest"], current["policyDigest"])

    def complete(self, attempt="attempt-one", outcome="accepted"):
        self.approve()
        manager.record_task(self.root, "feature-one", "implement", "ready")
        manager.record_task(self.root, "feature-one", "implement", "start", attempt)
        if outcome == "failed":
            manager.record_task(self.root, "feature-one", "implement", "fail", attempt, reason="Run failed")
            return
        task_brief, task_result = brief(self.plan), result(self.plan)
        task_brief["attemptId"] = task_result["attemptId"] = attempt
        result_id = "result-" + attempt
        manager.receive_result(self.root, "feature-one", result_id, task_brief, task_result)
        if outcome == "rejected":
            manager.record_task(self.root, "feature-one", "implement", "reject", attempt, reason="Evidence rejected")
        elif outcome == "accepted":
            manager.accept_task(self.root, "feature-one", {
                "schemaVersion": 1, "taskId": "implement", "attemptId": attempt,
                "resultId": result_id, "acceptanceCriteria": ["AC-1"],
                "revision": "baseline", "command": "python -m unittest",
                "summary": "Independent evidence check",
            })

    def revise(self):
        self.plan = copy.deepcopy(self.plan)
        self.plan["revision"] += 1
        manager.import_plan(self.root, self.plan)

    def files(self):
        return {str(path.relative_to(self.root)): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()}

    def issue(self, callback):
        with self.assertRaises(ContractIssue):
            callback()

    def test_snapshot_exact_contract_nulls_and_digest(self):
        before = self.files()
        snapshot = self.insights.build_snapshot(self.root, "feature-one")
        self.assertEqual({
            "schemaVersion", "kind", "binding", "approved", "writerLockPresent",
            "tasks", "controls", "snapshotDigest",
        }, set(snapshot))
        self.assertEqual("sdlc-execution-snapshot", snapshot["kind"])
        self.assertEqual(binding(self.plan), snapshot["binding"])
        self.assertFalse(snapshot["approved"])
        self.assertEqual({
            "id": "implement", "title": self.plan["tasks"][0]["title"], "status": "waiting",
            "attemptId": None, "reportedStatus": None, "estimateMs": None,
            "recordedIntervalMs": None, "requestedModel": None,
        }, snapshot["tasks"][0])
        self.assertEqual({"enabled": False, "paused": False, "pendingCancellationCount": 0,
                          "unknownNativeAttemptCount": 0}, snapshot["controls"])
        self.assertEqual(state.digest({k: v for k, v in snapshot.items() if k != "snapshotDigest"}),
                         snapshot["snapshotDigest"])
        self.assertEqual(before, self.files())
        self.assertEqual(snapshot, self.insights.build_snapshot(self.root, "feature-one"))

    def test_dashboard_cost_report_reads_selected_accepted_tasks_without_changing_consent(self):
        self.complete()
        bridge_file = ROOT / "packages" / "sdlc-dashboard" / "manager_bridge.py"
        spec = importlib.util.spec_from_file_location("dashboard_manager_bridge", bridge_file)
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        before = self.files()
        response = bridge.run({
            "operation": "cost-report", "projectRoot": str(self.root),
            "executionId": "feature-one",
            "expectedSnapshotDigest": bridge.live_view(self.root, "feature-one")["snapshotDigest"],
        })
        self.assertEqual("cost-report", response["operation"])
        report = response["report"]
        self.assertEqual(self.insights.accepted_task_cost_report(self.root, "feature-one"), report)
        self.assertIsNone(report["tasks"][0]["costMinor"])
        self.assertFalse(report["telemetry"]["enabled"])
        self.assertEqual(before, self.files())

    def test_dashboard_quality_report_reads_current_accepted_evidence_and_rejects_stale_views(self):
        bridge_file = ROOT / "packages" / "sdlc-dashboard" / "manager_bridge.py"
        spec = importlib.util.spec_from_file_location("quality_dashboard_bridge", bridge_file)
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        selected = bridge.run({"operation": "inspect", "projectRoot": str(self.root),
                               "executionId": "feature-one"})
        request = {"operation": "quality-report", "projectRoot": str(self.root),
                   "executionId": "feature-one", "expectedSnapshotDigest": selected["view"]["snapshotDigest"],
                   "expectedRecordDigest": selected["recordDigest"]}
        before = self.files()
        self.assertEqual([], bridge.run(request)["report"]["tasks"])
        self.assertEqual(before, self.files())
        self.complete()
        with self.assertRaises(ContractIssue) as error:
            bridge.run(request)
        self.assertEqual("E_DASHBOARD_STALE_REPORT", error.exception.code)
        selected = bridge.run({"operation": "inspect", "projectRoot": str(self.root),
                               "executionId": "feature-one"})
        request["expectedSnapshotDigest"] = selected["view"]["snapshotDigest"]
        request["expectedRecordDigest"] = selected["recordDigest"]
        before = self.files()
        response = bridge.run(request)
        self.assertEqual("quality-report", response["operation"])
        self.assertEqual(self.insights.accepted_task_quality_report(self.root, "feature-one"),
                         response["report"])
        self.assertEqual(before, self.files())

    def test_dashboard_quality_report_rejects_a_changed_unprojected_judgment(self):
        self.complete()
        bridge_file = ROOT / "packages" / "sdlc-dashboard" / "manager_bridge.py"
        spec = importlib.util.spec_from_file_location("quality_record_bridge", bridge_file)
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        selected = bridge.run({"operation": "inspect", "projectRoot": str(self.root),
                               "executionId": "feature-one"})
        record = manager._load(self.root, "feature-one")
        judgments = record["revisions"][-1]["acceptances"]
        next(iter(judgments.values()))["summary"] = "A different independent judgment"
        manager._write(self.root, manager.execution_path(self.root, "feature-one"), record)
        changed = bridge.live_view(self.root, "feature-one")
        self.assertEqual(selected["view"]["snapshotDigest"], changed["snapshotDigest"])
        request = {"operation": "quality-report", "projectRoot": str(self.root),
                   "executionId": "feature-one",
                   "expectedSnapshotDigest": selected["view"]["snapshotDigest"],
                   "expectedRecordDigest": selected["recordDigest"]}
        with self.assertRaises(ContractIssue) as error:
            bridge.run(request)
        self.assertEqual("E_DASHBOARD_STALE_REPORT", error.exception.code)

    def test_dashboard_blocker_report_binds_current_manager_view(self):
        bridge_file = ROOT / "packages" / "sdlc-dashboard" / "manager_bridge.py"
        spec = importlib.util.spec_from_file_location("blocker_dashboard_bridge", bridge_file)
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        self.approve()
        manager.record_task(self.root, "feature-one", "implement", "block", reason="Earlier reason")
        manager.record_task(self.root, "feature-one", "implement", "unblock")
        manager.record_task(self.root, "feature-one", "implement", "block", reason="Waiting for review")
        view = bridge.live_view(self.root, "feature-one")
        request = {"operation": "blocker-report", "projectRoot": str(self.root),
                   "executionId": "feature-one", "expectedSnapshotDigest": view["snapshotDigest"]}
        before = self.files()
        response = bridge.run(request)
        self.assertEqual("blocker-report", response["operation"])
        report = response["report"]
        self.assertEqual(view["binding"], report["binding"])
        self.assertEqual(view["snapshotDigest"], report["snapshotDigest"])
        self.assertEqual([{"taskId": "implement", "reason": "Waiting for review"}], report["blockers"])
        self.assertEqual(state.digest({key: value for key, value in report.items() if key != "reportDigest"}),
                         report["reportDigest"])
        self.assertEqual(before, self.files())
        manager.record_task(self.root, "feature-one", "implement", "unblock")
        self.issue(lambda: bridge.run(request))
        view = bridge.live_view(self.root, "feature-one")
        request["expectedSnapshotDigest"] = view["snapshotDigest"]
        self.assertEqual([], bridge.run(request)["report"]["blockers"])

    def test_dashboard_cost_report_rejects_stale_live_view(self):
        bridge_file = ROOT / "packages" / "sdlc-dashboard" / "manager_bridge.py"
        spec = importlib.util.spec_from_file_location("dashboard_manager_bridge", bridge_file)
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        old = bridge.live_view(self.root, "feature-one")
        self.complete()
        with self.assertRaises(ContractIssue) as error:
            bridge.run({
                "operation": "cost-report", "projectRoot": str(self.root),
                "executionId": "feature-one", "expectedSnapshotDigest": old["snapshotDigest"],
            })
        self.assertEqual("E_DASHBOARD_STALE_REPORT", error.exception.code)

    def test_snapshot_current_consent_approval_and_plain_labels(self):
        self.plan["revision"] += 1
        self.plan["tasks"][0]["title"] = '<img src="local"> [metadata] & text'
        self.plan["tasks"][0]["estimateMs"] = 0
        manager.import_plan(self.root, self.plan)
        self.approve()
        snapshot = self.insights.build_snapshot(self.root, "feature-one")
        self.assertTrue(snapshot["approved"])
        self.assertEqual(self.plan["tasks"][0]["title"], snapshot["tasks"][0]["title"])
        self.assertEqual(0, snapshot["tasks"][0]["estimateMs"])
        manager.configure_policy(self.root, policy(False))
        self.assertFalse(self.insights.build_snapshot(self.root, "feature-one")["approved"])

    def test_snapshot_reports_unaccepted_failed_and_controls(self):
        self.complete(outcome="reported")
        snapshot = self.insights.build_snapshot(self.root, "feature-one")
        self.assertEqual("reported", snapshot["tasks"][0]["status"])
        self.assertEqual("completed", snapshot["tasks"][0]["reportedStatus"])
        self.assertIsInstance(snapshot["tasks"][0]["recordedIntervalMs"], int)
        controls.configure_controls(self.root, {
            "schemaVersion": 1, "enabled": True, "mode": "manual", "maxAttempts": 4,
            "allowEscalation": False, "permittedModels": [],
        })
        controls.set_pause(self.root, True, "Inspect work")
        controls.request_cancel(self.root, "feature-one", "implement", "Stop requested")
        snapshot = self.insights.build_snapshot(self.root, "feature-one")
        self.assertEqual({"enabled": True, "paused": True, "pendingCancellationCount": 1,
                          "unknownNativeAttemptCount": 0}, snapshot["controls"])
        manager.record_task(self.root, "feature-one", "implement", "reject", "attempt-one", reason="Failed evidence")
        self.assertEqual("failed", self.insights.build_snapshot(self.root, "feature-one")["tasks"][0]["status"])

    def test_snapshot_ready_running_blocked_and_cancelled_context(self):
        self.approve()
        for action, expected, attempt, reason in (
            ("ready", "ready", None, None),
            ("start", "running", "attempt-one", None),
            ("block", "blocked", None, "Awaiting evidence"),
            ("unblock", "running", None, None),
            ("cancel", "cancelled", None, "User stopped work"),
        ):
            manager.record_task(self.root, "feature-one", "implement", action, attempt, reason)
            snapshot = self.insights.build_snapshot(self.root, "feature-one")
            self.assertEqual(expected, snapshot["tasks"][0]["status"])
        analysis = self.insights.analyze_executions(self.root, ["feature-one"])
        self.assertEqual(1, analysis["summary"]["cancelledCount"])
        self.assertEqual(1, analysis["summary"]["attemptCount"])
        self.assertEqual([], self.insights.propose_estimates(self.root, ["feature-one"])["estimates"])

    def test_explicit_selection_never_reads_unselected_history(self):
        path = manager.execution_path(self.root, "unselected")
        path.write_text('{"corrupt":true}', encoding="utf-8")
        self.insights.build_snapshot(self.root, "feature-one")
        analysis = self.insights.analyze_executions(self.root, ["feature-one"])
        self.assertEqual(["feature-one"], [item["executionId"] for item in analysis["sources"]])
        self.issue(lambda: self.insights.analyze_executions(self.root, ["unselected"]))
        self.issue(lambda: self.insights.analyze_executions(self.root, ["../feature-one"]))
        self.issue(lambda: self.insights.analyze_executions(self.root, ["feature-one", "feature-one"]))
        self.issue(lambda: self.insights.analyze_executions(self.root, []))
        self.issue(lambda: self.insights.analyze_executions(self.root, [f"record-{i}" for i in range(257)]))

    def test_analytics_retains_all_revisions_rejection_failure_and_rework(self):
        self.complete(outcome="rejected")
        self.revise()
        self.complete("attempt-two", "failed")
        self.revise()
        self.complete("attempt-three", "accepted")
        before = self.files()
        analysis = self.insights.analyze_executions(self.root, ["feature-one"])
        source = analysis["sources"][0]
        self.assertEqual(manager.inspect_execution(self.root, "feature-one")["record"], source["record"])
        self.assertEqual(state.digest(source["record"]), source["recordDigest"])
        self.assertEqual(3, analysis["summary"]["revisionCount"])
        self.assertEqual(3, analysis["summary"]["attemptCount"])
        self.assertEqual(1, analysis["summary"]["acceptedCount"])
        self.assertEqual(2, analysis["summary"]["failedCount"])
        self.assertEqual(1, analysis["summary"]["rejectedCount"])
        self.assertEqual(1, analysis["summary"]["reworkTaskCount"])
        self.assertEqual(3, analysis["summary"]["missingTelemetryAttemptCount"])
        self.assertIsNone(analysis["telemetry"]["storeDigest"])
        self.assertEqual([], analysis["telemetry"]["observations"])
        self.assertEqual(before, self.files())
        self.assertEqual(analysis, self.insights.analyze_executions(self.root, ["feature-one"]))

    def test_quality_report_contains_only_current_accepted_evidence(self):
        empty = self.insights.accepted_task_quality_report(self.root, "feature-one")
        self.assertEqual([], empty["tasks"])
        self.complete(outcome="rejected")
        self.revise()
        self.complete("attempt-two")
        current = manager.inspect_execution(self.root, "feature-one")
        before = self.files()
        report = self.insights.accepted_task_quality_report(self.root, "feature-one")
        self.assertEqual("sdlc-accepted-task-quality-report", report["kind"])
        self.assertEqual(binding(self.plan), report["binding"])
        self.assertEqual(state.digest(current["record"]), report["recordDigest"])
        task = report["tasks"][0]
        self.assertEqual("implement", task["taskId"])
        self.assertEqual("result-attempt-two", task["resultId"])
        self.assertEqual("attempt-two", task["acceptedAttemptId"])
        self.assertEqual(["attempt-two"], task["attemptIds"])
        self.assertEqual(0, task["rejectionCount"])
        self.assertEqual(1, task["criterionCount"])
        self.assertEqual("worker-verification-with-operator-judgment", task["acceptanceBasis"])
        self.assertEqual(state.digest(current["state"]["tasks"]["implement"]["acceptance"]),
                         task["acceptanceDigest"])
        self.assertEqual(state.digest(current["receipts"]["result-attempt-two"]["result"]),
                         task["resultDigest"])
        self.assertEqual(report, self.insights.validate_accepted_task_quality_report(report))
        self.assertEqual(report, self.insights.verify_accepted_task_quality_report(self.root, report))
        schema = json.loads((SCRIPTS.parent / "contracts" /
                             "execution-quality-report.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(set(task), set(schema["properties"]["tasks"]["items"]["required"]))
        self.assertEqual(state.digest({key: value for key, value in report.items() if key != "reportDigest"}),
                         report["reportDigest"])
        self.assertNotIn("Independent evidence check", json.dumps(report))
        self.assertEqual(before, self.files())
        self.assertEqual(report, self.insights.accepted_task_quality_report(self.root, "feature-one"))

        invalid = copy.deepcopy(report)
        invalid["tasks"][0]["acceptanceBasis"] = "unverified"
        invalid["reportDigest"] = state.digest({key: value for key, value in invalid.items()
                                                 if key != "reportDigest"})
        self.issue(lambda: self.insights.validate_accepted_task_quality_report(invalid))
        invalid = copy.deepcopy(report)
        invalid["tasks"][0]["rejectionCount"] += 1
        self.issue(lambda: self.insights.validate_accepted_task_quality_report(invalid))
        invalid["reportDigest"] = state.digest({key: value for key, value in invalid.items()
                                                 if key != "reportDigest"})
        self.assertEqual(invalid, self.insights.validate_accepted_task_quality_report(invalid))
        self.issue(lambda: self.insights.verify_accepted_task_quality_report(self.root, invalid))
        invalid = copy.deepcopy(report)
        invalid["tasks"][0]["acceptedAttemptId"] = "not-in-attempts"
        invalid["reportDigest"] = state.digest({key: value for key, value in invalid.items()
                                                 if key != "reportDigest"})
        self.issue(lambda: self.insights.validate_accepted_task_quality_report(invalid))
        self.revise()
        self.issue(lambda: self.insights.verify_accepted_task_quality_report(self.root, report))

    def test_quality_report_cli_is_explicit_and_read_only(self):
        self.complete()
        before = self.files()
        command = [sys.executable, "-B", str(SCRIPTS / "manage_insights.py"), "quality",
                   "--project-root", str(self.root), "--execution-id", "feature-one"]
        output = subprocess.run(command, capture_output=True, text=True, cwd=self.root)
        self.assertEqual(0, output.returncode, output.stderr)
        self.assertEqual(self.insights.accepted_task_quality_report(self.root, "feature-one"),
                         json.loads(output.stdout))
        self.assertEqual(before, self.files())
        saved = self.root / "quality.json"
        saved.write_text(output.stdout, encoding="utf-8")
        verify = subprocess.run([
            sys.executable, "-B", str(SCRIPTS / "manage_insights.py"), "verify-quality",
            "--project-root", str(self.root), "--input", str(saved),
        ], capture_output=True, text=True, cwd=self.root)
        self.assertEqual(0, verify.returncode, verify.stderr)
        self.assertEqual(json.loads(output.stdout), json.loads(verify.stdout))
        repeated = subprocess.run([*command, "--execution-id", "feature-one"],
                                  capture_output=True, text=True, cwd=self.root)
        self.assertNotEqual(0, repeated.returncode)
        self.assertEqual("", repeated.stdout)
        self.revise()
        stale = subprocess.run([
            sys.executable, "-B", str(SCRIPTS / "manage_insights.py"), "verify-quality",
            "--project-root", str(self.root), "--input", str(saved),
        ], capture_output=True, text=True, cwd=self.root)
        self.assertNotEqual(0, stale.returncode)
        self.assertEqual("", stale.stdout)
        self.assertIn("E_INSIGHTS_DERIVATION", stale.stderr)

    def test_analytics_selected_order_is_canonical(self):
        other = copy.deepcopy(self.plan)
        other["executionId"] = "another"
        manager.import_plan(self.root, other)
        left = self.insights.analyze_executions(self.root, ["feature-one", "another"])
        right = self.insights.analyze_executions(self.root, ["another", "feature-one"])
        self.assertEqual(left, right)

    def test_analysis_corruption_is_not_hidden_and_writer_lock_is_read_only(self):
        lock = manager.lock_path(self.root)
        lock.write_text("unowned", encoding="ascii")
        before = self.files()
        self.assertTrue(self.insights.build_snapshot(self.root, "feature-one")["writerLockPresent"])
        self.insights.analyze_executions(self.root, ["feature-one"])
        self.assertEqual(before, self.files())
        manager.execution_path(self.root, "feature-one").write_text("{}", encoding="ascii")
        self.issue(lambda: self.insights.build_snapshot(self.root, "feature-one"))
        self.issue(lambda: self.insights.analyze_executions(self.root, ["feature-one"]))

    def test_proposals_are_inactive_insufficient_and_review_never_adopts(self):
        self.complete()
        before = self.files()
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        self.assertFalse(proposal["active"])
        self.assertEqual("proposed", proposal["status"])
        self.assertEqual([], proposal["routingRecommendations"])
        self.assertTrue(proposal["estimates"])
        self.assertTrue(all(item["estimateMs"] is None for item in proposal["estimates"]))
        self.assertEqual(proposal, self.insights.validate_proposal(proposal))
        for approved, status in ((True, "approved"), (False, "rejected")):
            reviewed = self.insights.review_proposal(proposal, approved, "Independent proposal review")
            self.assertEqual(status, reviewed["status"])
            self.assertFalse(reviewed["active"])
            self.assertEqual(proposal["proposalDigest"], reviewed["review"]["proposalDigest"])
            self.assertEqual(reviewed, self.insights.validate_proposal(reviewed))
        self.assertEqual(before, self.files())
        self.assertEqual("proposed", proposal["status"])

    def test_proposal_complete_samples_and_metadata_changes_are_separate(self):
        for index in range(3):
            self.complete(f"attempt-{index}")
            if index < 2:
                self.revise()
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        declared = [item for item in proposal["estimates"] if item["basis"] == "manager-recorded-interval"]
        self.assertEqual(1, len(declared))
        self.assertEqual(3, declared[0]["sampleCount"])
        self.assertIsInstance(declared[0]["estimateMs"], int)
        self.revise()
        self.plan["tasks"][0]["title"] = "Different work"
        self.plan["revision"] += 1
        manager.import_plan(self.root, self.plan)
        self.complete("attempt-four")
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        declared = [item for item in proposal["estimates"] if item["basis"] == "manager-recorded-interval"]
        self.assertEqual([1, 3], sorted(item["sampleCount"] for item in declared))

    def test_proposal_tampering_unknown_fields_versions_and_forged_evidence(self):
        self.complete()
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        for key, value in (("active", True), ("schemaVersion", 2), ("unexpected", 1)):
            changed = copy.deepcopy(proposal)
            changed[key] = value
            self.issue(lambda: self.insights.validate_proposal(changed))
        changed = copy.deepcopy(proposal)
        changed["estimates"][0]["estimateMs"] = 999
        changed["proposalDigest"] = state.digest({k: v for k, v in changed.items() if k != "proposalDigest"})
        self.issue(lambda: self.insights.validate_proposal(changed))
        changed = copy.deepcopy(proposal)
        changed["analysis"]["sources"][0]["record"]["revisions"][0]["acceptances"] = {}
        self.issue(lambda: self.insights.validate_proposal(changed))
        self.issue(lambda: self.insights.review_proposal(proposal, 1, "Not a boolean"))
        self.issue(lambda: self.insights.review_proposal(proposal, True, ""))

    def observation(self, identifier="observation-one"):
        return {
            "schemaVersion": 1, "id": identifier, "binding": binding(self.plan),
            "taskId": "implement", "attemptId": "attempt-one",
            "source": {"kind": "manual-declaration", "hostId": None, "hostBuild": None, "callId": None},
            "requestedModel": None, "observedModel": None, "inventoryDigest": None,
            "window": {"clockId": "clock-one", "startMs": 100, "endMs": 150},
            "durationMs": 25, "usage": {"requests": None, "inputTokens": None, "outputTokens": None},
            "pricing": None,
        }

    def test_real_telemetry_retention_filtering_and_source_separation(self):
        self.complete()
        telemetry.configure_telemetry(self.root, {"schemaVersion": 1, "enabled": True})
        telemetry.record_observation(self.root, self.observation())
        other_plan = copy.deepcopy(self.plan)
        other_plan["executionId"] = "another"
        manager.import_plan(self.root, other_plan)
        current = manager.inspect_execution(self.root, "another")
        manager.approve_plan(self.root, "another", current["planDigest"], current["policyDigest"])
        manager.record_task(self.root, "another", "implement", "ready")
        manager.record_task(self.root, "another", "implement", "start", "other-attempt")
        other = self.observation("observation-other")
        other["binding"], other["attemptId"] = binding(other_plan), "other-attempt"
        telemetry.record_observation(self.root, other)
        telemetry.configure_telemetry(self.root, {"schemaVersion": 1, "enabled": False})
        before = self.files()
        analysis = self.insights.analyze_executions(self.root, ["feature-one"])
        self.assertFalse(analysis["telemetry"]["enabled"])
        self.assertEqual(1, len(analysis["telemetry"]["observations"]))
        self.assertEqual(0, analysis["summary"]["missingTelemetryAttemptCount"])
        self.assertEqual(25, analysis["telemetry"]["observations"][0]["observation"]["durationMs"])
        self.assertIsNone(analysis["telemetry"]["costs"][0]["costMinor"])
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        self.assertTrue(all(item["basis"] != "host-observed-duration" for item in proposal["estimates"]))
        self.assertEqual(proposal, self.insights.validate_proposal(proposal))
        self.assertEqual(before, self.files())
        telemetry.telemetry_path(self.root).write_text('{"schemaVersion":1}', encoding="ascii")
        self.issue(lambda: self.insights.analyze_executions(self.root, ["feature-one"]))

    def test_recomputed_digest_cannot_hide_float_counts(self):
        self.complete()
        telemetry.configure_telemetry(self.root, {"schemaVersion": 1, "enabled": True})
        telemetry.record_observation(self.root, self.observation())
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        changed = copy.deepcopy(proposal)
        changed["estimates"][0]["sampleCount"] = 1.0
        changed["proposalDigest"] = state.digest({k: v for k, v in changed.items() if k != "proposalDigest"})
        self.issue(lambda: self.insights.validate_proposal(changed))

    def test_recomputed_digest_cannot_hide_forged_host_context(self):
        self.complete()
        telemetry.configure_telemetry(self.root, {"schemaVersion": 1, "enabled": True})
        telemetry.record_observation(self.root, self.observation())
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        changed = copy.deepcopy(proposal)
        observation = changed["analysis"]["telemetry"]["observations"][0]["observation"]
        observation["source"] = {"kind": "host-observation", "hostId": "fake-host", "hostBuild": "fake",
                                 "callId": "fake-call"}
        fake_estimate = copy.deepcopy(changed["estimates"][0])
        fake_estimate.update(basis="host-observed-duration", source={
            "hostId": "fake-host", "hostBuild": "fake", "observedModel": None, "inventoryDigest": None,
        })
        fake_estimate["samples"][0].update(observationId=observation["id"], durationMs=25)
        changed["estimates"].insert(0, fake_estimate)
        changed["analysis"]["analysisDigest"] = state.digest({
            k: v for k, v in changed["analysis"].items() if k != "analysisDigest"
        })
        changed["proposalDigest"] = state.digest({k: v for k, v in changed.items() if k != "proposalDigest"})
        self.issue(lambda: self.insights.validate_proposal(changed))

    def test_cli_snapshot_analyze_propose_review_validate_and_strict_errors(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", str(SCRIPTS / "manage_insights.py"), *args],
                                  capture_output=True, text=True, cwd=self.root)

        for command in ("snapshot", "analyze", "propose"):
            output = run(command, "--project-root", str(self.root), "--execution-id", "feature-one")
            self.assertEqual(0, output.returncode, output.stderr)
            self.assertEqual(1, json.loads(output.stdout)["schemaVersion"])
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        path = self.root / "proposal.json"
        path.write_text(json.dumps(proposal), encoding="utf-8")
        before = self.files()
        for command in ("validate", "review"):
            args = [command, "--project-root", str(self.root), "--input", str(path)]
            if command == "review":
                args += ["--decision", "approved", "--reason", "Reviewed"]
            output = run(*args)
            self.assertEqual(0, output.returncode, output.stderr)
            self.assertFalse(json.loads(output.stdout)["active"])
        self.assertEqual(before, self.files())
        path.write_text('{"schemaVersion":1,"schemaVersion":1}', encoding="ascii")
        output = run("validate", "--project-root", str(self.root), "--input", str(path))
        self.assertNotEqual(0, output.returncode)
        self.assertIn("error[", output.stderr)
        self.assertEqual("", output.stdout)
        self.assertNotEqual(0, run("snapshot", "--execution-id", "feature-one").returncode)

    def test_cli_snapshot_repeated_id_is_rejected(self):
        output = subprocess.run([
            sys.executable, "-B", str(SCRIPTS / "manage_insights.py"), "snapshot",
            "--project-root", str(self.root), "--execution-id", "feature-one", "--execution-id", "feature-one",
        ], capture_output=True, text=True, cwd=self.root)
        self.assertNotEqual(0, output.returncode)
        self.assertEqual("", output.stdout)
        self.assertIn("error[", output.stderr)

    def test_real_native_receipt_attribution_cost_rates_and_unknown_work(self):
        from tests.test_native_execution import HOST
        import execution_profiles
        import native_execution

        execution_profiles.install_profiles(self.root, dry_run=False)
        self.approve()
        task_brief = brief(self.plan)
        task_brief["guidance"] = []
        request = native_execution.prepare_request(self.root, "feature-one", task_brief, "developer", HOST)
        native_execution.start_request(self.root, request, state.digest(request))
        snapshot = self.insights.build_snapshot(self.root, "feature-one")
        self.assertEqual(1, snapshot["controls"]["unknownNativeAttemptCount"])
        receipt = {"schemaVersion": 1, "requestDigest": state.digest(request),
                   "hostId": HOST["id"], "hostBuild": HOST["build"], "callId": "call-one",
                   "result": result(self.plan)}
        native_execution.receive_receipt(self.root, request, receipt, "result-one")
        manager.accept_task(self.root, "feature-one", {
            "schemaVersion": 1, "taskId": "implement", "attemptId": "attempt-one", "resultId": "result-one",
            "acceptanceCriteria": ["AC-1"], "revision": "baseline", "command": "python -m unittest",
            "summary": "Independent check",
        })
        telemetry.configure_telemetry(self.root, {"schemaVersion": 1, "enabled": True})
        for index, currency in enumerate(("USD", "EUR")):
            pricing = {"currency": currency, "rateVersion": f"rate-{index}", "unit": "input-token",
                       "units": 1000, "priceMinor": 2}
            inventory = {"schemaVersion": 1, "hostId": HOST["id"], "hostBuild": HOST["build"],
                         "source": "host-observation",
                         "models": [{"id": "model-one", "available": True, "pricing": pricing}]}
            supplied = self.observation(f"observation-{index}")
            supplied.update(observedModel="model-one", inventoryDigest=state.digest(inventory), pricing=pricing)
            supplied["source"] = {"kind": "host-observation", "hostId": HOST["id"],
                                  "hostBuild": HOST["build"], "callId": "call-one"}
            supplied["window"].update(startMs=100 + index * 100, endMs=150 + index * 100)
            supplied["usage"]["inputTokens"] = 1500
            telemetry.record_observation(self.root, supplied, inventory)
        analysis = self.insights.analyze_executions(self.root, ["feature-one"])
        self.assertEqual(["USD", "EUR"], [item["currency"] for item in analysis["telemetry"]["costs"]])
        self.assertEqual([3, 3], [item["costMinor"] for item in analysis["telemetry"]["costs"]])
        self.assertNotIn("totalCost", analysis["summary"])
        report = self.insights.accepted_task_cost_report(self.root, "feature-one")
        self.assertIsNone(report["tasks"][0]["costMinor"])
        self.assertIn("duplicate-call-observation", report["tasks"][0]["reasonCodes"])
        self.assertIn("pricing-incomparable", report["tasks"][0]["reasonCodes"])
        proposal = self.insights.propose_estimates(self.root, ["feature-one"])
        self.assertFalse(any(item["basis"] == "host-observed-duration" for item in proposal["estimates"]))
        self.assertEqual(proposal, self.insights.validate_proposal(proposal))

    def test_accepted_task_cost_report_keeps_unknown_cost_null_and_binds_evidence(self):
        from tests.test_native_execution import HOST
        import execution_profiles
        import native_execution

        execution_profiles.install_profiles(self.root, dry_run=False)
        self.approve()
        task_brief = brief(self.plan)
        task_brief["guidance"] = []
        request = native_execution.prepare_request(self.root, "feature-one", task_brief, "developer", HOST)
        native_execution.start_request(self.root, request, state.digest(request))
        receipt = {
            "schemaVersion": 1, "requestDigest": state.digest(request),
            "hostId": HOST["id"], "hostBuild": HOST["build"], "callId": "call-one",
            "result": result(self.plan),
        }
        native_execution.receive_receipt(self.root, request, receipt, "result-one")
        manager.accept_task(self.root, "feature-one", {
            "schemaVersion": 1, "taskId": "implement", "attemptId": "attempt-one",
            "resultId": "result-one", "acceptanceCriteria": ["AC-1"],
            "revision": "baseline", "command": "python -m unittest",
            "summary": "Independent validation",
        })

        report = self.insights.accepted_task_cost_report(self.root, "feature-one")

        self.assertEqual(1, len(report["tasks"]))
        self.assertIsNone(report["tasks"][0]["costMinor"])
        self.assertEqual(["usage-not-observed"], report["tasks"][0]["reasonCodes"])
        self.assertEqual(["attempt-one"], report["tasks"][0]["attemptIds"])
        self.assertEqual([], report["tasks"][0]["observationIds"])
        self.assertEqual(1, report["tasks"][0]["expectedCallCount"])
        self.assertEqual(0, report["tasks"][0]["observedCallCount"])
        self.assertEqual(state.digest(manager.inspect_execution(
            self.root, "feature-one",
        )["record"]), report["recordDigest"])

        telemetry.configure_telemetry(self.root, {"schemaVersion": 1, "enabled": True})
        pricing = {
            "currency": "USD", "rateVersion": "rate-one", "unit": "input-token",
            "units": 1000, "priceMinor": 2,
        }
        inventory = {
            "schemaVersion": 1, "hostId": HOST["id"], "hostBuild": HOST["build"],
            "source": "host-observation",
            "models": [{"id": "model-one", "available": True, "pricing": pricing}],
        }
        observation = self.observation()
        observation.update(
            observedModel="model-one", inventoryDigest=state.digest(inventory), pricing=pricing,
        )
        observation["source"] = {
            "kind": "host-observation", "hostId": HOST["id"],
            "hostBuild": HOST["build"], "callId": "call-one",
        }
        observation["usage"]["inputTokens"] = 1500
        telemetry.record_observation(self.root, observation, inventory)
        report = self.insights.accepted_task_cost_report(self.root, "feature-one")
        task_cost = report["tasks"][0]

        self.assertEqual(3, task_cost["costMinor"])
        self.assertEqual(("USD", "rate-one"), (task_cost["currency"], task_cost["rateVersion"]))
        self.assertEqual(["input-token"], task_cost["pricingUnits"])
        self.assertEqual(["model-one"], task_cost["observedModels"])
        self.assertEqual(["observation-one"], task_cost["observationIds"])
        self.assertEqual(1, task_cost["expectedCallCount"])
        self.assertEqual(1, task_cost["observedCallCount"])
        self.assertEqual("worker-verification-with-operator-judgment", task_cost["acceptanceBasis"])
        self.assertEqual([], task_cost["reasonCodes"])
        self.assertEqual(report, self.insights.validate_accepted_task_cost_report(report))
        invalid = copy.deepcopy(report)
        invalid["unexpected"] = True
        invalid["reportDigest"] = state.digest({
            key: value for key, value in invalid.items() if key != "reportDigest"
        })
        self.issue(lambda: self.insights.validate_accepted_task_cost_report(invalid))
        invalid = copy.deepcopy(report)
        invalid["tasks"][0]["observedCallCount"] = 1.0
        invalid["reportDigest"] = state.digest({
            key: value for key, value in invalid.items() if key != "reportDigest"
        })
        self.issue(lambda: self.insights.validate_accepted_task_cost_report(invalid))
        output = subprocess.run([
            sys.executable, "-B", str(SCRIPTS / "manage_insights.py"), "costs",
            "--project-root", str(self.root), "--execution-id", "feature-one",
        ], capture_output=True, text=True, cwd=self.root)
        self.assertEqual(0, output.returncode, output.stderr)
        self.assertEqual(report, json.loads(output.stdout))
        repeated = subprocess.run([
            sys.executable, "-B", str(SCRIPTS / "manage_insights.py"), "costs",
            "--project-root", str(self.root), "--execution-id", "feature-one",
            "--execution-id", "feature-one",
        ], capture_output=True, text=True, cwd=self.root)
        self.assertNotEqual(0, repeated.returncode)
        self.assertEqual("", repeated.stdout)
        self.assertIn("error[E_INSIGHTS_SELECTION]", repeated.stderr)

    def test_accepted_task_cost_report_does_not_hide_unobserved_retry_attempt(self):
        from tests.test_native_execution import HOST
        import execution_profiles
        import native_execution

        execution_profiles.install_profiles(self.root, dry_run=False)
        self.approve()
        manager.record_task(self.root, "feature-one", "implement", "ready")
        manager.record_task(self.root, "feature-one", "implement", "start", "attempt-one")
        task_brief = brief(self.plan)
        task_brief["attemptId"] = "attempt-one"
        failed = result(self.plan)
        failed.update(attemptId="attempt-one", status="failed")
        failed["verification"][0]["result"] = "failed"
        manager.receive_result(self.root, "feature-one", "result-one", task_brief, failed)
        with manager._transaction(self.root, "feature-one") as (_, record, revision):
            batch_digest = "sha256:" + "a" * 64
            manager._append_controller(record, revision, "BATCH_ATTEMPT_ACCOUNTED", "implement", "attempt-one", {
                "batchId": "review-batch", "batchDigest": batch_digest, "resultId": "result-one",
                "briefDigest": state.digest(revision["receipts"]["result-one"]["brief"]),
                "modelCalls": 1, "toolCalls": 0, "elapsedMs": 1, "inputBytes": 1, "outputBytes": 1,
            })
            manager._append_controller(record, revision, "TASK_RETRY_READY", "implement", "attempt-one", {
                "batchId": "review-batch", "batchDigest": batch_digest,
                "resultId": "result-one", "nextAttemptId": "attempt-two", "modelId": "model-one",
            })
        task_brief = brief(self.plan)
        task_brief["attemptId"] = "attempt-two"
        task_brief["guidance"] = []
        request = native_execution.prepare_request(self.root, "feature-one", task_brief, "developer", HOST)
        native_execution.start_request(self.root, request, state.digest(request))
        task_result = result(self.plan)
        task_result["attemptId"] = "attempt-two"
        receipt = {
            "schemaVersion": 1, "requestDigest": state.digest(request),
            "hostId": HOST["id"], "hostBuild": HOST["build"], "callId": "call-two",
            "result": task_result,
        }
        native_execution.receive_receipt(self.root, request, receipt, "result-two")
        manager.accept_task(self.root, "feature-one", {
            "schemaVersion": 1, "taskId": "implement", "attemptId": "attempt-two",
            "resultId": "result-two", "acceptanceCriteria": ["AC-1"],
            "revision": "baseline", "command": "python -m unittest",
            "summary": "Independent validation",
        })
        telemetry.configure_telemetry(self.root, {"schemaVersion": 1, "enabled": True})
        pricing = {
            "currency": "USD", "rateVersion": "rate-one", "unit": "input-token",
            "units": 1000, "priceMinor": 2,
        }
        inventory = {
            "schemaVersion": 1, "hostId": HOST["id"], "hostBuild": HOST["build"],
            "source": "host-observation",
            "models": [{"id": "model-one", "available": True, "pricing": pricing}],
        }
        observation = self.observation()
        observation.update(
            attemptId="attempt-two", observedModel="model-one",
            inventoryDigest=state.digest(inventory), pricing=pricing,
        )
        observation["source"] = {
            "kind": "host-observation", "hostId": HOST["id"],
            "hostBuild": HOST["build"], "callId": "call-two",
        }
        observation["usage"]["inputTokens"] = 1500
        telemetry.record_observation(self.root, observation, inventory)

        task_cost = self.insights.accepted_task_cost_report(self.root, "feature-one")["tasks"][0]

        self.assertIsNone(task_cost["costMinor"])
        self.assertEqual(2, task_cost["expectedCallCount"])
        self.assertEqual(["attempt-one", "attempt-two"], task_cost["attemptIds"])
        self.assertEqual(["attempt-usage-missing", "call-count-mismatch"], task_cost["reasonCodes"])
        quality = self.insights.accepted_task_quality_report(self.root, "feature-one")["tasks"][0]
        self.assertEqual(["attempt-one", "attempt-two"], quality["attemptIds"])
        self.assertEqual("attempt-two", quality["acceptedAttemptId"])
        self.assertEqual(0, quality["rejectionCount"])

    def test_project_local_ignore_proof_and_negation_are_real_git_checks(self):
        project = self.root / "enclosed"
        project.mkdir()
        ignore = self.root / ".gitignore"
        ignore.write_text("enclosed/.sdlc/local/\n", encoding="utf-8")
        manager.configure_policy(project, policy())
        manager.import_plan(project, self.plan)
        self.insights.build_snapshot(project, "feature-one")
        self.insights.analyze_executions(project, ["feature-one"])
        ignore.write_text("enclosed/.sdlc/local/\n!enclosed/.sdlc/local/\n", encoding="utf-8")
        self.issue(lambda: self.insights.build_snapshot(project, "feature-one"))
        self.issue(lambda: self.insights.analyze_executions(project, ["feature-one"]))

    def test_snapshot_unicode_and_large_integer_digest_contract(self):
        self.plan["revision"] += 1
        self.plan["tasks"][0].update(title="<script> Ω 😀 plain metadata", estimateMs=2**63 - 1)
        manager.import_plan(self.root, self.plan)
        snapshot = self.insights.build_snapshot(self.root, "feature-one")
        self.assertEqual(2**63 - 1, snapshot["tasks"][0]["estimateMs"])
        self.assertEqual("<script> Ω 😀 plain metadata", snapshot["tasks"][0]["title"])
        self.assertEqual(state.digest({k: v for k, v in snapshot.items() if k != "snapshotDigest"}),
                         snapshot["snapshotDigest"])

    def test_corrupt_selected_stored_attribution_fails_analysis_without_fallback(self):
        self.complete()
        telemetry.configure_telemetry(self.root, {"schemaVersion": 1, "enabled": True})
        telemetry.record_observation(self.root, self.observation())
        store = telemetry.inspect_telemetry(self.root)["store"]
        store["observations"][0]["observation"]["source"] = {
            "kind": "host-observation", "hostId": "fake-host", "hostBuild": "fake", "callId": "fake-call",
        }
        path = telemetry.telemetry_path(self.root)
        path.write_text(json.dumps(store), encoding="utf-8")
        before = self.files()
        self.issue(lambda: self.insights.analyze_executions(self.root, ["feature-one"]))
        self.assertEqual(before, self.files())

    def test_aggregate_capacity_is_explicit_without_pruning_records(self):
        from tests.test_execution_contracts import task

        large = plan()
        large["tasks"] = []
        for index in range(130):
            item = task(f"task-{index}")
            item.update(title="Ω" * 2000, produces=[f"output-{index}"], ownership=[f"src/file-{index}.py"])
            large["tasks"].append(item)
        for identifier in ("large-one", "large-two"):
            large["executionId"] = identifier
            manager.import_plan(self.root, large)
        before = self.files()
        self.issue(lambda: self.insights.analyze_executions(self.root, ["large-one", "large-two"]))
        self.assertEqual(before, self.files())
        self.assertEqual(130, len(self.insights.build_snapshot(self.root, "large-one")["tasks"]))

    def test_new_schema_roots_and_offline_refs(self):
        fixtures = {
            "execution-snapshot": self.insights.build_snapshot(self.root, "feature-one"),
            "execution-analysis": self.insights.analyze_executions(self.root, ["feature-one"]),
            "execution-proposal": self.insights.propose_estimates(self.root, ["feature-one"]),
            "execution-cost-report": self.insights.accepted_task_cost_report(self.root, "feature-one"),
            "execution-quality-report": self.insights.accepted_task_quality_report(self.root, "feature-one"),
        }
        schemas = {}
        for path in (SCRIPTS.parent / "contracts").glob("*.schema.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            if "$id" in data:
                schemas[data["$id"]] = data
        for name, fixture in fixtures.items():
            path = SCRIPTS.parent / "contracts" / (name + ".schema.json")
            self.assertTrue(path.is_file(), f"Strict {name} contract is unavailable")
            schema = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(fixture), set(schema["required"]))
            self.assertEqual(set(fixture), set(schema["properties"]))
            self.assertFalse(schema["additionalProperties"])

            def refs(node):
                if isinstance(node, dict):
                    if "$ref" in node:
                        base, _, pointer = node["$ref"].partition("#")
                        target = schemas[base] if base else schema
                        for component in pointer.lstrip("/").split("/") if pointer else ():
                            target = target[component]
                    for child in node.values():
                        refs(child)
                elif isinstance(node, list):
                    for child in node:
                        refs(child)

            refs(schema)


if __name__ == "__main__":
    unittest.main()
