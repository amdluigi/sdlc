"""Pure, bounded replay for explicitly managed manual executions."""

import hashlib
import json

from artifact_contracts import ContractIssue
import execution_contracts as contracts


def digest(value):
    return "sha256:" + hashlib.sha256(contracts._encoded(value).encode("utf-8")).hexdigest()


def context_digest(value):
    material = {key: value[key] for key in ("schemaVersion", "revision", "shared", "agents")}
    return digest(material)


def empty_context():
    context = {"schemaVersion": 1, "revision": 0, "shared": None, "agents": {}}
    return {**context, "digest": context_digest(context)}


def _context_entry(value, pointer, role, plan_revision):
    entry = contracts._object(value, pointer, (
        "content", "source", "author", "agent", "updatedAt", "planRevision", "digest",
    ))
    contracts._text(entry["content"], pointer + "/content", 2048)
    contracts._enum(entry["source"], pointer + "/source", ("operator", "worker"))
    contracts._text(entry["author"], pointer + "/author", 128)
    if role is None:
        if entry["agent"] is not None or entry["source"] != "operator" or entry["author"] != "operator":
            raise ContractIssue("E_EXECUTION_CONTEXT", pointer, "shared context must be operator-authored")
    else:
        contracts._id(role, pointer + "/agent")
        if entry["agent"] != role or (entry["source"] == "worker" and entry["author"] != role):
            raise ContractIssue("E_EXECUTION_CONTEXT", pointer, "agent context attribution is inconsistent")
        if entry["source"] == "operator" and entry["author"] != "operator":
            raise ContractIssue("E_EXECUTION_CONTEXT", pointer, "operator context attribution is inconsistent")
    contracts._time(entry["updatedAt"], pointer + "/updatedAt")
    contracts._number(entry["planRevision"], pointer + "/planRevision")
    if entry["planRevision"] > plan_revision:
        raise ContractIssue("E_EXECUTION_CONTEXT", pointer + "/planRevision",
                            "context cannot reference a future plan revision")
    contracts._digest(entry["digest"], pointer + "/digest")
    if entry["digest"] != digest(entry["content"]):
        raise ContractIssue("E_EXECUTION_CONTEXT", pointer + "/digest", "context content digest changed")
    return entry


def validate_context(value, plan_revision):
    context = contracts._object(json.loads(contracts._encoded(value)), "/context", (
        "schemaVersion", "revision", "shared", "agents", "digest",
    ))
    if type(context["schemaVersion"]) is not int or context["schemaVersion"] != 1:
        raise ContractIssue("E_EXECUTION_VERSION", "/context/schemaVersion",
                            "only context schema version 1 is supported")
    contracts._number(context["revision"], "/context/revision", 0)
    if context["shared"] is not None:
        context["shared"] = _context_entry(context["shared"], "/context/shared", None, plan_revision)
    agents = _mapping(context["agents"], "/context/agents")
    context["agents"] = {
        role: _context_entry(entry, "/context/agents/" + role, role, plan_revision)
        for role, entry in agents.items()
    }
    contracts._digest(context["digest"], "/context/digest")
    if context["digest"] != context_digest(context):
        raise ContractIssue("E_EXECUTION_CONTEXT", "/context/digest", "context snapshot digest changed")
    return json.loads(contracts._encoded(context))


def validate_policy(value):
    data = contracts._object(value, "", (
        "schemaVersion", "enabled", "mode", "retention", "detailedTelemetry",
    ))
    contracts._version(data)
    if type(data["enabled"]) is not bool or type(data["detailedTelemetry"]) is not bool:
        raise ContractIssue("E_SCHEMA_TYPE", "/", "policy flags must be booleans")
    contracts._enum(data["mode"], "/mode", ("manual",))
    contracts._enum(data["retention"], "/retention", ("manual",))
    if data["detailedTelemetry"]:
        raise ContractIssue("E_EXECUTION_POLICY", "/detailedTelemetry",
                            "detailed telemetry is not supported by manual execution")
    return json.loads(contracts._encoded(data))


def validate_consent(value):
    data = contracts._object(value, "", ("schemaVersion", "generation", "policy"))
    contracts._version(data)
    contracts._number(data["generation"], "/generation")
    validate_policy(data["policy"])
    return json.loads(contracts._encoded(data))


def validate_acceptance(value, *, allow_independent=True):
    if isinstance(value, dict) and value.get("schemaVersion") == 2 and type(value["schemaVersion"]) is int:
        if not allow_independent:
            raise ContractIssue("E_EXECUTION_VERSION", "/schemaVersion",
                                "independent validation acceptance requires a version-3 record")
        data = contracts._object(value, "", (
            "schemaVersion", "taskId", "attemptId", "resultId", "resultDigest", "acceptanceCriteria",
            "revision", "command", "summary",
        ))
        contracts._digest(data["resultDigest"], "/resultDigest")
    else:
        if isinstance(value, dict) and "schemaVersion" in value:
            contracts._version(value)
        data = contracts._object(value, "", (
            "schemaVersion", "taskId", "attemptId", "resultId", "acceptanceCriteria",
            "revision", "command", "summary",
        ))
        contracts._version(data)
    for field in ("taskId", "attemptId", "resultId"):
        contracts._id(data[field], "/" + field)
    contracts._refs(data["acceptanceCriteria"], "/acceptanceCriteria", True)
    for field in ("revision", "command", "summary"):
        contracts._text(data[field], "/" + field)
    return json.loads(contracts._encoded(data))


