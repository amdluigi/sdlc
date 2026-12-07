---
type: implementation-plan
prd-path: docs/prds/vscode-agent-orchestration.md
prd-id: vscode-agent-orchestration
prd-version: 2
---

# VS Code Agent Orchestration: Approved M0 assessment and implementation plan

**Status:** Approved and reconciled to PRD version 2. This plan was approved
for version 1 on 2026-11-19. Version 2 (approved 2026-11-20) adds FR-21 and
AC-33 through AC-38, implemented by the `m1-session-attachment` task.
Prior milestone results remain valid evidence for the unchanged FR-1 through
FR-20 requirements. This plan does not authorize publishing or release.

## Approach

Extend the existing SDLC control plane, manager, runtime, and dashboard.
Keep the manager authoritative and add provider discovery, routing, and
scheduling only as proposals consumed through existing manager controls.
Keep the current sequential execution path as the safe default. Qualify any
new adapter independently before advertising its capabilities.

Rejected for this proposal:

- Replacing the manager or adding a second execution authority.
- A new generic execution service before a concrete host use case requires it.
- Concurrent shared-worktree editing.
- Inferring effective model, billing, cancellation, or quality from a
  requested setting or provider declaration.

## Repository baseline and component map

The inspected public baseline is `ecef6ed1b55cf4768ca0fc2069f7f147aad25715`
on `main`, dated 2026-11-13. The approved staged-execution PRD version 3 and
its implementation are existing product authority. They remain unchanged by
this proposal.

| Proposed component | Existing implementation | Required change if approved | Main risk |
|---|---|---|---|
| Provider registry | No general registry. Native host/model observations and supplied controls inventory exist. | Add explicit model and agent registries with identity, capabilities, availability, qualification, and compatibility. | Discovery or self-declared capability mistaken for permission or proof. |
| Model router | `skills/sdlc/scripts/execution_routing.py` produces inactive, metadata-driven finite-batch proposals. Controls resolve supplied model inventory and pricing. | Extend proposal logic with task needs and evidence; preserve inactive/default behavior. | Declared ranks or capacity tiers misrepresented as quality or savings. |
| Adaptive scheduler | Manager dependency checks and finite batch controller dispatch approved tasks serially. Two-project command runs independent serial controllers. | Add a pure eligibility/assignment proposal consumed by existing manager controls. | Duplicate authority, incorrect dependency or ownership evaluation, uncontrolled concurrency. |
| Runtime coordinator | `packages/sdlc-runtime` runs bounded model requests; native delegation uses VS Code agent host. | Add provider-neutral coordination around the current interfaces without replacing the manager. | Unknown invocation outcomes, cancellation ambiguity, mismatched host/provider semantics. |
| Context builder | `driver.js` builds deterministic prompts from manager-validated role and context bindings. | Reuse and extend the builder only for concrete provider needs; keep digest and provenance checks. | Context drift, prompt growth, loss of required evidence, leakage to an unintended provider. |
| Agent lifecycle | Native VS Code delegation and bounded worker lifecycles exist; there is no provider-neutral agent registry. | Introduce adapter lifecycle events and normalized outcomes where a qualified adapter needs them. | Treating local stop as remote termination or worker completion as acceptance. |
| Command Center UI | `sdlc-runtime` commands and optional `sdlc-dashboard` views are independent packages. | Add a unified navigation surface while preserving both packages and existing commands. | Breaking independent usability, unsafe webview handling, accidental execution on open. |
| Persistence | `execution_manager.py` owns versioned local history, approvals, context, receipts, and acceptance. | Reuse its writer and records; add only justified additive versioned fields. | History loss, stale approval reuse, migration or rollback incompatibility. |
| Provider adapters | Existing VS Code LM and native delegation paths; no external provider adapters in the public packages. | Implement one adapter at a time after a concrete qualification plan and approval. | Vendor coupling, credentials, undocumented APIs, unsupported capability claims. |

## Observed M0 test baseline

Executed against the unchanged public implementation at the baseline revision
above. Python was run with `PYTHONDONTWRITEBYTECODE=1`; Git for Windows'
`bin` directory was added to `PATH` for installer tests.

| Command | Result |
|---|---|
| `python -B -m unittest discover -s tests -q` | 841 tests passed on Python 3.14.6. |
| `npm --prefix packages/sdlc-runtime test` | 68 tests passed on Node 24.19.0. |
| `npm --prefix packages/sdlc-dashboard test` | 66 tests passed on Node 24.19.0. |
| `npm --prefix packages/sdlc-dashboard run check` | Passed on Node 24.19.0 and npm 11.19.0. |
| `python -B scripts/validate.py` | Passed: 23 skills and 3 commands. |
| `python -B scripts/qualify.py verify-manifest` | Passed: release 1.1.0, bundle SHA-256 `cd496e2f8ab5b5719a8c7156747b18a3e777c4fe9034b460ab37701c33859310`. |

## Existing versus proposed interfaces

| Interface | Why needed | Existing equivalent | Owner and consumer | Versioning and tests |
|---|---|---|---|---|
| `ProviderDescriptor` | Stable identity and declared capability/availability view. | Supplied host/model inventories cover parts but are not a registry. | Runtime registry; consumed by UI, router, scheduler. | Versioned strict contract; unknown fields fail; test duplicates, unavailable states, and invalid capabilities. |
| `ModelProvider` | Inference request/stream seam independent of agent lifecycle. | Existing VS Code LM call path in runtime. | Runtime adapter; consumed by model routing and bounded execution. | Independent adapter contract version; test stream, errors, abort, and usage unknown. |
| `AgentProvider` | Session lifecycle, events, and cancellation results for autonomous coding agents. | Native VS Code delegation path, not provider-neutral. | Runtime adapter; consumed by coordinator. | Independent adapter contract version; test event ordering, unknown outcome, local versus remote stop. |
| `AdaptiveScheduler` | Explain why a task is or is not eligible and propose a bounded assignment. | Manager `next_attempt` and dependency checks are authoritative but serial. | Runtime proposal component; manager validates before dispatch. | Versioned policy and decision shapes; pure tests for prerequisites, ownership, limits, and approvals. |
| `ContextBuilder` | Assemble task-specific context while preserving existing digests and provenance. | `driver.js` has deterministic context assembly. | Runtime; consumed by each provider adapter. | Extend existing request binding rather than duplicate it; test stale digests, limits, and required evidence. |
| UI messages | Carry explicit, validated user actions and display state. | Native commands and manager bridge exist; no unified Command Center contract. | Extension owns presentation; manager validates consequential actions. | Strict message schemas; test malformed input, safe rendering, keyboard and empty/error states. |

No interface grants approval, dispatch permission, or acceptance. The manager
revalidates every consequential action using its existing bindings.

## Milestones and dependency-aware tasks

M0 records the baseline. This approved plan authorizes M1-M5 implementation
in the listed dependency order. The external-provider choice remains open:
M2 may establish and qualify the registry and native adapter, but must not
integrate an external adapter until the provider is explicitly selected.

Indicative durations from the request are M0, 3-5 working days; M1, 1-2
weeks; M2, 1-2 weeks; M3, 2-3 weeks; M4, 1-2 weeks; and M5, 2-3 weeks.
These are planning estimates, not commitments, and must be revisited after
scope approval and provider qualification.

