"""Explicit local batch consent, dependency scheduling and receipt-bound retries."""

import json
import re

from artifact_contracts import ContractIssue, semantic_fields
import execution_contracts as contracts
import execution_controls as controls
import execution_manager as manager
import execution_state as state
import execution_workspaces as workspaces


_ATTEMPT_LIMITS = {
    "maxIterations": 16, "maxToolCalls": 32, "maxInputBytes": 262144,
    "maxOutputBytes": 262144, "maxWallMs": 300000,
}
_BATCH_LIMITS = {
    "maxCalls": 256, "maxToolCalls": 256, "maxWallMs": 300000,
    "maxInputBytes": 262144, "maxOutputBytes": 262144,
}
_MAX_SCHEDULED_WORKERS = 2
_READ_ONLY_ACTIONS = frozenset(("read", "search"))


def _copy(value):
    return json.loads(contracts._encoded(value))


def terminal_reservations(events):
    from native_execution import BATCH_MARKER, RECEIPT_MARKER, REQUEST_MARKER
    pending = {}
    for event in events:
        identity = (event["taskId"], event["attemptId"])
        kind = event["type"]
        message = event["payload"].get("message", "")
        if kind == "TASK_PROGRESS_UPDATED" and message.startswith(BATCH_MARKER):
            pending[identity] = 4
        elif kind == "TASK_RETRY_READY":
            pending.pop(identity, None)
            pending[(event["taskId"], event["payload"]["nextAttemptId"])] = 8
        elif kind in ("VALIDATION_PASSED", "VALIDATION_FAILED", "TASK_FAILED"):
            pending.pop(identity, None)
        elif kind == "TASK_CANCELLED":
            pending = {key: count for key, count in pending.items() if key[0] != event["taskId"]}
        elif identity in pending and (
            kind in ("TASK_STARTED", "TASK_RESULT_RECEIVED", "BATCH_ATTEMPT_ACCOUNTED")
            or kind == "TASK_PROGRESS_UPDATED" and message.startswith((REQUEST_MARKER, RECEIPT_MARKER))
        ):
            pending[identity] -= 1
    return sum(pending.values())


def check_event_capacity(revision, kind, task_id, attempt_id, payload):
    proposed = {"type": kind, "taskId": task_id, "attemptId": attempt_id, "payload": payload or {}}
    events = [*revision["events"], proposed]
    reserved = terminal_reservations(events)
    if reserved and len(events) + reserved > contracts.MAX_ITEMS:
        raise ContractIssue("E_ORCHESTRATION_CAPACITY", "/events",
                            "batch receipt, accounting and independent judgment slots are reserved")


def validate_batch_contract(value):
    version = value.get("schemaVersion") if isinstance(value, dict) else None
    fields = (
        "schemaVersion", "batchId", "executionId", "planRevision", "tasks", "limits", "maxSpendMinor",
    ) + (("executionMode", "capabilityConstraints") if version in (2, 3) else ())
    data = contracts._object(value, "", fields)
    if type(data["schemaVersion"]) is not int or data["schemaVersion"] not in (1, 2, 3):
        raise ContractIssue("E_EXECUTION_VERSION", "/schemaVersion",
                            "only batch schema versions 1 through 3 are supported")
    if data["schemaVersion"] == 2:
        contracts._enum(data["executionMode"], "/executionMode", ("sequential", "read-only-parallel"))
    elif data["schemaVersion"] == 3:
        contracts._enum(data["executionMode"], "/executionMode", ("isolated-edit-parallel",))
    for field in ("batchId", "executionId"):
        contracts._id(data[field], "/" + field)
    contracts._number(data["planRevision"], "/planRevision")
    if data["maxSpendMinor"] is not None:
        contracts._number(data["maxSpendMinor"], "/maxSpendMinor", 0)
    limits = contracts._object(data["limits"], "/limits", tuple(_BATCH_LIMITS))
    for field, ceiling in _BATCH_LIMITS.items():
        if contracts._number(limits[field], "/limits/" + field, 1) > ceiling:
            raise ContractIssue("E_ORCHESTRATION_LIMIT", "/limits/" + field,
                                "batch limit exceeds the supported ceiling")
    tasks = contracts._array(data["tasks"], "/tasks", True)
    task_ids, attempt_ids = set(), set()
    for index, raw_task in enumerate(tasks):
        pointer = f"/tasks/{index}"
        item = contracts._object(raw_task, pointer, ("taskId", "role", "attempts"))
        contracts._id(item["taskId"], pointer + "/taskId")
        if item["taskId"] in task_ids:
            raise ContractIssue("E_ORCHESTRATION_DUPLICATE", pointer + "/taskId",
                                "batch task identity is duplicated")
        task_ids.add(item["taskId"])
        contracts._enum(item["role"], pointer + "/role", ("architecture", "developer", "testing", "review"))
        attempts = contracts._array(item["attempts"], pointer + "/attempts", True)
        if data["schemaVersion"] == 3 and len(attempts) != 1:
            raise ContractIssue("E_ORCHESTRATION_UNSUPPORTED", pointer + "/attempts",
                                "isolated edit batches admit one attempt per task")
        for attempt_index, raw_attempt in enumerate(attempts):
            attempt_pointer = f"{pointer}/attempts/{attempt_index}"
            attempt = contracts._object(raw_attempt, attempt_pointer, ("attemptId", "modelId", "limits", "brief"))
            contracts._id(attempt["attemptId"], attempt_pointer + "/attemptId")
            if attempt["attemptId"] in attempt_ids:
                raise ContractIssue("E_ORCHESTRATION_DUPLICATE", attempt_pointer + "/attemptId",
                                    "attempt identity is duplicated in the batch")
            attempt_ids.add(attempt["attemptId"])
            model_id = contracts._text(attempt["modelId"], attempt_pointer + "/modelId", 128)
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", model_id):
                raise ContractIssue("E_MODEL_ID", attempt_pointer + "/modelId", "invalid model identifier")
            attempt_limits = contracts._object(
                attempt["limits"], attempt_pointer + "/limits", tuple(_ATTEMPT_LIMITS)
            )
            for field, ceiling in _ATTEMPT_LIMITS.items():
                if contracts._number(attempt_limits[field], attempt_pointer + "/limits/" + field, 1) > ceiling:
                    raise ContractIssue("E_ORCHESTRATION_LIMIT", attempt_pointer + "/limits/" + field,
                                        "per-attempt limit exceeds the runtime ceiling")
            brief = contracts._object(attempt["brief"], attempt_pointer + "/brief", (
                "schemaVersion", "binding", "taskId", "attemptId", "allowedActions",
                "ownership", "guidance", "acceptanceCriteria", "verification",
            ))
            contracts._version(brief)
            contracts._id(brief["taskId"], attempt_pointer + "/brief/taskId")
            contracts._id(brief["attemptId"], attempt_pointer + "/brief/attemptId")
            if brief["taskId"] != item["taskId"] or brief["attemptId"] != attempt["attemptId"]:
                raise ContractIssue("E_ORCHESTRATION_BINDING", attempt_pointer + "/brief",
                                    "brief task and attempt identities must match the batch entry")
            if data["schemaVersion"] == 2 and data["executionMode"] == "read-only-parallel":
                if set(brief["allowedActions"]) - _READ_ONLY_ACTIONS or brief["ownership"]:
                    raise ContractIssue("E_ORCHESTRATION_UNSUPPORTED", attempt_pointer + "/brief",
                                        "parallel attempts require read/search actions and no owned paths")
            if data["schemaVersion"] == 3:
                actions = contracts._strings(brief["allowedActions"], attempt_pointer + "/brief/allowedActions", True)
                ownership = contracts._paths(brief["ownership"], attempt_pointer + "/brief/ownership")
                if "edit" not in actions or set(actions) - {"read", "search", "edit"} or not ownership:
                    raise ContractIssue("E_ORCHESTRATION_UNSUPPORTED", attempt_pointer + "/brief",
                                        "isolated edit attempts require owned paths and read/search/edit actions only")
    if data["schemaVersion"] == 3:
        if len(tasks) < 2:
            raise ContractIssue("E_ORCHESTRATION_MODE", "/tasks",
                                "isolated edit parallel mode requires at least two tasks")
        ownership_by_task = {}
        for item in data["tasks"]:
            scopes = [
                set(contracts._paths(attempt["brief"]["ownership"], "/tasks/ownership"))
                for attempt in item["attempts"]
            ]
            if any(scope != scopes[0] for scope in scopes[1:]):
                raise ContractIssue("E_ORCHESTRATION_OWNERSHIP", "/tasks",
                                    "attempts for one task must keep the same owned paths")
            ownership_by_task[item["taskId"]] = {path.casefold() for path in scopes[0]}
        task_ids = list(ownership_by_task)
        for index, task_id in enumerate(task_ids):
            for other_id in task_ids[index + 1:]:
                for path in ownership_by_task[task_id]:
                    if any(
                        path == other or path.startswith(other + "/") or other.startswith(path + "/")
                        for other in ownership_by_task[other_id]
                    ):
                        raise ContractIssue("E_ORCHESTRATION_OWNERSHIP", "/tasks",
                                            "isolated parallel tasks cannot claim overlapping paths")
    if data["schemaVersion"] in (2, 3):
        if data["executionMode"] == "read-only-parallel":
            if len(tasks) < 2:
                raise ContractIssue("E_ORCHESTRATION_MODE", "/tasks",
                                    "read-only parallel mode requires at least two tasks")
        import execution_routing
        capability_data, capability_models, _ = execution_routing.validate_batch_capability_constraints(
            data["capabilityConstraints"], data,
        )
        if capability_data["schemaVersion"] != 2:
            raise ContractIssue("E_ROUTING_CAPABILITY", "/capabilityConstraints/schemaVersion",
                                "version-2 and version-3 batches require a registry-backed capability snapshot")
        expected_models = {
            attempt["modelId"] for item in data["tasks"] for attempt in item["attempts"]
        }
        if set(capability_models) != expected_models:
            raise ContractIssue("E_ROUTING_CAPABILITY", "/capabilityConstraints/models",
                                "capability snapshot must declare exactly the batch models")
    return _copy(data)