def initial_execution_state(plan):
    validated = contracts.validate_execution_plan(plan)["data"]
    return {
        "schemaVersion": 1,
        "executionId": validated["executionId"],
        "planRevision": validated["revision"],
        "planDigest": digest(validated),
        "policyDigest": None,
        "approved": False,
        "sequence": 0,
        "lastRecordedAt": None,
        "attemptIds": [],
        "tasks": {
            item["id"]: {
                "status": "waiting", "attemptId": None, "resultId": None,
                "reportedStatus": None, "startedAt": None, "endedAt": None,
                "blockedFrom": None, "acceptance": None,
            }
            for item in validated["tasks"]
        },
    }


def _transition(condition, pointer="/type"):
    if not condition:
        raise ContractIssue("E_EXECUTION_TRANSITION", pointer,
                            "event is not permitted in the current execution state")


def _parallel_reservation(active, task_id, attempt_id):
    return next((event for event in active.values()
                 if (event["taskId"], event["attemptId"]) == (task_id, attempt_id)), None)


def _parallel_peers_allowed(active, plans, tasks, task_id, reservation, accounted_batch_attempts):
    batch = reservation["payload"]["batchId"]
    batch_digest = reservation["payload"]["batchDigest"]
    group = plans[task_id]["execution"]["group"]
    for identifier, current in tasks.items():
        if identifier == task_id or current["status"] not in ("running", "blocked", "reported"):
            continue
        if current["status"] == "reported" and (
            batch, batch_digest, identifier, current["attemptId"]
        ) in accounted_batch_attempts and plans[identifier]["execution"]["group"] == group:
            continue
        peer = _parallel_reservation(active, identifier, current["attemptId"])
        if peer is None or current["status"] != "running" or (
            peer["payload"]["batchId"], peer["payload"]["batchDigest"],
            plans[identifier]["execution"]["group"],
        ) != (batch, batch_digest, group):
            return False
    return True


def _isolated_edit_peers_allowed(active, plans, task_id, reservation):
    payload = reservation["payload"]
    group = plans[task_id]["execution"]["group"]
    owned = {path.casefold() for path in plans[task_id]["ownership"]}
    for event in active.values():
        other_id = event["taskId"]
        if other_id == task_id:
            continue
        other = event["payload"]
        other_owned = {path.casefold() for path in plans[other_id]["ownership"]}
        if (
            other["batchId"] != payload["batchId"]
            or other["batchDigest"] != payload["batchDigest"]
            or other["workspaceId"] == payload["workspaceId"]
            or other["sourceCommit"] != payload["sourceCommit"]
            or other["sourceTree"] != payload["sourceTree"]
            or plans[other_id]["execution"]["group"] != group
            or any(
                path == other_path
                or path.startswith(other_path + "/")
                or other_path.startswith(path + "/")
                for path in owned for other_path in other_owned
            )
        ):
            return False
    return True


def _mapping(value, pointer):
    if not isinstance(value, dict):
        raise ContractIssue("E_SCHEMA_TYPE", pointer, "expected a keyed object")
    if len(value) > contracts.MAX_ITEMS:
        raise ContractIssue("E_EXECUTION_LIMIT", pointer, "too many records")
    for key in value:
        contracts._id(key, pointer)
    return value


def _accepted_evidence(plan_task, result, acceptance, receipt=None):
    _transition(result["status"] == "completed")
    if result["blockers"] or set(acceptance["acceptanceCriteria"]) != set(plan_task["acceptanceCriteria"]):
        raise ContractIssue("E_EXECUTION_EVIDENCE", "/acceptanceCriteria",
                            "acceptance requires complete criteria and no reported blockers")
    verification = result["verification"]
    covered = [entry["acceptanceCriterion"] for entry in verification]
    if len(set(covered)) != len(covered) or set(covered) != set(plan_task["acceptanceCriteria"]):
        raise ContractIssue("E_EXECUTION_EVIDENCE", "/verification",
                            "verification must cover every criterion exactly once")
    if acceptance["schemaVersion"] == 2:
        # Batch receipts structurally cannot carry worker command provenance, so the operator's
        # independently supplied validation is the evidence; worker statuses are never treated as passed.
        if receipt is None or set(receipt) != {"briefDigest", "resultScope", "result"}:
            raise ContractIssue("E_EXECUTION_EVIDENCE", "/schemaVersion",
                                "independent validation acceptance applies only to bounded batch receipts")
        if any(entry["result"] == "failed" for entry in verification):
            raise ContractIssue("E_EXECUTION_EVIDENCE", "/verification",
                                "a worker-reported verification failure requires a new attempt")
        if acceptance["resultDigest"] != digest(result):
            raise ContractIssue("E_EXECUTION_EVIDENCE", "/resultDigest",
                                "independent validation must bind the exact recorded result")
        return
    if any(entry["result"] != "passed" or entry["revision"] != acceptance["revision"]
           or entry["command"] is None for entry in verification):
        raise ContractIssue("E_EXECUTION_EVIDENCE", "/verification",
                            "verification must pass at the independently checked revision with declared commands")