| Task | PRD refs | Outcome | Prerequisites | Consumes | Produces | Execution | Verification |
|---|---|---|---|---|---|---|---|
| m0-baseline | FR-2, FR-9, FR-10, AC-2, AC-9, AC-10, AC-21, AC-29, AC-30 | Record actual architecture, repository revision, and reproducible regression baseline. | none | Existing docs and tests | Compatibility baseline | sequential | Python, runtime, dashboard, validation, and manifest results recorded with environment qualifications. |
| m0-map | FR-2, FR-3, FR-5, FR-6, FR-7, FR-11, AC-2, AC-3, AC-5, AC-6, AC-7, AC-11 | Map proposed components to current owners and identify duplicates and gaps. | m0-baseline | Current implementation and contracts | Component responsibility map | sequential | Each proposal names existing implementation, owner, consumer, compatibility risk, and test seam. |
| m0-prd | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, FR-7, FR-8, FR-9, FR-10, FR-11, FR-12, FR-13, FR-14, FR-15, FR-16, FR-17, FR-18, FR-19, FR-20, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-8, AC-9, AC-10, AC-11, AC-12, AC-13, AC-14, AC-15, AC-16, AC-17, AC-18, AC-19, AC-20 | Create the draft feature PRD and record scope/open decisions. | m0-map | Component map and approved current product PRD | Draft PRD | sequential | Identity, requirements, acceptance criteria, constraints, security, and approval state are explicit. |
| m0-architecture | FR-3, FR-4, FR-5, FR-6, FR-7, FR-9, FR-11, FR-13, FR-16, FR-17, FR-19, AC-3, AC-4, AC-5, AC-6, AC-7, AC-9, AC-11, AC-13, AC-16, AC-17, AC-19 | Document provider contracts and scheduler authority boundaries. | m0-map | Current runtime and manager contracts | Provider and scheduling architecture; proposed ADRs | sequential | Every proposed interface names owner, consumer, versioning, failure behavior, and contract tests. |
| m0-plan | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, FR-7, FR-8, FR-9, FR-10, FR-11, FR-12, FR-13, FR-14, FR-15, FR-16, FR-17, FR-18, FR-19, FR-20, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-8, AC-9, AC-10, AC-11, AC-12, AC-13, AC-14, AC-15, AC-16, AC-17, AC-18, AC-19, AC-20 | Record milestone order, dependencies, tests, risks, and acceptance evidence. | m0-prd, m0-architecture | Approved PRD, architecture docs | Draft implementation plan | sequential | All requirements trace to a milestone and evidence; no task authorizes execution. |
| m0-baseline-check | FR-2, FR-13, AC-2, AC-13 | Run current repository tests and static/manifest validation. | m0-baseline | Current public main | Test baseline | sequential | Exact command, result, tool versions, and known environment limitations recorded. |
| m1-command-center | FR-1, FR-2, FR-8, FR-15, FR-20, AC-1, AC-2, AC-8, AC-15, AC-20, AC-31 | Deliver Command Center, Agents, Workflow, Execution, Timeline, History, and Monitoring views over existing manager state. | m0-plan | Existing runtime, dashboard, manager bridge | Unified VS Code views | sequential | UI tests prove lazy opening, safe messages, accessibility, and preserved old commands. |
| m1-session-attachment | FR-21, FR-1, FR-2, FR-11, FR-20, AC-33, AC-34, AC-35, AC-36, AC-37, AC-38 | The SDLC skill writes a minimal project-local attach request at session start and the dashboard opens and attaches the Command Center automatically, once per session. | m1-command-center | Unified VS Code views | Skill-initiated session attachment | sequential | Dashboard tests prove automatic focus without commands, once-per-session focus, exact execution following, fail-closed malformed/stale/untrusted requests, and detachment clearing; Python tests prove the helper writes only sanitized fields inside `.git`. |
| m2-provider-contracts | FR-3, FR-4, FR-12, FR-13, FR-14, FR-15, FR-19, AC-3, AC-4, AC-12, AC-13, AC-14, AC-15, AC-19, AC-22, AC-23, AC-24, AC-26, AC-27, AC-32 | Add versioned registry contracts and qualify the existing VS Code Language Model adapter; report autonomous agent sessions as unavailable until a supported adapter is explicitly selected. | m1-command-center | Existing host/model contracts | Versioned registry and qualified model adapter | sequential | Contract tests cover identity, kind separation, discovery states, malformed records, streaming, errors, local cancellation, unknown remote outcome, and unknown usage. |
| m3-adaptive-execution | FR-5, FR-6, FR-7, FR-9, FR-10, FR-11, FR-16, AC-5, AC-6, AC-7, AC-9, AC-10, AC-11, AC-16, AC-25, AC-28, AC-29, AC-30 | Add bounded scheduling proposals consumed by the existing manager. | m2-provider-contracts | Registry, current ownership, manager eligibility | Scheduler policy and decisions | sequential | No dispatch bypass; read-only concurrency and isolated-edit qualification are tested; unknown work blocks. |
| m3-readonly-contract | FR-6, FR-7, FR-9, FR-10, FR-11, FR-16, AC-6, AC-7, AC-9, AC-10, AC-11, AC-16, AC-28, AC-29 | Lock the additive version-2 batch policy, manager reservation event, and per-attempt runtime-store contracts. | m3-adaptive-execution | Approved PRD, adaptive-execution ADR, current batch/runtime/event contracts | Read-only concurrency contract and compatibility matrix | sequential | Strict schemas reject missing/unknown fields; version-1 batches and historical records remain unchanged; old consumers reject new event versions explicitly. |
| m3-readonly-admission | FR-6, FR-7, FR-9, FR-10, FR-11, FR-16, AC-6, AC-7, AC-9, AC-10, AC-11, AC-16, AC-28, AC-29 | Add durable manager-owned admission and attempt-addressed runtime accounting for no more than two eligible read-only workers. | m3-readonly-contract | Read-only concurrency contract, writer lock, batch approval, event projection | Atomic reservation, recovery barriers, independent runtime records | sequential | Real manager tests cover competing processes, cap, duplicate reservation, cancellation/pause, partial writes, restart, and unknown attempts. |
| m3-readonly-dispatch | FR-6, FR-7, FR-9, FR-10, FR-11, FR-16, AC-6, AC-7, AC-9, AC-10, AC-11, AC-16, AC-28, AC-29 | Dispatch and replenish only the manager-reserved read/search wave in the opt-in v2 batch path. | m3-readonly-admission | Durable reservations, validated read-only schedule, native model adapter | Opt-in same-execution read-only parallel execution | sequential | End-to-end tests prove no third start, no write/execute tools, stale approval rejection, and no retry of unresolved work. |
| m3-isolated-edit-design | FR-7, FR-10, FR-16, AC-7, AC-16, AC-29, AC-30 | Specify distinct Windows-qualified worktree isolation, result binding, user-owned data preservation, integration, recovery, and rollback. | m3-readonly-dispatch | Manager ownership, Git worktree metadata, Windows runtime constraints | Accepted isolated-edit design | sequential | Design review covers actual filesystem boundary, worktree metadata sharing, crashes, cleanup refusal, and rollback; no edit dispatch before qualification. |
| m3-isolated-edit | FR-7, FR-10, FR-16, AC-7, AC-16, AC-29, AC-30 | Implement opt-in parallel edits only inside qualified, manager-owned distinct worktrees. | m3-isolated-edit-design | Approved isolation contract, Windows qualification harness, durable admission | Isolated edit attempts and explicit review/integration flow | sequential | Windows tests prove path isolation, competing admission, interruption recovery, result/source binding, and that user work is never automatically deleted or overwritten. |
| m3-concurrency-qualification | FR-6, FR-7, FR-9, FR-10, FR-11, FR-16, FR-20, AC-6, AC-7, AC-9, AC-10, AC-11, AC-16, AC-20, AC-28, AC-29, AC-30, AC-31 | Qualify concurrent read-only and isolated-edit modes, accessibility, packaging, and resource behavior. | m3-readonly-dispatch, m3-isolated-edit | Both dispatch modes, Windows host, qualification workspace | Current concurrency and host qualification evidence | sequential | Repeated one/two-worker comparisons, contention/cancellation/restart tests, Windows host and accessibility evidence pass; synthetic timings are not user savings evidence. |
| m4-routing-and-measurement | FR-5, FR-9, FR-17, FR-18, AC-5, AC-9, AC-17, AC-18 | Add evidence-based suitability and accepted-task cost reporting. | m2-provider-contracts, m3-adaptive-execution | Qualified provider observations and consent | Inactive routing/analysis proposals | sequential | Unknown billing remains null; comparison claims require comparable accepted-task evidence. |
| m5-productisation | FR-12, FR-14, FR-20, AC-12, AC-14, AC-20 | Package, configure, document, and qualify the VS Code product. | m1-command-center, m2-provider-contracts, m3-concurrency-qualification, m4-routing-and-measurement | Approved adapters and UI | Distributable extension | sequential | Windows install/upgrade, accessibility, privacy, and rollback gates pass. |

