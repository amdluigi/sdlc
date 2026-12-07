"""Digest-bound native delegation bookkeeping; the active host invokes workers."""

import json
import stat

from artifact_contracts import ContractIssue, semantic_fields
import execution_contracts as contracts
import execution_controls as controls
import execution_manager as manager
import execution_profiles as profiles
import execution_state as state

REQUEST_MARKER = "native-request:"
RECEIPT_MARKER = "native-receipt:"
BATCH_MARKER = "native-batch:"


def _host(value):
    host = contracts._object(value, "/host", ("id", "build", "delegationTool", "allowedActions"))
    contracts._id(host["id"], "/host/id")
    for field in ("build", "delegationTool"):
        contracts._text(host[field], "/host/" + field, 128)
    actions = contracts._strings(host["allowedActions"], "/host/allowedActions", True)
    for action in actions:
        contracts._enum(action, "/host/allowedActions", ("read", "search", "edit", "execute"))
    return host


def _request(value):
    base_fields = (
        "schemaVersion", "projectRoot", "binding", "policyDigest", "role", "profileDigest", "host", "brief", "outcome",
    )
    if not isinstance(value, dict):
        raise ContractIssue("E_SCHEMA_TYPE", "/", "expected an object")
    version = value.get("schemaVersion")
    if type(version) is not int or version not in (1, 2, 3):
        raise ContractIssue("E_EXECUTION_VERSION", "/schemaVersion", "native requests require schema version 1 through 3")
    request = contracts._object(json.loads(contracts._encoded(value)), "",
                                base_fields if version == 1 else base_fields + (
                                    ("context",) if version == 2 else ("context", "workspaceBinding")
                                ))
    if version == 1:
        contracts._version(request)
    binding = contracts._object(request["binding"], "/binding", ("executionId", "planRevision", "planDigest"))
    contracts._id(binding["executionId"], "/binding/executionId")
    contracts._number(binding["planRevision"], "/binding/planRevision")
    contracts._digest(binding["planDigest"], "/binding/planDigest")
    supplied = contracts._object(request["brief"], "/brief", (
        "schemaVersion", "binding", "taskId", "attemptId", "allowedActions",
        "ownership", "guidance", "acceptanceCriteria", "verification",
    ))
    contracts._version(supplied)
    if supplied["binding"] != binding:
        raise ContractIssue("E_NATIVE_BINDING", "/binding", "request binding differs from its brief")
    for field in ("taskId", "attemptId"):
        contracts._id(supplied[field], "/brief/" + field)
    contracts._text(request["projectRoot"], "/projectRoot", 2048)
    for field in ("policyDigest", "profileDigest"):
        contracts._digest(request[field], "/" + field)
    contracts._enum(request["role"], "/role", ("architecture", "developer", "testing", "review"))
    _host(request["host"])
    contracts._text(request["outcome"], "/outcome")
    if version >= 2:
        request["context"] = state.validate_context(request["context"], binding["planRevision"])
    if version == 3:
        workspace = contracts._object(request["workspaceBinding"], "/workspaceBinding", (
            "batchId", "batchDigest", "workspaceId", "sourceCommit", "sourceTree",
        ))
        contracts._id(workspace["batchId"], "/workspaceBinding/batchId")
        contracts._digest(workspace["batchDigest"], "/workspaceBinding/batchDigest")
        workspace_id = contracts._text(workspace["workspaceId"], "/workspaceBinding/workspaceId", 67)
        if not contracts.WORKSPACE_ID_PATTERN.fullmatch(workspace_id):
            raise ContractIssue("E_NATIVE_BINDING", "/workspaceBinding/workspaceId",
                                "invalid manager workspace identity")
        for field in ("sourceCommit", "sourceTree"):
            object_id = contracts._text(workspace[field], "/workspaceBinding/" + field, 64)
            if not contracts.GIT_OBJECT_ID_PATTERN.fullmatch(object_id):
                raise ContractIssue("E_NATIVE_BINDING", "/workspaceBinding/" + field,
                                    "invalid Git object identity")
    return json.loads(contracts._encoded(request))