def _validate_receipt_result(receipt, plan, *, allow_controller):
    if not isinstance(receipt, dict):
        raise ContractIssue("E_EXECUTION_RECEIPT", "/receipts", "receipt must be an object")
    if set(receipt) == {"brief", "result"}:
        return contracts.validate_task_result(receipt["result"], plan, receipt["brief"])["data"]
    if not allow_controller or set(receipt) != {"briefDigest", "resultScope", "result"}:
        raise ContractIssue("E_EXECUTION_RECEIPT", "/receipts", "unsupported receipt representation")
    contracts._digest(receipt["briefDigest"], "/receipts/briefDigest")
    scope = contracts._object(receipt["resultScope"], "/receipts/resultScope", (
        "allowedActions", "ownership", "acceptanceCriteria",
    ))
    base_fields = (
        "schemaVersion", "binding", "taskId", "attemptId", "status",
        "artifacts", "verification", "findings", "blockers",
    )
    result_value = receipt["result"]
    result_version = result_value.get("schemaVersion") if isinstance(result_value, dict) else None
    fields = base_fields + (
        ("contextUpdate",) if result_version == 2 else (
            "contextUpdate", "workspaceId", "sourceCommit", "sourceTree", "resultTree",
            "changedPaths", "patchDigest",
        ) if result_version == 3 else ()
    )
    result = contracts._object(result_value, "/receipts/result", fields)
    task_id = contracts._id(result["taskId"], "/receipts/result/taskId")
    attempt_id = contracts._id(result["attemptId"], "/receipts/result/attemptId")
    brief = {
        "schemaVersion": 1,
        "binding": {"executionId": plan["executionId"], "planRevision": plan["revision"],
                    "planDigest": digest(plan)},
        "taskId": task_id, "attemptId": attempt_id,
        "allowedActions": scope["allowedActions"], "ownership": scope["ownership"],
        "guidance": [], "acceptanceCriteria": scope["acceptanceCriteria"],
        "verification": "Persisted batch result scope; full brief is not retained.",
    }
    return contracts.validate_task_result(receipt["result"], plan, brief)["data"]


def _receipt_brief_digest(receipt):
    return receipt.get("briefDigest", digest(receipt.get("brief")))


def _receipt_ownership(receipt):
    if "brief" in receipt:
        return receipt["brief"]["ownership"]
    return receipt["resultScope"]["ownership"]