def batch_digest(batch, plan_digest, execution_policy_digest, controls_digest, *, source_binding=None):
    for value in (plan_digest, execution_policy_digest, controls_digest):
        contracts._digest(value, "/batchDigest")
    batch = validate_batch_contract(batch)
    if batch["schemaVersion"] == 3:
        if source_binding is None:
            raise ContractIssue("E_EXECUTION_BINDING", "/sourceBinding",
                                "isolated-edit batch digest requires a manager-derived source binding")
        source_binding = workspaces.validate_source_binding(source_binding, batch)
        digest_version = 2
    else:
        if source_binding is not None:
            raise ContractIssue("E_EXECUTION_BINDING", "/sourceBinding",
                                "source bindings are valid only for isolated-edit batches")
        digest_version = 1
    return state.digest({
        "schemaVersion": digest_version, "batch": batch, "planDigest": plan_digest,
        "executionPolicyDigest": execution_policy_digest, "controlsDigest": controls_digest,
        **({"sourceBinding": source_binding} if source_binding is not None else {}),
    })


def _current_batch_digest(batch, current, store):
    return batch_digest(
        batch, current["planDigest"], current["policyDigest"], controls._digest(store),
        source_binding=current.get("sourceBinding"),
    )


def _prepared_batch(
    project_root, value, *, source_binding=None, accepted_integrated_tasks=(),
):
    batch = validate_batch_contract(value)
    if batch["maxSpendMinor"] is not None:
        raise ContractIssue("E_ORCHESTRATION_SPEND_UNAVAILABLE", "/maxSpendMinor",
                            "authoritative provider usage and pricing are unavailable")
    root = manager._root(project_root)
    manager._consent(root, enabled=True)
    store = controls._active(root)
    if store["schemaVersion"] not in (3, 4):
        raise ContractIssue("E_CONTROLS_CAPABILITY", "/", "explicit finite batch or autonomous controls are required")
    policy = store["policy"]
    if len(batch["tasks"]) > policy["maxBatchTasks"]:
        raise ContractIssue("E_ORCHESTRATION_LIMIT", "/tasks", "batch task count exceeds approved policy")
    for key, policy_key in (
        ("maxCalls", "maxBatchCalls"), ("maxToolCalls", "maxBatchToolCalls"),
        ("maxWallMs", "maxBatchWallMs"), ("maxInputBytes", "maxBatchInputBytes"),
        ("maxOutputBytes", "maxBatchOutputBytes"),
    ):
        if batch["limits"][key] > policy[policy_key]:
            raise ContractIssue("E_ORCHESTRATION_LIMIT", "/limits/" + key,
                                "batch exceeds the currently approved controls policy")
    attempts = 0
    reservations = {key: 0 for key in ("maxCalls", "maxToolCalls", "maxWallMs",
                                        "maxInputBytes", "maxOutputBytes")}
    permitted = set(policy["permittedModels"])
    record = manager._load(root, batch["executionId"])
    revision = record["revisions"][-1]
    current = manager.inspect_execution(root, batch["executionId"])
    plan_tasks = {task["id"]: task for task in current["plan"]["tasks"]}
    if batch["schemaVersion"] == 2 and batch["executionMode"] == "read-only-parallel":
        selected = {item["taskId"] for item in batch["tasks"]}
        planned = [plan_tasks.get(task_id) for task_id in selected]
        if any(item is None or item["execution"]["mode"] != "parallel"
               or item["execution"]["group"] is None or item["ownership"] for item in planned):
            raise ContractIssue("E_ORCHESTRATION_UNSUPPORTED", "/tasks",
                                "parallel batches require unowned tasks in an approved parallel group")
        groups = {item["execution"]["group"] for item in planned}
        if len(groups) != 1:
            raise ContractIssue("E_ORCHESTRATION_MODE", "/tasks",
                                "a parallel batch must bind one complete approved group")
        group = next(iter(groups))
        expected = {
            item["id"] for item in current["plan"]["tasks"]
            if item["execution"]["mode"] == "parallel" and item["execution"]["group"] == group
            and current["state"]["tasks"][item["id"]]["status"] != "accepted"
        }
        if selected != expected:
            raise ContractIssue("E_ORCHESTRATION_MODE", "/tasks",
                                "parallel batch must include every unresolved task in its group")
    elif batch["schemaVersion"] == 3:
        selected = {item["taskId"] for item in batch["tasks"]}
        accepted_integrated_tasks = set(accepted_integrated_tasks)
        if not accepted_integrated_tasks <= selected:
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/tasks",
                                "accepted integration peers must belong to this batch")
        planned = [plan_tasks.get(task_id) for task_id in selected]
        if any(item is None or item["execution"]["mode"] != "parallel"
               or item["execution"]["group"] is None or not item["ownership"] for item in planned):
            raise ContractIssue("E_ORCHESTRATION_UNSUPPORTED", "/tasks",
                                "isolated edit batches require owned tasks in an approved parallel group")
        groups = {item["execution"]["group"] for item in planned}
        if len(groups) != 1:
            raise ContractIssue("E_ORCHESTRATION_MODE", "/tasks",
                                "an isolated edit batch must bind one complete approved group")
        group = next(iter(groups))
        expected = {
            item["id"] for item in current["plan"]["tasks"]
            if item["execution"]["mode"] == "parallel" and item["execution"]["group"] == group
            and (
                current["state"]["tasks"][item["id"]]["status"] != "accepted"
                or item["id"] in accepted_integrated_tasks
            )
        }
        if selected != expected:
            raise ContractIssue("E_ORCHESTRATION_MODE", "/tasks",
                                "isolated edit batch must include every unresolved task in its group")
        for item in batch["tasks"]:
            planned_task = plan_tasks[item["taskId"]]
            ownership = set(planned_task["ownership"])
            if any(set(attempt["brief"]["ownership"]) != ownership for attempt in item["attempts"]):
                raise ContractIssue("E_ORCHESTRATION_OWNERSHIP", "/tasks",
                                    "attempt ownership must match the approved plan exactly")
    for index, item in enumerate(batch["tasks"]):
        if len(item["attempts"]) > min(policy["maxAttempts"], contracts.MAX_ITEMS):
            raise ContractIssue("E_ORCHESTRATION_LIMIT", f"/tasks/{index}/attempts",
                                "attempt allowance exceeds the approved controls policy")
        models = [attempt["modelId"] for attempt in item["attempts"]]
        if any(model not in permitted for model in models):
            raise ContractIssue("E_MODEL_DENIED", f"/tasks/{index}/attempts",
                                "every exact attempt model must already be permitted")
        if not policy["allowEscalation"] and len(set(models)) > 1:
            raise ContractIssue("E_CONTROLS_ESCALATION", f"/tasks/{index}/attempts",
                                "ordered model escalation is not permitted")
        for attempt in item["attempts"]:
            limits = attempt["limits"]
            reservations["maxCalls"] += limits["maxIterations"]
            reservations["maxToolCalls"] += limits["maxToolCalls"]
            reservations["maxWallMs"] += limits["maxWallMs"]
            reservations["maxInputBytes"] += limits["maxInputBytes"]
            reservations["maxOutputBytes"] += limits["maxOutputBytes"]
            validated_brief = contracts.validate_task_brief(attempt["brief"], revision["plan"])["data"]
            if validated_brief["taskId"] != item["taskId"] or validated_brief["attemptId"] != attempt["attemptId"]:
                raise ContractIssue("E_ORCHESTRATION_BINDING", f"/tasks/{index}/attempts",
                                    "attempt brief identity differs from its batch entry")
            planned = plan_tasks.get(item["taskId"])
            accepted_roles = {item["role"], "sdlc-" + item["role"]}
            if planned is None or planned["assignment"]["agent"].casefold() not in {
                name.casefold() for name in accepted_roles
            }:
                raise ContractIssue("E_NATIVE_ROLE", f"/tasks/{index}/role",
                                    "batch role does not match the approved plan assignment")
            if "execute" in validated_brief["allowedActions"]:
                raise ContractIssue("E_ORCHESTRATION_UNSUPPORTED", f"/tasks/{index}/attempts",
                                    "batch attempts do not authorize process execution")
            attempts += 1
    if any(reservations[key] > batch["limits"][key] for key in reservations):
        raise ContractIssue("E_ORCHESTRATION_LIMIT", "/limits",
                            "cumulative limit does not cover every approved bounded attempt")
    if batch["planRevision"] != current["plan"]["revision"]:
        raise ContractIssue("E_ORCHESTRATION_BINDING", "/planRevision", "batch does not bind the current plan")
    if not current["state"]["approved"]:
        raise ContractIssue("E_EXECUTION_APPROVAL", "/", "current manager plan approval is required")
    remaining = sum(
        8 for item in batch["tasks"]
        if current["state"]["tasks"][item["taskId"]]["status"] != "accepted"
        for attempt in item["attempts"]
        if attempt["attemptId"] not in current["state"]["attemptIds"]
        and attempt["attemptId"] != current["state"]["tasks"][item["taskId"]].get("pendingAttemptId")
    )
    remaining += terminal_reservations(revision["events"])
    if len(revision["events"]) + remaining > contracts.MAX_ITEMS:
        raise ContractIssue("E_ORCHESTRATION_CAPACITY", "/events",
                            "remaining ledger cannot hold all bounded attempts and terminal judgments")
    selected = {item["taskId"] for item in batch["tasks"]}
    selected_order = {item["taskId"]: index for index, item in enumerate(batch["tasks"])}
    for item in batch["tasks"]:
        planned = plan_tasks.get(item["taskId"])
        if planned is None:
            raise ContractIssue("E_ORCHESTRATION_REFERENCE", "/tasks", "batch references an unknown task")
        accepted = current["state"]["tasks"][item["taskId"]]["status"] == "accepted"
        missing = [parent for parent in planned["prerequisites"]
                   if current["state"]["tasks"][parent]["status"] != "accepted" and (
                       parent not in selected or selected_order[parent] > selected_order[item["taskId"]]
                   )]
        if missing and not accepted:
            raise ContractIssue("E_ORCHESTRATION_DEPENDENCY", "/tasks",
                                "unaccepted prerequisites must be included in the batch or accepted first")
    if batch["schemaVersion"] == 3:
        binding = (
            workspaces.derive_source_binding(root, batch)
            if source_binding is None
            else workspaces.validate_source_binding(source_binding, batch)
        )
        current = {**current, "sourceBinding": binding}
    return root, batch, store, current