def _validate_workspace_binding(request, revision):
    workspace = request["workspaceBinding"]
    brief = request["brief"]
    reservations = [
        event for event in state.parallel_reservations(revision["events"])
        if event["schemaVersion"] == 7
        and event["type"] == "ISOLATED_EDIT_ATTEMPT_RESERVED"
        and (event["taskId"], event["attemptId"]) == (brief["taskId"], brief["attemptId"])
    ]
    if len(reservations) != 1:
        raise ContractIssue("E_NATIVE_BINDING", "/workspaceBinding",
                            "request requires one active manager workspace reservation")
    reservation = reservations[0]["payload"]
    expected = {
        "batchId": reservation["batchId"],
        "batchDigest": reservation["batchDigest"],
        "workspaceId": reservation["workspaceId"],
        "sourceCommit": reservation["sourceCommit"],
        "sourceTree": reservation["sourceTree"],
    }
    if workspace != expected or reservation["briefDigest"] != state.digest(brief) or (
        reservation["ownershipDigest"] != state.digest(sorted(brief["ownership"]))
    ):
        raise ContractIssue("E_NATIVE_BINDING", "/workspaceBinding",
                            "request differs from its exact manager reservation")


def _validate(root, request, revision, *, check_guidance=True, record=None):
    request = _request(request)
    if request["projectRoot"] != str(root) or request["policyDigest"] != state.digest(revision["consent"]):
        raise ContractIssue("E_NATIVE_APPROVAL", "/", "request root or consent binding changed")
    brief = contracts.validate_task_brief(request["brief"], revision["plan"])["data"]
    if request["binding"] != brief["binding"]:
        raise ContractIssue("E_NATIVE_BINDING", "/binding", "request binding differs from its brief")
    task = next(item for item in revision["plan"]["tasks"] if item["id"] == brief["taskId"])
    current_record = manager._load(root, request["binding"]["executionId"]) if record is None else record
    current_context = manager._context_for_record(current_record, revision["plan"]["revision"])
    if request["schemaVersion"] >= 2:
        if request["context"] != current_context:
            raise ContractIssue("E_NATIVE_CONTEXT", "/context", "request context is stale")
    elif current_context["revision"] != 0:
        raise ContractIssue("E_NATIVE_CONTEXT", "/context",
                            "version-1 native requests cannot omit recorded project context")
    if request["schemaVersion"] == 3:
        _validate_workspace_binding(request, revision)
    info = profiles.inspect_profile(root, request["role"])
    accepted_names = {request["role"], "sdlc-" + request["role"], info["name"].casefold()}
    if task["assignment"]["agent"].casefold() not in accepted_names:
        raise ContractIssue("E_NATIVE_ROLE", "/role", "role does not match the approved task assignment")
    if request["profileDigest"] != info["digest"] or request["outcome"] != task["outcome"]:
        raise ContractIssue("E_NATIVE_APPROVAL", "/", "profile or planned outcome changed")
    if not set(brief["allowedActions"]) <= set(info["allowedActions"]):
        raise ContractIssue("E_NATIVE_ROLE", "/brief/allowedActions", "brief escalates the role's actions")
    if not set(brief["allowedActions"]) <= set(request["host"]["allowedActions"]):
        raise ContractIssue("E_NATIVE_CAPABILITY", "/host", "observed native host lacks required actions")
    if task["assignment"]["model"] is not None or task["assignment"]["modelProfile"] != "host-default":
        raise ContractIssue("E_NATIVE_CAPABILITY", "/assignment", "effective explicit model routing is not qualified")
    manager._ownership(root, revision["plan"], brief["taskId"])
    for claim in brief["ownership"]:
        claim = claim.casefold()
        if claim.split("/")[0] in (".git", ".sdlc") or claim.startswith(".github/agents/"):
            raise ContractIssue("E_NATIVE_SCOPE", "/ownership", "worker cannot own execution or profile controls")
    if check_guidance:
        for relative in brief["guidance"]:
            path = manager._safe(root, root.joinpath(*relative.split("/")))
            if not path.is_file() or not stat.S_ISREG(path.stat().st_mode):
                raise ContractIssue("E_NATIVE_GUIDANCE", "/guidance", "guidance must name existing regular project files")
    if not manager._projection(revision)["approved"]:
        raise ContractIssue("E_NATIVE_APPROVAL", "/", "current immutable plan must be explicitly approved")
    return request


