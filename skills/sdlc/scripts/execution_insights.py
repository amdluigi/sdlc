"""Selected, read-only execution evidence and inactive, reproducible proposals."""

import importlib
import json
import re
from datetime import datetime

from artifact_contracts import ContractIssue
import execution_contracts as contracts
import execution_controls as controls
import execution_manager as manager
import execution_state as state


LIMITS = {
    "minimumSamples": 3,
    "sampling": "selected-local-records",
    "quality": "independent-acceptance-required",
    "timing": "separate-sources-no-speed-or-savings-claim",
    "routing": "qualified-comparable-model-evidence-unavailable",
    "adoption": "inactive-review-is-not-adoption",
}
SUMMARY_FIELDS = (
    "executionCount", "revisionCount", "taskCount", "attemptCount", "acceptedCount",
    "failedCount", "rejectedCount", "cancelledCount", "reportedCount", "reworkTaskCount",
    "missingEstimateCount", "missingRecordedIntervalCount", "missingTelemetryAttemptCount",
)


def _copy(value):
    return json.loads(contracts._encoded(value))


def _signed(value, field):
    return _copy({**value, field: state.digest(value)})


def _check_digest(value, field):
    contracts._digest(value[field], "/" + field)
    if value[field] != state.digest({key: item for key, item in value.items() if key != field}):
        raise ContractIssue("E_INSIGHTS_DIGEST", "/" + field, "artifact digest differs")


def _binding(plan):
    return {"executionId": plan["executionId"], "planRevision": plan["revision"],
            "planDigest": state.digest(plan)}


def _interval(current):
    if current["startedAt"] is None or current["endedAt"] is None:
        return None
    start = datetime.strptime(current["startedAt"], "%Y-%m-%dT%H:%M:%SZ")
    end = datetime.strptime(current["endedAt"], "%Y-%m-%dT%H:%M:%SZ")
    return contracts._number(int((end - start).total_seconds()) * 1000, "/recordedIntervalMs", 0)


def build_snapshot(project_root, execution_id):
    current = manager.inspect_execution(project_root, execution_id)
    reconciled = controls.reconcile_execution(project_root, execution_id)
    barrier = reconciled["controls"]
    tasks = []
    # Version 2 adds acceptance provenance only when an independent-validation acceptance exists,
    # so version-1 readers refuse it instead of presenting it as worker-verified acceptance.
    independent = any(projected["status"] == "accepted" and projected["acceptance"]["schemaVersion"] == 2
                      for projected in current["state"]["tasks"].values())
    for task in current["plan"]["tasks"]:
        projected = current["state"]["tasks"][task["id"]]
        tasks.append({
            "id": task["id"], "title": task["title"], "status": projected["status"],
            "attemptId": projected["attemptId"], "reportedStatus": projected["reportedStatus"],
            "estimateMs": task["estimateMs"], "recordedIntervalMs": _interval(projected),
            "requestedModel": task["assignment"]["model"],
            **({"acceptanceBasis": state.acceptance_basis(projected)} if independent else {}),
        })
    return _signed({
        "schemaVersion": 2 if independent else 1, "kind": "sdlc-execution-snapshot", "binding": _binding(current["plan"]),
        "approved": current["state"]["approved"], "writerLockPresent": current["writerLockPresent"],
        "tasks": tasks,
        "controls": {
            "enabled": barrier["enabled"], "paused": barrier["paused"],
            "pendingCancellationCount": sum(item["status"] == "pending" for item in barrier["cancelRequests"]),
            "unknownNativeAttemptCount": len(reconciled["unknownNativeAttempts"]),
        },
    }, "snapshotDigest")


def _telemetry_module():
    try:
        return importlib.import_module("execution_telemetry")
    except ModuleNotFoundError as error:
        if error.name != "execution_telemetry":
            raise
        raise ContractIssue("E_INSIGHTS_DEPENDENCY", "/", "execution telemetry inspection is unavailable") from error


def _identity(binding, task_id, attempt_id):
    return (binding["executionId"], binding["planRevision"], binding["planDigest"], task_id, attempt_id)


def _attempts(sources):
    for source in sources:
        for revision in source["record"]["revisions"]:
            projected = manager._projection(revision)
            binding = _binding(revision["plan"])
            for task in revision["plan"]["tasks"]:
                yield source, revision, binding, task, projected["tasks"][task["id"]]


