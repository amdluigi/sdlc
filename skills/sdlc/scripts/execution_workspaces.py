"""Manager-derived source and workspace identities for isolated execution."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from artifact_contracts import ContractIssue
import execution_contracts as contracts
import execution_manager as manager
import manage_metrics


_GIT_TIMEOUT_SECONDS = 10
_GIT_WORKTREE_TIMEOUT_SECONDS = 120
_WORKSPACE_ID_PREFIX = "ws-"


def _source_error(message):
    raise ContractIssue("E_ORCHESTRATION_SOURCE", "/sourceBinding", message)


def _result_error(message):
    raise ContractIssue("E_ORCHESTRATION_RESULT", "/result", message)


def _integration_error(message):
    raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/integration", message)


def _git(root, arguments, *, allow_missing=False, input_data=None, working_directory=None,
         timeout=_GIT_TIMEOUT_SECONDS, binary=False, index_file=None):
    executable = shutil.which("git")
    if executable is None:
        _source_error("Git is required to validate isolated-edit source")
    try:
        with tempfile.TemporaryDirectory(prefix="sdlc-git-check-") as temporary:
            temporary_path = Path(temporary)
            hooks = temporary_path / "hooks"
            hooks.mkdir()
            environment = os.environ.copy()
            redirected_repository_variables = {
                "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                "GIT_CEILING_DIRECTORIES", "GIT_EXEC_PATH", "GIT_CONFIG_COUNT",
                "GIT_CONFIG_PARAMETERS",
            }
            environment = {
                key: value for key, value in environment.items()
                if key.upper() not in redirected_repository_variables
                and not key.upper().startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
            }
            environment["GIT_TERMINAL_PROMPT"] = "0"
            environment["GIT_OPTIONAL_LOCKS"] = "0"
            if index_file is not None:
                environment["GIT_INDEX_FILE"] = str(index_file)
            command = [
                    executable, "--no-optional-locks",
                    "-c", f"core.hooksPath={hooks}",
                    "-c", "core.fsmonitor=false",
                    "-c", "submodule.recurse=false",
                    "-C", str(working_directory or root), *arguments,
                ]
            result = subprocess.run(
                command,
                stdin=subprocess.DEVNULL if input_data is None else None,
                input=input_data,
                capture_output=True,
                check=False,
                encoding=None if binary else "utf-8",
                errors=None if binary else "replace",
                env=environment,
                timeout=timeout,
            )
    except (OSError, subprocess.SubprocessError) as error:
        raise ContractIssue(
            "E_ORCHESTRATION_SOURCE", "/sourceBinding",
            "Git could not validate the isolated-edit source",
        ) from error
    if result.returncode and not (allow_missing and result.returncode == 1):
        _source_error("Git could not validate the isolated-edit source")
    return result.stdout


def _workspace_id(execution_id, batch_id, task_id, attempt_id):
    identity = {
        "schemaVersion": 1,
        "executionId": execution_id,
        "batchId": batch_id,
        "taskId": task_id,
        "attemptId": attempt_id,
    }
    encoded = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _WORKSPACE_ID_PREFIX + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _primary_source(project_root):
    root = manager._root(project_root)
    git_directory = root / ".git"
    try:
        metadata = git_directory.lstat()
    except OSError as error:
        raise ContractIssue(
            "E_ORCHESTRATION_SOURCE", "/sourceBinding",
            "isolated edits require a regular Git repository root",
        ) from error
    if manage_metrics._is_link_or_reparse(git_directory, metadata=metadata) or not stat.S_ISDIR(
        metadata.st_mode
    ):
        _source_error("isolated edits require a regular Git repository root")

    top_level = Path(_git(root, ["rev-parse", "--show-toplevel"]).strip()).resolve(strict=True)
    common_directory = Path(
        _git(root, ["rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    ).resolve(strict=True)
    expected_common = git_directory.resolve(strict=True)
    if os.path.normcase(str(top_level)) != os.path.normcase(str(root)) or (
        os.path.normcase(str(common_directory)) != os.path.normcase(str(expected_common))
    ):
        _source_error("isolated edits require a normal, non-linked Git worktree")
    if _git(root, ["rev-parse", "--show-superproject-working-tree"]).strip():
        _source_error("isolated edits do not support submodule roots")

    index_entries = _git(root, ["ls-files", "--stage", "-z"])
    if any(entry.startswith("160000 ") for entry in index_entries.split("\0")):
        _source_error("isolated edits do not support repositories containing submodules")
    index_flags = _git(root, ["ls-files", "-v", "-z"])
    if any(entry and entry[0] != "H" for entry in index_flags.split("\0")):
        _source_error("isolated edits do not support hidden or sparse index entries")
    tracked_paths = _git(root, ["ls-files", "-z"])
    if tracked_paths:
        filter_attributes = _git(
            root, ["check-attr", "--stdin", "-z", "filter"], input_data=tracked_paths,
        ).split("\0")
        if any(value not in ("", "unspecified", "unset")
               for value in filter_attributes[2::3]):
            _source_error("isolated edits do not support active Git content filters")
    if _git(root, ["status", "--porcelain=v1", "-z", "--untracked-files=all",
                   "--ignore-submodules=none"]):
        _source_error("isolated edits require a clean primary worktree and index")

    source_commit = _git(root, ["rev-parse", "--verify", "HEAD^{commit}"]).strip()
    source_tree = _git(root, ["rev-parse", "--verify", "HEAD^{tree}"]).strip()
    if not contracts.GIT_OBJECT_ID_PATTERN.fullmatch(source_commit) or (
        not contracts.GIT_OBJECT_ID_PATTERN.fullmatch(source_tree)
    ):
        _source_error("isolated edits require a committed source revision")
    return source_commit, source_tree


def _workspace_binding(reservation):
    if not isinstance(reservation, dict):
        raise ContractIssue("E_EXECUTION_BINDING", "/reservation", "expected a manager reservation")
    workspace_id = contracts._text(reservation.get("workspaceId"), "/workspaceId", 67)
    if not contracts.WORKSPACE_ID_PATTERN.fullmatch(workspace_id):
        raise ContractIssue("E_EXECUTION_BINDING", "/workspaceId", "invalid manager workspace identity")
    source = {}
    for field in ("sourceCommit", "sourceTree"):
        object_id = contracts._text(reservation.get(field), "/" + field, 64)
        if not contracts.GIT_OBJECT_ID_PATTERN.fullmatch(object_id):
            raise ContractIssue("E_EXECUTION_BINDING", "/" + field, "invalid Git source identity")
        source[field] = object_id
    return workspace_id, source


def workspace_path(project_root, workspace_id):
    workspace_id = contracts._text(workspace_id, "/workspaceId", 67)
    if not contracts.WORKSPACE_ID_PATTERN.fullmatch(workspace_id):
        raise ContractIssue("E_EXECUTION_BINDING", "/workspaceId", "invalid manager workspace identity")
    root = manager._root(project_root)
    git_directory = root / ".git"
    try:
        metadata = git_directory.lstat()
    except OSError as error:
        raise ContractIssue("E_ORCHESTRATION_SOURCE", "/workspaceId",
                            "isolated edits require a regular Git repository root") from error
    if manage_metrics._is_link_or_reparse(git_directory, metadata=metadata) or not stat.S_ISDIR(
        metadata.st_mode
    ):
        raise ContractIssue("E_ORCHESTRATION_SOURCE", "/workspaceId",
                            "isolated edits require a regular Git repository root")
    return manager._safe(
        root, git_directory / "sdlc" / "worktrees" / workspace_id[3:],
    )


def _canonical_path(path):
    return os.path.normcase(os.path.normpath(str(Path(path).resolve(strict=False))))


def _registered_worktrees(root):
    output = _git(root, ["worktree", "list", "--porcelain", "-z"])
    records = []
    for raw_record in output.split("\0\0"):
        fields = raw_record.split("\0")
        worktree = next((field[len("worktree "):] for field in fields
                         if field.startswith("worktree ")), None)
        if worktree is not None:
            records.append((worktree, fields))
    return records


def _ensure_worktree_parent(root, target):
    current = root / ".git"
    for part in ("sdlc", "worktrees"):
        current = manager._safe(root, current / part)
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            try:
                current.mkdir()
            except FileExistsError:
                pass
            metadata = current.lstat()
        except OSError as error:
            raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                                "cannot inspect the manager workspace directory") from error
        if manage_metrics._is_link_or_reparse(current, metadata=metadata) or not stat.S_ISDIR(
            metadata.st_mode
        ):
            raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                                "manager workspace directory is not a regular directory")
    if _canonical_path(current) != _canonical_path(target.parent):
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "manager workspace path is not derived from its identity")


def provision_workspace(project_root, reservation):
    workspace_id, source = _workspace_binding(reservation)
    root = manager._root(project_root)
    if _primary_source(root) != (source["sourceCommit"], source["sourceTree"]):
        _source_error("primary source differs from the exact approved workspace binding")
    target = workspace_path(root, workspace_id)
    _ensure_worktree_parent(root, target)
    try:
        target_metadata = target.lstat()
    except FileNotFoundError:
        target_metadata = None
    except OSError as error:
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "cannot inspect the requested workspace path") from error
    if target_metadata is not None:
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "workspace path already exists and will not be reused")
    if any(_canonical_path(path) == _canonical_path(target)
           for path, _ in _registered_worktrees(root)):
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "workspace identity is already registered and will not be reused")
    _git(
        root,
        ["worktree", "add", "--detach", "--",
         str(target), source["sourceCommit"]],
        timeout=_GIT_WORKTREE_TIMEOUT_SECONDS,
    )
    return validate_workspace(root, reservation)


def validate_workspace(project_root, reservation, *, require_primary_match=True):
    workspace_id, source = _workspace_binding(reservation)
    root = manager._root(project_root)
    target = workspace_path(root, workspace_id)
    try:
        target_metadata = target.lstat()
    except OSError as error:
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "reserved workspace is missing or unavailable") from error
    if manage_metrics._is_link_or_reparse(target, metadata=target_metadata) or not stat.S_ISDIR(
        target_metadata.st_mode
    ):
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "reserved workspace is not a regular directory")
    git_file = manager._safe(root, target / ".git")
    try:
        git_metadata = git_file.lstat()
        marker = git_file.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "reserved workspace has invalid Git registration metadata") from error
    if manage_metrics._is_link_or_reparse(git_file, metadata=git_metadata) or not stat.S_ISREG(
        git_metadata.st_mode
    ) or git_metadata.st_size > 4096 or not marker.startswith("gitdir: "):
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "reserved workspace has invalid Git registration metadata")

    top_level = Path(_git(root, ["rev-parse", "--show-toplevel"],
                          working_directory=target).strip()).resolve(strict=True)
    common_directory = Path(
        _git(root, ["rev-parse", "--path-format=absolute", "--git-common-dir"],
             working_directory=target).strip()
    ).resolve(strict=True)
    expected_common = (root / ".git").resolve(strict=True)
    head = _git(root, ["rev-parse", "--verify", "HEAD^{commit}"],
                working_directory=target).strip()
    tree = _git(root, ["rev-parse", "--verify", "HEAD^{tree}"],
                working_directory=target).strip()
    registrations = [
        fields for path, fields in _registered_worktrees(root)
        if _canonical_path(path) == _canonical_path(target)
    ]
    if (
        os.path.normcase(str(top_level)) != os.path.normcase(str(target.resolve(strict=True)))
        or os.path.normcase(str(common_directory)) != os.path.normcase(str(expected_common))
        or head != source["sourceCommit"] or tree != source["sourceTree"]
        or len(registrations) != 1
        or any(field in ("locked", "prunable") for field in registrations[0])
    ):
        raise ContractIssue("E_ORCHESTRATION_WORKSPACE", "/workspaceId",
                            "Git worktree registration or source binding differs")
    if require_primary_match and _primary_source(root) != (
        source["sourceCommit"], source["sourceTree"],
    ):
        _source_error("primary source differs from the exact approved workspace binding")
    return target


def capture_result(project_root, reservation, ownership):
    workspace = validate_workspace(project_root, reservation, require_primary_match=False)
    workspace_id, source = _workspace_binding(reservation)
    owned_paths = contracts._paths(ownership, "/ownership")
    if not owned_paths:
        _result_error("result capture requires nonempty manager-owned file paths")
    index_entries = _git(
        project_root, ["ls-files", "--stage", "-z"],
        working_directory=workspace, binary=True,
    )
    if any(entry.startswith(b"160000 ") for entry in index_entries.split(b"\0")):
        _result_error("isolated result capture does not support Git submodules")
    index_flags = _git(
        project_root, ["ls-files", "-v", "-z"],
        working_directory=workspace, binary=True,
    )
    if any(entry and entry[:1] != b"H" for entry in index_flags.split(b"\0")):
        _result_error("isolated result capture refuses hidden or sparse index entries")

    tracked_paths = _git(
        project_root, ["ls-files", "-z"], working_directory=workspace, binary=True,
    )
    changed_paths = _git(
        project_root,
        ["diff", "--name-only", "--no-renames", "-z", "HEAD"],
        working_directory=workspace, binary=True,
    )
    untracked_paths = _git(
        project_root, ["ls-files", "--others", "--exclude-standard", "-z"],
        working_directory=workspace, binary=True,
    )
    tracked = [path for path in tracked_paths.split(b"\0") if path]
    candidates = list(dict.fromkeys(
        path for path in (changed_paths + untracked_paths).split(b"\0") if path
    ))
    attribute_paths = list(dict.fromkeys(tracked + candidates))
    if attribute_paths:
        attributes = _git(
            project_root, ["check-attr", "--stdin", "-z", "filter"],
            input_data=b"\0".join(attribute_paths) + b"\0",
            working_directory=workspace, binary=True,
        ).split(b"\0")
        if any(value not in (b"", b"unspecified", b"unset") for value in attributes[2::3]):
            _result_error("isolated result capture refuses active Git content filters")

    for raw_path in candidates:
        try:
            relative = raw_path.decode("utf-8")
        except UnicodeError as error:
            raise ContractIssue(
                "E_ORCHESTRATION_RESULT", "/changedPaths",
                "changed paths must be valid UTF-8 project-relative paths",
            ) from error
        relative = contracts._path(relative, "/changedPaths")
        parts = relative.split("/")
        if parts[0].casefold() in (".git", ".sdlc") or (
            relative.casefold().startswith(".github/agents/")
        ):
            _result_error("isolated result changed a protected manager or profile path")
        path = manager._safe(workspace, workspace.joinpath(*parts))
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            continue
        except OSError as error:
            raise ContractIssue(
                "E_ORCHESTRATION_RESULT", "/changedPaths",
                "cannot inspect a changed workspace path",
            ) from error
        if manage_metrics._is_link_or_reparse(path, metadata=metadata) or (
            not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1
        ):
            _result_error("isolated result paths must be single-link regular files")

    try:
        _git(project_root, ["add", "--all"], working_directory=workspace)
        result_tree = _git(
            project_root, ["write-tree"], working_directory=workspace,
        ).strip()
        changed_output = _git(
            project_root,
            ["diff-tree", "--no-commit-id", "--no-renames", "--name-only", "-r", "-z",
             source["sourceTree"], result_tree],
            working_directory=workspace, binary=True,
        )
        patch = _git(
            project_root,
            ["diff", "--binary", "--no-ext-diff", "--no-textconv",
             source["sourceTree"], result_tree, "--"],
            working_directory=workspace, binary=True,
        )
    except ContractIssue as error:
        raise ContractIssue(
            "E_ORCHESTRATION_RESULT", "/result",
            "Git could not capture the isolated workspace result",
        ) from error
    try:
        changed = [path.decode("utf-8") for path in changed_output.split(b"\0") if path]
    except UnicodeError as error:
        raise ContractIssue(
            "E_ORCHESTRATION_RESULT", "/changedPaths",
            "changed paths must be valid UTF-8 project-relative paths",
        ) from error
    changed = sorted(changed)
    if len(changed) != len(set(changed)):
        _result_error("isolated result contains duplicate changed paths")
    if any(
        not any(
            path.casefold() == owner.casefold()
            or path.casefold().startswith(owner.casefold() + "/")
            for owner in owned_paths
        )
        for path in changed
    ):
        _result_error("isolated result changed paths exceed manager-owned paths")
    if not contracts.GIT_OBJECT_ID_PATTERN.fullmatch(result_tree):
        _result_error("Git returned an invalid isolated result tree identity")
    validate_workspace(
        project_root, {"workspaceId": workspace_id, **source}, require_primary_match=False,
    )
    return {
        "resultTree": result_tree,
        "changedPaths": changed,
        "patchDigest": "sha256:" + hashlib.sha256(patch).hexdigest(),
    }


def validate_result_claim(project_root, reservation, ownership, result):
    if not isinstance(result, dict):
        _result_error("isolated result claim must be an object")
    snapshot = capture_result(project_root, reservation, ownership)
    expected = {
        "workspaceId": reservation["workspaceId"],
        "sourceCommit": reservation["sourceCommit"],
        "sourceTree": reservation["sourceTree"],
        **snapshot,
    }
    if any(result.get(field) != value for field, value in expected.items()):
        _result_error("isolated result claim differs from manager-captured workspace evidence")
    return snapshot


def _tree_entries(root, tree):
    output = _git(
        root, ["ls-tree", "-r", "-z", "--full-tree", tree], binary=True,
    )
    entries = {}
    for entry in output.split(b"\0"):
        if not entry:
            continue
        try:
            metadata, raw_path = entry.split(b"\t", 1)
            mode, object_type, object_id = metadata.decode("ascii").split(" ")
            relative = raw_path.decode("utf-8")
            relative = contracts._path(relative, "/changedPaths")
        except (UnicodeError, ValueError, ContractIssue) as error:
            raise ContractIssue(
                "E_ORCHESTRATION_INTEGRATION", "/resultTree",
                "result tree contains an unsupported path or entry",
            ) from error
        entries[relative] = (mode, object_type, object_id)
    return entries


def _reject_active_filters(root, paths):
    if not paths:
        return
    attributes = _git(
        root, ["check-attr", "--stdin", "-z", "filter"],
        input_data=b"\0".join(paths) + b"\0", binary=True,
    ).split(b"\0")
    if any(value not in (b"", b"unspecified", b"unset") for value in attributes[2::3]):
        _integration_error("primary integration refuses active Git content filters")


def verify_integrated_result(
    project_root, reservation, ownership, result, *, base_tree=None, verify_full_tree=True,
):
    workspace_id, source = _workspace_binding(reservation)
    snapshot = validate_result_claim(project_root, reservation, ownership, result)
    changed_paths = snapshot["changedPaths"]
    root = manager._root(project_root)
    git_directory = root / ".git"
    try:
        git_metadata = git_directory.lstat()
    except OSError as error:
        raise ContractIssue(
            "E_ORCHESTRATION_INTEGRATION", "/projectRoot",
            "primary project root has no regular Git metadata",
        ) from error
    if manage_metrics._is_link_or_reparse(git_directory, metadata=git_metadata) or not stat.S_ISDIR(
        git_metadata.st_mode
    ):
        _integration_error("primary project root has no regular Git metadata")
    top_level = Path(
        _git(root, ["rev-parse", "--show-toplevel"]).strip()
    ).resolve(strict=True)
    common_directory = Path(
        _git(root, ["rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    ).resolve(strict=True)
    if os.path.normcase(str(top_level)) != os.path.normcase(str(root)) or (
        os.path.normcase(str(common_directory))
        != os.path.normcase(str(git_directory.resolve(strict=True)))
    ):
        _integration_error("integration requires the original primary Git worktree")
    primary_commit = _git(root, ["rev-parse", "--verify", "HEAD"]).strip()
    primary_tree = _git(root, ["rev-parse", "--verify", "HEAD^{tree}"]).strip()
    if (primary_commit, primary_tree) != (source["sourceCommit"], source["sourceTree"]):
        _integration_error("primary HEAD differs from the reserved source binding")
    tracked = _git(root, ["ls-files", "-z"], binary=True)
    untracked = _git(
        root, ["ls-files", "--others", "--exclude-standard", "-z"], binary=True,
    )
    primary_paths = list(dict.fromkeys(
        path for path in (tracked + untracked + b"\0".join(
            path.encode("utf-8") for path in changed_paths
        )).split(b"\0") if path
    ))
    _reject_active_filters(root, primary_paths)

    result_entries = _tree_entries(root, snapshot["resultTree"])
    base_entries = (
        _tree_entries(root, source["sourceTree"] if base_tree is None else base_tree)
        if verify_full_tree else None
    )
    for relative in changed_paths:
        path = manager._safe(root, root.joinpath(*relative.split("/")))
        expected = result_entries.get(relative)
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            metadata = None
        except OSError as error:
            raise ContractIssue(
                "E_ORCHESTRATION_INTEGRATION", "/changedPaths",
                "cannot inspect a primary integration path",
            ) from error
        if expected is None:
            if metadata is not None:
                _integration_error("primary deletion differs from the exact worker result")
            continue
        if expected[0] not in ("100644", "100755") or expected[1] != "blob":
            _integration_error("worker result contains a non-regular file")
        if metadata is None or manage_metrics._is_link_or_reparse(path, metadata=metadata) or (
            not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1
        ):
            _integration_error("primary integration paths must be single-link regular files")
        expected_content = _git(
            root, ["cat-file", "--filters", "--path=" + relative, expected[2]], binary=True,
        )
        try:
            actual_content = path.read_bytes()
        except OSError as error:
            raise ContractIssue(
                "E_ORCHESTRATION_INTEGRATION", "/changedPaths",
                "cannot read a primary integration path",
            ) from error
        if actual_content != expected_content:
            _integration_error("primary changed-path contents differ from the exact worker result")

    try:
        with tempfile.TemporaryDirectory(prefix="sdlc-integration-index-") as temporary:
            index_file = Path(temporary) / "index"
            _git(root, ["read-tree", primary_tree], index_file=index_file)
            _git(root, ["add", "--all"], index_file=index_file)
            index_entries = _git(
                root, ["ls-files", "--stage", "-z"], binary=True, index_file=index_file,
            )
            if any(entry.startswith(b"160000 ") for entry in index_entries.split(b"\0")):
                _integration_error("primary integration tree cannot contain Git submodules")
            integrated_tree = _git(
                root, ["write-tree"], index_file=index_file,
            ).strip()
    except ContractIssue as error:
        if error.code == "E_ORCHESTRATION_INTEGRATION":
            raise
        raise ContractIssue(
            "E_ORCHESTRATION_INTEGRATION", "/integratedTree",
            "Git could not capture the primary integration tree",
        ) from error
    if not contracts.GIT_OBJECT_ID_PATTERN.fullmatch(integrated_tree):
        _integration_error("Git returned an invalid primary integration tree identity")
    current_commit = _git(root, ["rev-parse", "--verify", "HEAD"]).strip()
    current_tree = _git(root, ["rev-parse", "--verify", "HEAD^{tree}"]).strip()
    if (current_commit, current_tree) != (primary_commit, primary_tree):
        _integration_error("primary HEAD changed during integration verification")
    integrated_entries = _tree_entries(root, integrated_tree)
    paths_to_verify = (
        set(base_entries) | set(integrated_entries) | set(changed_paths)
        if base_entries is not None else set(changed_paths)
    )
    for relative in paths_to_verify:
        expected = (
            result_entries.get(relative)
            if relative in changed_paths
            else base_entries.get(relative)
        )
        if integrated_entries.get(relative) != expected:
            _integration_error("primary integration tree differs from the exact worker result")
    import execution_state
    return {
        "integratedTree": integrated_tree,
        "changedPathsDigest": execution_state.digest(changed_paths),
        "resultTree": snapshot["resultTree"],
        "patchDigest": snapshot["patchDigest"],
        "workspaceId": workspace_id,
        **source,
    }


def derive_source_binding(project_root, batch):
    if not isinstance(batch, dict) or batch.get("schemaVersion") != 3:
        raise ContractIssue(
            "E_ORCHESTRATION_MODE", "/schemaVersion",
            "source bindings are available only for isolated-edit batches",
        )
    execution_id = contracts._id(batch.get("executionId"), "/executionId")
    batch_id = contracts._id(batch.get("batchId"), "/batchId")
    source_commit, source_tree = _primary_source(project_root)
    workspaces = []
    for task_index, item in enumerate(contracts._array(batch.get("tasks"), "/tasks", True)):
        task_id = contracts._id(item.get("taskId"), f"/tasks/{task_index}/taskId")
        for attempt_index, attempt in enumerate(
            contracts._array(item.get("attempts"), f"/tasks/{task_index}/attempts", True)
        ):
            attempt_id = contracts._id(
                attempt.get("attemptId"), f"/tasks/{task_index}/attempts/{attempt_index}/attemptId",
            )
            workspaces.append({
                "taskId": task_id,
                "attemptId": attempt_id,
                "workspaceId": _workspace_id(execution_id, batch_id, task_id, attempt_id),
            })
    return {
        "schemaVersion": 1,
        "sourceCommit": source_commit,
        "sourceTree": source_tree,
        "workspaces": workspaces,
    }


def validate_source_binding(value, batch):
    binding = contracts._object(
        value, "/sourceBinding", ("schemaVersion", "sourceCommit", "sourceTree", "workspaces"),
    )
    if type(binding["schemaVersion"]) is not int or binding["schemaVersion"] != 1:
        raise ContractIssue("E_EXECUTION_VERSION", "/sourceBinding/schemaVersion",
                            "only source binding version 1 is supported")
    for field in ("sourceCommit", "sourceTree"):
        object_id = contracts._text(binding[field], "/sourceBinding/" + field, 64)
        if not contracts.GIT_OBJECT_ID_PATTERN.fullmatch(object_id):
            raise ContractIssue("E_EXECUTION_BINDING", "/sourceBinding/" + field,
                                "invalid Git source identity")
    workspaces = contracts._array(binding["workspaces"], "/sourceBinding/workspaces", True)
    if len(workspaces) != len(batch["tasks"]):
        raise ContractIssue("E_EXECUTION_BINDING", "/sourceBinding/workspaces",
                            "source binding must identify every batch attempt")
    expected = []
    for item in batch["tasks"]:
        attempt = item["attempts"][0]
        expected.append({
            "taskId": item["taskId"],
            "attemptId": attempt["attemptId"],
            "workspaceId": _workspace_id(
                batch["executionId"], batch["batchId"], item["taskId"], attempt["attemptId"],
            ),
        })
    for index, (candidate, expected_item) in enumerate(zip(workspaces, expected)):
        candidate = contracts._object(
            candidate, f"/sourceBinding/workspaces/{index}", ("taskId", "attemptId", "workspaceId"),
        )
        if candidate != expected_item:
            raise ContractIssue(
                "E_EXECUTION_BINDING", f"/sourceBinding/workspaces/{index}",
                "workspace identity differs from the exact batch attempt",
            )
    return binding