The order preserves the existing manager-backed experience first, establishes
provider contracts before scheduling depends on them, defers measurement
until comparable accepted outcomes exist, and packages only qualified
capabilities. M1 cannot expose a provider registry that does not yet exist:
it must show an explicit unavailable state until M2 supplies qualified data.
The reviewed public VS Code extension API has no general autonomous
agent-session lifecycle interface, so M2 does not claim an AgentProvider
adapter or select an external provider by assumption.

## M1 first tasks

Implement these tasks as one incremental, reviewable M1 milestone:

1. Inventory the existing dashboard views, manager bridge, commands, and
   runtime entry points. Choose the smallest integration boundary that keeps
   the runtime and dashboard independently usable.
2. Define the Activity Bar navigation and view states using current
   manager-projected data. Specify empty, loading, error, and unavailable
   provider states; opening the interface must not dispatch or start polling.
3. Write failing focused tests for navigation, existing command compatibility,
   manager selection and stale bindings, accessible labels, and explicit
   actions. Reuse the dashboard's existing test fixtures and bridge.
4. Implement and verify one read-only vertical slice over an explicitly
   selected execution, then add task inspection, timeline, history, and
   manager actions incrementally without bypassing existing confirmations.
5. Run dashboard and runtime regression checks and qualify keyboard and
   screen-reader behavior in the supported VS Code host. Report missing
   provider and billing evidence as unknown rather than inventing data.

## M2 first tasks

Implement the provider-contract milestone against the approved provider
architecture and preserve the open external-provider choice:

1. Define strict, versioned provider and model descriptors. Keep model
   inference and autonomous agent sessions as separate provider kinds;
   reject unknown versions, duplicate identities, invalid capabilities, and
   malformed records.
2. Wrap the existing `vscode.lm` discovery and streaming path as the
   built-in model adapter. Preserve existing requested model identity,
   manager bindings, bounded accounting, and explicit per-run consent.
3. Add an explicit, read-only discovery operation and project its validated
   registry snapshot in the Agents view. Opening the view must not trigger
   discovery or execution. Empty and failed discovery remain distinct.
4. Test discovery success, unavailable and unknown states, malformed and
   duplicate records, kind mismatch, stream failure, local cancellation,
   unknown remote outcome, and unknown usage.
5. Keep autonomous agent sessions unavailable and unqualified until an
   approved provider exposes a supported lifecycle API and passes its
   capability-specific qualification. Do not select or integrate an
   external provider without explicit approval.

## Component responsibilities

- **SDLC Core:** owns requirements, lifecycle gates, plans, approvals, manager
  state, history, and independent acceptance.
- **Agent Runtime:** owns provider adapters, normalized capabilities,
  scheduling proposals, and task-specific execution context. It cannot grant
  approvals or change manager state outside manager operations.
- **VS Code Extension:** owns commands, views, explicit user actions, and
  presentation. It is not authoritative for execution.
- **Provider adapters:** execute only the capabilities the host actually
  exposes and has qualified. They do not gain additional authority from
  registration.
- **Persistence:** remains the existing manager's local, versioned store.

## Risks and rollback

Primary risks are duplicate execution authority, stale or fabricated provider
capabilities, provider-specific behavior leaking into SDLC contracts,
concurrent ownership conflicts, credential exposure, unknown remote outcomes,
and incompatible execution-record evolution. Each milestone must fail closed
on unsupported capabilities and preserve existing versions.

M0 rollback is removal of the proposed documentation. Later milestones require
their own rollback and versioned-record strategy. No current record migration
or runtime activation is authorized.

## M0 acceptance checklist

- **M0-AC-1:** Existing architecture, public revision, package boundaries,
  current PRD/plan, tests, and execution contracts are inspected.
- **M0-AC-2:** Existing component responsibility and duplicate-authority risks
  are documented.
- **M0-AC-3:** Every new proposed interface explains necessity, equivalent
  behavior, owner, consumer, versioning, and tests.
- **M0-AC-4:** PRD, plan, provider architecture, scheduling architecture, and
  both proposed ADRs exist and agree.
- **M0-AC-5:** Compatibility, security, provider, concurrency, and
  Windows-specific risks are explicit.
- **M0-AC-6:** Existing test baseline is reproducible and accurately reported.
- **M0-AC-7:** The proposed milestone order and dependencies are justified.
- **M0-AC-8:** No code, tests, runtime configuration, or existing product
  behavior was changed as part of M0.
- **M0-AC-9:** Approval states were explicit before M1 implementation began.

## Verification commands