def _attempt_contexts(sources):
    for source, revision, binding, task, current in _attempts(sources):
        for event in revision["events"]:
            if event["type"] == "TASK_STARTED" and event["taskId"] == task["id"]:
                yield source, revision, binding, task, current, event["attemptId"]


def _attempt_interval(revision, task_id, attempt_id):
    events = revision["events"]
    start = next((index for index, event in enumerate(events)
                  if event["type"] == "TASK_STARTED"
                  and (event["taskId"], event["attemptId"]) == (task_id, attempt_id)), None)
    if start is None:
        return None
    ended = next((event for event in events[start + 1:]
                  if (event["taskId"], event["attemptId"]) == (task_id, attempt_id)
                  and event["type"] in ("TASK_RESULT_RECEIVED", "TASK_FAILED", "TASK_CANCELLED")), None)
    if ended is None:
        return None
    return _interval({"startedAt": events[start]["recordedAt"], "endedAt": ended["recordedAt"]})


def _cost(entry):
    observation = entry["observation"]
    pricing = observation["pricing"]
    cost = {"observationId": observation["id"], "costMinor": None, "currency": None,
            "rateVersion": None, "unit": None}
    if pricing is not None:
        key = {"request": "requests", "input-token": "inputTokens", "output-token": "outputTokens"}[pricing["unit"]]
        units = observation["usage"][key]
        cost.update(currency=pricing["currency"], rateVersion=pricing["rateVersion"], unit=pricing["unit"])
        if units is not None:
            model = {"id": observation["observedModel"], "available": True, "pricing": pricing}
            cost["costMinor"] = controls.estimate_cost(model, units)["costMinor"]
    return cost


def _analysis(sources, telemetry):
    summary = dict.fromkeys(SUMMARY_FIELDS, 0)
    summary["executionCount"] = len(sources)
    observed = {
        _identity(item["observation"]["binding"], item["observation"]["taskId"], item["observation"]["attemptId"])
        for item in telemetry["observations"]
    }
    started = {}
    for source in sources:
        summary["revisionCount"] += len(source["record"]["revisions"])
        for revision in source["record"]["revisions"]:
            summary["rejectedCount"] += sum(event["type"] == "VALIDATION_FAILED" for event in revision["events"])
    for source, _, _, task, current in _attempts(sources):
        summary["taskCount"] += 1
        summary["missingEstimateCount"] += task["estimateMs"] is None
        for status in ("accepted", "failed", "cancelled", "reported"):
            summary[status + "Count"] += current["status"] == status
    for source, revision, binding, task, _, attempt_id in _attempt_contexts(sources):
        summary["attemptCount"] += 1
        key = (source["executionId"], task["id"])
        started[key] = started.get(key, 0) + 1
        summary["missingRecordedIntervalCount"] += _attempt_interval(
            revision, task["id"], attempt_id,
        ) is None
        summary["missingTelemetryAttemptCount"] += _identity(
            binding, task["id"], attempt_id,
        ) not in observed
    summary["reworkTaskCount"] = sum(count > 1 for count in started.values())
    return _signed({
        "schemaVersion": 1, "kind": "sdlc-execution-analysis", "sources": sources,
        "telemetry": {**telemetry, "costs": [_cost(item) for item in telemetry["observations"]]},
        "summary": summary,
    }, "analysisDigest")


def analyze_executions(project_root, execution_ids):
    identifiers = sorted(contracts._ids(execution_ids, "/executionIds", True))
    root = manager._root(project_root)
    sources = []
    for identifier in identifiers:
        inspected = manager.inspect_execution(root, identifier)
        sources.append({
            "executionId": identifier, "recordDigest": state.digest(inspected["record"]),
            "currentPolicyDigest": inspected["policyDigest"], "record": inspected["record"],
        })
    identities = {_identity(binding, task["id"], attempt_id)
                  for _, _, binding, task, _, attempt_id in _attempt_contexts(sources)}
    inspected = _telemetry_module().inspect_telemetry(root)
    observations = [] if inspected["store"] is None else inspected["store"]["observations"]
    selected = [entry for entry in observations if _identity(
        entry["observation"]["binding"], entry["observation"]["taskId"], entry["observation"]["attemptId"],
    ) in identities]
    selected.sort(key=lambda entry: entry["observation"]["id"])
    return _validate_analysis(_analysis(
        sources, {"enabled": inspected["enabled"], "storeDigest": inspected["storeDigest"], "observations": selected},
    ))


