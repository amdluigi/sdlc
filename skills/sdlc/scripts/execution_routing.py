"""Pure task-aware model planning; proposals never approve or dispatch work."""

import json

from artifact_contracts import ContractIssue
import execution_contracts as contracts
import execution_controls as controls
import execution_orchestration as orchestration
import execution_state as state


_UNSUPPLIED = object()
_MODEL_CAPABILITIES = (
    "chat", "streaming", "structured-output", "tool-use", "cancellation", "usage-reporting",
)


def _copy(value):
    return json.loads(contracts._encoded(value))


def _capacity(value, pointer):
    if contracts._number(value, pointer) > 3:
        raise ContractIssue("E_ROUTING_CAPACITY", pointer, "capacity must be between 1 and 3")
    return value


def validate_routing_policy(value):
    data = contracts._object(value, "", (
        "schemaVersion", "kind", "permittedModels", "models", "profiles",
    ))
    contracts._version(data)
    contracts._enum(data["kind"], "/kind", ("sdlc-model-routing-policy",))
    permitted = controls._models(data["permittedModels"])
    models = {}
    for raw in contracts._array(data["models"], "/models"):
        model = contracts._object(raw, "/models", ("id", "capacity", "costRank"))
        identifier = controls._model_id(model["id"])
        if identifier in models:
            raise ContractIssue("E_ROUTING_DUPLICATE", "/models", "duplicate model identity")
        _capacity(model["capacity"], "/models/capacity")
        contracts._number(model["costRank"], "/models/costRank", 0)
        models[identifier] = model
    if not set(permitted) <= models.keys():
        raise ContractIssue("E_ROUTING_MODEL", "/permittedModels", "model declaration is missing")
    profiles = set()
    for raw in contracts._array(data["profiles"], "/profiles"):
        profile = contracts._object(raw, "/profiles", ("id", "minimumCapacity", "candidates"))
        identifier = contracts._id(profile["id"], "/profiles/id")
        if identifier in profiles:
            raise ContractIssue("E_ROUTING_DUPLICATE", "/profiles", "duplicate profile identity")
        profiles.add(identifier)
        _capacity(profile["minimumCapacity"], "/profiles/minimumCapacity")
        if not set(controls._models(profile["candidates"])) <= models.keys():
            raise ContractIssue("E_ROUTING_MODEL", "/profiles/candidates", "model declaration is missing")
    return _copy(data)


def _shape_capacity(task):
    paths = len(task["ownership"])
    criteria = len(task["acceptanceCriteria"])
    prerequisites = len(task["prerequisites"])
    if paths >= 4 or criteria >= 4 or prerequisites >= 2:
        return 3
    return 2 if paths or prerequisites or criteria > 1 else 1


def _capabilities(value, pointer):
    capabilities = contracts._strings(value, pointer)
    for capability in capabilities:
        contracts._enum(capability, pointer, _MODEL_CAPABILITIES)
    return capabilities


def _parse_capability_constraints(value):
    registry_source = isinstance(value, dict) and type(value.get("schemaVersion")) is int \
        and value["schemaVersion"] == 2
    fields = ("schemaVersion", "kind", "models", "tasks")
    data = contracts._object(value, "", fields + (("registryDigest",) if registry_source else ()))
    if registry_source:
        contracts._digest(data["registryDigest"], "/registryDigest")
    else:
        contracts._version(data)
    contracts._enum(data["kind"], "/kind", ("sdlc-model-capability-constraints",))
    models, tasks = {}, {}
    for raw in contracts._array(data["models"], "/models"):
        model = contracts._object(
            raw, "/models", ("id", "capabilities") + (("providerId", "vendor") if registry_source else ()),
        )
        identifier = controls._model_id(model["id"])
        if identifier in models:
            raise ContractIssue("E_ROUTING_DUPLICATE", "/models", "duplicate model identity")
        if registry_source:
            for key in ("providerId", "vendor"):
                identity = contracts._text(model[key], "/models/" + key, 128)
                if identity.strip() != identity:
                    raise ContractIssue("E_ROUTING_CAPABILITY", "/models/" + key, "invalid provider identity")
        models[identifier] = set(_capabilities(model["capabilities"], "/models/capabilities"))
    for raw in contracts._array(data["tasks"], "/tasks"):
        task = contracts._object(raw, "/tasks", ("id", "requiredCapabilities"))
        identifier = contracts._id(task["id"], "/tasks/id")
        if identifier in tasks:
            raise ContractIssue("E_ROUTING_DUPLICATE", "/tasks", "duplicate task identity")
        tasks[identifier] = set(_capabilities(task["requiredCapabilities"], "/tasks/requiredCapabilities"))
    return _copy(data), models, tasks


def validate_capability_constraints(value, batch, policy):
    data, models, tasks = _parse_capability_constraints(value)
    if set(models) != {model["id"] for model in policy["models"]}:
        raise ContractIssue("E_ROUTING_CAPABILITY", "/models", "every policy model must have exactly one declaration")
    if set(tasks) != {task["taskId"] for task in batch["tasks"]}:
        raise ContractIssue("E_ROUTING_CAPABILITY", "/tasks", "every batch task must have exactly one declaration")
    return data, models, tasks