def _retry_candidate(record, item, projected, batch, approved_digest):
    prior = projected["attemptId"]
    candidates = item["attempts"]
    prior_index = next((index for index, candidate in enumerate(candidates)
                        if candidate["attemptId"] == prior), None)
    if prior_index is None:
        return "not-retryable", None
    from native_execution import _metadata
    if not any(entry["resultId"] == projected["resultId"] for entry in _metadata(record)):
        return "unknown-barrier", None
    revision = record["revisions"][-1]
    receipt = revision["receipts"].get(projected["resultId"])
    if receipt is None or not _retryable(receipt["result"]):
        return "not-retryable", None
    accounted = any(
        isinstance(event, dict) and event.get("schemaVersion") in (2, 4, 5)
        and event["type"] == "BATCH_ATTEMPT_ACCOUNTED"
        and event["payload"]["batchId"] == batch["batchId"]
        and event["payload"]["batchDigest"] == approved_digest
        and event["payload"]["resultId"] == projected["resultId"]
        for event in revision["events"]
    )
    if not accounted:
        return "unknown-barrier", None
    if prior_index + 1 >= len(candidates):
        return "attempts-exhausted", None
    return "ready", candidates[prior_index + 1]


def _scheduling_proposal(root, batch, store, current, capabilities=None):
    plan_tasks = {task["id"]: task for task in current["plan"]["tasks"]}
    task_states = current["state"]["tasks"]
    batch_tasks = {item["taskId"]: item for item in batch["tasks"]}
    pending_cancellation = any(item["status"] == "pending" for item in store["cancelRequests"])
    peer_unresolved = not pending_cancellation and manager._other_execution_unresolved(root, batch["executionId"])
    unknown_native = (not pending_cancellation and not peer_unresolved and store["safetyActivated"]
                      and controls._project_has_unknown_native(root))
    autonomous = store["policy"]["mode"] == "autonomous"
    try:
        controls.batch_approval(root, batch)
        approval_state = "approved"
    except ContractIssue as error:
        if error.code != "E_ORCHESTRATION_APPROVAL":
            raise
        approval_state = "stale" if batch["batchId"] in store["batchApprovals"] else "not-approved"
    decisions = {}
    digest = _current_batch_digest(batch, current, store)
    if capabilities is not None:
        capability_data, capability_models, capability_tasks = capabilities
        identities = {item["id"]: item for item in capability_data["models"]}

    for item in batch["tasks"]:
        task_id = item["taskId"]
        planned = plan_tasks[task_id]
        allow_reported_peers = (
            batch["schemaVersion"] == 2
            and batch["executionMode"] == "read-only-parallel"
            and planned["execution"]["mode"] == "parallel"
        )
        task_state = task_states[task_id]
        retry_status, retry_spec = (None, None)
        if task_state["status"] == "reported" and task_state["reportedStatus"] == "failed":
            retry_status, retry_spec = _retry_candidate(current["record"], item, task_state, batch, digest)
        elif task_state["status"] == "ready" and task_state.get("pendingAttemptId") is not None:
            retry_spec = next((candidate for candidate in item["attempts"]
                               if candidate["attemptId"] == task_state["pendingAttemptId"]), None)
            retry_status = "ready" if retry_spec is not None else "history-conflict"
        prerequisites_accepted = all(
            task_states[parent]["status"] == "accepted" for parent in planned["prerequisites"]
        )
        decision = {
            "taskId": task_id,
            "eligible": True,
            "executionMode": "serial",
            "wave": None,
            "requestedModel": (retry_spec or item["attempts"][0])["modelId"],
            "prerequisitesAccepted": prerequisites_accepted,
            "ownershipState": "claimed" if planned["ownership"] else "none",
            "reasonCodes": [],
            "approvalState": approval_state,
            "requiresApproval": approval_state != "approved",
            "resourceLimits": {
                "batch": _copy(batch["limits"]),
                "attempts": [{
                    "attemptId": attempt["attemptId"], "limits": _copy(attempt["limits"]),
                } for attempt in item["attempts"]],
            },
        }
        if capabilities is not None:
            model_id = decision["requestedModel"]
            missing = sorted(capability_tasks[task_id] - capability_models[model_id])
            decision["requiredCapabilities"] = sorted(capability_tasks[task_id])
            decision["missingCapabilities"] = missing
            if capability_data["schemaVersion"] == 2:
                decision["providerId"] = identities[model_id]["providerId"]
                decision["vendor"] = identities[model_id]["vendor"]
        if store["paused"]:
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["execution-paused"])
        elif pending_cancellation:
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["cancellation-pending"])
        elif peer_unresolved:
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["other-execution-unresolved"])
        elif task_state["status"] == "accepted":
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["already-accepted"])
        elif task_state["status"] == "running" or (
            task_state["status"] == "blocked" and task_state["blockedFrom"] == "running"
        ):
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["unknown-outcome"])
        elif task_state["status"] == "blocked":
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["manager-blocked"])
        elif task_state["status"] == "cancelled":
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["task-cancelled"])
        elif retry_status is not None and retry_spec is None:
            decision.update(eligible=False, executionMode="blocked", reasonCodes=[retry_status])
        elif task_state["status"] in ("reported", "failed") and retry_spec is None:
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["waiting-for-review"])
        elif task_state["status"] not in ("waiting", "ready") and retry_spec is None:
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["unknown-outcome"])
        elif unknown_native:
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["unconfirmed-native-work"])
        elif not prerequisites_accepted:
            decision.update(eligible=False, executionMode="blocked",
                            reasonCodes=["prerequisite-unaccepted"])
        elif any(
            identifier != task_id and (
                other["status"] in ("running", "blocked")
                or not autonomous and other["status"] == "reported" and not (
                    allow_reported_peers
                    and identifier in batch_tasks
                    and plan_tasks[identifier]["execution"]["group"] == planned["execution"]["group"]
                )
            )
            for identifier, other in task_states.items()
        ):
            decision.update(eligible=False, executionMode="blocked", reasonCodes=["other-task-unresolved"])
        elif capabilities is not None and missing:
            decision.update(eligible=False, executionMode="blocked",
                            reasonCodes=["capability-declaration-missing"])
        elif retry_spec is not None:
            decision["reasonCodes"] = [
                "preapproved-retry" if approval_state == "approved" else "retry-approval-required"
            ]
        elif planned["execution"]["mode"] == "sequential":
            decision["reasonCodes"] = ["sequential-default"]
        decisions[task_id] = decision

    next_wave = 0
    processed_groups = set()
    for item in batch["tasks"]:
        task_id = item["taskId"]
        planned = plan_tasks[task_id]
        decision = decisions[task_id]
        if not decision["eligible"]:
            continue
        if planned["execution"]["mode"] == "sequential":
            decision["wave"] = next_wave
            next_wave += 1
            continue

        group = planned["execution"]["group"]
        if group in processed_groups:
            continue
        processed_groups.add(group)
        members = [
            candidate["id"] for candidate in current["plan"]["tasks"]
            if candidate["execution"]["mode"] == "parallel"
            and candidate["execution"]["group"] == group
            and task_states[candidate["id"]]["status"] != "accepted"
            and not (
                batch["schemaVersion"] == 2
                and batch["executionMode"] == "read-only-parallel"
                and task_states[candidate["id"]]["status"] == "reported"
                and not decisions[candidate["id"]]["eligible"]
            )
        ]
        selected = {member for member in members if member in batch_tasks}
        retry_reasons = (["preapproved-retry"], ["retry-approval-required"])
        if any(decisions[member]["eligible"] and decisions[member]["reasonCodes"] in retry_reasons
               for member in selected):
            for member in members:
                member_decision = decisions.get(member)
                if member_decision is not None and member_decision["eligible"]:
                    if member_decision["reasonCodes"] not in retry_reasons:
                        member_decision["reasonCodes"] = ["parallel-group-blocked"]
                    member_decision["wave"] = next_wave
                    next_wave += 1
            continue
        if selected != set(members):
            fallback = "parallel-group-incomplete"
        elif any(not decisions[member]["eligible"] for member in members):
            fallback = "parallel-group-blocked"
        elif batch["schemaVersion"] == 3:
            if any(
                not plan_tasks[member]["ownership"]
                or any(
                    not set(attempt["brief"]["ownership"]) == set(plan_tasks[member]["ownership"])
                    or not set(attempt["brief"]["allowedActions"]) <= {"read", "search", "edit"}
                    for attempt in batch_tasks[member]["attempts"]
                )
                for member in members
            ):
                fallback = "isolation-unqualified"
            else:
                fallback = None
        elif any(
            plan_tasks[member]["ownership"]
            or any(
                not set(attempt["brief"]["allowedActions"]) <= _READ_ONLY_ACTIONS
                for attempt in batch_tasks[member]["attempts"]
            )
            for member in members
        ):
            fallback = "isolation-unqualified"
        else:
            fallback = None

        if fallback:
            for member in members:
                member_decision = decisions.get(member)
                if member_decision is not None and member_decision["eligible"]:
                    member_decision["reasonCodes"] = [fallback]
                    member_decision["wave"] = next_wave
                    next_wave += 1
            continue

        if len(members) == 1:
            decision = decisions[members[0]]
            if batch["schemaVersion"] == 3:
                decision.update(eligible=False, executionMode="blocked",
                                reasonCodes=["isolated-edit-singleton"])
            else:
                decision["reasonCodes"] = ["parallel-singleton"]
            decision["wave"] = next_wave
            next_wave += 1
            continue

        for offset in range(0, len(members), _MAX_SCHEDULED_WORKERS):
            wave_members = members[offset:offset + _MAX_SCHEDULED_WORKERS]
            parallel = len(wave_members) > 1
            for member in wave_members:
                member_decision = decisions[member]
                member_decision["executionMode"] = "parallel" if parallel else "serial"
                member_decision["ownershipState"] = (
                    "claimed" if batch["schemaVersion"] == 3 else "none"
                )
                member_decision["reasonCodes"] = [
                    ("isolated-edit-parallel" if batch["schemaVersion"] == 3 else "read-only-parallel")
                    if parallel else "concurrency-limit"
                ]
                member_decision["wave"] = next_wave
            next_wave += 1

    proposal = {
        "schemaVersion": 2 if capabilities is not None else 1,
        "mode": "proposal-only",
        "dispatch": False,
        "maxConcurrentWorkers": _MAX_SCHEDULED_WORKERS,
        "decisions": [decisions[item["taskId"]] for item in batch["tasks"]],
    }
    if capabilities is not None:
        proposal["capabilityConstraintsDigest"] = state.digest(capability_data)
        proposal["capabilityEvidence"] = ("registry-declared-unverified"
                                          if capability_data["schemaVersion"] == 2
                                          else "operator-supplied-unverified")
        if capability_data["schemaVersion"] == 2:
            proposal["registryDigest"] = capability_data["registryDigest"]
    return proposal