def _validate_analysis(value):
    data = contracts._object(value, "/analysis", (
        "schemaVersion", "kind", "sources", "telemetry", "summary", "analysisDigest",
    ))
    contracts._version(data)
    contracts._enum(data["kind"], "/kind", ("sdlc-execution-analysis",))
    sources = contracts._array(data["sources"], "/sources", True)
    identifiers = []
    for raw in sources:
        source = contracts._object(raw, "/source", ("executionId", "recordDigest", "currentPolicyDigest", "record"))
        identifiers.append(contracts._id(source["executionId"], "/executionId"))
        record = state.validate_record(source["record"])
        contracts._digest(source["recordDigest"], "/recordDigest")
        if source["currentPolicyDigest"] is not None:
            contracts._digest(source["currentPolicyDigest"], "/currentPolicyDigest")
        if record["executionId"] != source["executionId"] or state.digest(record) != source["recordDigest"]:
            raise ContractIssue("E_INSIGHTS_SOURCE", "/sources", "source identity or digest differs")
    if identifiers != sorted(set(identifiers)):
        raise ContractIssue("E_INSIGHTS_SOURCE", "/sources", "sources must be unique and canonical")
    telemetry = contracts._object(data["telemetry"], "/telemetry", ("enabled", "storeDigest", "observations", "costs"))
    if type(telemetry["enabled"]) is not bool:
        raise ContractIssue("E_SCHEMA_TYPE", "/enabled", "expected boolean")
    if telemetry["storeDigest"] is not None:
        contracts._digest(telemetry["storeDigest"], "/storeDigest")
    observations = contracts._array(telemetry["observations"], "/observations")
    identities = {_identity(binding, task["id"], attempt_id)
                  for _, _, binding, task, _, attempt_id in _attempt_contexts(sources)}
    contexts = {_identity(binding, task["id"], attempt_id): (source, revision, task)
                for source, revision, binding, task, _, attempt_id in _attempt_contexts(sources)}
    observation_ids = []
    prior_observations = []
    for raw in observations:
        entry = contracts._object(raw, "/observationEntry", ("consentGeneration", "observation"))
        contracts._number(entry["consentGeneration"], "/consentGeneration")
        module = _telemetry_module()
        observation = module.validate_observation(entry["observation"])
        observation_ids.append(observation["id"])
        identity = _identity(observation["binding"], observation["taskId"], observation["attemptId"])
        if identity not in identities:
            raise ContractIssue("E_INSIGHTS_SOURCE", "/observation", "observation does not bind selected attempt")
        source, revision, task = contexts[identity]
        if observation["requestedModel"] != task["assignment"]["model"]:
            raise ContractIssue("E_INSIGHTS_SOURCE", "/requestedModel", "requested model differs from the bound plan")
        from native_execution import _metadata, _request_markers
        attribution = observation["source"]
        if attribution["kind"] == "manual-declaration":
            if _request_markers(revision["events"], observation["taskId"], observation["attemptId"]):
                raise ContractIssue("E_INSIGHTS_SOURCE", "/source", "manual timing cannot replace native observations")
        elif not any(
            entry["resultId"] in revision["receipts"]
            and revision["receipts"][entry["resultId"]]["result"]["taskId"] == observation["taskId"]
            and revision["receipts"][entry["resultId"]]["result"]["attemptId"] == observation["attemptId"]
            and all(entry[field] == attribution[field] for field in ("hostId", "hostBuild", "callId"))
            for entry in _metadata(source["record"])
        ):
            raise ContractIssue("E_INSIGHTS_SOURCE", "/source", "host timing has no retained native attribution")
        if any(module._scope(observation) == module._scope(prior) and module._overlap(observation, prior)
               for prior in prior_observations):
            raise ContractIssue("E_INSIGHTS_SOURCE", "/observations", "attributed observation windows overlap")
        prior_observations.append(observation)
    if observation_ids != sorted(set(observation_ids)) or observations and telemetry["storeDigest"] is None:
        raise ContractIssue("E_INSIGHTS_SOURCE", "/observations", "observation provenance is missing or ambiguous")
    summary = contracts._object(data["summary"], "/summary", SUMMARY_FIELDS)
    for key in SUMMARY_FIELDS:
        contracts._number(summary[key], "/" + key, 0)
    contracts._array(telemetry["costs"], "/costs")
    _check_digest(data, "analysisDigest")
    expected = _analysis(sources, {key: telemetry[key] for key in ("enabled", "storeDigest", "observations")})
    if contracts._encoded(data) != contracts._encoded(expected):
        raise ContractIssue("E_INSIGHTS_DERIVATION", "/analysis", "analysis differs from retained evidence")
    return expected


