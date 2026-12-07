import hashlib
import importlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_execution_contracts import SCRIPTS
from artifact_contracts import ContractIssue


if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import execution_workspaces as workspaces


class ExecutionWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "config", "user.name", "SDLC test"], cwd=self.root, check=True)
        subprocess.run(
            ["git", "config", "user.email", "sdlc-test@example.invalid"], cwd=self.root, check=True,
        )
        (self.root / ".gitignore").write_text(".sdlc/\n", encoding="utf-8")
        source = self.root / "src" / "feature.py"
        source.parent.mkdir()
        source.write_bytes(b"source\n")
        subprocess.run(["git", "add", "--all"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "source fixture"], cwd=self.root, check=True)
        self.batch = {
            "schemaVersion": 3,
            "executionId": "feature-one",
            "batchId": "edit-batch",
            "tasks": [
                {"taskId": task_id, "attempts": [{"attemptId": attempt_id}]}
                for task_id, attempt_id in (
                    ("implement", "attempt-one"), ("other", "attempt-two"),
                )
            ],
        }
        self.binding = workspaces.derive_source_binding(self.root, self.batch)

    def reservation(self, index=0):
        return {
            **self.binding["workspaces"][index],
            "sourceCommit": self.binding["sourceCommit"],
            "sourceTree": self.binding["sourceTree"],
        }

    def test_provisioned_worktree_is_detached_registered_and_not_reused(self):
        provision = getattr(workspaces, "provision_workspace", None)
        self.assertTrue(callable(provision), "manager-owned Git worktree provisioning is missing")

        reservation = self.reservation()
        path = provision(self.root, reservation)
        expected = self.root / ".git" / "sdlc" / "worktrees" / reservation["workspaceId"][3:]
        self.assertEqual(expected, path)
        self.assertTrue(path.is_dir())
        self.assertTrue((path / ".git").is_file())
        self.assertEqual(
            reservation["sourceCommit"],
            subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=path, check=True,
                capture_output=True, text=True,
            ).stdout.strip(),
        )
        self.assertEqual(
            reservation["sourceTree"],
            subprocess.run(
                ["git", "rev-parse", "HEAD^{tree}"], cwd=path, check=True,
                capture_output=True, text=True,
            ).stdout.strip(),
        )
        self.assertEqual(path, workspaces.validate_workspace(self.root, reservation))
        with self.assertRaises(ContractIssue) as caught:
            provision(self.root, reservation)
        self.assertEqual("E_ORCHESTRATION_WORKSPACE", caught.exception.code)
        self.assertTrue(path.is_dir())

    def test_provision_refuses_an_existing_unregistered_workspace_path(self):
        reservation = self.reservation()
        target = workspaces.workspace_path(self.root, reservation["workspaceId"])
        target.parent.mkdir(parents=True)
        target.mkdir()

        with self.assertRaises(ContractIssue) as caught:
            workspaces.provision_workspace(self.root, reservation)

        self.assertEqual("E_ORCHESTRATION_WORKSPACE", caught.exception.code)
        self.assertTrue(target.is_dir())

    def test_provision_refuses_primary_source_drift(self):
        reservation = self.reservation()
        (self.root / "src" / "feature.py").write_text("changed\n", encoding="utf-8")

        with self.assertRaises(ContractIssue) as caught:
            workspaces.provision_workspace(self.root, reservation)

        self.assertEqual("E_ORCHESTRATION_SOURCE", caught.exception.code)
        self.assertFalse(workspaces.workspace_path(self.root, reservation["workspaceId"]).exists())

    def test_source_binding_refuses_a_linked_worktree_root(self):
        linked_container = tempfile.TemporaryDirectory()
        self.addCleanup(linked_container.cleanup)
        linked_root = Path(linked_container.name) / "linked"
        subprocess.run(
            ["git", "worktree", "add", "--detach", str(linked_root), "HEAD"],
            cwd=self.root, check=True, capture_output=True, text=True,
        )
        self.addCleanup(
            subprocess.run,
            ["git", "worktree", "remove", "--force", str(linked_root)],
            cwd=self.root, check=True, capture_output=True, text=True,
        )

        with self.assertRaises(ContractIssue) as caught:
            workspaces.derive_source_binding(linked_root, self.batch)

        self.assertEqual("E_ORCHESTRATION_SOURCE", caught.exception.code)

    def test_source_binding_refuses_gitlinks(self):
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=self.root, check=True,
            capture_output=True, text=True,
        ).stdout.strip()
        subprocess.run(
            ["git", "update-index", "--add", "--cacheinfo", f"160000,{commit},vendor/module"],
            cwd=self.root, check=True,
        )
        subprocess.run(["git", "commit", "-qm", "record gitlink"], cwd=self.root, check=True)

        with self.assertRaises(ContractIssue) as caught:
            workspaces.derive_source_binding(self.root, self.batch)

        self.assertEqual("E_ORCHESTRATION_SOURCE", caught.exception.code)

    def test_source_binding_refuses_active_content_filters(self):
        (self.root / ".gitattributes").write_text(
            "src/feature.py filter=custom\n", encoding="utf-8",
        )
        subprocess.run(["git", "add", ".gitattributes"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "add active filter"], cwd=self.root, check=True)

        with self.assertRaises(ContractIssue) as caught:
            workspaces.derive_source_binding(self.root, self.batch)

        self.assertEqual("E_ORCHESTRATION_SOURCE", caught.exception.code)

    @unittest.skipUnless(os.name == "nt", "Windows junction behavior")
    def test_workspace_path_refuses_a_reparse_point_parent(self):
        reservation = self.reservation()
        worktrees = self.root / ".git" / "sdlc" / "worktrees"
        worktrees.parent.mkdir(parents=True)
        external = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: os.rmdir(external))
        self.addCleanup(lambda: os.rmdir(worktrees))
        result = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(worktrees), str(external)],
            capture_output=True, text=True,
        )
        if result.returncode:
            self.skipTest("directory junction creation is unavailable")

        with self.assertRaises(ContractIssue):
            workspaces.workspace_path(self.root, reservation["workspaceId"])

    def test_capture_result_binds_worker_tree_changed_paths_and_patch(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        (workspace / "src" / "feature.py").write_text("worker edit\n", encoding="utf-8")
        (workspace / "src" / "new.py").write_text("worker addition\n", encoding="utf-8")
        capture = getattr(workspaces, "capture_result", None)
        self.assertTrue(callable(capture), "manager-owned worktree result capture is missing")

        snapshot = capture(self.root, reservation, ["src/feature.py", "src/new.py"])

        diff = subprocess.run(
            ["git", "diff", "--binary", "--no-ext-diff", "--no-textconv",
             self.binding["sourceTree"], snapshot["resultTree"], "--"],
            cwd=workspace, check=True, capture_output=True,
        ).stdout
        self.assertEqual(["src/feature.py", "src/new.py"], snapshot["changedPaths"])
        self.assertEqual(
            "sha256:" + hashlib.sha256(diff).hexdigest(),
            snapshot["patchDigest"],
        )
        self.assertEqual(
            snapshot["resultTree"],
            subprocess.run(
                ["git", "write-tree"], cwd=workspace, check=True,
                capture_output=True, text=True,
            ).stdout.strip(),
        )
        self.assertEqual(
            "source\n", (self.root / "src" / "feature.py").read_text(encoding="utf-8"),
        )
        self.assertEqual(
            "", subprocess.run(
                ["git", "status", "--porcelain=v1", "-z"], cwd=self.root, check=True,
                capture_output=True, text=True,
            ).stdout,
        )

    def test_capture_rejects_out_of_ownership_changes(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        (workspace / "src" / "new.py").write_text("outside ownership\n", encoding="utf-8")

        with self.assertRaises(ContractIssue) as caught:
            workspaces.capture_result(self.root, reservation, ["src/feature.py"])

        self.assertEqual("E_ORCHESTRATION_RESULT", caught.exception.code)

    def test_capture_refuses_hidden_index_entries_and_active_filters(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        subprocess.run(
            ["git", "update-index", "--assume-unchanged", "--", "src/feature.py"],
            cwd=workspace, check=True,
        )
        with self.assertRaises(ContractIssue) as caught:
            workspaces.capture_result(self.root, reservation, ["src/feature.py"])
        self.assertEqual("E_ORCHESTRATION_RESULT", caught.exception.code)

        subprocess.run(
            ["git", "update-index", "--no-assume-unchanged", "--", "src/feature.py"],
            cwd=workspace, check=True,
        )
        (workspace / ".gitattributes").write_text(
            "src/feature.py filter=custom\n", encoding="utf-8",
        )
        with self.assertRaises(ContractIssue) as caught:
            workspaces.capture_result(self.root, reservation, ["src/feature.py"])
        self.assertEqual("E_ORCHESTRATION_RESULT", caught.exception.code)

    def test_capture_does_not_add_ignored_workspace_files_to_result(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        excluded = self.root / ".git" / "info" / "exclude"
        with excluded.open("a", encoding="utf-8") as stream:
            stream.write("\n*.secret\n")
        (workspace / "src" / "token.secret").write_text("not a result\n", encoding="utf-8")

        snapshot = workspaces.capture_result(self.root, reservation, ["src/feature.py"])

        self.assertEqual([], snapshot["changedPaths"])
        self.assertNotIn(
            "src/token.secret",
            subprocess.run(
                ["git", "ls-tree", "-r", "--name-only", snapshot["resultTree"]],
                cwd=workspace, check=True, capture_output=True, text=True,
            ).stdout.splitlines(),
        )

    def test_bounded_file_root_resolves_only_the_reserved_workspace(self):
        state = importlib.import_module("execution_state")
        runtime = importlib.import_module("bounded_runtime")
        reservation = self.reservation()
        workspace_path = workspaces.provision_workspace(self.root, reservation)
        worker_file = workspace_path / "src" / "feature.py"
        worker_file.write_bytes(b"workspace copy\n")
        task_brief = {
            "taskId": "implement", "attemptId": "attempt-one",
            "ownership": ["src/feature.py"],
        }
        workspace_binding = {
            "batchId": "edit-batch", "batchDigest": state.digest({"batch": "approved"}),
            **{
                field: reservation[field]
                for field in ("workspaceId", "sourceCommit", "sourceTree")
            },
        }
        reserved_event = {
            "schemaVersion": 7, "type": "ISOLATED_EDIT_ATTEMPT_RESERVED",
            "taskId": "implement", "attemptId": "attempt-one",
            "payload": {
                **workspace_binding,
                "briefDigest": state.digest(task_brief),
                "ownershipDigest": state.digest(["src/feature.py"]),
            },
        }
        envelope = {
            "schemaVersion": 4,
            "request": {"binding": {"executionId": "feature-one"},
                        "brief": task_brief, "workspaceBinding": workspace_binding},
        }
        resolve_root = getattr(runtime, "_operation_root", None)
        self.assertTrue(callable(resolve_root), "bounded file operations lack workspace binding")

        operation_root = resolve_root(self.root, envelope, {"events": [reserved_event]})
        self.assertEqual(workspace_path, operation_root)
        self.assertEqual(b"source\n", runtime._bytes(self.root, "src/feature.py"))
        self.assertEqual(b"workspace copy\n", runtime._bytes(operation_root, "src/feature.py"))
        original_file = runtime.__file__
        runtime.__file__ = str(self.root / "skills" / "sdlc" / "scripts" / "bounded_runtime.py")
        try:
            with self.assertRaises(ContractIssue):
                runtime._path(
                    operation_root, "skills/sdlc/scripts/private.py", control_root=self.root,
                )
        finally:
            runtime.__file__ = original_file
        altered = {
            **envelope,
            "request": {
                **envelope["request"],
                "workspaceBinding": {**workspace_binding, "workspaceId": "ws-" + "0" * 64},
            },
        }
        with self.assertRaises(ContractIssue):
            resolve_root(self.root, altered, {"events": [reserved_event]})

    def test_result_claim_must_match_manager_captured_workspace_evidence(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        (workspace / "src" / "feature.py").write_text("worker edit\n", encoding="utf-8")
        snapshot = workspaces.capture_result(
            self.root, reservation, ["src/feature.py"],
        )
        claim = {
            "workspaceId": reservation["workspaceId"],
            "sourceCommit": reservation["sourceCommit"],
            "sourceTree": reservation["sourceTree"],
            **snapshot,
        }
        validate = getattr(workspaces, "validate_result_claim", None)
        self.assertTrue(callable(validate), "manager result evidence validation is missing")

        self.assertEqual(
            snapshot,
            validate(self.root, reservation, ["src/feature.py"], claim),
        )
        tampered = {**claim, "resultTree": "0" * len(snapshot["resultTree"])}
        with self.assertRaises(ContractIssue) as caught:
            validate(self.root, reservation, ["src/feature.py"], tampered)
        self.assertEqual("E_ORCHESTRATION_RESULT", caught.exception.code)

    def test_integration_verifies_exact_worker_paths_without_changing_primary_index(self):
        state = importlib.import_module("execution_state")
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        changed = workspace / "src" / "feature.py"
        changed.write_text("worker edit\n", encoding="utf-8")
        snapshot = workspaces.capture_result(self.root, reservation, ["src/feature.py"])
        claim = {
            "workspaceId": reservation["workspaceId"],
            "sourceCommit": reservation["sourceCommit"],
            "sourceTree": reservation["sourceTree"],
            **snapshot,
        }
        (self.root / "src" / "feature.py").write_text("worker edit\n", encoding="utf-8")
        index_before = subprocess.run(
            ["git", "write-tree"], cwd=self.root, check=True,
            capture_output=True, text=True,
        ).stdout.strip()
        verify = getattr(workspaces, "verify_integrated_result", None)
        self.assertTrue(callable(verify), "exact primary-path integration verification is missing")

        integration = verify(
            self.root, reservation, ["src/feature.py"], claim,
        )

        self.assertEqual(state.digest(["src/feature.py"]), integration["changedPathsDigest"])
        self.assertRegex(integration["integratedTree"], r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
        self.assertEqual(
            index_before,
            subprocess.run(
                ["git", "write-tree"], cwd=self.root, check=True,
                capture_output=True, text=True,
            ).stdout.strip(),
        )
        (self.root / "src" / "feature.py").write_text("conflicting edit\n", encoding="utf-8")
        with self.assertRaises(ContractIssue) as caught:
            verify(self.root, reservation, ["src/feature.py"], claim)
        self.assertEqual("E_ORCHESTRATION_INTEGRATION", caught.exception.code)

    def test_integration_refuses_primary_head_drift_after_workspace_reservation(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        (workspace / "src" / "feature.py").write_text("worker result\n", encoding="utf-8")
        snapshot = workspaces.capture_result(self.root, reservation, ["src/feature.py"])
        claim = {
            "workspaceId": reservation["workspaceId"],
            "sourceCommit": reservation["sourceCommit"],
            "sourceTree": reservation["sourceTree"],
            **snapshot,
        }
        unrelated = self.root / "src" / "unrelated.py"
        unrelated.write_text("advance primary HEAD\n", encoding="utf-8")
        subprocess.run(["git", "add", "src/unrelated.py"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "advance primary source"], cwd=self.root, check=True)
        (self.root / "src" / "feature.py").write_text("worker result\n", encoding="utf-8")

        with self.assertRaises(ContractIssue) as caught:
            workspaces.verify_integrated_result(
                self.root, reservation, ["src/feature.py"], claim,
            )

        self.assertEqual("E_ORCHESTRATION_INTEGRATION", caught.exception.code)

    def test_integration_refuses_primary_mode_mismatch(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        worker_file = workspace / "src" / "feature.py"
        worker_file.write_text("worker result\n", encoding="utf-8")
        # The on-disk bit is honoured where core.fileMode is true; the index bit covers Windows.
        worker_file.chmod(worker_file.stat().st_mode | 0o111)
        subprocess.run(
            ["git", "update-index", "--chmod=+x", "src/feature.py"],
            cwd=workspace, check=True,
        )
        snapshot = workspaces.capture_result(self.root, reservation, ["src/feature.py"])
        entry = subprocess.run(
            ["git", "ls-tree", snapshot["resultTree"], "src/feature.py"],
            cwd=self.root, check=True, capture_output=True, text=True,
        ).stdout
        self.assertTrue(entry.startswith("100755 blob "))
        claim = {
            "workspaceId": reservation["workspaceId"],
            "sourceCommit": reservation["sourceCommit"],
            "sourceTree": reservation["sourceTree"],
            **snapshot,
        }
        (self.root / "src" / "feature.py").write_text("worker result\n", encoding="utf-8")

        with self.assertRaises(ContractIssue) as caught:
            workspaces.verify_integrated_result(
                self.root, reservation, ["src/feature.py"], claim,
            )

        self.assertEqual("E_ORCHESTRATION_INTEGRATION", caught.exception.code)

    def test_integration_refuses_unreported_primary_files(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        (workspace / "src" / "feature.py").write_text("worker result\n", encoding="utf-8")
        snapshot = workspaces.capture_result(self.root, reservation, ["src/feature.py"])
        claim = {
            "workspaceId": reservation["workspaceId"],
            "sourceCommit": reservation["sourceCommit"],
            "sourceTree": reservation["sourceTree"],
            **snapshot,
        }
        (self.root / "src" / "feature.py").write_text("worker result\n", encoding="utf-8")
        (self.root / "src" / "stray.py").write_text("unreported change\n", encoding="utf-8")

        with self.assertRaises(ContractIssue) as caught:
            workspaces.verify_integrated_result(
                self.root, reservation, ["src/feature.py"], claim,
            )

        self.assertEqual("E_ORCHESTRATION_INTEGRATION", caught.exception.code)

    def test_integration_refuses_changed_path_drift_during_tree_capture(self):
        reservation = self.reservation()
        workspace = workspaces.provision_workspace(self.root, reservation)
        (workspace / "src" / "feature.py").write_text("worker result\n", encoding="utf-8")
        snapshot = workspaces.capture_result(self.root, reservation, ["src/feature.py"])
        claim = {
            "workspaceId": reservation["workspaceId"],
            "sourceCommit": reservation["sourceCommit"],
            "sourceTree": reservation["sourceTree"],
            **snapshot,
        }
        primary_file = self.root / "src" / "feature.py"
        primary_file.write_text("worker result\n", encoding="utf-8")
        original_git = workspaces._git

        def mutate_before_tree_capture(root, arguments, **options):
            if arguments == ["add", "--all"] and options.get("index_file") is not None:
                primary_file.write_text("changed during capture\n", encoding="utf-8")
            return original_git(root, arguments, **options)

        workspaces._git = mutate_before_tree_capture
        try:
            with self.assertRaises(ContractIssue) as caught:
                workspaces.verify_integrated_result(
                    self.root, reservation, ["src/feature.py"], claim,
                )
        finally:
            workspaces._git = original_git

        self.assertEqual("E_ORCHESTRATION_INTEGRATION", caught.exception.code)