def _replay_execution(plan, events, receipts=None, policy_digest=None, acceptances=None, approvals=None,
                      *, allow_controller=False, allow_autonomous=False):
    """Replay declarations and explicit manager records, never authenticating a caller."""
    state = initial_execution_state(plan)
    plans = {item["id"]: item for item in plan["tasks"]}
    if policy_digest is not None:
        contracts._digest(policy_digest, "/policyDigest")
    state["policyDigest"] = policy_digest
    events = contracts._array(events, "/events")
    receipts = _mapping({} if receipts is None else receipts, "/receipts")
    acceptances = _mapping({} if acceptances is None else acceptances, "/acceptances")
    approvals = _mapping({} if approvals is None else approvals, "/approvals")
    used_receipts, used_acceptances, used_approvals, event_ids = set(), set(), set(), set()
    accounted_attempts = set()
    accounted_batch_attempts = set()
    unknown_attempts = set()
    integrated_results = {}
    active_parallel_reservations = {}
    active_isolated_reservations = {}
    autonomous_starts = {}
    started_autonomous = {}
    for position, raw in enumerate(events):
        if isinstance(raw, dict) and raw.get("schemaVersion") in (2, 3, 4, 5, 6, 7):
            event_version = raw.get("schemaVersion")
            if event_version in (2, 4, 5, 6, 7) and not allow_controller or (
                event_version == 3 and not allow_autonomous
            ):
                raise ContractIssue("E_EXECUTION_VERSION", "/schemaVersion",
                                    "version-1 replay does not accept controller events")
            event = contracts.validate_controller_event(raw, plan)["data"]
            kind, event_id = event["type"], event["eventId"]
            _transition(event["sequence"] == position + 1 and event_id not in event_ids, "/sequence")
            if state["lastRecordedAt"] is not None:
                _transition(event["recordedAt"] >= state["lastRecordedAt"], "/recordedAt")
            _transition(event["occurredAt"] == event["recordedAt"], "/occurredAt")
            event_ids.add(event_id)
            task_id, attempt = event["taskId"], event["attemptId"]
            current = state["tasks"].get(task_id)
            payload = event["payload"]
            if kind == "AUTONOMOUS_ATTEMPT_STARTED":
                identity = (task_id, attempt)
                _transition(state["approved"] and current is not None
                            and current["status"] in ("waiting", "ready")
                            and identity not in autonomous_starts
                            and attempt not in state["attemptIds"], "/attemptId")
                if current["status"] == "ready":
                    _transition(current.get("pendingAttemptId") == attempt, "/attemptId")
                reservation = _parallel_reservation(active_parallel_reservations, task_id, attempt)
                isolated_reservation = _parallel_reservation(active_isolated_reservations, task_id, attempt)
                reservation = reservation or isolated_reservation
                if (active_parallel_reservations or active_isolated_reservations) and reservation is None:
                    raise ContractIssue("E_EXECUTION_CONFLICT", "/attemptId",
                                        "active parallel reservations exclude unreserved starts")
                if reservation is None:
                    _transition(not any(item["status"] in ("running", "blocked")
                                        for item in state["tasks"].values()), "/taskId")
                else:
                    bound = (
                        reservation["payload"]["batchId"] == payload["batchId"]
                        and reservation["payload"]["batchDigest"] == payload["batchDigest"]
                        and reservation["payload"]["briefDigest"] == payload["briefDigest"]
                        and reservation["payload"]["modelId"] == payload["modelId"]
                    )
                    peers_allowed = (
                        _isolated_edit_peers_allowed(
                            active_isolated_reservations, plans, task_id, reservation,
                        )
                        if isolated_reservation is not None else
                        _parallel_peers_allowed(
                            active_parallel_reservations, plans, state["tasks"], task_id, reservation,
                            accounted_batch_attempts,
                        )
                    )
                    _transition(bound and peers_allowed, "/payload")
                _transition(all(state["tasks"][parent]["status"] == "accepted"
                                for parent in plans[task_id]["prerequisites"]), "/taskId")
                autonomous_starts[identity] = payload
            elif kind == "BATCH_ATTEMPT_ACCOUNTED":
                start = started_autonomous.get((task_id, attempt))
                if start is not None and (
                    start["batchId"] != payload["batchId"]
                    or start["batchDigest"] != payload["batchDigest"]
                    or start["briefDigest"] != payload["briefDigest"]
                ):
                    raise ContractIssue("E_EXECUTION_RECEIPT", "/payload",
                                        "accounting differs from the autonomous start binding")
                batch_attempt_key = (payload["batchId"], payload["batchDigest"], task_id, attempt)
                accounting_key = (
                    payload["batchId"], payload["batchDigest"], task_id, attempt, payload["resultId"]
                )
                _transition(current is not None and current["status"] == "reported"
                            and current["attemptId"] == attempt
                            and current["resultId"] == payload["resultId"]
                            and accounting_key not in accounted_attempts
                            and batch_attempt_key not in unknown_attempts
                            and batch_attempt_key not in accounted_batch_attempts, "/payload/resultId")
                receipt = receipts.get(payload["resultId"])
                if receipt is None or receipt["result"]["taskId"] != task_id or (
                    receipt["result"]["attemptId"] != attempt
                ) or (
                    receipt.get("briefDigest", digest(receipt.get("brief")))
                    != payload["briefDigest"]
                ):
                    raise ContractIssue("E_EXECUTION_RECEIPT", "/payload/resultId",
                                        "accounting requires the matching complete manager receipt")
                accounted_attempts.add(accounting_key)
                accounted_batch_attempts.add(batch_attempt_key)
                active_parallel_reservations.pop(batch_attempt_key, None)
            elif kind == "PARALLEL_ATTEMPT_RESERVED":
                reservation_key = (payload["batchId"], payload["batchDigest"], task_id, attempt)
                planned = plans.get(task_id)
                _transition(
                    state["approved"] and current is not None
                    and current["status"] in ("waiting", "ready")
                    and attempt not in state["attemptIds"]
                    and reservation_key not in active_parallel_reservations
                    and not any(key[2] == task_id for key in active_parallel_reservations)
                    and len(active_parallel_reservations) < 2
                    and not active_isolated_reservations
                    and planned is not None and planned["execution"]["mode"] == "parallel"
                    and planned["execution"]["group"] is not None and not planned["ownership"]
                    and all(state["tasks"][parent]["status"] == "accepted"
                            for parent in planned["prerequisites"]),
                    "/payload",
                )
                if active_parallel_reservations:
                    prior = next(iter(active_parallel_reservations.values()))
                    _transition(
                        prior["payload"]["batchId"] == payload["batchId"]
                        and prior["payload"]["batchDigest"] == payload["batchDigest"]
                        and plans[prior["taskId"]]["execution"]["group"]
                        == planned["execution"]["group"],
                        "/payload/batchDigest",
                    )
                active_parallel_reservations[reservation_key] = event
            elif kind == "ISOLATED_EDIT_ATTEMPT_RESERVED":
                reservation_key = (payload["batchId"], payload["batchDigest"], task_id, attempt)
                planned = plans.get(task_id)
                _transition(
                    state["approved"] and current is not None
                    and current["status"] in ("waiting", "ready")
                    and attempt not in state["attemptIds"]
                    and reservation_key not in active_isolated_reservations
                    and not any(key[2] == task_id for key in active_isolated_reservations)
                    and len(active_isolated_reservations) < 2
                    and not active_parallel_reservations
                    and planned is not None and planned["execution"]["mode"] == "parallel"
                    and planned["execution"]["group"] is not None and planned["ownership"]
                    and payload["ownershipDigest"] == digest(sorted(planned["ownership"]))
                    and all(state["tasks"][parent]["status"] == "accepted"
                            for parent in planned["prerequisites"]),
                    "/payload",
                )
                if active_isolated_reservations:
                    prior = next(iter(active_isolated_reservations.values()))
                    _transition(
                        prior["payload"]["batchId"] == payload["batchId"]
                        and prior["payload"]["batchDigest"] == payload["batchDigest"]
                        and plans[prior["taskId"]]["execution"]["group"]
                        == planned["execution"]["group"]
                        and _isolated_edit_peers_allowed(
                            active_isolated_reservations, plans, task_id, event,
                        ),
                        "/payload/batchDigest",
                    )
                active_isolated_reservations[reservation_key] = event
            elif kind == "ISOLATED_EDIT_INTEGRATION_RECORDED":
                reservation = _parallel_reservation(active_isolated_reservations, task_id, attempt)
                if reservation is None or current is None or current["status"] != "reported" or (
                    current["attemptId"] != attempt or current["resultId"] != payload["resultId"]
                ):
                    raise ContractIssue("E_EXECUTION_INTEGRATION", "/payload",
                                        "integration requires the exact reported reserved result")
                reservation_payload = reservation["payload"]
                receipt = receipts.get(payload["resultId"])
                if receipt is None:
                    raise ContractIssue("E_EXECUTION_INTEGRATION", "/payload/resultId",
                                        "integration requires the matching manager receipt")
                result = _validate_receipt_result(receipt, plan, allow_controller=allow_controller)
                expected_binding = {
                    "batchId": reservation_payload["batchId"],
                    "batchDigest": reservation_payload["batchDigest"],
                    "workspaceId": reservation_payload["workspaceId"],
                    "sourceCommit": reservation_payload["sourceCommit"],
                    "sourceTree": reservation_payload["sourceTree"],
                    "resultTree": result.get("resultTree"),
                    "changedPathsDigest": digest(result.get("changedPaths")),
                    "patchDigest": result.get("patchDigest"),
                }
                actual_binding = {field: payload[field] for field in expected_binding}
                if result["schemaVersion"] != 3 or result["status"] != "completed" or (
                    actual_binding != expected_binding
                    or _receipt_brief_digest(receipt) != reservation_payload["briefDigest"]
                    or reservation_payload["ownershipDigest"] != digest(
                        sorted(_receipt_ownership(receipt))
                    )
                ):
                    raise ContractIssue("E_EXECUTION_INTEGRATION", "/payload",
                                        "integration differs from the reserved worker result")
                integration_key = (task_id, attempt)
                if integration_key in integrated_results:
                    raise ContractIssue("E_EXECUTION_INTEGRATION", "/payload",
                                        "result integration is already recorded")
                integrated_results[integration_key] = payload["resultId"]
                reservation_key = (
                    reservation_payload["batchId"], reservation_payload["batchDigest"], task_id, attempt,
                )
                active_isolated_reservations.pop(reservation_key)
            elif kind == "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN":
                start = started_autonomous.get((task_id, attempt))
                if start is not None and (
                    start["batchId"] != payload["batchId"]
                    or start["batchDigest"] != payload["batchDigest"]
                    or start["briefDigest"] != payload["briefDigest"]
                ):
                    raise ContractIssue("E_EXECUTION_RECEIPT", "/payload",
                                        "unknown accounting differs from the autonomous start binding")
                batch_attempt_key = (payload["batchId"], payload["batchDigest"], task_id, attempt)
                _transition(current is not None and current["status"] == "running"
                            and current["attemptId"] == attempt
                            and batch_attempt_key not in unknown_attempts
                            and batch_attempt_key not in accounted_batch_attempts, "/payload")
                unknown_attempts.add(batch_attempt_key)
            elif kind == "TASK_RETRY_READY":
                accounting_key = (
                    payload["batchId"], payload["batchDigest"], task_id, attempt, payload["resultId"]
                )
                _transition(current is not None and current["status"] == "reported"
                            and current["reportedStatus"] == "failed"
                            and current["attemptId"] == attempt
                            and current["resultId"] == payload["resultId"]
                            and accounting_key in accounted_attempts, "/payload/resultId")
                receipt = receipts.get(payload["resultId"])
                if receipt is None or receipt["result"]["status"] != "failed" or (
                    receipt["result"]["taskId"], receipt["result"]["attemptId"]
                ) != (task_id, attempt):
                    raise ContractIssue("E_EXECUTION_RETRY", "/payload/resultId",
                                        "retry requires the matching complete failed receipt")
                _transition(payload["nextAttemptId"] not in state["attemptIds"]
                            and payload["nextAttemptId"] != attempt, "/payload/nextAttemptId")
                current.update(
                    status="ready", attemptId=None, resultId=None, reportedStatus=None,
                    startedAt=None, endedAt=None, blockedFrom=None,
                )
                current["pendingAttemptId"] = payload["nextAttemptId"]
            else:
                _transition(False)
            state.update(sequence=event["sequence"], lastRecordedAt=event["recordedAt"])
            continue
        event = contracts.validate_execution_event(raw, plan)["data"]
        kind, event_id = event["type"], event["eventId"]
        _transition(event["sequence"] == position + 1 and event_id not in event_ids, "/sequence")
        if state["lastRecordedAt"] is not None:
            _transition(event["recordedAt"] >= state["lastRecordedAt"], "/recordedAt")
        _transition(event["occurredAt"] == event["recordedAt"], "/occurredAt")
        event_ids.add(event_id)
        task_id, attempt = event["taskId"], event["attemptId"]
        current = state["tasks"].get(task_id)
        payload = event["payload"]
        expected_actor = (
            {"role": "user", "id": "operator"}
            if kind in ("PLAN_APPROVED", "VALIDATION_PASSED", "VALIDATION_FAILED", "TASK_CANCELLED")
            else {"role": "manager", "id": "local-manager"}
        )
        if event["actor"] != expected_actor:
            raise ContractIssue("E_EXECUTION_ACTOR", "/actor", "event is outside the manual manager boundary")
        if position == 0:
            _transition(kind in ("PLAN_PROPOSED", "PLAN_UPDATED"))
        elif kind in ("PLAN_PROPOSED", "PLAN_UPDATED"):
            _transition(False)
        if kind == "PLAN_APPROVED":
            _transition(not state["approved"] and all(
                item["status"] == "waiting" for item in state["tasks"].values()
            ))
            decision = contracts._object(approvals.get(event_id), "/approvals", ("planDigest", "policyDigest"))
            if decision != {"planDigest": state["planDigest"], "policyDigest": policy_digest} or policy_digest is None:
                raise ContractIssue("E_EXECUTION_APPROVAL", "/approvals", "approval binding is missing or stale")
            _transition(payload["decisionId"] == event_id)
            used_approvals.add(event_id)
            state["approved"] = True
        elif kind in ("PLAN_PROPOSED", "PLAN_UPDATED"):
            pass
        elif current is None:
            _transition(False)
        else:
            if kind not in ("TASK_CANCELLED",):
                if not state["approved"]:
                    raise ContractIssue("E_EXECUTION_APPROVAL", "/type", "plan approval is required")
            status = current["status"]
            if kind == "TASK_READY":
                _transition(status == "waiting" and all(
                    state["tasks"][parent]["status"] == "accepted"
                    for parent in plans[task_id]["prerequisites"]
                ))
                current["status"] = "ready"
            elif kind == "TASK_STARTED":
                pending = current.get("pendingAttemptId")
                _transition(status == "ready" and attempt not in state["attemptIds"]
                            and (pending is None or attempt == pending))
                autonomous_marker = autonomous_starts.pop((task_id, attempt), None)
                autonomous = autonomous_marker is not None
                reservation = _parallel_reservation(active_parallel_reservations, task_id, attempt)
                isolated_reservation = _parallel_reservation(
                    active_isolated_reservations, task_id, attempt,
                )
                reservation = reservation or isolated_reservation
                if (active_parallel_reservations or active_isolated_reservations) and reservation is None:
                    raise ContractIssue("E_EXECUTION_CONFLICT", "/attemptId",
                                        "active parallel reservations exclude unreserved starts")
                conflicts = any(item["status"] in ("running", "blocked") or (
                    not autonomous and item["status"] == "reported"
                ) for item in state["tasks"].values())
                if conflicts:
                    if isolated_reservation is not None:
                        peers_allowed = _isolated_edit_peers_allowed(
                            active_isolated_reservations, plans, task_id, isolated_reservation,
                        )
                    else:
                        peers_allowed = reservation is not None and _parallel_peers_allowed(
                            active_parallel_reservations, plans, state["tasks"], task_id, reservation,
                            accounted_batch_attempts,
                        )
                    if not peers_allowed:
                        raise ContractIssue("E_EXECUTION_CONFLICT", "/taskId",
                                            "attempts require matching active parallel reservations")
                if autonomous:
                    _transition(all(state["tasks"][parent]["status"] == "accepted"
                                    for parent in plans[task_id]["prerequisites"]), "/taskId")
                    started_autonomous[(task_id, attempt)] = autonomous_marker
                state["attemptIds"].append(attempt)
                current.update(status="running", attemptId=attempt, startedAt=event["recordedAt"])
                current.pop("pendingAttemptId", None)
            elif kind == "TASK_PROGRESS_UPDATED":
                _transition(status == "running" and attempt == current["attemptId"])
            elif kind == "TASK_BLOCKED":
                _transition(status in ("waiting", "ready", "running"))
                current.update(status="blocked", blockedFrom=status)
            elif kind == "TASK_UNBLOCKED":
                _transition(status == "blocked")
                current.update(status=current["blockedFrom"], blockedFrom=None)
            elif kind == "TASK_RESULT_RECEIVED":
                _transition(status == "running" and attempt == current["attemptId"])
                result_id = payload["resultId"]
                _transition(result_id not in used_receipts)
                receipt = receipts.get(result_id)
                result = _validate_receipt_result(receipt, plan, allow_controller=allow_controller)
                _transition(result["taskId"] == task_id and result["attemptId"] == attempt)
                if result["schemaVersion"] == 3:
                    reservation = _parallel_reservation(
                        active_isolated_reservations, task_id, attempt,
                    )
                    if reservation is None:
                        raise ContractIssue("E_EXECUTION_INTEGRATION", "/payload/resultId",
                                            "isolated result has no active manager workspace reservation")
                    reservation_payload = reservation["payload"]
                    if any(
                        result[field] != reservation_payload[target]
                        for field, target in (
                            ("workspaceId", "workspaceId"),
                            ("sourceCommit", "sourceCommit"),
                            ("sourceTree", "sourceTree"),
                        )
                    ) or (
                        _receipt_brief_digest(receipt) != reservation_payload["briefDigest"]
                        or reservation_payload["ownershipDigest"]
                        != digest(sorted(_receipt_ownership(receipt)))
                    ):
                        raise ContractIssue("E_EXECUTION_INTEGRATION", "/payload/resultId",
                                            "isolated result differs from its active reservation")
                used_receipts.add(result_id)
                current.update(status="reported", resultId=result_id, reportedStatus=result["status"],
                               endedAt=event["recordedAt"])
            elif kind == "VALIDATION_PASSED":
                _transition(status == "reported" and attempt == current["attemptId"])
                receipt = receipts[current["resultId"]]
                result = _validate_receipt_result(receipt, plan, allow_controller=allow_controller)
                if result["schemaVersion"] == 3 and integrated_results.get(
                    (task_id, attempt)
                ) != current["resultId"]:
                    raise ContractIssue("E_EXECUTION_INTEGRATION", "/type",
                                        "isolated result requires current exact integration evidence")
                acceptance = validate_acceptance(acceptances.get(event_id), allow_independent=allow_autonomous)
                _transition(acceptance["taskId"] == task_id and acceptance["attemptId"] == attempt
                            and acceptance["resultId"] == current["resultId"]
                            and set(payload["acceptanceCriteria"]) == set(acceptance["acceptanceCriteria"]))
                receipt = receipts[current["resultId"]]
                _accepted_evidence(plans[task_id], receipt["result"], acceptance, receipt)
                used_acceptances.add(event_id)
                current.update(status="accepted", acceptance=acceptance)
            elif kind == "VALIDATION_FAILED":
                _transition(status == "reported" and attempt == current["attemptId"])
                current["status"] = "failed"
            elif kind == "TASK_COMPLETED":
                _transition(status == "reported" and attempt == current["attemptId"]
                            and current["reportedStatus"] == "completed")
            elif kind == "TASK_FAILED":
                _transition(status in ("running", "blocked", "reported") and attempt == current["attemptId"])
                current.update(status="failed", endedAt=event["recordedAt"], blockedFrom=None)
            elif kind == "TASK_CANCELLED":
                _transition(status not in ("accepted", "failed", "cancelled"))
                current.update(status="cancelled", endedAt=event["recordedAt"], blockedFrom=None)
            else:
                _transition(False)
        state.update(sequence=event["sequence"], lastRecordedAt=event["recordedAt"])
    _transition(set(receipts) == used_receipts, "/receipts")
    _transition(not autonomous_starts, "/events")
    _transition(set(acceptances) == used_acceptances, "/acceptances")
    _transition(set(approvals) == used_approvals, "/approvals")
    return json.loads(contracts._encoded(state))