def accepted_task_quality_report(project_root, execution_id):
    current = manager.inspect_execution(project_root, execution_id)
    tasks = []
    for planned in current["plan"]["tasks"]:
        projected = current["state"]["tasks"][planned["id"]]
        if projected["status"] != "accepted":
            continue
        task_events = [event for event in current["events"] if event["taskId"] == planned["id"]]
        receipt = current["receipts"][projected["resultId"]]["result"]
        tasks.append({
            "taskId": planned["id"],
            "taskDefinitionDigest": state.digest({key: value for key, value in planned.items() if key != "estimateMs"}),
            "resultId": projected["resultId"], "resultDigest": state.digest(receipt),
            "acceptanceDigest": state.digest(projected["acceptance"]),
            "acceptanceBasis": state.acceptance_basis(projected),
            "acceptedAttemptId": projected["attemptId"],
            "attemptIds": [event["attemptId"] for event in task_events if event["type"] == "TASK_STARTED"],
            "rejectionCount": sum(event["type"] == "VALIDATION_FAILED" for event in task_events),
            "criterionCount": len(projected["acceptance"]["acceptanceCriteria"]),
        })
    return validate_accepted_task_quality_report(_signed({
        "schemaVersion": 1, "kind": "sdlc-accepted-task-quality-report",
        "binding": _binding(current["plan"]), "recordDigest": state.digest(current["record"]),
        "tasks": tasks,
    }, "reportDigest"))


def validate_accepted_task_quality_report(value):
    data = contracts._object(value, "/report", (
        "schemaVersion", "kind", "binding", "recordDigest", "tasks", "reportDigest",
    ))
    contracts._version(data)
    contracts._enum(data["kind"], "/kind", ("sdlc-accepted-task-quality-report",))
    binding = contracts._object(data["binding"], "/binding", ("executionId", "planRevision", "planDigest"))
    contracts._id(binding["executionId"], "/binding/executionId")
    contracts._number(binding["planRevision"], "/binding/planRevision")
    contracts._digest(binding["planDigest"], "/binding/planDigest")
    contracts._digest(data["recordDigest"], "/recordDigest")
    task_ids = set()
    for index, raw in enumerate(contracts._array(data["tasks"], "/tasks")):
        pointer = f"/tasks/{index}"
        task = contracts._object(raw, pointer, (
            "taskId", "taskDefinitionDigest", "resultId", "resultDigest", "acceptanceDigest",
            "acceptanceBasis", "acceptedAttemptId", "attemptIds", "rejectionCount", "criterionCount",
        ))
        task_id = contracts._id(task["taskId"], pointer + "/taskId")
        if task_id in task_ids:
            raise ContractIssue("E_INSIGHTS_QUALITY", pointer + "/taskId", "duplicate accepted task")
        task_ids.add(task_id)
        contracts._id(task["resultId"], pointer + "/resultId")
        for field in ("taskDefinitionDigest", "resultDigest", "acceptanceDigest"):
            contracts._digest(task[field], pointer + "/" + field)
        contracts._enum(task["acceptanceBasis"], pointer + "/acceptanceBasis", (
            "independent-operator-validation", "worker-verification-with-operator-judgment",
        ))
        accepted_attempt = contracts._id(task["acceptedAttemptId"], pointer + "/acceptedAttemptId")
        if accepted_attempt not in contracts._ids(task["attemptIds"], pointer + "/attemptIds", True):
            raise ContractIssue("E_INSIGHTS_QUALITY", pointer + "/acceptedAttemptId",
                                "accepted attempt is absent from the task history")
        for field in ("rejectionCount", "criterionCount"):
            contracts._number(task[field], pointer + "/" + field, 0)
    _check_digest(data, "reportDigest")
    return _copy(data)