def _preview_batch(root, batch, store, current, capabilities=None):
    digest = _current_batch_digest(batch, current, store)
    projection = current["state"]["tasks"]
    eligible = []
    for item in batch["tasks"]:
        task_state = projection[item["taskId"]]
        eligible.append({
            "taskId": item["taskId"], "status": task_state["status"],
            "attempts": len(item["attempts"]), "nextAttemptId": item["attempts"][0]["attemptId"],
        })
    preview = {
        **semantic_fields(), "batchId": batch["batchId"], "batchDigest": digest,
        "planDigest": current["planDigest"], "executionPolicyDigest": current["policyDigest"],
        "controlsDigest": controls._digest(store),
        "taskCount": len(batch["tasks"]), "cumulativeLimits": batch["limits"],
        "schedule": eligible, "spend": "unavailable-not-capped",
        "schedulingProposal": _scheduling_proposal(root, batch, store, current, capabilities),
        "dispatch": "not-started",
    }
    if batch["schemaVersion"] == 3:
        preview["sourceBinding"] = current["sourceBinding"]
    return preview


def preview_batch(project_root, value):
    root, batch, store, current = _prepared_batch(project_root, value)
    if batch["schemaVersion"] in (2, 3):
        import execution_routing
        capabilities = execution_routing.validate_batch_capability_constraints(
            batch["capabilityConstraints"], batch,
        )
        return _preview_batch(root, batch, store, current, capabilities)
    return _preview_batch(root, batch, store, current)


def preview_batch_with_capabilities(project_root, value, capability_constraints):
    from execution_routing import validate_batch_capability_constraints
    root, batch, store, current = _prepared_batch(project_root, value)
    capabilities = validate_batch_capability_constraints(capability_constraints, batch)
    return _preview_batch(root, batch, store, current, capabilities)


def next_parallel_wave(project_root, value, approved_digest):
    root, batch, store, current = _prepared_batch(project_root, value)
    if batch["schemaVersion"] != 2 or batch["executionMode"] != "read-only-parallel":
        raise ContractIssue("E_ORCHESTRATION_MODE", "/executionMode",
                            "parallel wave selection requires a version-2 read-only batch")
    approval = controls.batch_approval(root, batch)
    expected = _current_batch_digest(batch, current, store)
    if approved_digest != approval["batchDigest"] or expected != approved_digest:
        raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest",
                            "parallel wave selection requires current exact batch approval")
    active = state.parallel_reservations(current["events"])
    import execution_routing
    capabilities = execution_routing.validate_batch_capability_constraints(
        batch["capabilityConstraints"], batch,
    )
    proposal = _scheduling_proposal(root, batch, store, current, capabilities)
    candidates = [
        decision for decision in proposal["decisions"]
        if decision["eligible"] and decision["executionMode"] == "parallel"
        and decision["reasonCodes"] == ["read-only-parallel"]
    ]
    if not candidates:
        candidates = [
            decision for decision in proposal["decisions"]
            if decision["eligible"] and decision["executionMode"] == "serial"
            and decision["reasonCodes"] in (["parallel-singleton"], ["concurrency-limit"])
        ]
    if not candidates:
        if active:
            raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/tasks",
                                "active reservations do not match a resumable scheduled wave")
        return {
            **semantic_fields(), "status": "no-parallel-wave", "dispatch": False,
            "batchId": batch["batchId"], "batchDigest": expected,
            "attempts": [], "schedulingProposal": proposal,
        }
    wave = min(decision["wave"] for decision in candidates)
    candidates = [decision for decision in candidates if decision["wave"] == wave]
    parallel = candidates[0]["executionMode"] == "parallel"
    if len(candidates) != (2 if parallel else 1):
        raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/wave",
                            "manager proposed an incomplete worker wave")
    requires_confirmation = bool(active)
    attempts = []
    for decision in candidates:
        item = next(task for task in batch["tasks"] if task["taskId"] == decision["taskId"])
        projected = current["state"]["tasks"][decision["taskId"]]
        attempt = next((
            candidate for candidate in item["attempts"]
            if candidate["attemptId"] == (projected.get("pendingAttemptId") or item["attempts"][0]["attemptId"])
        ), None)
        if attempt is None:
            raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/attemptId",
                                "parallel wave has no exact approved next attempt")
        check_batch_attempt(
            root, batch, expected, decision["taskId"], attempt["attemptId"],
            attempt["modelId"], attempt["limits"],
        )
        attempts.append({
            "taskId": decision["taskId"], "attemptId": attempt["attemptId"],
            "modelId": attempt["modelId"], "brief": _copy(attempt["brief"]),
            "limits": _copy(attempt["limits"]), "wave": wave,
        })
    if active:
        reservation_ids = set()
        for reservation in active:
            payload = reservation["payload"]
            if (
                payload["batchId"] != batch["batchId"]
                or payload["batchDigest"] != approved_digest
                or payload["wave"] != wave
            ):
                raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/tasks",
                                    "active reservations do not match the next approved wave")
            reservation_ids.add((reservation["taskId"], reservation["attemptId"]))
        attempt_ids = {(attempt["taskId"], attempt["attemptId"]) for attempt in attempts}
        if reservation_ids != attempt_ids:
            raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/tasks",
                                "active reservations are not a complete scheduled wave")
        import bounded_runtime
        for attempt in attempts:
            projected = current["state"]["tasks"][attempt["taskId"]]
            if projected["status"] not in ("waiting", "ready") or (
                attempt["attemptId"] in current["state"]["attemptIds"]
            ):
                raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/tasks",
                                    "started reservations require explicit inspection")
            _parallel_reservation(
                current["record"]["revisions"][-1], batch, approved_digest,
                attempt["taskId"], attempt["attemptId"], attempt["modelId"], attempt["limits"],
            )
            identity = {
                "executionId": batch["executionId"], "batchId": batch["batchId"],
                "taskId": attempt["taskId"], "attemptId": attempt["attemptId"],
            }
            if bounded_runtime._store_path(root, identity=identity).exists():
                raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/tasks",
                                    "an existing attempt runtime requires explicit inspection")
    return {
        **semantic_fields(),
        "status": "resume-required" if requires_confirmation else "ready",
        "dispatch": not requires_confirmation,
        **({"requiresConfirmation": True} if requires_confirmation else {}),
        "batchId": batch["batchId"], "batchDigest": expected, "wave": wave,
        "waveMode": "parallel" if parallel else "serial",
        "attempts": attempts, "schedulingProposal": proposal,
    }


def resume_parallel_wave(project_root, value, approved_digest, attempts):
    proposed = next_parallel_wave(project_root, value, approved_digest)
    if proposed["status"] != "resume-required":
        raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/attempts",
                            "no unstarted manager-reserved wave is available to resume")
    supplied = contracts._array(attempts, "/attempts", True)
    identities = {
        (
            contracts._id(item["taskId"], f"/attempts/{index}/taskId"),
            contracts._id(item["attemptId"], f"/attempts/{index}/attemptId"),
        )
        for index, value in enumerate(supplied)
        for item in (contracts._object(value, f"/attempts/{index}", ("taskId", "attemptId")),)
    }
    expected = {(item["taskId"], item["attemptId"]) for item in proposed["attempts"]}
    if len(identities) != len(supplied) or identities != expected:
        raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/attempts",
                            "resume confirmation must name the complete exact reserved wave")
    return {
        **{key: value for key, value in proposed.items()
           if key not in ("status", "dispatch", "requiresConfirmation")},
        "status": "ready", "dispatch": True,
    }


def approve_batch(project_root, value, approved_digest):
    root, batch, store, current = _prepared_batch(project_root, value)
    expected = _current_batch_digest(batch, current, store)
    if approved_digest != expected:
        raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest",
                            "explicit consent must bind the exact current batch digest")
    return controls.approve_batch(
        root, batch, current["planDigest"], current["policyDigest"], controls._digest(store), expected
    )