def validate_batch_capability_constraints(value, batch):
    data, models, tasks = _parse_capability_constraints(value)
    required_models = {attempt["modelId"] for task in batch["tasks"] for attempt in task["attempts"]}
    if not required_models <= models.keys():
        raise ContractIssue("E_ROUTING_CAPABILITY", "/models", "every batch attempt model needs a declaration")
    if set(tasks) != {task["taskId"] for task in batch["tasks"]}:
        raise ContractIssue("E_ROUTING_CAPABILITY", "/tasks", "every batch task must have exactly one declaration")
    return data, models, tasks


def propose_routing(plan, batch, inventory, policy, capability_constraints=_UNSUPPLIED):
    plan = contracts.validate_execution_plan(plan)["data"]
    batch = orchestration.validate_batch_contract(batch)
    inventory = controls.validate_inventory(inventory)
    policy = validate_routing_policy(policy)
    if (batch["executionId"], batch["planRevision"]) != (plan["executionId"], plan["revision"]):
        raise ContractIssue("E_ROUTING_BINDING", "/", "batch and supplied plan differ")
    if batch["maxSpendMinor"] is not None:
        raise ContractIssue("E_ORCHESTRATION_SPEND_UNAVAILABLE", "/maxSpendMinor",
                            "authoritative provider usage and pricing are unavailable")
    if sum(len(item["attempts"]) for item in batch["tasks"]) > contracts.MAX_ITEMS:
        raise ContractIssue("E_ROUTING_LIMIT", "/tasks", "routing attempt count exceeds the supported bound")
    capability_models, capability_tasks = None, None
    if capability_constraints is not _UNSUPPLIED:
        capability_constraints, capability_models, capability_tasks = validate_capability_constraints(
            capability_constraints, batch, policy,
        )
    tasks = {item["id"]: item for item in plan["tasks"]}
    profiles = {item["id"]: item for item in policy["profiles"]}
    models = {item["id"]: item for item in policy["models"]}
    available = {item["id"] for item in inventory["models"] if item["available"]}
    decisions = []
    for item in batch["tasks"]:
        task = tasks.get(item["taskId"])
        if task is None:
            raise ContractIssue("E_ROUTING_BINDING", "/tasks", "batch task is absent from the plan")
        if task["assignment"]["agent"].casefold() not in (item["role"], "sdlc-" + item["role"]):
            raise ContractIssue("E_NATIVE_ROLE", "/tasks/role", "role differs from the plan assignment")
        profile = profiles.get(task["assignment"]["modelProfile"])
        if profile is None:
            raise ContractIssue("E_ROUTING_PROFILE", "/profiles", "task model profile is missing")
        shape = _shape_capacity(task)
        required = max(shape, profile["minimumCapacity"])
        candidates = set(profile["candidates"]) & set(policy["permittedModels"]) & available
        if capability_models is not None:
            candidates = {
                name for name in candidates
                if capability_tasks[task["id"]] <= capability_models[name]
            }
        suitable = [models[name] for name in candidates if models[name]["capacity"] >= required]
        suitable.sort(key=lambda model: (model["costRank"], model["id"]))
        current = None
        for index, attempt in enumerate(item["attempts"]):
            contracts.validate_task_brief(attempt["brief"], plan)
            if "execute" in attempt["brief"]["allowedActions"]:
                raise ContractIssue("E_ORCHESTRATION_UNSUPPORTED", "/tasks/attempts",
                                    "batch attempts do not authorize process execution")
            pinned = task["assignment"]["model"] if index == 0 else None
            if pinned is not None:
                controls.resolve_model(inventory, {
                    "id": profile["id"], "candidates": profile["candidates"],
                }, policy["permittedModels"], pinned)
                current = models[pinned]
                if current["capacity"] < required:
                    raise ContractIssue("E_ROUTING_CAPACITY", "/tasks",
                                        "explicit model is below the required declared capacity")
                if capability_models is not None and not (
                    capability_tasks[task["id"]] <= capability_models[pinned]
                ):
                    raise ContractIssue("E_ROUTING_CAPABILITY", "/tasks",
                                        "explicit model lacks required declared capabilities")
                reason = "explicit-model"
            elif current is None:
                if not suitable:
                    raise ContractIssue("E_MODEL_UNAVAILABLE", "/tasks", "no suitable available permitted model")
                current, reason = suitable[0], "lowest-ranked-suitable"
            else:
                stronger = [model for model in suitable if model["capacity"] > current["capacity"]]
                if stronger:
                    current, reason = stronger[0], "stronger-fallback"
                else:
                    reason = "same-model-retry"
            controls.resolve_model(inventory, {
                "id": profile["id"], "candidates": profile["candidates"],
            }, policy["permittedModels"], current["id"])
            decisions.append({
                "taskId": task["id"], "attemptId": attempt["attemptId"], "profileId": profile["id"],
                "modelId": current["id"], "shapeCapacity": shape, "requiredCapacity": required,
                "costRank": current["costRank"], "reason": reason,
            })
    proposal = {
        "schemaVersion": 1, "kind": "sdlc-model-routing-proposal", "active": False,
        "planDigest": state.digest(plan), "batchDigest": state.digest(batch),
        "inventoryDigest": state.digest(inventory), "policyDigest": state.digest(policy),
        "decisions": decisions,
    }
    if capability_models is not None:
        proposal["kind"] = "sdlc-model-capability-routing-proposal"
        proposal["capabilityConstraintsDigest"] = state.digest(capability_constraints)
    return {**proposal, "proposalDigest": state.digest(proposal)}