def verify_accepted_task_quality_report(project_root, value):
    report = validate_accepted_task_quality_report(value)
    expected = accepted_task_quality_report(project_root, report["binding"]["executionId"])
    if contracts._encoded(report) != contracts._encoded(expected):
        raise ContractIssue("E_INSIGHTS_DERIVATION", "/report", "quality report differs from current manager evidence")
    return expected


def accepted_task_cost_report(project_root, execution_id):
    root = manager._root(project_root)
    analysis = analyze_executions(root, [execution_id])
    source = analysis["sources"][0]
    current = manager.inspect_execution(root, execution_id)
    revision = next(
        item for item in source["record"]["revisions"]
        if item["plan"]["revision"] == current["plan"]["revision"]
        and state.digest(item["plan"]) == current["planDigest"]
    )
    binding = _binding(current["plan"])
    observations = [
        entry["observation"] for entry in analysis["telemetry"]["observations"]
        if entry["observation"]["binding"] == binding
    ]
    costs = {
        item["observationId"]: item
        for item in analysis["telemetry"]["costs"]
    }
    from native_execution import _metadata
    metadata = [
        item for item in _metadata(source["record"])
        if item["resultId"] in revision["receipts"]
    ]
    tasks = []
    for planned in current["plan"]["tasks"]:
        projected = current["state"]["tasks"][planned["id"]]
        if projected["status"] != "accepted":
            continue
        attempt_ids = [
            event["attemptId"] for event in revision["events"]
            if event["type"] == "TASK_STARTED" and event["taskId"] == planned["id"]
        ]
        if not attempt_ids:
            raise ContractIssue(
                "E_INSIGHTS_COST", "/tasks/" + planned["id"],
                "accepted task has no retained attempt history",
            )
        task_observations = [
            item for item in observations
            if item["taskId"] == planned["id"] and item["attemptId"] in attempt_ids
        ]
        observations_by_attempt = {
            attempt_id: [item for item in task_observations if item["attemptId"] == attempt_id]
            for attempt_id in attempt_ids
        }
        expected_counts = []
        reasons = set()
        for attempt_id in attempt_ids:
            unknown_accounting = any(
                event["type"] == "BATCH_ATTEMPT_ACCOUNTING_UNKNOWN"
                and (event["taskId"], event["attemptId"]) == (planned["id"], attempt_id)
                for event in revision["events"]
            )
            accounted = [
                event["payload"]["modelCalls"] for event in revision["events"]
                if event["type"] == "BATCH_ATTEMPT_ACCOUNTED"
                and (event["taskId"], event["attemptId"]) == (planned["id"], attempt_id)
            ]
            attributed = [
                item for item in metadata
                if item["resultId"] in revision["receipts"]
                and revision["receipts"][item["resultId"]]["result"]["taskId"] == planned["id"]
                and revision["receipts"][item["resultId"]]["result"]["attemptId"] == attempt_id
            ]
            if unknown_accounting:
                expected_counts.append(None)
                reasons.add("call-count-unknown")
            elif accounted:
                count = sum(accounted)
                if attributed and count != len(attributed):
                    reasons.add("call-count-conflict")
                    expected_counts.append(None)
                else:
                    expected_counts.append(count)
            elif attributed:
                expected_counts.append(len(attributed))
            else:
                expected_counts.append(None)
                reasons.add("call-count-unknown")
        expected_call_count = (
            sum(expected_counts) if expected_counts and all(item is not None for item in expected_counts)
            else None
        )
        if not task_observations:
            reasons.add("usage-not-observed")
        elif any(not observations_by_attempt[attempt_id] for attempt_id in attempt_ids):
            reasons.add("attempt-usage-missing")

        calls = {}
        for observation in task_observations:
            source_data = observation["source"]
            if source_data["kind"] != "host-observation":
                reasons.add("usage-not-observed")
                continue
            call = (
                observation["attemptId"], source_data["hostId"],
                source_data["hostBuild"], source_data["callId"],
            )
            calls.setdefault(call, []).append(observation)
        if any(len(entries) != 1 for entries in calls.values()):
            reasons.add("duplicate-call-observation")
        observed_call_count = len(calls)
        if task_observations and expected_call_count is not None and expected_call_count != observed_call_count:
            reasons.add("call-count-mismatch")

        cost_entries = [costs[item["id"]] for item in task_observations]
        if any(item["costMinor"] is None for item in cost_entries):
            reasons.add("cost-unknown")
        currencies = {item["currency"] for item in cost_entries if item["currency"] is not None}
        rates = {item["rateVersion"] for item in cost_entries if item["rateVersion"] is not None}
        pricing_units = sorted({item["unit"] for item in cost_entries if item["unit"] is not None})
        if len(currencies) > 1 or len(rates) > 1 or len(pricing_units) > 1:
            reasons.add("pricing-incomparable")
        observed_models = sorted({
            item["observedModel"] for item in task_observations if item["observedModel"] is not None
        })
        cost_minor = None
        currency = rate_version = None
        if not reasons and expected_call_count is not None and expected_call_count > 0:
            cost_minor = contracts._number(sum(item["costMinor"] for item in cost_entries), "/costMinor", 0)
            currency = next(iter(currencies))
            rate_version = next(iter(rates))
        elif not reasons:
            reasons.add("cost-unknown")
        definition = state.digest({key: value for key, value in planned.items() if key != "estimateMs"})
        tasks.append({
            "taskId": planned["id"], "title": planned["title"],
            "taskDefinitionDigest": definition, "resultId": projected["resultId"],
            "acceptanceBasis": state.acceptance_basis(projected),
            "attemptIds": attempt_ids,
            "observationIds": sorted(item["id"] for item in task_observations),
            "expectedCallCount": expected_call_count, "observedCallCount": observed_call_count,
            "observedModels": observed_models, "pricingUnits": pricing_units,
            "costMinor": cost_minor, "currency": currency, "rateVersion": rate_version,
            "reasonCodes": sorted(reasons),
        })
    return validate_accepted_task_cost_report(_signed({
        "schemaVersion": 1, "kind": "sdlc-accepted-task-cost-report",
        "binding": binding, "recordDigest": source["recordDigest"],
        "telemetry": {
            "enabled": analysis["telemetry"]["enabled"],
            "storeDigest": analysis["telemetry"]["storeDigest"],
        },
        "tasks": tasks,
    }, "reportDigest"))