def next_attempt(project_root, value, approved_digest):
    batch = validate_batch_contract(value)
    if batch["schemaVersion"] == 3:
        raise ContractIssue("E_ORCHESTRATION_UNSUPPORTED", "/executionMode",
                            "isolated edit dispatch is unavailable pending qualification")
    root, batch, store, current = _prepared_batch(project_root, batch)
    approval = controls.batch_approval(root, batch)
    if approved_digest != approval["batchDigest"]:
        raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest", "batch consent digest differs")
    expected = _current_batch_digest(batch, current, store)
    if expected != approved_digest:
        raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest", "batch approval is stale")
    autonomous = store["policy"]["mode"] == "autonomous"
    tasks = current["state"]["tasks"]
    unfinished = any(tasks[item["taskId"]]["status"] != "accepted" for item in batch["tasks"])
    if (autonomous or unfinished) and store["paused"]:
        return {**semantic_fields(), "status": "paused", "dispatch": False}
    if (autonomous or unfinished) and any(item["status"] == "pending" for item in store["cancelRequests"]):
        return {**semantic_fields(), "status": "cancellation-pending", "dispatch": False}
    if unfinished and manager._other_execution_unresolved(root, batch["executionId"]):
        return {**semantic_fields(), "status": "other-execution-unresolved", "dispatch": False}
    active = next((task_id for task_id, projected in tasks.items()
                   if projected["status"] in ("running", "blocked")), None)
    if active is not None and (autonomous or unfinished):
        return {**semantic_fields(), "status": "unknown-barrier", "taskId": active, "dispatch": False}
    if unfinished and store["safetyActivated"] and controls._project_has_unknown_native(root):
        active = next((item["taskId"] for item in batch["tasks"]
                       if tasks[item["taskId"]]["status"] in ("running", "blocked")), None)
        if active is not None:
            return {**semantic_fields(), "status": "unknown-barrier", "taskId": active, "dispatch": False}
        return {**semantic_fields(), "status": "unconfirmed-native-work", "dispatch": False}
    plan_tasks = {item["id"]: item for item in current["plan"]["tasks"]}
    deferred_barrier = None
    for item in batch["tasks"]:
        task_id = item["taskId"]
        projected = tasks[task_id]
        prerequisites = plan_tasks[task_id]["prerequisites"]
        if autonomous and projected["status"] in ("running", "blocked"):
            return {**semantic_fields(), "status": "unknown-barrier", "taskId": task_id, "dispatch": False}
        if any(tasks[parent]["status"] != "accepted" for parent in prerequisites):
            if autonomous and projected["status"] not in ("running", "blocked"):
                if deferred_barrier is None:
                    deferred_barrier = {**semantic_fields(), "status": "waiting-for-acceptance",
                                        "taskId": task_id, "dispatch": False}
                continue
            return {**semantic_fields(), "status": "waiting-for-acceptance", "taskId": task_id,
                    "dispatch": False}
        if projected["status"] == "accepted":
            continue
        if not autonomous:
            reported = next((identifier for identifier, other in tasks.items()
                             if identifier != task_id and other["status"] == "reported"), None)
            if reported is not None:
                return {**semantic_fields(), "status": "unknown-barrier", "taskId": reported, "dispatch": False}
        if projected["status"] in ("running", "blocked"):
            return {**semantic_fields(), "status": "unknown-barrier", "taskId": task_id, "dispatch": False}
        if projected["status"] == "ready":
            pending_id = projected.get("pendingAttemptId")
            spec = next((candidate for candidate in item["attempts"]
                         if candidate["attemptId"] == pending_id), None) if pending_id else item["attempts"][0]
            if spec is None or (pending_id is None and spec["attemptId"] in current["state"]["attemptIds"]):
                return {**semantic_fields(), "status": "history-conflict", "taskId": task_id, "dispatch": False}
            return {**semantic_fields(), "status": "ready", "taskId": task_id,
                    "attemptId": spec["attemptId"], "modelId": spec["modelId"],
                    "brief": spec["brief"], "limits": spec["limits"],
                    "batchId": batch["batchId"], "batchDigest": approved_digest, "dispatch": True}
        if projected["status"] == "reported" or (
            projected["status"] == "failed" and projected["reportedStatus"] == "failed"
        ):
            if projected["reportedStatus"] != "failed":
                if autonomous:
                    if deferred_barrier is None:
                        deferred_barrier = {**semantic_fields(), "status": "waiting-for-acceptance",
                                            "taskId": task_id, "dispatch": False}
                    continue
                return {**semantic_fields(), "status": "waiting-for-acceptance", "taskId": task_id,
                        "dispatch": False}
            prior = projected["attemptId"]
            record = manager._load(root, batch["executionId"])
            retry_status, next_spec = _retry_candidate(record, item, projected, batch, approved_digest)
            if next_spec is None:
                barrier = {**semantic_fields(), "status": retry_status, "taskId": task_id, "dispatch": False}
                if autonomous and retry_status in ("not-retryable", "attempts-exhausted"):
                    if deferred_barrier is None:
                        deferred_barrier = barrier
                    continue
                return barrier
            with manager._transaction(root, batch["executionId"], require_binding=False) as (locked, active_record, active):
                current_controls = controls._active(locked)
                if current_controls["paused"]:
                    return {**semantic_fields(), "status": "paused", "dispatch": False}
                if any(entry["status"] == "pending" for entry in current_controls["cancelRequests"]):
                    return {**semantic_fields(), "status": "cancellation-pending", "dispatch": False}
                if manager._other_execution_unresolved(locked, batch["executionId"]):
                    return {**semantic_fields(), "status": "other-execution-unresolved", "dispatch": False}
                if current_controls["safetyActivated"] and controls._project_has_unknown_native(locked):
                    return {**semantic_fields(), "status": "unconfirmed-native-work", "dispatch": False}
                current_digest = _current_batch_digest(
                    batch, {
                        "planDigest": state.digest(active["plan"]),
                        "policyDigest": state.digest(active["consent"]),
                    }, current_controls,
                )
                if current_digest != approved_digest:
                    raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest",
                                        "batch policy or plan changed before retry authorization")
                controls.batch_approval(locked, batch)
                projection = manager._projection(active)
                other_active = next((identifier for identifier, other in projection["tasks"].items()
                                     if identifier != task_id and (
                                         other["status"] in ("running", "blocked")
                                         or not autonomous and other["status"] == "reported"
                                     )), None)
                if other_active is not None:
                    return {**semantic_fields(), "status": "unknown-barrier",
                            "taskId": other_active, "dispatch": False}
                state_task = projection["tasks"][task_id]
                if (
                    state_task["status"] != "reported" or state_task["reportedStatus"] != "failed"
                    or state_task["resultId"] != projected["resultId"] or state_task["attemptId"] != prior
                ):
                    raise ContractIssue("E_ORCHESTRATION_RETRY", "/", "failed receipt changed before retry authorization")
                manager._append_controller(active_record, active, "TASK_RETRY_READY", task_id, prior, {
                    "batchId": batch["batchId"], "batchDigest": approved_digest,
                    "resultId": projected["resultId"], "nextAttemptId": next_spec["attemptId"],
                    "modelId": next_spec["modelId"],
                })
            return {**semantic_fields(), "status": "ready", "taskId": task_id,
                    "attemptId": next_spec["attemptId"], "modelId": next_spec["modelId"],
                    "brief": next_spec["brief"], "limits": next_spec["limits"],
                    "batchId": batch["batchId"], "batchDigest": approved_digest, "dispatch": True}
        if projected["status"] == "waiting":
            first = item["attempts"][0]
            if first["attemptId"] in current["state"]["attemptIds"]:
                return {**semantic_fields(), "status": "history-conflict", "taskId": task_id, "dispatch": False}
            return {**semantic_fields(), "status": "ready", "taskId": task_id,
                    "attemptId": first["attemptId"], "modelId": first["modelId"],
                    "brief": first["brief"], "limits": first["limits"],
                    "batchId": batch["batchId"], "batchDigest": approved_digest, "dispatch": True}
        return {**semantic_fields(), "status": "waiting-for-review", "taskId": task_id, "dispatch": False}
    return deferred_barrier or {**semantic_fields(), "status": "complete", "dispatch": False}


def check_batch_attempt(project_root, batch, approved_digest, task_id, attempt_id, model_id, limits,
                        *, in_flight=False):
    root, batch, store, current = _prepared_batch(project_root, batch)
    approval = controls.batch_approval(root, batch)
    if approval["batchDigest"] != approved_digest or _current_batch_digest(
        batch, current, store,
    ) != approved_digest:
        raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest", "batch approval is stale")
    task = next((item for item in batch["tasks"] if item["taskId"] == task_id), None)
    attempt = None if task is None else next(
        (candidate for candidate in task["attempts"] if candidate["attemptId"] == attempt_id), None
    )
    if attempt is None or attempt["modelId"] != model_id or attempt["limits"] != limits:
        raise ContractIssue("E_ORCHESTRATION_BINDING", "/", "runtime choice differs from the exact batch attempt")
    accounted_events = [
        event for event in current["events"]
        if isinstance(event, dict) and event.get("schemaVersion") in (2, 4, 5)
        and event["type"] in ("BATCH_ATTEMPT_ACCOUNTED", "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN")
        and event["payload"]["batchId"] == batch["batchId"]
        and event["payload"]["batchDigest"] == approved_digest
    ]
    totals = {
        field: sum(event["payload"][field] for event in accounted_events)
        for field in ("modelCalls", "toolCalls", "elapsedMs", "inputBytes", "outputBytes")
    }
    batch_limits = {
        "modelCalls": "maxCalls", "toolCalls": "maxToolCalls", "elapsedMs": "maxWallMs",
        "inputBytes": "maxInputBytes", "outputBytes": "maxOutputBytes",
    }
    if any(totals[field] > approval["limits"][limit] for field, limit in batch_limits.items()):
        raise ContractIssue("E_ORCHESTRATION_LIMIT", "/batch", "recorded batch usage exhausted its approved bound")
    projected = current["state"]["tasks"][task_id]
    ready_id = projected.get("pendingAttemptId")
    active = in_flight and projected["status"] == "running" and projected.get("attemptId") == attempt_id
    if (projected["status"] not in ("waiting", "ready") and not active) or (
        ready_id is not None and ready_id != attempt_id
    ) or (not active and ready_id is None and attempt_id != task["attempts"][0]["attemptId"]):
        raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/", "attempt is not the next scheduled batch item")
    planned = next(item for item in current["plan"]["tasks"] if item["id"] == task_id)
    if any(current["state"]["tasks"][parent]["status"] != "accepted" for parent in planned["prerequisites"]):
        raise ContractIssue("E_ORCHESTRATION_DEPENDENCY", "/", "all prerequisite judgments must be accepted")
    if batch["schemaVersion"] == 2 and batch["executionMode"] == "read-only-parallel" and in_flight:
        _parallel_reservation(
            current["record"]["revisions"][-1], batch, approved_digest, task_id, attempt_id, model_id, limits,
        )
    return {**semantic_fields(), "batch": batch, "batchDigest": approved_digest,
            "attempt": attempt, "taskId": task_id}


def _parallel_reservation(revision, batch, approved_digest, task_id, attempt_id, model_id, limits):
    reservation = next((
        event for event in state.parallel_reservations(revision["events"])
        if (event["taskId"], event["attemptId"]) == (task_id, attempt_id)
    ), None)
    attempt = next((
        candidate for item in batch["tasks"] if item["taskId"] == task_id
        for candidate in item["attempts"] if candidate["attemptId"] == attempt_id
    ), None)
    if reservation is None or attempt is None:
        raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/attemptId",
                            "parallel runtime requires a current manager reservation")
    payload = reservation["payload"]
    if (
        payload["batchId"] != batch["batchId"] or payload["batchDigest"] != approved_digest
        or payload["briefDigest"] != state.digest(attempt["brief"])
        or payload["modelId"] != model_id or payload["limits"] != limits
    ):
        raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/attemptId",
                            "runtime differs from the exact manager reservation")
    return reservation