def _verified_proposal(plan, batch, inventory, policy, proposal, capability_constraints):
    expected = propose_routing(plan, batch, inventory, policy, capability_constraints)
    if contracts._encoded(proposal) != contracts._encoded(expected):
        raise ContractIssue("E_ROUTING_PROPOSAL", "/", "proposal differs from the bound inputs or derived choices")
    return expected


def explain_routing(plan, batch, inventory, policy, proposal, capability_constraints=_UNSUPPLIED):
    expected = _verified_proposal(plan, batch, inventory, policy, proposal, capability_constraints)
    if len(expected["decisions"]) * len(policy["models"]) > 8192:
        raise ContractIssue("E_ROUTING_LIMIT", "/models", "routing explanation exceeds its candidate bound")
    profiles = {profile["id"]: set(profile["candidates"]) for profile in policy["profiles"]}
    permitted = set(policy["permittedModels"])
    inventory_models = {model["id"]: model["available"] for model in inventory["models"]}
    capability_models, capability_tasks = None, None
    registry_models = None
    if capability_constraints is not _UNSUPPLIED:
        _, capability_models, capability_tasks = validate_capability_constraints(
            capability_constraints, batch, policy,
        )
        if capability_constraints["schemaVersion"] == 2:
            registry_models = {model["id"]: model for model in capability_constraints["models"]}
    decisions = []
    for decision in expected["decisions"]:
        candidates = []
        for model in sorted(policy["models"], key=lambda item: item["id"]):
            identifier = model["id"]
            status = ("not-in-inventory" if identifier not in inventory_models else
                      "available" if inventory_models[identifier] else "unavailable")
            profile_candidate = identifier in profiles[decision["profileId"]]
            allowed = identifier in permitted
            meets_capacity = model["capacity"] >= decision["requiredCapacity"]
            candidate = {
                "modelId": identifier, "declaredCapacity": model["capacity"], "costRank": model["costRank"],
                "profileCandidate": profile_candidate, "permitted": allowed, "availability": status,
                "meetsRequiredCapacity": meets_capacity,
                "eligible": profile_candidate and allowed and status == "available" and meets_capacity,
            }
            if capability_models is not None:
                missing = sorted(capability_tasks[decision["taskId"]] - capability_models[identifier])
                candidate["missingCapabilities"] = missing
                candidate["meetsDeclaredConstraints"] = candidate.pop("eligible") and not missing
            if registry_models is not None:
                candidate["providerId"] = registry_models[identifier]["providerId"]
                candidate["vendor"] = registry_models[identifier]["vendor"]
            candidates.append(candidate)
        decisions.append({
            "taskId": decision["taskId"], "attemptId": decision["attemptId"],
            "profileId": decision["profileId"], "selectedModelId": decision["modelId"],
            "requiredCapacity": decision["requiredCapacity"], "selectionReason": decision["reason"],
            "candidates": candidates,
        })
    explanation = {
        "schemaVersion": 1, "kind": "sdlc-model-routing-explanation", "active": False,
        "proposalDigest": expected["proposalDigest"],
        "planDigest": expected["planDigest"], "batchDigest": expected["batchDigest"],
        "inventoryDigest": expected["inventoryDigest"], "policyDigest": expected["policyDigest"],
        "capabilityEvidence": "not-supplied", "measuredQualityEvidence": "not-supplied",
        "billingEvidence": "not-supplied", "decisions": decisions,
    }
    if capability_models is not None:
        explanation["kind"] = "sdlc-model-capability-routing-explanation"
        explanation["capabilityConstraintsDigest"] = expected["capabilityConstraintsDigest"]
        explanation["capabilityEvidence"] = "operator-supplied-unverified"
        if registry_models is not None:
            explanation["capabilityEvidence"] = "registry-declared-unverified"
            explanation["registryDigest"] = capability_constraints["registryDigest"]
    return {**explanation, "explanationDigest": state.digest(explanation)}


def materialize_routing(plan, batch, inventory, policy, proposal, capability_constraints=_UNSUPPLIED):
    expected = _verified_proposal(plan, batch, inventory, policy, proposal, capability_constraints)
    output = orchestration.validate_batch_contract(batch)
    selected = {(item["taskId"], item["attemptId"]): item["modelId"] for item in expected["decisions"]}
    for item in output["tasks"]:
        for attempt in item["attempts"]:
            attempt["modelId"] = selected[(item["taskId"], attempt["attemptId"])]
    return orchestration.validate_batch_contract(output)