def validate_accepted_task_cost_report(value):
    data = contracts._object(value, "/report", (
        "schemaVersion", "kind", "binding", "recordDigest", "telemetry", "tasks", "reportDigest",
    ))
    contracts._version(data)
    contracts._enum(data["kind"], "/kind", ("sdlc-accepted-task-cost-report",))
    binding = contracts._object(data["binding"], "/binding", ("executionId", "planRevision", "planDigest"))
    contracts._id(binding["executionId"], "/executionId")
    contracts._number(binding["planRevision"], "/planRevision")
    contracts._digest(binding["planDigest"], "/planDigest")
    contracts._digest(data["recordDigest"], "/recordDigest")
    telemetry_data = contracts._object(data["telemetry"], "/telemetry", ("enabled", "storeDigest"))
    if type(telemetry_data["enabled"]) is not bool:
        raise ContractIssue("E_SCHEMA_TYPE", "/telemetry/enabled", "expected boolean")
    if telemetry_data["storeDigest"] is not None:
        contracts._digest(telemetry_data["storeDigest"], "/telemetry/storeDigest")
    task_ids, observation_ids = set(), set()
    for index, raw in enumerate(contracts._array(data["tasks"], "/tasks")):
        pointer = f"/tasks/{index}"
        task = contracts._object(raw, pointer, (
            "taskId", "title", "taskDefinitionDigest", "resultId", "acceptanceBasis",
            "attemptIds", "observationIds", "expectedCallCount", "observedCallCount",
            "observedModels", "pricingUnits", "costMinor", "currency", "rateVersion", "reasonCodes",
        ))
        task_id = contracts._id(task["taskId"], pointer + "/taskId")
        if task_id in task_ids:
            raise ContractIssue("E_INSIGHTS_COST", pointer + "/taskId", "duplicate accepted task")
        task_ids.add(task_id)
        contracts._text(task["title"], pointer + "/title")
        contracts._digest(task["taskDefinitionDigest"], pointer + "/taskDefinitionDigest")
        contracts._id(task["resultId"], pointer + "/resultId")
        contracts._enum(task["acceptanceBasis"], pointer + "/acceptanceBasis", (
            "independent-operator-validation", "worker-verification-with-operator-judgment",
        ))
        attempts = contracts._array(task["attemptIds"], pointer + "/attemptIds", True)
        if not attempts or len(attempts) != len(set(attempts)):
            raise ContractIssue("E_INSIGHTS_COST", pointer + "/attemptIds", "accepted task attempts must be unique")
        for attempt_id in attempts:
            contracts._id(attempt_id, pointer + "/attemptIds")
        supplied_observations = contracts._array(task["observationIds"], pointer + "/observationIds")
        for observation_id in supplied_observations:
            contracts._id(observation_id, pointer + "/observationIds")
            if observation_id in observation_ids:
                raise ContractIssue("E_INSIGHTS_COST", pointer + "/observationIds", "duplicate observation identity")
            observation_ids.add(observation_id)
        expected = task["expectedCallCount"]
        if expected is not None:
            contracts._number(expected, pointer + "/expectedCallCount", 0)
        observed = contracts._number(task["observedCallCount"], pointer + "/observedCallCount", 0)
        models = contracts._array(task["observedModels"], pointer + "/observedModels")
        if models != sorted(set(models)):
            raise ContractIssue("E_INSIGHTS_COST", pointer + "/observedModels", "models must be unique and canonical")
        for model in models:
            controls._model_id(model)
        units = contracts._array(task["pricingUnits"], pointer + "/pricingUnits")
        if units != sorted(set(units)):
            raise ContractIssue("E_INSIGHTS_COST", pointer + "/pricingUnits", "pricing units must be unique and canonical")
        for unit in units:
            contracts._enum(unit, pointer + "/pricingUnits", ("request", "input-token", "output-token"))
        reasons = contracts._array(task["reasonCodes"], pointer + "/reasonCodes")
        if reasons != sorted(set(reasons)):
            raise ContractIssue("E_INSIGHTS_COST", pointer + "/reasonCodes", "reason codes must be unique and canonical")
        for reason in reasons:
            contracts._enum(reason, pointer + "/reasonCodes", (
                "attempt-usage-missing", "call-count-conflict",
                "call-count-mismatch", "call-count-unknown", "cost-unknown",
                "duplicate-call-observation", "pricing-incomparable", "usage-not-observed",
            ))
        cost = task["costMinor"]
        if cost is None:
            if not reasons or task["currency"] is not None or task["rateVersion"] is not None:
                raise ContractIssue("E_INSIGHTS_COST", pointer, "unknown cost requires reasons and null pricing")
        else:
            contracts._number(cost, pointer + "/costMinor", 0)
            if reasons or expected is None or expected <= 0 or expected != observed:
                raise ContractIssue("E_INSIGHTS_COST", pointer, "known cost requires complete call evidence")
            contracts._text(task["currency"], pointer + "/currency", 3)
            contracts._text(task["rateVersion"], pointer + "/rateVersion", 128)
            if not re.fullmatch(r"[A-Z]{3}", task["currency"]):
                raise ContractIssue("E_INSIGHTS_COST", pointer + "/currency", "currency must be an uppercase ISO code")
    _check_digest(data, "reportDigest")
    return _copy(data)