def prepare_request(project_root, execution_id, brief, role, host, *, _workspace_binding=None):
    root = manager._root(project_root)
    manager._consent(root, enabled=True)
    record = manager._load(root, execution_id)
    revision = record["revisions"][-1]
    if manager._consent(root, enabled=True) != revision["consent"]:
        raise ContractIssue("E_NATIVE_APPROVAL", "/", "current consent differs from approved plan")
    supplied = contracts.validate_task_brief(brief, revision["plan"])["data"]
    task = next(item for item in revision["plan"]["tasks"] if item["id"] == supplied["taskId"])
    info = profiles.inspect_profile(root, role)
    request = {
        "schemaVersion": 3 if _workspace_binding is not None else 2,
        "projectRoot": str(root), "binding": supplied["binding"],
        "policyDigest": state.digest(revision["consent"]), "role": role, "profileDigest": info["digest"],
        "host": host, "brief": supplied, "outcome": task["outcome"],
        "context": manager._context_for_record(record, revision["plan"]["revision"]),
    }
    if _workspace_binding is not None:
        request["workspaceBinding"] = _workspace_binding
    return _validate(root, request, revision, record=record)


def request_digest(request):
    """Compute a request digest without approving or starting work."""
    return {**semantic_fields(), "requestDigest": state.digest(_request(request))}


def start_request(project_root, request, approved_request_digest, *, _guard=None, _bounded=False, _batch=None,
                  _writer_wait_ms=0):
    request = _request(request)
    contracts._digest(approved_request_digest, "/approvedRequestDigest")
    if state.digest(request) != approved_request_digest:
        raise ContractIssue("E_NATIVE_APPROVAL", "/", "separate explicit native request digest approval is required")
    if request["schemaVersion"] == 3:
        raise ContractIssue("E_NATIVE_CAPABILITY", "/schemaVersion",
                            "isolated edit dispatch is unavailable pending Windows and host qualification")
    execution_id = request["binding"]["executionId"]
    with manager._transaction(
        project_root, execution_id, require_binding=False, writer_wait_ms=_writer_wait_ms,
    ) as (root, record, revision):
        if manager._consent(root, enabled=True) != revision["consent"]:
            raise ContractIssue("E_NATIVE_APPROVAL", "/", "consent changed after request preparation")
        _validate(root, request, revision, record=record)
        brief = request["brief"]
        if _batch is not None and _batch["batch"]["schemaVersion"] == 2 and (
            _batch["batch"]["executionMode"] == "read-only-parallel"
        ):
            import execution_orchestration
            execution_orchestration._parallel_reservation(
                revision, _batch["batch"], _batch["batchDigest"], _batch["taskId"],
                _batch["attemptId"], _batch["modelId"], _batch["limits"],
            )
        manager._project_attempt_available(root, execution_id, brief["taskId"], brief["attemptId"],
                                           native=True, bounded=_bounded,
                                           batch=None if _batch is None else _batch["batch"])
        projected = manager._projection(revision)["tasks"][brief["taskId"]]
        if _batch is not None:
            active_controls = controls._active(root)
            if active_controls["policy"]["mode"] == "autonomous":
                manager._append_controller(record, revision, "AUTONOMOUS_ATTEMPT_STARTED",
                                           brief["taskId"], brief["attemptId"], {
                    "batchId": _batch["batch"]["batchId"], "batchDigest": _batch["batchDigest"],
                    "briefDigest": state.digest(brief), "modelId": _batch["modelId"],
                }, version=3)
        if projected["status"] == "waiting":
            manager._append(revision, "TASK_READY", brief["taskId"])
        manager._append(revision, "TASK_STARTED", brief["taskId"], brief["attemptId"])
        manager._append(revision, "TASK_PROGRESS_UPDATED", brief["taskId"], brief["attemptId"],
                        {"message": REQUEST_MARKER + approved_request_digest})
        if _batch is not None:
            if _batch["attemptId"] != brief["attemptId"] or _batch["taskId"] != brief["taskId"]:
                raise ContractIssue("E_NATIVE_BINDING", "/batch", "batch attempt differs from native brief")
            manager._append(revision, "TASK_PROGRESS_UPDATED", brief["taskId"], brief["attemptId"], {
                "message": BATCH_MARKER + contracts._encoded({
                    "batchId": _batch["batch"]["batchId"], "batchDigest": _batch["batchDigest"],
                    "modelId": _batch["modelId"],
                })
            })
        if _guard is not None:
            state.validate_record(record)
            _guard(root, revision)
    return {**semantic_fields(), "requestDigest": approved_request_digest, "hostInvocation": "required",
            "modelObservation": "unavailable", "cancellation": "unqualified"}