def reserve_parallel_wave(project_root, batch, approved_digest, attempts):
    batch = validate_batch_contract(batch)
    if batch["schemaVersion"] != 2 or batch["executionMode"] != "read-only-parallel":
        raise ContractIssue("E_ORCHESTRATION_MODE", "/executionMode",
                            "manager reservations require a version-2 read-only parallel batch")
    attempts = contracts._array(attempts, "/attempts", True)
    if len(attempts) not in (1, 2):
        raise ContractIssue("E_ORCHESTRATION_LIMIT", "/attempts",
                            "a complete bounded worker wave contains one or two attempts")
    requested = []
    for index, value in enumerate(attempts):
        item = contracts._object(value, f"/attempts/{index}", ("taskId", "attemptId"))
        requested.append((
            contracts._id(item["taskId"], f"/attempts/{index}/taskId"),
            contracts._id(item["attemptId"], f"/attempts/{index}/attemptId"),
        ))
    if len(set(requested)) != len(requested) or (
        len({task_id for task_id, _ in requested}) != len(requested)
    ):
        raise ContractIssue("E_ORCHESTRATION_DUPLICATE", "/attempts",
                            "parallel wave reservations must identify two distinct tasks")

    with manager._transaction(project_root, batch["executionId"]) as (root, record, revision):
        root, current_batch, store, current = _prepared_batch(root, batch)
        if current_batch != batch or current["record"] != record:
            raise ContractIssue("E_ORCHESTRATION_BINDING", "/batch",
                                "manager state changed while preparing the reservation")
        if store["paused"]:
            raise ContractIssue("E_ORCHESTRATION_PAUSED", "/", "paused executions cannot admit work")
        if any(item["status"] == "pending" for item in store["cancelRequests"]):
            raise ContractIssue("E_ORCHESTRATION_CANCELLED", "/", "pending cancellation blocks new admission")
        if manager._other_execution_unresolved(root, batch["executionId"]):
            raise ContractIssue("E_ORCHESTRATION_BARRIER", "/", "another execution has unresolved work")
        if store["safetyActivated"] and controls._project_has_unknown_native(root):
            raise ContractIssue("E_ORCHESTRATION_BARRIER", "/", "unconfirmed native work blocks admission")
        active = state.parallel_reservations(revision["events"])
        if active:
            raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/attempts",
                                "the previous wave has unresolved reservations")

        approved = controls.batch_approval(root, batch)
        current_digest = _current_batch_digest(batch, current, store)
        if approved["batchDigest"] != approved_digest or current_digest != approved_digest:
            raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest",
                                "parallel reservation requires current approval of the exact batch")

        import execution_routing
        capabilities = execution_routing.validate_batch_capability_constraints(
            batch["capabilityConstraints"], batch,
        )
        proposal = _scheduling_proposal(root, batch, store, current, capabilities)
        eligible = [
            item for item in proposal["decisions"]
            if item["eligible"] and item["executionMode"] == "parallel"
            and item["reasonCodes"] == ["read-only-parallel"]
        ]
        parallel = bool(eligible)
        if not eligible:
            eligible = [
                item for item in proposal["decisions"]
                if item["eligible"] and item["executionMode"] == "serial"
                and item["reasonCodes"] == ["parallel-singleton"]
            ]
        if not eligible:
            raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/wave",
                                "manager did not propose an eligible bounded worker wave")
        wave = min(
            item["wave"] for item in eligible
        )
        decisions = [
            item for item in eligible if item["wave"] == wave
        ]
        decision_attempts = set()
        for item in decisions:
            planned_batch_item = next(task for task in batch["tasks"] if task["taskId"] == item["taskId"])
            projected = current["state"]["tasks"][item["taskId"]]
            decision_attempts.add((
                item["taskId"],
                projected.get("pendingAttemptId") or planned_batch_item["attempts"][0]["attemptId"],
            ))
        expected_count = 2 if parallel else 1
        if len(decisions) != expected_count or decision_attempts != set(requested):
            raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/attempts",
                                "reservation identities must match the next complete approved wave")

        reserved = []
        for task_id, attempt_id in requested:
            task = next(item for item in batch["tasks"] if item["taskId"] == task_id)
            attempt = next(item for item in task["attempts"] if item["attemptId"] == attempt_id)
            projected = current["state"]["tasks"][task_id]
            expected_attempt = projected.get("pendingAttemptId") or task["attempts"][0]["attemptId"]
            if projected["status"] not in ("waiting", "ready") or expected_attempt != attempt_id:
                raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/attempts",
                                    "reservation is not the next exact attempt for its task")
            check_batch_attempt(
                root, batch, approved_digest, task_id, attempt_id, attempt["modelId"], attempt["limits"],
            )
            decision = next(item for item in decisions if item["taskId"] == task_id)
            manager._append_controller(record, revision, "PARALLEL_ATTEMPT_RESERVED", task_id, attempt_id, {
                "batchId": batch["batchId"], "batchDigest": approved_digest,
                "briefDigest": state.digest(attempt["brief"]), "modelId": attempt["modelId"],
                "limits": _copy(attempt["limits"]), "wave": decision["wave"],
            }, version=6)
            reserved.append({"taskId": task_id, "attemptId": attempt_id, "wave": decision["wave"]})
        return {
            **semantic_fields(), "status": "reserved", "batchId": batch["batchId"],
            "batchDigest": approved_digest, "wave": wave, "reservations": reserved,
            "activeReservations": len(reserved),
        }


def reserve_isolated_wave(project_root, batch, approved_digest, attempts):
    batch = validate_batch_contract(batch)
    if batch["schemaVersion"] != 3 or batch["executionMode"] != "isolated-edit-parallel":
        raise ContractIssue("E_ORCHESTRATION_MODE", "/executionMode",
                            "isolated reservations require a version-3 isolated-edit batch")
    contracts._digest(approved_digest, "/batchDigest")
    attempts = contracts._array(attempts, "/attempts", True)
    if len(attempts) != 2:
        raise ContractIssue("E_ORCHESTRATION_LIMIT", "/attempts",
                            "an isolated edit wave must reserve exactly two attempts")
    requested = []
    for index, value in enumerate(attempts):
        item = contracts._object(value, f"/attempts/{index}", ("taskId", "attemptId"))
        requested.append((
            contracts._id(item["taskId"], f"/attempts/{index}/taskId"),
            contracts._id(item["attemptId"], f"/attempts/{index}/attemptId"),
        ))
    if len(set(requested)) != len(requested) or (
        len({task_id for task_id, _ in requested}) != len(requested)
    ):
        raise ContractIssue("E_ORCHESTRATION_DUPLICATE", "/attempts",
                            "isolated reservations must identify two distinct tasks")

    reservations = []
    with manager._transaction(project_root, batch["executionId"]) as (root, record, revision):
        root, current_batch, store, current = _prepared_batch(root, batch)
        if current_batch != batch or current["record"] != record:
            raise ContractIssue("E_ORCHESTRATION_BINDING", "/batch",
                                "manager state changed while preparing the reservation")
        if store["paused"]:
            raise ContractIssue("E_ORCHESTRATION_PAUSED", "/", "paused executions cannot admit work")
        if any(item["status"] == "pending" for item in store["cancelRequests"]):
            raise ContractIssue("E_ORCHESTRATION_CANCELLED", "/", "pending cancellation blocks new admission")
        if manager._other_execution_unresolved(root, batch["executionId"]):
            raise ContractIssue("E_ORCHESTRATION_BARRIER", "/", "another execution has unresolved work")
        if store["safetyActivated"] and controls._project_has_unknown_native(root):
            raise ContractIssue("E_ORCHESTRATION_BARRIER", "/", "unconfirmed native work blocks admission")
        if state.parallel_reservations(revision["events"]):
            raise ContractIssue("E_ORCHESTRATION_RESERVATION", "/attempts",
                                "the previous wave has unresolved reservations")

        approved = controls.batch_approval(root, batch)
        current_digest = _current_batch_digest(batch, current, store)
        if approved["batchDigest"] != approved_digest or current_digest != approved_digest:
            raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest",
                                "isolated reservation requires current approval of the exact source binding")

        import execution_routing
        capabilities = execution_routing.validate_batch_capability_constraints(
            batch["capabilityConstraints"], batch,
        )
        proposal = _scheduling_proposal(root, batch, store, current, capabilities)
        eligible = [
            item for item in proposal["decisions"]
            if item["eligible"] and item["executionMode"] == "parallel"
            and item["reasonCodes"] == ["isolated-edit-parallel"]
        ]
        if not eligible:
            raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/wave",
                                "manager did not propose an eligible isolated-edit wave")
        wave = min(item["wave"] for item in eligible)
        decisions = [item for item in eligible if item["wave"] == wave]
        decision_attempts = set()
        for item in decisions:
            batch_item = next(task for task in batch["tasks"] if task["taskId"] == item["taskId"])
            projected = current["state"]["tasks"][item["taskId"]]
            decision_attempts.add((
                item["taskId"],
                projected.get("pendingAttemptId") or batch_item["attempts"][0]["attemptId"],
            ))
        if len(decisions) != 2 or decision_attempts != set(requested):
            raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/attempts",
                                "reservation identities must match the next complete isolated-edit wave")

        source_binding = workspaces.validate_source_binding(current["sourceBinding"], batch)
        for task_id, attempt_id in requested:
            batch_item = next(item for item in batch["tasks"] if item["taskId"] == task_id)
            attempt = next(
                item for item in batch_item["attempts"] if item["attemptId"] == attempt_id
            )
            projected = current["state"]["tasks"][task_id]
            expected_attempt = projected.get("pendingAttemptId") or batch_item["attempts"][0]["attemptId"]
            if projected["status"] not in ("waiting", "ready") or expected_attempt != attempt_id:
                raise ContractIssue("E_ORCHESTRATION_TRANSITION", "/attempts",
                                    "reservation is not the next exact attempt for its task")
            check_batch_attempt(
                root, batch, approved_digest, task_id, attempt_id, attempt["modelId"], attempt["limits"],
            )
            decision = next(item for item in decisions if item["taskId"] == task_id)
            source_workspace = next(
                item for item in source_binding["workspaces"]
                if (item["taskId"], item["attemptId"]) == (task_id, attempt_id)
            )
            payload = {
                "batchId": batch["batchId"], "batchDigest": approved_digest,
                "briefDigest": state.digest(attempt["brief"]), "modelId": attempt["modelId"],
                "limits": _copy(attempt["limits"]), "wave": decision["wave"],
                "workspaceId": source_workspace["workspaceId"],
                "sourceCommit": source_binding["sourceCommit"],
                "sourceTree": source_binding["sourceTree"],
                "ownershipDigest": state.digest(sorted(attempt["brief"]["ownership"])),
            }
            manager._append_controller(
                record, revision, "ISOLATED_EDIT_ATTEMPT_RESERVED", task_id, attempt_id,
                payload, version=7,
            )
            reservations.append({
                "taskId": task_id, "attemptId": attempt_id, "wave": decision["wave"],
                **{field: payload[field] for field in (
                    "workspaceId", "sourceCommit", "sourceTree",
                )},
            })

    for reservation in reservations:
        workspaces.provision_workspace(root, reservation)
    return {
        **semantic_fields(), "status": "reserved", "dispatch": False,
        "batchId": batch["batchId"], "batchDigest": approved_digest,
        "wave": wave, "reservations": reservations, "activeReservations": len(reservations),
    }