def _estimates(analysis):
    groups = {}
    observations = {}
    for entry in analysis["telemetry"]["observations"]:
        observation = entry["observation"]
        identity = _identity(observation["binding"], observation["taskId"], observation["attemptId"])
        observations.setdefault(identity, []).append(observation)
    for source, _, binding, task, current in _attempts(analysis["sources"]):
        if current["status"] != "accepted" or current["attemptId"] is None:
            continue
        definition = state.digest({key: item for key, item in task.items() if key != "estimateMs"})
        candidates = [("manager-recorded-interval", _interval(current), None, None)]
        host = [item for item in observations.get(_identity(binding, task["id"], current["attemptId"]), [])
                if item["source"]["kind"] == "host-observation" and item["durationMs"] is not None]
        # Separate windows are not independent attempts or a complete task-duration claim.
        if len(host) == 1:
            observation = host[0]
            attribution = {key: observation["source"][key] for key in ("hostId", "hostBuild")}
            attribution.update(observedModel=observation["observedModel"], inventoryDigest=observation["inventoryDigest"])
            candidates.append(("host-observed-duration", observation["durationMs"], observation["id"], attribution))
        for basis, duration, observation_id, attribution in candidates:
            if duration is None:
                continue
            key = (source["executionId"], task["id"], definition, basis, contracts._encoded(attribution))
            if key not in groups:
                groups[key] = {
                    "executionId": source["executionId"], "taskId": task["id"], "taskDefinitionDigest": definition,
                    "basis": basis, "source": attribution, "sampleCount": 0, "estimateMs": None, "samples": [],
                }
            groups[key]["samples"].append({
                "binding": binding, "taskId": task["id"], "attemptId": current["attemptId"],
                "observationId": observation_id, "durationMs": duration,
            })
    estimates = []
    for key in sorted(groups):
        group = groups[key]
        contracts._array(group["samples"], "/samples", True)
        group["sampleCount"] = len(group["samples"])
        if group["sampleCount"] >= LIMITS["minimumSamples"]:
            ordered = sorted(sample["durationMs"] for sample in group["samples"])
            middle = len(ordered) // 2
            group["estimateMs"] = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) // 2
        estimates.append(group)
    return contracts._array(estimates, "/estimates")