def _receipt(value):
    receipt = contracts._object(value, "", (
        "schemaVersion", "requestDigest", "hostId", "hostBuild", "callId", "result",
    ))
    contracts._version(receipt)
    contracts._digest(receipt["requestDigest"], "/requestDigest")
    contracts._id(receipt["hostId"], "/hostId")
    contracts._text(receipt["hostBuild"], "/hostBuild", 128)
    contracts._text(receipt["callId"], "/callId", 256)
    return json.loads(contracts._encoded(receipt))


def _request_markers(events, task_id, attempt_id):
    return [event["payload"]["message"][len(REQUEST_MARKER):]
            for previous, event in zip(events, events[1:])
            if previous["type"] == "TASK_STARTED" and event["type"] == "TASK_PROGRESS_UPDATED"
            and (previous["taskId"], previous["attemptId"]) == (task_id, attempt_id)
            and (event["taskId"], event["attemptId"]) == (task_id, attempt_id)
            and event["payload"]["message"].startswith(REQUEST_MARKER)
            and contracts.DIGEST_PATTERN.fullmatch(event["payload"]["message"][len(REQUEST_MARKER):])]


def _batch_markers(events, task_id, attempt_id):
    markers = []
    for event in events:
        message = event["payload"].get("message", "")
        if event["type"] != "TASK_PROGRESS_UPDATED" or (
            event["taskId"], event["attemptId"]
        ) != (task_id, attempt_id) or not message.startswith(BATCH_MARKER):
            continue
        try:
            data = json.loads(message[len(BATCH_MARKER):])
        except (ValueError, RecursionError) as error:
            raise ContractIssue("E_NATIVE_HISTORY", "/", "invalid batch attribution marker") from error
        data = contracts._object(data, "/batch", ("batchId", "batchDigest", "modelId"))
        contracts._id(data["batchId"], "/batchId")
        contracts._digest(data["batchDigest"], "/batchDigest")
        contracts._text(data["modelId"], "/modelId", 128)
        if contracts._encoded(data) != message[len(BATCH_MARKER):]:
            raise ContractIssue("E_NATIVE_HISTORY", "/", "batch attribution is not canonical")
        markers.append(data)
    return markers