The baseline commands used for M0 are:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PATH = 'C:\Program Files\Git\bin;' + $env:PATH
python -B -m unittest discover -s tests -q
npm --prefix packages/sdlc-runtime test
npm --prefix packages/sdlc-dashboard test
npm --prefix packages/sdlc-dashboard run check
python -B scripts/validate.py
python -B scripts/qualify.py verify-manifest
```

The Python suite requires Git for Windows' `bin` directory on `PATH` for
installer tests. Run with `PYTHONDONTWRITEBYTECODE=1` to avoid transient
bytecode affecting bundle inventory checks.

The repository validation result above is the clean baseline result. In the
current worktree, the same command reports an em dash in the separate
untracked `docs/prds/sdlc-command-center.md`; that source prompt is not part
of these proposal documents and has not been changed.

## Plan approval

- Status: Approved for implementation
- Approver: Maintainer
- Evidence: Explicit authorization to implement the full plan in the
  conversation on 2026-11-19.
- Scope: M1-M5, executed incrementally under this plan's dependencies and
  acceptance gates.
- Limitation: External-provider selection remains open and blocks external
  adapter integration; this approval does not authorize publishing or release.

## M5 productisation evidence

M5 packaging and isolated Windows installation checks completed on
2026-11-19. With Node 24.19.0, npm 11.19.0, and VSCE 4.1.1, the package
staging tests passed 2/2. The runtime 0.1.0 and dashboard 0.1.0 VSIX files
were built and inspected: required bridges, schemas, provider registry,
license, and VSIX metadata were present; tests and qualification files were
excluded. Both packages installed in isolated user-data and extension
directories using Stable VS Code 1.131.0 on Windows x64. A temporary runtime
0.1.1 package upgraded the 0.1.0 installation and was reinstalled; the final
isolated extension list showed runtime 0.1.1 and dashboard 0.1.0. No provider
was invoked.

Earlier verification passed: 849 Python tests, 77 runtime Node tests, 71
dashboard Node tests, runtime and dashboard syntax checks, 2 packaging tests,
both VSIX builds, and qualification manifest verification. The bundle version
and 104-file inventory were advanced to 1.2.0. `npm ci --ignore-scripts`
completed with zero audit findings; npm reports a deprecated build-only
Secretlint preset dependency, documented in runtime qualification notes.
`scripts/validate.py` remains blocked only by an em dash in the unrelated,
pre-existing `docs/prds/sdlc-command-center.md`; that file was not changed.
`git diff --check` passed.

This is local packaging evidence, not installed-VSIX activation, Marketplace,
global-install, minimum-engine, full accessibility, external-provider, or
release qualification. Publishing and release remain unauthorized.

Subsequent M5 evidence includes normal activation of the installed runtime
VSIX on isolated Windows VS Code Insiders 1.148.0. An independent development
test driver invoked the runtime's explicit discovery command; the installed
runtime activated, returned no available models and reported agent sessions
unavailable, without a model request. This does not qualify authenticated
inference, Marketplace distribution, minimum-engine support or accessibility.

## Continuation and remaining acceptance gaps

The earlier milestone-completion report was premature. M3 currently produces
advisory scheduling proposals, while actual same-project batch dispatch stays
serial. The proposal does not yet provide the approved provider-capability
and scheduling-policy inputs. Parallel read-only execution and isolated
parallel edits require manager-owned enforcement and Windows qualification;
neither is claimed by this implementation (FR-6, FR-7, FR-16, AC-16, AC-30).
The approved proposal-only plan was reconciled with the PRD by the execution
follow-on below before same-execution dispatch was implemented.

Existing model routing uses declared capacity and cost ranks. Comparable
evidence-based routing and quality reporting are not established (FR-5,
FR-17, FR-18, AC-5, AC-17, AC-18). The external agent-provider choice and
any measurement beyond existing consent remain open decisions.

The M4 continuation adds an offline explanation of an existing routing
proposal, with a separate version-1 output and explicit per-candidate
profile, permission, availability and declared-capacity checks (AC-17).
It must rederive and bind the proposal and all four existing inputs, retain
unknown capability, measured quality and billing, and make no execution,
consent, selection or existing proposal-contract changes. This improves the
explanation without claiming provider-aware or evidence-based routing.
`manage_routing.py explain` is opt-in and read-only; its bounded explanation
preserves unknown evidence. Routing, controls and orchestration regression
tests passed, including stale input, CLI error and candidate-limit checks.
The subsequent full Python run passed 854 tests. Both VSIX packages were
rebuilt, the 2 packaging tests passed, and the bundled routing scripts matched
the current source. Manifest verification passed for the refreshed skill
bundle. These results do not establish the outstanding acceptance criteria.

For AC-18, add a separate read-only version-1 quality-evidence report for one
selected execution's current plan revision. Bind its manager record and
accepted task definitions, results, judgments, attempts and rejection counts.
Exclude unaccepted tasks and comparison or model-quality claims. Preserve the
existing analysis, snapshot, cost and manager contracts. Test the real manager
and CLI, strict report validation, empty and stale/tampered evidence, and
unmodified project files; document provenance, limitations and reversal.
This report and its explicit rederivation are implemented. The final Python
suite passed 856 tests; the new contract and scripts are included in both
rebuilt VSIX packages, and the refreshed 105-file bundle manifest verifies.

The Agents view now shows declared provider/model capabilities and
manager-recorded specialist assignments without implying observed provider
identity. The timeline shows manager-event start offsets and durations, and
the Workflow view shows current approval, acceptance and prerequisite
states. Monitoring can explicitly refresh
the existing accepted-task cost report for the selected manager view,
preserving unknowns and identifying calculated estimates as not billing
(AC-1, AC-9). It does not enable telemetry or execute providers.

For AC-18 and AC-31, Monitoring also exposes the existing accepted-task
quality-evidence report through an explicit read-only refresh. The bridge
and view bind it to the selected manager snapshot, inspected record digest
and accepted task provenance; selection changes, overlapping refreshes, and
invalid reports cannot retain stale evidence. A record-only change requires
a manager-view refresh even if the visible snapshot is unchanged. The
additive record digest is outside the unchanged version-2 live-view shape;
older bridge responses can still be displayed but cannot refresh quality
evidence until a compatible bridge is available. Empty evidence is explicit.
The report is neither a score nor a provider comparison. Focused tests failed
before the bridge, validation and rows were implemented. Review found
unprojected judgment drift and missing refresh-action names; both were
reproduced, fixed and independently re-reviewed. The dashboard suite passed
104 tests and syntax checks; 39 insights and bridge tests and both packaging
tests passed. The first 39-test run encountered a Windows access denial when
promoting a temporary native-profile directory; the affected test and a
subsequent full rerun passed. The rebuilt dashboard VSIX contains the current
view, validator and bridge bytes. An isolated Insiders host attempt
was blocked by the shared editor update mutex and did not run the test.
Rendered keyboard, screen-reader and current automated accessibility
evidence for this new flow remain open.

For AC-1, expose the manager's latest active `TASK_BLOCKED` reason through
an explicit read-only Workflow refresh. Use a separate strict version-1
report bound to the selected snapshot and manager record; reject stale
responses, clear them on selection changes, and render reasons as plain
accessible labels. Existing live-view contracts and dispatch remain unchanged.
Exercise real manager block/unblock and stale records, malformed reports,
selection races, keyboard access and packaging.
The report, validation and refresh are implemented; the manager regression
and dashboard seam tests pass, including full 2,048-character reason
accessibility through ordered parts. The dashboard VSIX was rebuilt and the
packaging tests pass. The current Python suite passed 857 tests and the
dashboard suite passed 87 tests with syntax checks. An isolated VS Code
Insiders extension-development host loaded the installed VSIX and exercised
the refresh command through the real bridge against a disposable blocked
execution, checking native item labels and zero provider calls. A separate
normal installed-VSIX host exercised the blocker row with keyboard and ran
scoped axe checks. A critical native sticky-tree ARIA finding and two
incomplete contrast checks remain open. The emulated narrow viewport
overflowed; a separate actual 800 x 600 window resize showed no document
horizontal overflow and retained the sampled full accessible label and hover
tooltip. See the dashboard qualification record for limits. Screen-reader
qualification remains open.

Focused tests observed missing workflow and cost behavior before
implementation; the dashboard suite passed 83 tests, the runtime suite
passed 77 tests, the Python suite passed 851 tests, and packaging tests
passed 2. A Windows VS Code Insiders 1.148.0 isolated extension-development host
loaded freshly installed dashboard VSIX files, checked synthetic UI rows, and
used a real local accepted-task fixture to exercise cost refresh through the
packaged manager bridge, with no provider calls. This is not a GUI keyboard,
screen-reader, or normal installed-extension activation qualification.
Subsequent isolated Insiders 1.148.0 qualification activated the installed
dashboard VSIX and used keyboard input to select a disposable execution,
expand Workflow and Timeline, and refresh Monitoring costs. Scoped axe
checks of the eight populated trees found no violations or incomplete
checks; an emulated narrow viewport had no document horizontal overflow.
This still does not establish screen-reader or all consequential-action
accessibility (AC-20, AC-31).

For AC-1 and AC-9, label provider-reported model price sources as declared,
unverified metadata in the Agents view. Do not present their `authoritative`
source string as proof of provider billing or display absent pricing as zero.
Cover accessible labels and retain the existing registry format.
The label regression failed with `cost authoritative` before the change and
passes with `declared cost source: authoritative (unverified)`. The full
dashboard suite passed 89 tests, its syntax check and two packaging tests
passed, and the dashboard VSIX was rebuilt. An isolated VS Code Insiders
1.148.0 extension-development host inspected the packaged model's accessible
label with zero provider calls. This is not a screen-reader qualification.

For AC-3 and AC-23, reject autonomous workspace and parallel-session
capabilities declared on nested models as well as model providers. The
version-1 registry already forbids those claims on model providers; accepting
them on their models misrepresents the same kind boundary. Test the shared
validator and dashboard consumer with valid and invalid registries, preserve
other version-1 fields and discovery output, and document the fail-closed
validation. No dispatch or provider integration changes are included.
The same kind boundary also rejects operations inherited from the opposite
adapter kind, not only operations defined directly on an adapter object.
Adapter registration must require its declared version 1 and explicitly
reject missing or unsupported versions before use (AC-23, AC-24).
The validator and Agents-view regressions failed before the fixes and pass
afterward. The full runtime suite passed 80 tests, dashboard suite passed 88,
both syntax checks and two packaging tests passed, and both rebuilt VSIX
archives contain the updated validator. This does not qualify additional
providers or add capability-based dispatch.
An isolated VS Code Insiders extension-development host loaded the rebuilt
dashboard and rejected a synthetic model's workspace-edit claim while still
rendering valid provider data, with zero provider calls.

For AC-6 and AC-10, make the advisory scheduling preview reflect the existing
project-wide pending-cancellation barrier. A cancellation in a different
execution blocks manager starts and autonomous batch advancement, so it must
not leave selected tasks marked eligible. Test against two real manager
executions and retain the existing decision shape and reason code. This does
not authorize parallel execution, dispatch or automatic cancellation recovery.
The regression observed an incorrectly eligible decision before the fix and
passes after the fix, including explicit reconciliation. The 60 scheduler and
controls tests, 80 runtime tests, syntax check, two package staging tests and
both VSIX builds pass. The 105-file bundle manifest verifies.

The manager also blocks starts while another execution has unresolved work.
For AC-6 and AC-10, reflect that existing project-wide barrier in advisory
preview eligibility and distinguish it from pending cancellation. Exercise
real peer manager records and clear the barrier only after that work is
resolved. The preview remains read-only and does not change dispatch authority.
For autonomous controls, also reflect the existing same-execution running or
blocked task barrier when a different task is selected. Preserve the selected
task's own specific terminal and prerequisite states where applicable, and
exercise the actual manager and batch advancement together.
Both additional regressions failed before their respective fixes and pass for
running and blocked work; the peer case also covers a reported result awaiting
independent judgment. The runtime consent test exercises the real manager
bridge and displays the unresolved-peer reason without starting a worker.
The existing version-1 decision shape is unchanged, but two new reason-code
values may require updates in consumers that assumed an exhaustive list.
Preview reads do not reserve state; the manager still rechecks under its
writer. Removing the preview changes restores the previous advisory display
without changing manager records or dispatch behavior.
For AC-6 and AC-10, batch advancement must likewise return a non-dispatching
barrier when a peer execution has unresolved work. Reuse the manager's
project-wide check, keep the authoritative start-time recheck, and verify
that independent peer judgment clears the barrier. This is a conservative
version-1 status addition, not a reservation or parallel-dispatch change.
Apply the existing project-wide cancellation and pause start barriers to
batch advancement in both batch and autonomous modes. Preserve completion for
fully accepted non-autonomous batches; test the actual manager and controls
rather than treating a stop request as confirmed cancellation.
Regressions demonstrated that batch advancement previously returned dispatch
for an unreconciled cancellation and for a paused project; both now return
their existing non-dispatch statuses. A peer execution produces the new
`other-execution-unresolved` status, also without dispatch. These checks are
conservative snapshots and do not replace the manager's start-time checks.
Also surface the existing safety barrier for unconfirmed native attempts in
older revisions. Reuse the controls check rather than inferring a stop from
the current revision, and verify an actual native request record created before
safety activation. No provider request or automatic recovery is involved.
The historical-native regression failed before implementation and passes
afterward. The earlier active-request `unknown-barrier` result remains
unchanged; historical unresolved requests use `unconfirmed-native-work`.
Current verification: 863 Python tests, 80 runtime tests, 89 dashboard
tests, JavaScript syntax checks, two packaging tests, and both rebuilt VSIX
files pass. Git Bash was explicitly selected for the Windows installer tests.
The 105-file bundle manifest verifies, and both archives' manager, controls,
and orchestration helper bytes match source. The runtime VSIX also activated
in the isolated Insiders host through a separate development test driver.
Repository validation still fails on the unrelated untracked em dash noted
above. These checks do not qualify actual same-project parallel execution.

An independent review identified a same-execution barrier gap in batch mode,
a stale pause/cancellation race before retry authorization, and an active
runtime record created before a rejected manager transition. Regressions
reproduced each issue. Preview and advancement now block running or blocked
peer tasks in both modes and reported peer tasks in batch mode; the manager
revalidates retry barriers under its writer; native start validates the
proposed record before creating its active bounded runtime. The focused
regressions and 123 orchestration, bounded-runtime, native and controls tests
passed on Windows. The retry remains explicitly prebound by the approved
finite batch and only a validated retryable failure permits it; an unknown
outcome still blocks. The preview now uses the same retryability checks,
reports the next retry model, and distinguishes preapproved retries from
unverified or exhausted failures; the new version-1 reason-code values may
affect strict consumers. Runtime and manager files are not atomically
committed together, so a later storage failure can still require inspection.
Before the final narrow preview-model correction, the complete Python suite
passed 868 tests. After it, 155 affected Python tests, including the
qualification suite, passed. Runtime and dashboard suites passed 80 and 89
tests, respectively, and their syntax checks passed. Both VSIX packages were
rebuilt, two packaging tests passed, and the final bundled manager/runtime
helpers matched their source bytes. The 105-file skill manifest verifies.
Repository validation still fails on the unrelated untracked em dash noted
above. These changes do not authorize actual parallel execution.

The M4 continuation adds an opt-in model-capability constraint file to
finite-batch routing. Red tests observed a capability-agnostic proposal and
an unsupported explicit pin being accepted; the implementation filters all
initial and fallback choices, rejects missing or malformed declarations,
and binds materialization and explanations to the input digest. A separate
CLI test first failed on the missing option, then exercised proposal,
explanation, materialization, omitted inputs and invalid null inputs. Legacy
commands and output remain unchanged. The version-1 declarations are supplied
by the operator and explicitly unverified; they are not joined to the provider
registry, independently qualified or enforced at dispatch. Provider-aware
selection and the full AC-5 and AC-17 requirements remain open. No execution
authority or provider call is added. The full Python suite passed 872 tests;
the routing suite passed 18 tests; the runtime suite passed 80 tests; the
two standalone packaging tests passed; and both VSIX files were rebuilt with
matching routing helper bytes. The 105-file bundle manifest verifies.
Repository validation remains blocked by the unrelated untracked em dash
noted above.

An opt-in M4 slice connects explicit registry snapshots to offline model
routing without dispatch. An internal version-1 runtime command accepts a
validated provider registry, an explicit provider/vendor/model identity for
each policy model, and explicit task requirements. It returns a version-2
capability-constraints document retaining those identities and a registry
digest. It rejects ambiguous model IDs, unavailable providers, mismatched
identities and malformed requests. Only capabilities declared by both the
provider and its model are included. The offline router binds the entire
document into its inactive proposal and explains selected identities and
missing capabilities. Registry declarations and the supplied digest remain
unverified; they cannot authorize work or prove effective runtime identity.
Existing version-1 constraints, outputs, commands and manager records retain
their behavior. No provider discovery, model request, file write, implicit
policy approval, or external adapter is added. Focused command and contract
tests exercised registry validation, ambiguity, declaration intersection,
the real Python router and stale bindings. A temporary mutation confirmed
that the intersection assertion detects an unsafe union. The full Python
suite passed 873 tests, the runtime suite passed 82 tests, the dashboard
suite passed 89 tests, and two packaging tests and syntax checks passed.
Both VSIX files were rebuilt and their routing and registry bytes matched
source. The attempted normal installed-runtime host check was blocked by the
shared VS Code Insiders update mutex; no other editor process was stopped.
The new command is not yet qualified in that host.

The opt-in Command Center slice makes those constraints usable without
writing code. For a selected trusted manager execution and explicitly
refreshed registry, the developer selects the policy models, batch tasks and
per-task model capabilities. An explicit command copies the resulting JSON
to the clipboard; cancellation, invalid or ambiguous identities, a changed
selection or registry, and conversion errors must not copy anything. The
clipboard contains only identities, capabilities and the snapshot digest,
never task text or a prompt. It does not write a project file, approve
policy, dispatch, or qualify provider claims. The developer saves the JSON
and independently uses the existing offline routing commands.

The Command Center slice is implemented but not fully qualified. Focused
tests first failed for the missing command, then passed with the real local
registry converter. Additional failing regressions exposed an in-flight
registry refresh, a snapshot change-and-revert, and an altered converter
response; the guards now reject each without copying. Cancellation at each
picker, empty selections, lost workspace trust, ambiguous model IDs and
empty task capability requirements are covered by the simulated host seam.
Newer provider refreshes supersede older ones. No provider request is made.
An isolated Stable VS Code 1.131.0 extension-development host loaded the
rebuilt VSIX contents and the real converter with synthetic data. Keyboard
input selected a model and task, reached the capability picker and cancelled;
focus returned to the Agents tree. A prior host run also selected a capability
before cancelling. The picker now says to leave the selection empty for none;
a regression failed on the previous ambiguous wording and the 97-test
dashboard suite passed after correction. Clipboard completion, a normal
installed-VSIX picker, screen-reader use and full accessibility qualification
remain unverified. An Insiders host had been blocked by the shared update
mutex, and no unrelated editor process was stopped.
This slice does not satisfy provider-aware dispatch or actual concurrency.
The dashboard suite passed 97 tests and its syntax checks passed; the two
packaging tests and both VSIX builds passed. The earlier full Python suite
result was recovered and confirmed as 873 passing tests. Plan validation is
structural only, and the 105-file bundle manifest verifies. Repository-wide
validation remains blocked by an em dash in the unrelated untracked
`docs/prds/sdlc-command-center.md`, which was not modified.

The next M3 slice adds an opt-in, read-only capability-constrained batch
preview using the existing versioned routing constraints. It binds the
constraints digest, requires declarations for every batch task and attempt
model, reports the registry identities when supplied, and blocks proposals
whose selected model lacks declared capabilities. Declarations remain
unverified; matching them does not establish provider qualification or
dispatch eligibility. Existing previews and approval digests are unchanged.
The existing manager remains authoritative and the batch remains serial.
Focused Python checks passed 112 tests, including malformed and incompatible
declarations, retry model selection, wave grouping and the fixed runtime CLI
boundary. A later scheduler and routing rerun passed 61 tests; the full Python
suite passed 878 tests. The runtime suite passed 82 tests; two packaging tests
and both VSIX builds passed. The 105-file bundle manifest verifies with
SHA-256 `70e4d74c2681dc19d6c7b535c868d501d346c781f2b56ae27abc90cda7440378`.
This is a proposal, not enforcement of provider capability at dispatch.

The runtime now exposes a separate command to preview an explicitly selected
local `batch` and `capabilities` JSON object. The strict Python parser receives
the original UTF-8 input, including duplicate keys, and the report labels its
constraints unverified and not enforced at dispatch. The command does not
discover providers, approve or dispatch. A focused test failed before command
registration and then passed against a real disposable manager, including
duplicate keys, invalid UTF-8, lost trust, cancellation, and version-2
provider identities. Runtime regression passed 83 tests and syntax checks;
two packaging tests passed and the runtime VSIX was rebuilt. A normal
installed Stable VS Code 1.131.0 host with a disposable project used keyboard
input to open the command and select the input, then showed the missing
`tool-use` declaration and unverified, serial-only limits in a custom dialog.
Closing it left no batch approval or runtime record. This does not qualify
screen-reader behavior, native OS dialogs, or actual capability enforcement.
The normal host used isolated profile directories but also opened the
editor's shared application storage; it was not fully hermetic.

For AC-4 and AC-5, the finite-batch consent now displays each selected model's
declared vendor, family and version. The IDE rechecks those declarations
after consent and before each attempt, stopping if the chosen ID is missing,
ambiguous or changed. Two regressions failed before the change: a batch could
be approved after inventory drift during consent, and independently approved
parallel projects could invoke stale model objects. Review also found
uncancellable discovery and a two-project startup race; further regressions
failed before the fixes. Post-consent discovery is now locally cancellable,
and initial dispatchable attempts share one fresh inventory snapshot before
either project starts. The runtime suite passed 91 tests and syntax checks,
including paused-peer, delayed drift and cancelled discovery cases; two
packaging tests passed and the runtime VSIX was rebuilt. A focused independent
review found no remaining significant issues in this slice.
These are local snapshot checks, not a durable provider binding, capability
enforcement, or proof of effective routing. An already recorded approval
remains recorded if a later check fails; subsequent failure can occur after
the other project starts. The changed consent dialog and progress flow have
not been requalified in a rendered host or with assistive technology.

The Agents view also labels provider qualification as a declaration rather
than independent evidence. A focused accessibility-label regression failed
before the correction and passed afterward; 89 dashboard tests and syntax
checks passed. An isolated Windows Insiders 1.148.0 extension-development
host loaded the rebuilt dashboard VSIX and checked synthetic model and agent
labels with zero provider calls. Existing sticky-tree and screen-reader
limitations remain open.

## Approved M3 execution follow-on

The approved M3 task above authorized proposals, not same-project dispatch.
The approved PRD still requires the execution modes; neither artifact
supersedes that requirement. The maintainer approved continuing with this follow-on on 2026-11-20. That
approval authorizes implementation and qualification work, not enabling
parallel dispatch by default or claiming an unqualified mode is safe.

The current bounded runtime stores one project-wide
`bounded-runtime.json`, and each step verifies that its envelope matches that
single record. A second same-project worker would therefore overwrite or
conflict with the first even if the manager admitted it. Manager events and
the runtime file are also persisted separately. A concurrent design must
replace neither safety check with parallel calls to the existing serial
controller: it needs independently addressed durable attempt records and a
recovery protocol for partial manager/runtime writes, while retaining a
single project writer and refusing unknown work.

1. Keep version-1 batches and current sequential dispatch unchanged. An
   explicit version-2 batch selects `sequential` or `read-only-parallel`;
   sequential remains the default. The mode and an exact capability snapshot
   are covered by the batch approval digest. Read-only parallelism is fixed
   at two workers and is eligible only for a complete proposed wave with no
   ownership claims and only `read`/`search` actions. Declared provider
   capability, capacity, or cost never grants admission.
2. Record each admission in the existing manager-owned execution record
   under its project-wide writer. A strict new controller-event version
   binds batch, attempt, model, brief and per-attempt resource limits.
   The event projection is the durable reservation ledger, so concurrent
   processes cannot exceed the two-worker cap. Existing unresolved work in
   another execution remains a project-wide barrier. New event readers reject
   unknown versions; old records remain unchanged.
3. Give each reserved attempt its own bounded-runtime record, addressed by a
   digest of its execution, batch, task and attempt identity. Retain the
   existing single-runtime path for version-1 and serial work. Recovery
   cross-checks manager reservations and runtime records. Partial writes,
   missing records, abandoned reservations and unknown provider outcomes
   block dispatch and require explicit inspection; no lease timeout or
   automatic cleanup can release them.
4. Qualify read-only dispatch first, with only manager-authorized read/search
   tools, no mutable ownership and no automatic acceptance. The model never
   receives workspace access outside the host-controlled tool surface. A
   list of tool names alone is not an operating-system sandbox. Provider
   declarations do not qualify confinement (FR-6, FR-7, FR-16, AC-7, AC-16,
   AC-30).
5. Separately design isolated edits. Define the ownership and lifetime of
   distinct worktrees or another qualified boundary, how worker results bind
   to source and isolated revisions, and the explicit reviewed integration and
   rollback procedure. Do not automatically delete or overwrite user work.
   No edit dispatch is allowed until filesystem and interruption behavior are
   qualified on supported Windows environments (FR-7, FR-10, FR-16, AC-7,
   AC-16, AC-29, AC-30).
6. Add deterministic red-before-green contract, race and recovery tests:
   admission by competing processes; a third worker denied; stale approvals;
   conflicting paths; pause and cancellation; failed, interrupted and unknown
   workers; aggregate budget exhaustion; and independent acceptance. Measure
   repeated one- and two-worker synthetic workloads, resource use and
   correctness under contention; do not present synthetic timings as user
   savings. Qualify the actual Windows isolation and host interaction before
   advertising a mode (FR-6, FR-7, FR-9, FR-10, FR-11, FR-16, FR-20,
   AC-6, AC-7, AC-9, AC-10, AC-11, AC-16, AC-20, AC-28, AC-29, AC-30,
   AC-31).

Alternatives rejected are parallel calls to the existing serial controller,
shared-worktree concurrent edits, time-based reservation expiry, automatic
worktree cleanup, a second manager authority, and treating provider claims as
qualification. The additive manager-event version and fail-closed old-reader
behavior are intentional compatibility constraints; there is no rewrite or
backfill of existing records. Reverting code after a version-6 event is
persisted is not a supported rollback: restore the compatible updated build
and inspect the unresolved reservation before proceeding. No edit dispatch
will be exposed until Windows isolation and recovery qualification passes.
This approval does not choose an external provider or authorize additional
telemetry.

### Same-execution read-only dispatch progress

The opt-in version-2 read-only path now dispatches a complete approved group
in manager-reserved waves. A real-manager, synthetic-model extension-path
test starts two workers concurrently, drains a third task serially, records
all three as reported without accepting them, and confirms that accounted
attempts release their reservations. It does not invoke a real provider or
qualify a rendered VS Code host.

Runtime metadata writes for these attempts wait up to 12 seconds for the
existing project writer. The bound stays below the bridge process timeout;
lock acquisition retries without reading or deleting the lock, so abandoned
locks remain fail-closed. Manager replay permits a later wave to proceed past
reported peers only when their exact batch identity is already accounted and
they belong to the same approved parallel group. Running, blocked,
unaccounted, or differently bound peers remain barriers.

The prior end-to-end regression exposed two defects before the fix: the
scheduler treated completed-but-unaccepted peers as a group blocker, and
manager replay rejected the serial tail after those peers were reported.
The focused runtime integration then passed. The full runtime suite passed
92 tests, the runtime syntax check passed, 208 focused Python regressions
passed, changed Python modules compiled, and `git diff --check` passed.

An interrupted wave is now offered for explicit resume only when every
reservation exactly matches the current approved wave, no task-start event
exists, and no per-attempt runtime record exists. The user must confirm the
exact wave; declining writes no start and leaves reservations unchanged.
Started, active, mismatched, or otherwise ambiguous reservations remain
blocked. A real-manager extension-path regression interrupted both attempts
after reservation but before start, declined once, then explicitly resumed;
it verified no early provider call, at most two concurrent calls, a serial
third task, reported-but-unaccepted outcomes, and complete reservation
release. Focused Python manager/orchestration tests passed.

For FR-10 and AC-10, `manage_controls.py inspect-parallel` now produces a
strict version-1 read-only diagnostic for each outstanding reservation. It
binds the current execution and runtime-store digests, refuses an active or
changing manager writer, reports manager task state and runtime
presence/state, and compares available start markers and reserved model
identity. A missing runtime before manager start is reported as
`unstarted-no-runtime`; started work stays `started-unknown`; manager-state
conflicts and invalid or mismatched runtime state are identified without
repair. Started attempts whose manager state is blocked are reported as
`manager-blocked`, without implying that the provider stopped. The report
always sets `dispatch: false`; only the separate exact-wave confirmation path
can revalidate an unstarted reservation. Red-before-green orchestration tests
cover pre-start, active, mismatched and malformed runtime states, manager
drift and blocked classification, report digest/shape, unchanged
manager/runtime files, and the actual CLI response. The existing
reconciliation output and persisted manager/runtime contracts remain
unchanged.

The recovery slice passed 78 orchestration/control tests, 35 qualification
and public-release tests, the 882-test Python suite, and both package-staging
tests. The 882-test run required Git for Windows Bash at the front of `PATH`;
without it, three installer tests selected the Windows Bash shim and failed.
The qualification manifest now covers 109 bundle files with digest
`581c17d74fd622a6e7342bb8a4551855a743c4a2ade823844b4120dc9949111d`.
Both VSIX packages were built in a temporary location and the new diagnostic
schema was verified byte-for-byte in each archive.

The isolated-edit design is accepted for implementation and qualification in
[`docs/adr/isolated-parallel-edit-workspaces.md`](../adr/isolated-parallel-edit-workspaces.md);
the delegated choice selects the conservative design and does not authorize
edit dispatch before qualification. Terminal reconciliation for started or
mismatched manager/runtime state, Windows filesystem qualification, effective
provider-aware dispatch, rendered-host accessibility, and final independent
review remain open. No default-on dispatch, provider selection, publication,
or release is authorized.

### Isolated-edit integration hardening

The implementation now binds each integrated result to the complete captured
tree, including blob object IDs, and rejects unreported primary-root changes.
Sequential disjoint integrations use the prior recorded integration tree as
their base. Acceptance revalidates the accepted task's changed paths so a
later disjoint peer integration does not invalidate it.

Duplicate integration is rejected before a second event is appended: the
first integration consumes its reservation, and the reducer also rejects a
second integration for the same attempt. Windows regressions cover competing
reservations, interruption recovery, exact source/result binding, unreported
files, changed-path drift during capture, peer integrations, and duplicate
integration.

The full Python suite passed 916 tests on Windows with Git for Windows Bash
on `PATH`. Package staging passed two tests, `git diff --check` passed, plan
validation passed, and the qualification manifest verifies at release 1.2.0
with SHA-256
`309d388183a0368c5cf422b2cf332c775d1880f553d874a7d4edd2a6d488a29a`.
Repository validation remains blocked by an em dash in the unrelated,
untracked `docs/prds/sdlc-command-center.md`; that file was not changed.

The `m3-isolated-edit` implementation is complete. `m3-concurrency-qualification`
is still open. Repeated local concurrency and process-tree resource evidence
is now recorded below, but the native sticky-tree accessibility finding and
missing assistive-input evidence still block qualification and isolated-edit
dispatch. The overall PRD remains incomplete.

### 2026-11-20 continuation evidence

The current M4 routing and accepted-task reporting slices were reverified:
`python -B -m unittest tests.test_execution_routing tests.test_execution_insights
-q` passed 50 tests; the dashboard suite passed 104 tests and its syntax check
passed; standalone package staging passed 2 tests. This verifies the
implemented offline proposal explanation and read-only accepted-task reports,
not provider quality or billing. Unknown billing remains unknown and no
comparative provider claims are made.

M4 offline routing and accepted-task reports are implemented. The current
routing, insights and telemetry tests pass 70/70, but M4 remains open because
there are no qualified provider observations and the PRD's persistent-
measurement approval decision remains unresolved. No provider was invoked or
telemetry enabled. M3 concurrency qualification also remains open. On 2026-11-20,
an isolated installed Stable VS Code 1.131.0 host reproduced the native
sticky-tree accessibility violation in the expanded Command Center; the
collapsed comparison passed but is not a fix. That host run started no
workers or providers.

The earlier focused Windows runtime command
`node --test --test-reporter spec packages\sdlc-runtime\test\parallel.test.js
packages\sdlc-runtime\test\readonly-batch.test.js` passed 23 tests. The
updated `node --test --test-reporter spec
packages\sdlc-runtime\test\parallel.test.js` run passed 25 tests, including
three two-worker trials and three matched one-worker controls. Each trial
used two independent manager fixtures, one attempt per manager, and a 200 ms
synthetic adapter delay. Parallel trials reached two concurrent adapters;
the serial controls reached one. All retained distinct, unaccepted results.
Parallel adapter-interval unions were 380-397 ms (median 384 ms), versus
630-651 ms (median 635 ms) for serial controls. Whole-command times were
5.13-5.75 seconds (median 5.60) and 7.62-7.67 seconds (median 7.66),
respectively, but the command paths include different consent and manager
operations and are not user-savings evidence. Node heap deltas and Node-only
CPU were recorded in that test run; Python child processes and OS-level
process memory were not profiled in that run. The adapters were local
synthetic seams, not external provider requests.
The full runtime package suite subsequently passed 95 tests.

The separate `python -B -m unittest tests.test_execution_orchestration
tests.test_execution_workspaces -q` run passed 71 tests in 297.195 seconds.
These results exercise two-worker behavior, a matched serial control,
cancellation, pause and recovery, but do not constitute full resource
qualification or user-savings/capacity evidence.

A local Windows process-tree profile ran each of the three parallel and three
serial synthetic cases separately. It sampled the Node test runner and
observed descendants through `Win32_Process` parent IDs and `Get-Process`.
The 11-17 observations per 6.06-9.32 second run were about 0.5 seconds apart.
Parallel runs had up to 6 observed processes, sampled peak aggregate working
sets of 153.7-159.4 MiB (median 154.2 MiB), sampled peak private bytes of
118.0-124.5 MiB (median 118.5 MiB), and observed process-tree CPU of
1.672-4.234 seconds (median 3.531 seconds). Serial runs had up to 4 observed
processes, sampled peak aggregate working sets of 118.4-120.0 MiB (median
119.0 MiB), sampled peak private bytes of 99.5-100.6 MiB (median 99.7 MiB),
and observed process-tree CPU of 2.375-2.594 seconds (median 2.438 seconds).
These local, instrumented samples can miss short-lived descendants and peaks
between observations. They are not provider resource, capacity, or
user-savings evidence.

The process profile is now supplemented by the Windows Job Object evidence
below, which accounts for the complete isolated test process tree without
periodic sampling. M3 remains open because of the native sticky-tree
accessibility finding and missing screen-reader evidence. M5 and dispatch
remain blocked by the open qualification gates.

On Windows 11 Pro build 26300 with Node v24.19.0, three Job Object profile
runs per mode each executed three matched cases in `test/parallel.test.js`.
Each case used two independent manager fixtures and a 200 ms synthetic
adapter delay. Parallel runs reached two concurrent adapters; serial runs
reached one. Across nine cases per mode, synthetic adapter-interval unions
were 368-419 ms (median 402 ms) for parallel and 651-1106 ms (median 738 ms)
for serial. Per-case elapsed times were 5.083-5.871 seconds (median 5.204)
and 7.898-12.553 seconds (median 9.727), respectively. These synthetic
timings do not establish user savings or provider latency.

Across each three-case process group, aggregate descendant CPU was
25.547-28.516 seconds (median 26.266) for parallel and 25.094-28.328 seconds
(median 27.141) for serial. Peak Job Object memory was 186.2-188.1 MiB
(median 186.3) and 170.2-172.1 MiB (median 171.0), respectively. The
largest individual process used 59.5-60.6 MiB (median 59.7) and 58.9-60.2
MiB (median 59.1). Each group created 139 test and helper processes. These
are local test-job measurements, not provider resource, capacity, or
production evidence.

The runtime suite initially failed one real stop-lock contention case while
the M4 Python suite was running concurrently. The isolated case passed, then
the sequential full runtime suite passed 95/95. No product code changed.

### 2026-11-22 milestone disposition

The maintainer delegated the remaining M3 and M4 choices. The conservative
options were taken:

- M3 accessibility: the expanded native TreeView sticky-container
  `aria-required-children` violation is accepted as a VS Code platform
  limitation, to be reported upstream. No webview migration or global
  sticky-scroll setting change was made.
- M3 assistive input: automated and keyboard evidence is retained; no
  screen-reader run was performed. This is a recorded gap, not a pass.
- M3 isolated-edit dispatch: remains disabled until its own Windows
  isolation, recovery, and real host qualification gates pass.
- M4 provider observations: none were collected. The provider budget is zero
  and no provider was invoked.
- M4 persistent measurement: not approved. Reports remain offline and
  read-only, and telemetry remains disabled.

`m3-concurrency-qualification` and `m4-routing-and-measurement` are closed
with these documented limitations. M4 is not provider-qualified: routing
proposals stay inactive and make no quality, latency, or savings claims.
Reopening either gate requires an explicit provider budget, a measurement
consent and retention decision, screen-reader evidence, or a real host for
isolated-edit qualification. M5 must carry these limitations forward.

The real stop-lock contention test in `packages/sdlc-runtime/test/driver.test.js`
previously released its test-held writer lock on a fixed 800 ms timer. Under
the additional parallel runtime tests, the first stop could start after the
release, so contention was intermittently unobserved. The test now releases the
lock only after a busy stop is observed. Three consecutive full runtime suite
runs then passed 95/95; the unchanged `main` suite passed 68/68 twice.