def propose_estimates(project_root, execution_ids):
    analysis = analyze_executions(project_root, execution_ids)
    return _signed({
        "schemaVersion": 1, "kind": "sdlc-execution-proposal", "active": False, "status": "proposed",
        "analysis": analysis, "estimates": _estimates(analysis), "routingRecommendations": [],
        "limits": LIMITS, "review": None,
    }, "proposalDigest")


def validate_proposal(value):
    data = contracts._object(value, "", (
        "schemaVersion", "kind", "active", "status", "analysis", "estimates",
        "routingRecommendations", "limits", "review", "proposalDigest",
    ))
    contracts._version(data)
    contracts._enum(data["kind"], "/kind", ("sdlc-execution-proposal",))
    if data["active"] is not False:
        raise ContractIssue("E_INSIGHTS_INACTIVE", "/active", "proposals cannot activate policy")
    contracts._enum(data["status"], "/status", ("proposed", "approved", "rejected"))
    analysis = _validate_analysis(data["analysis"])
    contracts._array(data["estimates"], "/estimates")
    contracts._array(data["routingRecommendations"], "/routingRecommendations")
    if (contracts._encoded(data["estimates"]) != contracts._encoded(_estimates(analysis))
            or data["routingRecommendations"] != []
            or contracts._encoded(data["limits"]) != contracts._encoded(LIMITS)):
        raise ContractIssue("E_INSIGHTS_DERIVATION", "/", "proposal differs from evidence or fixed safety limits")
    if data["status"] == "proposed":
        if data["review"] is not None:
            raise ContractIssue("E_INSIGHTS_REVIEW", "/review", "proposed artifact has no review")
    else:
        review = contracts._object(data["review"], "/review", ("decision", "reason", "proposalDigest"))
        contracts._enum(review["decision"], "/decision", ("approved", "rejected"))
        contracts._text(review["reason"], "/reason")
        base = {key: item for key, item in data.items() if key != "proposalDigest"}
        base.update(status="proposed", review=None)
        if review["decision"] != data["status"] or review["proposalDigest"] != state.digest(base):
            raise ContractIssue("E_INSIGHTS_REVIEW", "/review", "review does not bind the inactive proposal")
    _check_digest(data, "proposalDigest")
    return _copy(data)


def review_proposal(value, approved, reason):
    data = validate_proposal(value)
    if type(approved) is not bool:
        raise ContractIssue("E_SCHEMA_TYPE", "/approved", "expected boolean")
    contracts._text(reason, "/reason")
    if data["status"] != "proposed":
        raise ContractIssue("E_INSIGHTS_REVIEW", "/status", "only an unreviewed proposal can be reviewed")
    data["status"] = "approved" if approved else "rejected"
    data["review"] = {"decision": data["status"], "reason": reason, "proposalDigest": data.pop("proposalDigest")}
    return validate_proposal(_signed(data, "proposalDigest"))