def _metadata(record):
    for revision in record["revisions"]:
        for index, event in enumerate(revision["events"]):
            message = event["payload"].get("message", "")
            if event["type"] == "TASK_PROGRESS_UPDATED" and message.startswith(RECEIPT_MARKER):
                following = revision["events"][index + 1] if index + 1 < len(revision["events"]) else None
                if following is None or following["type"] != "TASK_RESULT_RECEIVED" or (
                    following["taskId"], following["attemptId"]
                ) != (event["taskId"], event["attemptId"]):
                    continue
                requests = _request_markers(revision["events"][:index], event["taskId"], event["attemptId"])
                if not requests:
                    continue
                if len(requests) != 1:
                    raise ContractIssue("E_NATIVE_HISTORY", "/", "attribution has no unique native request")
                try:
                    value = json.loads(message[len(RECEIPT_MARKER):])
                except (ValueError, RecursionError) as error:
                    raise ContractIssue("E_NATIVE_HISTORY", "/", "invalid native attribution marker") from error
                data = contracts._object(value, "/attribution", (
                    "requestDigest", "hostId", "hostBuild", "callId", "resultId", "receiptDigest",
                ))
                for field in ("requestDigest", "receiptDigest"):
                    contracts._digest(data[field], "/attribution/" + field)
                contracts._id(data["hostId"], "/attribution/hostId")
                contracts._id(data["resultId"], "/attribution/resultId")
                contracts._text(data["hostBuild"], "/attribution/hostBuild", 128)
                contracts._text(data["callId"], "/attribution/callId", 256)
                stored = revision["receipts"].get(data["resultId"])
                if stored is None or data["resultId"] != following["payload"]["resultId"] or (
                    data["requestDigest"] != requests[0]
                    or contracts._encoded(data) != message[len(RECEIPT_MARKER):]
                ):
                    raise ContractIssue("E_NATIVE_HISTORY", "/", "attribution differs from its request or result")
                envelope = {
                    "schemaVersion": 1, "requestDigest": data["requestDigest"],
                    "hostId": data["hostId"], "hostBuild": data["hostBuild"],
                    "callId": data["callId"], "result": stored["result"],
                }
                if state.digest(envelope) != data["receiptDigest"]:
                    raise ContractIssue("E_NATIVE_HISTORY", "/", "attribution receipt digest changed")
                yield data