def replay_execution(plan, events, receipts=None, policy_digest=None, acceptances=None, approvals=None):
    return _replay_execution(plan, events, receipts, policy_digest, acceptances, approvals)


def replay_execution_v2(plan, events, receipts=None, policy_digest=None, acceptances=None, approvals=None):
    return _replay_execution(plan, events, receipts, policy_digest, acceptances, approvals,
                             allow_controller=True)

def replay_execution_v3(plan, events, receipts=None, policy_digest=None, acceptances=None, approvals=None):
    return _replay_execution(plan, events, receipts, policy_digest, acceptances, approvals,
                             allow_controller=True, allow_autonomous=True)


def parallel_reservations(events):
    active = {}
    for event in events:
        if not isinstance(event, dict):
            continue
        if (
            event.get("schemaVersion") == 6 and event.get("type") == "PARALLEL_ATTEMPT_RESERVED"
        ) or (
            event.get("schemaVersion") == 7 and event.get("type") == "ISOLATED_EDIT_ATTEMPT_RESERVED"
        ):
            payload = event["payload"]
            key = (payload["batchId"], payload["batchDigest"], event["taskId"], event["attemptId"])
            active[key] = event
        elif event.get("schemaVersion") == 7 and event.get("type") == "ISOLATED_EDIT_INTEGRATION_RECORDED":
            payload = event["payload"]
            key = (payload["batchId"], payload["batchDigest"], event["taskId"], event["attemptId"])
            active.pop(key, None)
        elif event.get("schemaVersion") in (2, 4, 5) and event.get("type") == "BATCH_ATTEMPT_ACCOUNTED":
            payload = event["payload"]
            key = (payload["batchId"], payload["batchDigest"], event["taskId"], event["attemptId"])
            active.pop(key, None)
    return tuple(active.values())