def record_isolated_integration(project_root, batch, approved_digest, task_id, attempt_id, result_id):
    batch = validate_batch_contract(batch)
    if batch["schemaVersion"] != 3 or batch["executionMode"] != "isolated-edit-parallel":
        raise ContractIssue("E_ORCHESTRATION_MODE", "/executionMode",
                            "integration requires a version-3 isolated-edit batch")
    contracts._digest(approved_digest, "/batchDigest")
    for value, pointer in (
        (task_id, "/taskId"), (attempt_id, "/attemptId"), (result_id, "/resultId"),
    ):
        contracts._id(value, pointer)

    with manager._transaction(project_root, batch["executionId"]) as (
        root, record, revision,
    ):
        reservation_events = [
            event for event in revision["events"]
            if event["schemaVersion"] == 7
            and event["type"] == "ISOLATED_EDIT_ATTEMPT_RESERVED"
            and event["payload"]["batchId"] == batch["batchId"]
            and event["payload"]["batchDigest"] == approved_digest
        ]
        if len(reservation_events) != len(batch["tasks"]):
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/reservation",
                                "integration requires one reservation for every batch peer")
        source_commits = {event["payload"]["sourceCommit"] for event in reservation_events}
        source_trees = {event["payload"]["sourceTree"] for event in reservation_events}
        reservations_by_task = {event["taskId"]: event for event in reservation_events}
        if len(source_commits) != 1 or len(source_trees) != 1 or (
            set(reservations_by_task) != {item["taskId"] for item in batch["tasks"]}
        ):
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/reservation",
                                "peer reservations do not share one exact source binding")
        source_binding = {
            "schemaVersion": 1,
            "sourceCommit": next(iter(source_commits)),
            "sourceTree": next(iter(source_trees)),
            "workspaces": [{
                "taskId": item["taskId"],
                "attemptId": item["attempts"][0]["attemptId"],
                "workspaceId": reservations_by_task[item["taskId"]]["payload"]["workspaceId"],
            } for item in batch["tasks"]],
        }
        projection = manager._projection(revision, allow_controller=True)
        accepted_tasks = {
            identifier for identifier in {item["taskId"] for item in batch["tasks"]}
            if projection["tasks"][identifier]["status"] == "accepted"
        }
        integrated_tasks = {
            event["taskId"] for event in revision["events"]
            if event["schemaVersion"] == 7
            and event["type"] == "ISOLATED_EDIT_INTEGRATION_RECORDED"
            and event["payload"]["batchId"] == batch["batchId"]
            and event["payload"]["batchDigest"] == approved_digest
        }
        if not accepted_tasks <= integrated_tasks:
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/tasks",
                                "accepted peers require prior exact integration evidence")
        root, current_batch, store, current = _prepared_batch(
            root, batch, source_binding=source_binding,
            accepted_integrated_tasks=accepted_tasks,
        )
        if current_batch != batch or current["record"] != record:
            raise ContractIssue("E_ORCHESTRATION_BINDING", "/batch",
                                "manager state changed while preparing integration")
        approved = controls.batch_approval(
            root, batch, source_binding=source_binding,
        )
        if approved["batchDigest"] != approved_digest or (
            _current_batch_digest(batch, current, store) != approved_digest
        ):
            raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest",
                                "integration requires current approval of the exact source binding")
        task_ids = [item["taskId"] for item in batch["tasks"]]
        if any(
            identifier not in accepted_tasks and (
                current["state"]["tasks"][identifier]["status"] != "reported"
                or current["state"]["tasks"][identifier]["reportedStatus"] != "completed"
            )
            for identifier in task_ids
        ):
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/tasks",
                                "every isolated-edit peer must report completion before integration")

        item = next((entry for entry in batch["tasks"] if entry["taskId"] == task_id), None)
        attempt = None if item is None else next(
            (entry for entry in item["attempts"] if entry["attemptId"] == attempt_id), None,
        )
        projected = current["state"]["tasks"].get(task_id)
        if attempt is None or projected is None or projected["status"] != "reported" or (
            projected["attemptId"] != attempt_id or projected["resultId"] != result_id
        ):
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/resultId",
                                "integration requires the exact reported batch attempt")
        reservations = [
            event for event in state.parallel_reservations(revision["events"])
            if event["schemaVersion"] == 7
            and event["type"] == "ISOLATED_EDIT_ATTEMPT_RESERVED"
            and event["taskId"] == task_id and event["attemptId"] == attempt_id
            and event["payload"]["batchId"] == batch["batchId"]
            and event["payload"]["batchDigest"] == approved_digest
        ]
        if len(reservations) != 1:
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/reservation",
                                "integration requires one active exact manager workspace reservation")
        previous_integrations = [
            event for event in revision["events"]
            if event["schemaVersion"] == 7
            and event["type"] == "ISOLATED_EDIT_INTEGRATION_RECORDED"
            and event["payload"]["batchId"] == batch["batchId"]
            and event["payload"]["batchDigest"] == approved_digest
        ]
        integration_base_tree = (
            previous_integrations[-1]["payload"]["integratedTree"]
            if previous_integrations else source_binding["sourceTree"]
        )
        receipt = revision["receipts"].get(result_id)
        if receipt is None:
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/resultId",
                                "integration requires the manager-owned worker result")
        result = contracts.validate_task_result(
            receipt.get("result"), revision["plan"], attempt["brief"],
        )["data"]
        expected_scope = {
            "allowedActions": attempt["brief"]["allowedActions"],
            "ownership": attempt["brief"]["ownership"],
            "acceptanceCriteria": attempt["brief"]["acceptanceCriteria"],
        }
        if result["schemaVersion"] != 3 or result["status"] != "completed" or (
            receipt.get("briefDigest") != state.digest(attempt["brief"])
            or receipt.get("resultScope") != expected_scope
        ):
            raise ContractIssue("E_ORCHESTRATION_INTEGRATION", "/resultId",
                                "integration result differs from the exact approved worker brief")

        reservation = reservations[0]["payload"]
        evidence = workspaces.verify_integrated_result(
            root, reservation, attempt["brief"]["ownership"], result,
            base_tree=integration_base_tree,
        )
        payload = {
            "batchId": batch["batchId"], "batchDigest": approved_digest,
            "resultId": result_id, "workspaceId": reservation["workspaceId"],
            "sourceCommit": reservation["sourceCommit"], "sourceTree": reservation["sourceTree"],
            "resultTree": evidence["resultTree"], "integratedTree": evidence["integratedTree"],
            "changedPathsDigest": evidence["changedPathsDigest"],
            "patchDigest": evidence["patchDigest"],
        }
        manager._append_controller(
            record, revision, "ISOLATED_EDIT_INTEGRATION_RECORDED",
            task_id, attempt_id, payload, version=7,
        )
    return {
        **semantic_fields(), "status": "recorded", "dispatch": False,
        "resultId": result_id, "workspaceId": payload["workspaceId"],
        "integratedTree": payload["integratedTree"],
        "changedPathsDigest": payload["changedPathsDigest"],
        "patchDigest": payload["patchDigest"],
    }


def _retryable(result):
    verification = result["verification"]
    return (
        result["status"] == "failed" and not result["blockers"] and not result["findings"]
        and bool(verification)
        and any(item["result"] == "failed" for item in verification)
        and all(item["result"] in ("failed", "passed") for item in verification)
    )