def receive_receipt(project_root, request, receipt, result_id, *, _guard=None, _batch=None, _usage=None,
                    _writer_wait_ms=0):
    request, receipt = _request(request), _receipt(receipt)
    contracts._id(result_id, "/resultId")
    digest = state.digest(request)
    if receipt["requestDigest"] != digest or receipt["hostId"] != request["host"]["id"] or receipt["hostBuild"] != request["host"]["build"]:
        raise ContractIssue("E_NATIVE_BINDING", "/", "receipt does not match the prepared native host request")
    with manager._transaction(
        project_root, request["binding"]["executionId"], writer_wait_ms=_writer_wait_ms,
    ) as (root, record, revision):
        _validate(root, request, revision, check_guidance=False, record=record)
        if _guard is not None:
            _guard(root, revision)
        brief = request["brief"]
        markers = [item for item in _request_markers(revision["events"], brief["taskId"], brief["attemptId"])
                   if item == digest]
        if len(markers) != 1:
            raise ContractIssue("E_NATIVE_BINDING", "/", "attempt has no unique recorded native request")
        if _batch is not None:
            expected_batch = {"batchId": _batch["batch"]["batchId"],
                              "batchDigest": _batch["batchDigest"], "modelId": _batch["modelId"]}
            if _batch_markers(revision["events"], brief["taskId"], brief["attemptId"]) != [expected_batch]:
                raise ContractIssue("E_NATIVE_BINDING", "/batch", "attempt lacks its exact batch consent marker")
            item = next((entry for entry in _batch["batch"]["tasks"]
                         if entry["taskId"] == brief["taskId"]), None)
            attempt = None if item is None else next(
                (entry for entry in item["attempts"] if entry["attemptId"] == brief["attemptId"]), None
            )
            if attempt is None or attempt["brief"] != brief:
                raise ContractIssue("E_NATIVE_BINDING", "/batch", "receipt brief differs from the exact approved attempt")
        validated = contracts.validate_task_result(receipt["result"], revision["plan"], brief)["data"]
        if (validated["schemaVersion"] == 3) != (request["schemaVersion"] == 3) or (
            request["schemaVersion"] == 3 and (
                _batch is None or _batch["batch"]["schemaVersion"] != 3
                or _batch["batch"]["executionMode"] != "isolated-edit-parallel"
            )
        ):
            raise ContractIssue("E_NATIVE_BINDING", "/result",
                                "isolated results require their exact version-3 workspace request")
        if request["schemaVersion"] == 3:
            workspace = request["workspaceBinding"]
            if validated["schemaVersion"] != 3 or any(
                validated[field] != workspace[target]
                for field, target in (
                    ("workspaceId", "workspaceId"),
                    ("sourceCommit", "sourceCommit"),
                    ("sourceTree", "sourceTree"),
                )
            ):
                raise ContractIssue("E_NATIVE_BINDING", "/result",
                                    "isolated result differs from the reserved workspace source")
            import execution_workspaces
            execution_workspaces.validate_result_claim(
                root, workspace, brief["ownership"], validated,
            )
        stored_receipt = {"brief": brief, "result": validated}
        if _batch is not None:
            if validated["findings"] or validated["blockers"] or any(
                item["command"] is not None or item["revision"] is not None
                or item["summary"] != item["result"] for item in validated["verification"]
            ):
                raise ContractIssue("E_NATIVE_PROTOCOL", "/", "batch receipt contains unbounded worker-authored text")
            stored_receipt = {
                "briefDigest": state.digest(brief),
                "resultScope": {
                    "allowedActions": brief["allowedActions"], "ownership": brief["ownership"],
                    "acceptanceCriteria": brief["acceptanceCriteria"],
                },
                "result": validated,
            }
        attribution = {
            "requestDigest": digest, "hostId": receipt["hostId"], "hostBuild": receipt["hostBuild"],
            "callId": receipt["callId"], "resultId": result_id, "receiptDigest": state.digest(receipt),
        }
        for identifier in manager._record_ids(root):
            peer = record if identifier == record["executionId"] else manager._load(root, identifier)
            for prior in _metadata(peer):
                if (prior["hostId"], prior["callId"]) == (receipt["hostId"], receipt["callId"]):
                    existing = revision["receipts"].get(result_id)
                    if prior == attribution and existing == stored_receipt:
                        return {**semantic_fields(), "idempotent": True}
                    raise ContractIssue("E_NATIVE_DUPLICATE", "/callId", "native call identity already has a receipt")
        if any(result_id in old["receipts"] for old in record["revisions"]):
            raise ContractIssue("E_NATIVE_DUPLICATE", "/resultId", "receipt ID already belongs to recorded work")
        if validated["schemaVersion"] in (2, 3):
            target_version = 5 if validated["schemaVersion"] == 3 else 4
            if record["schemaVersion"] < 4:
                record["context"] = state.empty_context()
            record["schemaVersion"] = max(record["schemaVersion"], target_version)
            if validated["contextUpdate"] is not None:
                manager._set_context(record, "agent", request["role"], validated["contextUpdate"],
                                     "worker", revision["plan"]["revision"])
        manager._append(revision, "TASK_PROGRESS_UPDATED", brief["taskId"], brief["attemptId"],
                        {"message": RECEIPT_MARKER + contracts._encoded(attribution)})
        revision["receipts"][result_id] = stored_receipt
        manager._append(revision, "TASK_RESULT_RECEIVED", brief["taskId"], brief["attemptId"],
                        {"resultId": result_id})
        if _batch is not None:
            if _usage is None:
                raise ContractIssue("E_ORCHESTRATION_ACCOUNTING", "/usage",
                                    "batch receipts require observed runtime accounting")
            import execution_orchestration
            execution_orchestration.record_accounting_locked(
                root, record, revision, _batch["batch"]["batchId"], _batch["batchDigest"],
                brief["taskId"], brief["attemptId"], result_id, _usage,
            )
    return {**semantic_fields(), "idempotent": False, "acceptance": "not-assessed"}