def replay_record_revision(record_version, revision):
    """Replay one stored revision with the semantics its validated record version permits."""
    replay = replay_execution_v3 if record_version >= 3 else (
        replay_execution_v2 if record_version == 2 else replay_execution
    )
    return replay(revision["plan"], revision["events"], revision["receipts"], digest(revision["consent"]),
                  revision["acceptances"], revision["approvals"])


ACCEPTANCE_BASES = {1: "worker-verification-with-operator-judgment", 2: "independent-operator-validation"}


def acceptance_basis(task_state):
    """Provenance of a recorded acceptance; None unless the task is accepted."""
    if task_state["status"] != "accepted":
        return None
    return ACCEPTANCE_BASES[task_state["acceptance"]["schemaVersion"]]


def validate_record(value):
    if not isinstance(value, dict):
        raise ContractIssue("E_SCHEMA_TYPE", "/", "expected an object")
    version = value.get("schemaVersion")
    if type(version) is not int or version not in (1, 2, 3, 4, 5):
        raise ContractIssue("E_EXECUTION_VERSION", "/schemaVersion", "unsupported execution record version")
    record_fields = ("schemaVersion", "executionId", "revisions") + (("context",) if version >= 4 else ())
    record = contracts._object(value, "", record_fields)
    contracts._id(record["executionId"], "/executionId")
    revisions = contracts._array(record["revisions"], "/revisions", True)
    previous, attempts, receipt_ids = 0, set(), set()
    for raw in revisions:
        revision = contracts._object(raw, "/revisions", (
            "plan", "consent", "events", "receipts", "acceptances", "approvals",
        ))
        plan = contracts.validate_execution_plan(revision["plan"])["data"]
        consent = validate_consent(revision["consent"])
        _transition(consent["policy"]["enabled"], "/consent")
        _transition(plan["executionId"] == record["executionId"] and plan["revision"] > previous, "/revision")
        if version < 5 and any(
            isinstance(event, dict) and event.get("schemaVersion") == 7
            for event in revision["events"]
        ):
            raise ContractIssue("E_EXECUTION_VERSION", "/revisions/events",
                                "version-7 controller events require execution record version 5")
        state = replay_record_revision(record["schemaVersion"], {**revision, "plan": plan, "consent": consent})
        if record["schemaVersion"] < 4 and any(
            isinstance(receipt, dict) and isinstance(receipt.get("result"), dict)
            and receipt["result"].get("schemaVersion") == 2
            for receipt in revision["receipts"].values()
        ):
            raise ContractIssue("E_EXECUTION_VERSION", "/revisions/receipts",
                                "version-2 task results require execution record version 4")
        if record["schemaVersion"] < 5 and any(
            isinstance(receipt, dict) and isinstance(receipt.get("result"), dict)
            and receipt["result"].get("schemaVersion") == 3
            for receipt in revision["receipts"].values()
        ):
            raise ContractIssue("E_EXECUTION_VERSION", "/revisions/receipts",
                                "version-3 task results require execution record version 5")
        _transition(bool(revision["events"]), "/events")
        first = revision["events"][0]
        _transition(first["type"] == ("PLAN_PROPOSED" if previous == 0 else "PLAN_UPDATED"))
        if previous:
            _transition(first["payload"]["previousRevision"] == previous)
        _transition(not attempts.intersection(state["attemptIds"]), "/attemptIds")
        _transition(not receipt_ids.intersection(revision["receipts"]), "/receipts")
        if raw is not revisions[-1]:
            _transition(not any(item["status"] in ("running", "blocked", "reported")
                                for item in state["tasks"].values()), "/revisions")
        attempts.update(state["attemptIds"])
        receipt_ids.update(revision["receipts"])
        previous = plan["revision"]
    if record["schemaVersion"] >= 4:
        record["context"] = validate_context(record["context"], previous)
    return json.loads(contracts._encoded(record))