def record_accounting_locked(root, record, revision, batch_id, batch_digest_value, task_id,
                             attempt_id, result_id, usage):
    batch_id = contracts._id(batch_id, "/batchId")
    contracts._digest(batch_digest_value, "/batchDigest")
    for value, pointer in ((task_id, "/taskId"), (attempt_id, "/attemptId"), (result_id, "/resultId")):
        contracts._id(value, pointer)
    base_fields = (
        "modelCalls", "toolCalls", "elapsedMs", "inputBytes", "outputBytes", "totalInputBytes",
        "promptComponents", "retries", "modelId", "providerId", "hostId", "hostBuild",
        "providerInputTokens", "providerOutputTokens", "cachedInputTokens",
        "billableInputTokens", "billableOutputTokens", "authoritativeCost",
    )
    lifecycle = isinstance(usage, dict) and "requestAccounting" in usage
    usage = contracts._object(
        usage, "/usage", base_fields + (("requestAccounting",) if lifecycle else ())
    )
    for field in ("modelCalls", "toolCalls", "elapsedMs", "inputBytes", "outputBytes",
                  "totalInputBytes", "retries"):
        contracts._number(usage[field], "/usage/" + field, 0)
    if usage["totalInputBytes"] > usage["inputBytes"]:
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/totalInputBytes",
                            "model-facing input bytes exceed bounded input bytes")
    if usage["retries"] > 1:
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/retries",
                            "retry count exceeds the approved attempt bound")
    components = contracts._object(
        usage["promptComponents"], "/usage/promptComponents", contracts.PROMPT_COMPONENT_FIELDS,
    )
    for component in contracts.PROMPT_COMPONENT_FIELDS:
        contracts._number(components[component], "/usage/promptComponents/" + component, 0)
    if sum(components.values()) != usage["totalInputBytes"]:
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/promptComponents",
                            "component totals differ from model-facing input bytes")
    contracts._text(usage["modelId"], "/usage/modelId", 128)
    contracts._text(usage["providerId"], "/usage/providerId", 128)
    contracts._id(usage["hostId"], "/usage/hostId")
    contracts._text(usage["hostBuild"], "/usage/hostBuild", 128)
    for field in ("providerInputTokens", "providerOutputTokens", "cachedInputTokens",
                  "billableInputTokens", "billableOutputTokens"):
        if usage[field] is not None:
            contracts._number(usage[field], "/usage/" + field, 0)
    if usage["authoritativeCost"] is not None:
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/authoritativeCost",
                            "authoritative provider pricing is unavailable")
    if lifecycle:
        counts = contracts._object(usage["requestAccounting"], "/usage/requestAccounting", (
            "prepared", "dispatched", "completed", "interrupted", "unknown",
        ))
        for field in ("prepared", "dispatched", "completed", "interrupted", "unknown"):
            contracts._number(counts[field], "/usage/requestAccounting/" + field, 0)
        if (
            counts["prepared"] < counts["dispatched"]
            or counts["prepared"] < counts["completed"] + counts["interrupted"] + counts["unknown"]
            or counts["dispatched"] < counts["completed"] + counts["interrupted"]
            or counts["interrupted"] or counts["unknown"]
        ):
            raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/requestAccounting",
                                "completed accounting has unresolved request lifecycle states")
    store = controls._active(root)
    approval = store["batchApprovals"].get(batch_id)
    if approval is None or approval["batchDigest"] != batch_digest_value:
        raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/", "attempt accounting is not bound to approved batch")
    task_attempts = [candidate for candidate in approval["attempts"] if candidate["taskId"] == task_id]
    attempt_index = next((index for index, candidate in enumerate(task_attempts)
                          if candidate["attemptId"] == attempt_id), None)
    if attempt_index is None:
        raise ContractIssue("E_ORCHESTRATION_BINDING", "/", "attempt is absent from the approved batch")
    attempt = task_attempts[attempt_index]
    if usage["modelId"] != attempt["modelId"] or usage["retries"] != int(attempt_index > 0):
        raise ContractIssue("E_ORCHESTRATION_BINDING", "/usage",
                            "accounting model or retry count differs from the approved attempt")
    receipt = revision["receipts"].get(result_id)
    if receipt is None or receipt.get("briefDigest") != attempt["briefDigest"]:
        raise ContractIssue("E_ORCHESTRATION_RECEIPT", "/resultId",
                            "batch accounting requires the exact digest-only batch receipt")
    limits = attempt["limits"]
    mapping = {
        "modelCalls": "maxIterations", "toolCalls": "maxToolCalls",
        "elapsedMs": "maxWallMs", "inputBytes": "maxInputBytes", "outputBytes": "maxOutputBytes",
    }
    if any(usage[field] > limits[limit] for field, limit in mapping.items()):
        raise ContractIssue("E_ORCHESTRATION_LIMIT", "/usage", "observed attempt exceeded its approved bound")
    existing = [event for event in revision["events"] if isinstance(event, dict)
                and event.get("schemaVersion") in (2, 4, 5)
                and event["type"] in ("BATCH_ATTEMPT_ACCOUNTED", "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN")
                and event["payload"]["batchId"] == batch_id]
    existing = [event for event in existing if event["payload"]["batchDigest"] == batch_digest_value]
    if any(event["attemptId"] == attempt_id for event in existing):
        raise ContractIssue("E_ORCHESTRATION_DUPLICATE", "/attemptId",
                            "attempt accounting already exists")
    resource_fields = ("modelCalls", "toolCalls", "elapsedMs", "inputBytes", "outputBytes")
    totals = {field: usage[field] for field in resource_fields}
    for event in existing:
        for field in totals:
            totals[field] += event["payload"][field]
    batch_limits = {
        "modelCalls": "maxCalls", "toolCalls": "maxToolCalls", "elapsedMs": "maxWallMs",
        "inputBytes": "maxInputBytes", "outputBytes": "maxOutputBytes",
    }
    if any(totals[field] > approval["limits"][limit] for field, limit in batch_limits.items()):
        raise ContractIssue("E_ORCHESTRATION_LIMIT", "/usage", "observed cumulative batch bound exceeded")
    projected = manager._projection(revision, allow_controller=True)["tasks"][task_id]
    if (
        projected["status"] != "reported" or projected["attemptId"] != attempt_id
        or projected["resultId"] != result_id
    ):
        raise ContractIssue("E_ORCHESTRATION_RECEIPT", "/resultId",
                            "accounting requires the matching reported manager receipt")
    record_version = record["schemaVersion"]
    manager._append_controller(record, revision, "BATCH_ATTEMPT_ACCOUNTED", task_id, attempt_id, {
        "batchId": batch_id, "batchDigest": batch_digest_value, "resultId": result_id,
        "briefDigest": attempt["briefDigest"], **usage,
    }, version=5 if lifecycle else 4)
    if lifecycle:
        record["schemaVersion"] = max(record_version, 3)
    return {"batchId": batch_id, "attemptId": attempt_id, "usage": usage}


def record_unknown_accounting_locked(root, record, revision, batch, batch_digest_value,
                                     task_id, attempt_id, usage):
    batch = validate_batch_contract(batch)
    batch_id = batch["batchId"]
    contracts._digest(batch_digest_value, "/batchDigest")
    task_id, attempt_id = contracts._id(task_id, "/taskId"), contracts._id(attempt_id, "/attemptId")
    fields = (
        "modelCalls", "toolCalls", "elapsedMs", "inputBytes", "outputBytes", "totalInputBytes",
        "promptComponents", "retries", "modelId", "providerId", "hostId", "hostBuild",
        "providerInputTokens", "providerOutputTokens", "cachedInputTokens", "billableInputTokens",
        "billableOutputTokens", "authoritativeCost", "requestAccounting",
    )
    usage = contracts._object(usage, "/usage", fields)
    for field in ("modelCalls", "toolCalls", "elapsedMs", "inputBytes", "outputBytes",
                  "totalInputBytes", "retries"):
        contracts._number(usage[field], "/usage/" + field, 0)
    if usage["totalInputBytes"] > usage["inputBytes"]:
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/totalInputBytes",
                            "model-facing input bytes exceed bounded input bytes")
    if usage["retries"] > 1:
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/retries",
                            "retry count exceeds the attempt bound")
    components = contracts._object(
        usage["promptComponents"], "/usage/promptComponents", contracts.PROMPT_COMPONENT_FIELDS,
    )
    for component in contracts.PROMPT_COMPONENT_FIELDS:
        contracts._number(components[component], "/usage/promptComponents/" + component, 0)
    if sum(components.values()) != usage["totalInputBytes"]:
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/promptComponents",
                            "component totals differ from model-facing input bytes")
    counts = contracts._object(usage["requestAccounting"], "/usage/requestAccounting", (
        "prepared", "dispatched", "completed", "interrupted", "unknown",
    ))
    for field in ("prepared", "dispatched", "completed", "interrupted", "unknown"):
        contracts._number(counts[field], "/usage/requestAccounting/" + field, 0)
    if (
        counts["prepared"] < counts["dispatched"]
        or counts["prepared"] < counts["completed"] + counts["interrupted"] + counts["unknown"]
        or counts["dispatched"] < counts["completed"] + counts["interrupted"]
    ):
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/requestAccounting",
                            "request lifecycle totals are inconsistent")
    contracts._text(usage["modelId"], "/usage/modelId", 128)
    contracts._text(usage["providerId"], "/usage/providerId", 128)
    contracts._id(usage["hostId"], "/usage/hostId")
    contracts._text(usage["hostBuild"], "/usage/hostBuild", 128)
    for field in ("providerInputTokens", "providerOutputTokens", "cachedInputTokens",
                  "billableInputTokens", "billableOutputTokens"):
        if usage[field] is not None:
            raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/" + field,
                                "provider usage is unavailable from the current host")
    if usage["authoritativeCost"] is not None:
        raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage/authoritativeCost",
                            "authoritative provider pricing is unavailable")

    import native_execution
    expected_marker = {"batchId": batch_id, "batchDigest": batch_digest_value,
                       "modelId": usage["modelId"]}
    # The caller binds the full envelope to its durable runtime digest. The start
    # marker survives revoked approval and authorizes observation only, never work.
    if native_execution._batch_markers(revision["events"], task_id, attempt_id) != [expected_marker]:
        raise ContractIssue("E_ORCHESTRATION_APPROVAL", "/batchDigest",
                            "unknown accounting lacks the exact original batch start binding")
    batch_item = next((item for item in batch["tasks"] if item["taskId"] == task_id), None)
    attempt_index = None if batch_item is None else next(
        (index for index, candidate in enumerate(batch_item["attempts"])
         if candidate["attemptId"] == attempt_id), None
    )
    attempt = None if attempt_index is None else batch_item["attempts"][attempt_index]
    if attempt is None or usage["modelId"] != attempt["modelId"] or (
        usage["retries"] != int(attempt_index > 0)
    ):
        raise ContractIssue("E_ORCHESTRATION_BINDING", "/usage",
                            "unknown accounting differs from its approved model attempt")
    if any(usage[field] > attempt["limits"][limit] for field, limit in {
        "modelCalls": "maxIterations", "toolCalls": "maxToolCalls",
        "inputBytes": "maxInputBytes",
    }.items()):
        raise ContractIssue("E_ORCHESTRATION_LIMIT", "/usage",
                            "unknown attempt exceeded an approved call or input bound")
    attempt_key = (batch_id, batch_digest_value, task_id, attempt_id)
    existing = [event for event in revision["events"] if isinstance(event, dict)
                and event.get("schemaVersion") in (2, 4, 5)
                and event["type"] in ("BATCH_ATTEMPT_ACCOUNTED", "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN")
                and (event["payload"]["batchId"], event["payload"]["batchDigest"],
                     event["taskId"], event["attemptId"]) == attempt_key]
    if existing:
        expected = {
            "batchId": batch_id, "batchDigest": batch_digest_value,
            "briefDigest": state.digest(attempt["brief"]), **usage,
        }
        if len(existing) == 1 and existing[0]["type"] == "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN" and (
            existing[0]["payload"] == expected
        ):
            return {"batchId": batch_id, "attemptId": attempt_id, "idempotent": True}
        raise ContractIssue("E_ORCHESTRATION_DUPLICATE", "/attemptId",
                            "attempt already has conflicting batch accounting")

    projected = manager._projection(revision, allow_controller=True)["tasks"][task_id]
    if projected["status"] != "running" or projected["attemptId"] != attempt_id:
        raise ContractIssue("E_ORCHESTRATION_RECEIPT", "/attemptId",
                            "unknown accounting requires the exact still-running attempt")
    batch_attempt = batch_item["attempts"][attempt_index]
    record_version = record["schemaVersion"]
    manager._append_controller(record, revision, "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN", task_id, attempt_id, {
        "batchId": batch_id, "batchDigest": batch_digest_value,
        "briefDigest": state.digest(batch_attempt["brief"]),
        **usage,
    }, version=5)
    record["schemaVersion"] = max(record_version, 3)
    manager._persist(root, record)
    return {"batchId": batch_id, "attemptId": attempt_id, "idempotent": False}
