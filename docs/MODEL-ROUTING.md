# Task-aware finite model planning

The optional installed `scripts/manage_routing.py` helper prepares model
choices for an existing finite batch. Nothing calls it automatically. It
does not execute tasks, invoke models, approve a plan or adopt a policy.
The existing manager remains the sole execution writer and independent
acceptance authority.

## Inputs and selection

Supply four explicit UTF-8 JSON files:

- A version-1 execution plan, including task model-profile assignments.
- An existing version-1 finite batch with exact attempt IDs, briefs and
  runtime/cumulative limits.
- A model inventory using the existing
  [controls contract](EXECUTION-CONTROLS.md). Its supplied observations are
  not authenticated by this helper.
- A version-1 routing policy such as:

```json
{
  "schemaVersion": 1,
  "kind": "sdlc-model-routing-policy",
  "permittedModels": ["small-model", "strong-model"],
  "models": [
    {"id": "small-model", "capacity": 2, "costRank": 1},
    {"id": "strong-model", "capacity": 3, "costRank": 2}
  ],
  "profiles": [
    {
      "id": "host-default",
      "minimumCapacity": 2,
      "candidates": ["small-model", "strong-model"]
    }
  ]
}
```

Use your actual permitted model IDs. `capacity` is a declared tier (1..3),
not a provider qualification. `costRank` is a nonnegative integer preference:
lower ranks are preferred, but they do not represent actual prices, billing
or demonstrated savings. Profile IDs must match the plan. All candidate and
permitted IDs require model declarations. Duplicate identities, unknown
fields/versions and invalid values are rejected.

The fixed task-shape heuristic uses declared metadata, never source content:

| Declared shape | Tier |
|----------------|------|
| At least four owned paths, four acceptance criteria, or two prerequisites | 3 |
| Otherwise any owned path, prerequisite, or multiple criteria | 2 |
| Otherwise | 1 |

The profile's `minimumCapacity` can increase this requirement. These are
transparent planning heuristics, not semantic complexity or quality
assessments. Choose an appropriately strong profile for security-sensitive
or otherwise difficult work regardless of file count.

For the first attempt, an explicit plan model is respected and checked for
suitability, profile membership, permission and supplied availability.
Otherwise the helper selects the suitable available permitted candidate with
the lowest declared rank, breaking ties by model ID. Each existing fallback
slot selects the lowest ranked strictly stronger candidate, or repeats the
current model when none exists. It does not create attempts or enlarge limits.

## Optional declared capability constraints

To constrain a proposal to explicit task needs, supply `--capabilities`
to all three commands. The file is an operator-supplied declaration, not
verified provider evidence. For example, replace these IDs with every model
in your routing policy and every task in your batch:

```json
{
  "schemaVersion": 1,
  "kind": "sdlc-model-capability-constraints",
  "models": [
    {"id": "small-model", "capabilities": ["chat"]},
    {"id": "strong-model", "capabilities": ["chat", "tool-use"]}
  ],
  "tasks": [
    {"id": "task-one", "requiredCapabilities": ["chat", "tool-use"]}
  ]
}
```

Allowed model capabilities are `chat`, `streaming`, `structured-output`,
`tool-use`, `cancellation`, and `usage-reporting`. Autonomous workspace and
parallel-session claims are not model capabilities. Each policy model and
batch task must have exactly one entry, even when its list is empty; unknown
fields, duplicates and unsupported capabilities fail closed. A model must
declare every required capability in addition to passing the existing
profile, permission, availability and capacity checks. An unsupported
explicit pin blocks rather than substituting another model.

The separate `sdlc-model-capability-routing-proposal` and
`sdlc-model-capability-routing-explanation` version-1 kinds bind the
capability file by digest. Explanations identify missing declarations and
report `meetsDeclaredConstraints`, not verified execution eligibility.
They mark capability evidence `operator-supplied-unverified`. Reusing a
proposal without the same constraint content fails. Legacy commands
and their version-1 output remain unchanged when the option is omitted.

The version-1 model-ID-only offline input is not joined to the provider registry and
does not establish provider identity, independent qualification, a guarantee
that a model supports a capability, or runtime enforcement of task
requirements. Inspect declarations independently before accepting a batch.
The manager's existing exact-batch approval and dispatch safeguards still
apply; this option does not grant authorization or enable provider dispatch.

### Creating constraints from a registry snapshot

In the Command Center, select a trusted local execution, explicitly refresh
the provider registry, and invoke **SDLC: Copy Model Routing Constraints**.
Choose every policy model and batch task, then each task's required
capabilities. Save the copied JSON as a UTF-8 file and pass it to the routing
commands. The optional dashboard and compatible runtime extensions are both
required. Cancellation, changed execution or registry, ambiguous model IDs,
or a conversion failure does not copy a document.

An extension can explicitly call the internal VS Code command
`sdlc.runtime.providers.routingConstraints.v1` with a previously returned
version-1 registry and this request as its two arguments:

```json
{
  "schemaVersion": 1,
  "kind": "sdlc-registry-routing-request",
  "models": [
    {"id": "model-id", "providerId": "provider-id", "vendor": "vendor-id"}
  ],
  "tasks": [
    {"id": "task-one", "requiredCapabilities": ["chat"]}
  ]
}
```

List every model in the routing policy and every task in the batch. The
command validates the entire snapshot and request, rejects missing,
unavailable, ambiguous or mismatched identities, and does not discover
providers or write files. It returns a version-2 capability-constraints
document. A caller may explicitly save that document as UTF-8 JSON and supply
it to all three routing commands with `--capabilities`. Its model
capabilities are the intersection of provider and model declarations.
Descriptions include the requested provider and vendor, and the proposal
binds the whole constraint document and the snapshot digest.

The digest is a supplied snapshot reference, not authenticated provenance;
the Python router does not retrieve or independently verify the registry.
Registry capability and qualification declarations remain unverified. A
materialized batch still contains model IDs, not provider identities, and
the current host must independently resolve an ID uniquely. This conversion
does not bind requirements to manager dispatch, approve a policy or prove
the effective provider or model. Unsupported or stale work must still be
blocked by the existing manager and runtime safeguards.

## Propose, inspect and materialize

```text
python scripts/manage_routing.py propose --plan plan.json --batch batch.json --inventory inventory.json --policy routing-policy.json
python scripts/manage_routing.py explain --plan plan.json --batch batch.json --inventory inventory.json --policy routing-policy.json --proposal proposal.json
python scripts/manage_routing.py materialize --plan plan.json --batch batch.json --inventory inventory.json --policy routing-policy.json --proposal proposal.json
```

All commands emit JSON only to stdout and write no files. Deliberately save
the first output as UTF-8 `proposal.json` when you want to inspect and use it.
Materialization emits the proposed finite batch; save it separately and
present it to the existing
[runtime batch preview and confirmation](EXECUTION-ORCHESTRATION.md).
Do not overwrite a previously approved batch and assume its consent survives.

Proposals contain only identifiers, tier/rank values, closed reason codes and
canonical input/decision digests. They have `active: false`, never include
briefs or task instructions, and never establish effective model identity.
Materialization rederives every choice from all four inputs and rejects any
changed input, stale brief, edited decision, digest mismatch or extra field.
Its only changes to the batch are exact model IDs.

`explain` independently rederives the exact proposal against all four inputs
and rejects stale or edited proposals. Its separate version-1 inactive
explanation binds the proposal and input digests and reports each declared
model's profile membership, permission, supplied availability, declared
capacity and eligibility for each decision. Candidate entries are ordered by
model ID. Selection reasons describe the existing rank and fallback rules;
they are not performance or quality findings. Without the optional
capability file, capability evidence is marked `not-supplied`. Measured
quality and authoritative billing evidence are always marked `not-supplied`.
Output is limited to 8,192 decision-candidate entries; larger explanations
fail explicitly with `E_ROUTING_LIMIT` rather than truncating. The existing
2 MiB canonical JSON limit also applies and can reject a smaller matrix.

The current manager still requires enabled execution and controls, current
plan/control approval, permitted models, escalation consent, finite budgets
and explicit consent to the new exact batch digest. Unknown outcomes,
unaccepted prerequisites, pauses and cancellation intent remain barriers.
Only a manager-confirmed retryable failure can advance to an already approved
fallback. Low confidence or a worker's self-assessment alone cannot authorize
another request. Worker completion never becomes independent acceptance.

The existing attempt ledger records actual chosen model IDs and outcomes;
match task/attempt IDs to the proposal for analysis. Planning does not prove
remote receipt, effective routing, billing, improved quality or lower cost.
The current native worker still requires plan assignments with
`modelProfile: "host-default"` and `model: null`. Other profile IDs and
explicit pins can be structurally planned, but the native capability guard
does not qualify them for execution. Use exact model IDs in the finite
batch; do not confuse planning support with host qualification.
No telemetry, credentials, provider calls, historical discovery, scheduler,
parallel execution, production migration or automatic policy adoption is added.

## Compatibility and errors

The policy, proposal and explanation are separate version-1 formats with
distinct `kind` identifiers. The explanation is a new opt-in command and
does not alter existing consumers' outputs. The existing execution-insights
version-1 proposal, whose routing recommendations must stay empty, is
unchanged. Manager, event, runtime-store, controls and finite-batch versions
are unchanged.

The CLI uses the existing strict JSON loader and sanitized `ContractIssue`
diagnostics. Invalid input produces a nonzero exit code and no successful JSON.
Policies may be empty, but a missing task profile or lack of a suitable model
is an explicit error, never a silent fallback to a host default.

Removing the additive helpers disables this planning convenience without
rewriting any execution history or active configuration.
