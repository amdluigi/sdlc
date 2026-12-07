---
type: prd
id: vscode-agent-orchestration
status: approved
version: 2
---

# Product requirements: VS Code Agent Orchestration

## Status and relationship to existing product

Version 1 was authored for M0 discovery and approved on 2026-11-19. Version 2
was approved on 2026-11-20 and adds automatic Command Center attachment
initiated by the SDLC skill during a Copilot session. It does not
replace or amend the approved
[staged execution orchestration PRD](staged-execution-orchestration.md),
version 3. That PRD's project-level planning, reusable specialist context,
ownership safeguards, and Gantt experience have shipped. This proposal covers
the broader provider-independent registry and adaptive execution capability
described here. The version-1 implementation plan was approved separately.
Version 2 requires renewed approval and plan reconciliation before further
implementation.

## Problem and context

Developers using multiple AI models and coding agents manage provider
capabilities, execution, workflow state, cost evidence, and results through
fragmented interfaces. The existing SDLC product already provides a
conservative control plane, execution manager, native VS Code runtime, model
routing proposals, and optional dashboard. It does not provide a general
provider registry or adaptive same-project scheduler.

The proposed feature must extend those existing foundations. It must not
recreate workflow authority, approvals, execution history, or independent
acceptance.

The current Command Center requires a manual launch and explicit
project/execution selection. That leaves an active SDLC conversation
disconnected from its interface and cannot show an attached session before
manager execution records exist. The skill should initiate attachment rather
than making the developer repeat startup actions.

## Target users and benefit

Individual software developers using VS Code. They should be able to inspect
available agent and model capabilities, prepare a finite SDLC workflow, and
coordinate qualified providers through one session-attached, recoverable
interface while retaining explicit execution actions.

## Outcome

Provide a unified VS Code experience that coordinates qualified model and
agent providers through the existing SDLC control plane and execution manager,
with automatic session attachment, bounded adaptive scheduling, visible
provider status, and independently accepted results.

## Goals

- Preserve the existing SDLC control plane, execution manager, contracts,
  history, approvals, manager-backed inspection, and legacy commands.
- Automatically present the Command Center for a supported Copilot session
  invoking the SDLC skill and bind it to that session's current project.
- Separate inference-only model providers from autonomous agent execution
  providers.
- Discover provider availability and declared capabilities without granting
  execution permissions.
- Propose capability-aware assignments and dependency-aware scheduling.
- Keep sequential execution as the default. Permit parallel read-only work
  only when policy allows it, and parallel edits only with qualified isolation.
- Make provider identity, execution status, unknown outcomes, and missing
  usage or billing information visible.
- Keep local execution usable without cloud services or provider substitution.

## Non-goals

- Rewriting the SDLC lifecycle or replacing the existing execution manager.
  The skill's new session-attachment startup responsibility is in scope.
- A second scheduler, persistence system, approval authority, or acceptance
  path.
- Unrestricted parallel editing, automatic result acceptance, or silent
  provider substitution.
- Mandatory cloud services, automatic telemetry, automatic deployment, or
  release.
- Undocumented extension APIs or arbitrary shell execution.
- Future IDE, desktop, team, or enterprise distribution channels.
- Claiming measured model quality, cost savings, or provider capability based
  only on declared metadata.
- Observing unrelated Copilot conversations or inferring session activity
  from process scans or chat transcripts.

## User scenarios

1. A supported active Copilot session invokes the SDLC skill. The skill
   initiates automatic Command Center attachment to the current project
   without a manual launch or project/execution picker on the normal bound
   path. The developer can inspect state without starting execution.
2. A developer explicitly approves a finite plan. The manager remains the
   sole authority for state transitions, dispatch controls, and acceptance.
3. A read-only task may run alongside independent work only when its required
   capabilities and concurrency policy are satisfied.
4. An edit task is blocked if another active task owns a conflicting resource
   or if qualified isolation is absent.
5. A provider failure, cancellation request, or unknown result is shown as
   unresolved and cannot cause automatic duplicate dispatch.
6. Missing provider billing or model identity is shown as unknown rather than
   estimated or inferred.
7. After interruption, the developer inspects manager history and explicitly
   resumes only when the recorded state permits it.
8. Before a manager execution exists, the Command Center shows the attached
   SDLC session and project with a no-execution-yet state. Once the existing
   workflow supplies an exact manager execution, the interface follows it
   without asking the developer to reselect it.
9. Repeated skill entry does not repeatedly steal focus or create duplicate
   attachment work. A missing host integration or invalid workspace is
   explicit rather than presented as successful attachment.

## Functional requirements

- **FR-1**: Provide a unified VS Code Command Center with views for
  requirements, agents, workflow, execution, timeline, history, and monitoring.
- **FR-2**: Preserve the existing SDLC Core, execution manager, and contracts.
- **FR-3**: Support separate model-provider and agent-provider abstractions.
- **FR-4**: Discover provider availability and declared capabilities.
- **FR-5**: Route tasks according to requirements and explicitly approved policy.
- **FR-6**: Support adaptive, dependency-aware execution proposals.
- **FR-7**: Enforce workspace, file, and resource ownership isolation.
- **FR-8**: Expose agent status, lifecycle events, and execution history.
- **FR-9**: Provide bounded execution and transparent accounting.
- **FR-10**: Support safe recovery after interruption.
- **FR-11**: Preserve approval and independent acceptance authority.
- **FR-12**: Support local-first execution and optional cloud integrations.
- **FR-13**: Provide provider qualification and automated contract tests.
- **FR-14**: Keep the extension independently distributable.
- **FR-15**: Provide one visible registry for agents and models.
- **FR-16**: Support sequential, adaptive read-only, and isolated parallel
  execution modes.
- **FR-17**: Provide capability-aware model and provider selection.
- **FR-18**: Measure delivery quality and cost per independently accepted task
  only where authoritative evidence exists.
- **FR-19**: Provide an extensible provider integration mechanism.
- **FR-20**: Provide accessible developer interfaces and transparent
  execution monitoring.
- **FR-21**: The SDLC skill initiates automatic Command Center attachment
  when invoked in a supported active Copilot session, bound to the current
  validated session/project without manual developer activation.

## Acceptance criteria

- **AC-1** (`FR-1`): The Command Center exposes agents with provider, model,
  capabilities, availability, task, and status; workflow tasks with
  dependencies, blockers, approvals, and acceptance state; a timeline with
  planned and recorded intervals; history; and available usage/cost data.
  Opening it never starts execution.
- **AC-2** (`FR-2`): Existing manager authority, contracts, history, approvals,
  acceptance, and legacy commands remain compatible and pass regression tests.
- **AC-3** (`FR-3`): Contract tests distinguish inference requests from
  autonomous agent sessions and reject using one provider kind as the other.
- **AC-4** (`FR-4`): Discovery reports unavailable and unknown states
  explicitly; discovery alone grants no permission or qualification.
- **AC-5** (`FR-5`): Routing obeys task requirements and approved policy;
  unsupported or unavailable choices block without substitution.
- **AC-6** (`FR-6`): Scheduling decisions include eligibility, prerequisites,
  ownership, resource limits, approval state, and explicit reason codes.
- **AC-7** (`FR-7`): Conflicting edits are blocked; parallel edits require a
  qualified isolation boundary and disjoint ownership.
- **AC-8** (`FR-8`): Provider events and manager state are inspectable and
  attributable without rewriting prior execution history.
- **AC-9** (`FR-9`): Every configured execution bound is enforced; missing
  usage and cost remain unknown, not zero or estimates presented as fact.
- **AC-10** (`FR-10`): Restart inspection preserves unresolved outcomes and
  never redispatches unknown work automatically.
- **AC-11** (`FR-11`): Workers cannot approve plans, change policy, or accept
  their own results; acceptance remains an independent manager judgment.
- **AC-12** (`FR-12`): The system runs without mandatory cloud APIs and makes
  every optional remote dependency explicit.
- **AC-13** (`FR-13`): Each adapter has positive and negative contract tests
  for capability claims, malformed events, failures, cancellation, and unknown
  billing.
- **AC-14** (`FR-14`): The extension can be packaged without requiring a
  separate service or undocumented host internals.
- **AC-15** (`FR-15`): A developer can inspect model and agent identities,
  capabilities, availability, and qualification state in one registry view.
- **AC-16** (`FR-16`): Sequential mode is the default; read-only parallelism
  and isolated editing are independently policy-gated and bounded to at most
  two project workers initially.
- **AC-17** (`FR-17`): Selection explains suitability and policy constraints;
  declared capacity is not represented as measured quality.
- **AC-18** (`FR-18`): Quality and cost-per-accepted-task reports include
  evidence provenance and omit comparative claims without comparable data.
- **AC-19** (`FR-19`): A new adapter can pass an adapter contract suite without
  changes to SDLC workflow semantics or manager authority.
- **AC-20** (`FR-20`): Views support keyboard access, accessible names,
  safe rendering, empty/error states, and explicit execution actions.
- **AC-21** (`FR-2`): Existing behavior and persisted versioned records remain
  readable without silent downgrade or loss. (NFR-1)
- **AC-22** (`FR-14`): No runtime dependency is added without an explicitly
  reviewed design and qualification. (NFR-2)
- **AC-23** (`FR-4`, `FR-13`): Malformed provider records, duplicate
  identities, and unsupported versions fail closed. (NFR-3)
- **AC-24** (`FR-3`, `FR-19`): Provider and manager-facing contract changes
  have explicit versions and compatibility behavior. (NFR-4)
- **AC-25** (`FR-6`): Identical scheduling inputs produce the same ordered
  decisions and reason codes. (NFR-5)
- **AC-26** (`FR-12`): Core workflow and manager operation work without a
  mandatory cloud service. (NFR-6)
- **AC-27** (`FR-12`): Provider credentials use host-approved secret storage
  and never appear in prompts or execution history. (NFR-7)
- **AC-28** (`FR-9`): Configured task, concurrency, and resource limits are
  enforced before dispatch. (NFR-8)
- **AC-29** (`FR-10`): Interrupted work is reconciled from manager history;
  unknown work is never silently restarted. (NFR-9)
- **AC-30** (`FR-7`, `FR-10`): Filesystem isolation and interruption
  behavior are qualified on supported Windows environments. (NFR-10)
- **AC-31** (`FR-20`): All primary navigation and consequential actions are
  keyboard-operable and expose accessible labels and status. (NFR-11)
- **AC-32** (`FR-13`): Provider, routing, scheduling, and recovery contracts
  can be tested independently with deterministic fixtures. (NFR-12)
- **AC-33** (`FR-21`, `FR-1`): With the integration installed and available,
  skill entry in a supported active Copilot session automatically presents
  the Command Center and attaches the host-bound trusted local project.
  No palette command or project/execution picker is required on that path.
- **AC-34** (`FR-21`, `FR-2`, `FR-11`): Attachment works before manager
  execution records exist and shows the session/project with a
  no-execution-yet state. When the existing SDLC workflow supplies an exact
  manager execution, its current state appears automatically. Attachment
  neither fabricates workflow progress nor creates durable manager records.
- **AC-35** (`FR-21`, `FR-20`): Repeated skill entry in the same session is
  idempotent, creates no duplicate background work, and does not repeatedly
  move keyboard focus. Hiding the view is respected for that session; a new
  session can initiate its own attachment.
- **AC-36** (`FR-21`, `FR-12`, `FR-13`): Missing extension, unavailable or
  disabled host tool, unsupported host, untrusted/non-local project, or
  ambiguous session/project context produces an explicit unavailable or
  blocked state, never false attachment success. No automatic installation,
  first-workspace-root fallback, or undocumented host API is used. Core SDLC
  remains usable without claiming that the interface attached.
- **AC-37** (`FR-21`, `FR-7`, `FR-10`): Validated session/project changes,
  confirmed detachment, trust loss, or workspace removal clear prior
  attachment data and stop its background reads. Stale or overlapping
  attachment requests cannot display another session's data. UI detachment
  does not cancel workers, rewrite history, or infer unobserved session end.
- **AC-38** (`FR-21`, `FR-11`, `FR-18`): Automatic attachment does not call
  model/agent providers, dispatch workers, grant approvals, accept results,
  change policy, enable telemetry, persist chat content, or scan unrelated
  projects. Project authority comes from the open trusted workspace folder
  that contains the request, not from caller-supplied identifiers; the
  session ID is only an opaque correlation label.

## Non-functional requirements

- **NFR-1:** Preserve backward compatibility.
- **NFR-2:** Avoid unnecessary external dependencies.
- **NFR-3:** Maintain strict input validation.
- **NFR-4:** Use versioned contracts.
- **NFR-5:** Use deterministic execution wherever possible.
- **NFR-6:** Support local execution without mandatory cloud services.
- **NFR-7:** Keep provider credentials secure.
- **NFR-8:** Maintain bounded resource usage.
- **NFR-9:** Ensure safe interruption and recovery.
- **NFR-10:** Preserve Windows compatibility.
- **NFR-11:** Maintain accessibility.
- **NFR-12:** Maintain testability of individual architectural components.

## Data, permissions, privacy, and security

Treat providers, agents, workspace content, and provider output as untrusted.
Provider output is data, never authority. Provider discovery does not grant
workspace access. Credentials must remain in host-approved secret storage and
must not enter plans, prompts, logs, or execution records.

Bind consequential approvals to the exact plan, policy, task, and execution
digests. Keep the existing manager as sole writer and independent acceptance
authority. Use restrictive webview CSP, local scripts only, strict message
schemas, and safe rendering if a webview is approved. No telemetry is
collected without separate explicit consent.

Session attachment uses only minimal in-memory session/project metadata and
existing manager-backed display state. It does not copy prompts, transcripts,
credentials, or private instructions into the dashboard or manager store.
Loss of host/workspace authority invalidates the attachment independently of
durable manager history.

## Constraints and dependencies

- The existing manager remains authoritative for execution state, approvals,
  event history, ownership, and acceptance.
- The runtime remains provider-independent; adapters declare verified
  capabilities rather than promising universal parity.
- The runtime and optional dashboard remain independently usable.
- VS Code's native Language Model API is the first model integration. Other
  integrations remain optional and require explicit qualification.
- The current public repository standard favors Python standard-library
  helpers and host APIs with built-in dependencies. New runtime dependencies
  require a separate reviewed decision.
- Preserve Windows behavior and existing execution records. Evolve contracts
  additively and version each independently.
- No live provider, billing, remote cancellation, or model-quality claim is
  accepted without direct evidence.
- Automatic attachment uses a versioned, project-local request written by a
  bundled standard-library helper under the project's own `.git` directory.
  The extension reads it only from open, trusted, local workspace folders, so
  project authority comes from the workspace that contains the request, never
  from a caller-supplied path. The session ID is an opaque correlation label
  for idempotence and display, not an authority. Gitfile worktrees and
  non-Git projects report an explicit unsupported state. Native VS Code
  Copilot and Copilot SDK hosts must be qualified separately.
- Preserve existing manual inspection commands for compatibility and
  recovery, but do not require them for normal supported session attachment.

## Success measures

The primary economic measure is cost per independently accepted task, only
when provider-reported cost and acceptance evidence are both available and
comparable. Secondary measures are time per accepted task, acceptance rate,
rework, retries, human intervention, provider failure, and recovery success.
Unknown values remain unknown. Synthetic tests are not production savings
evidence.

For automatic attachment, AC-33 through AC-38 define success through observable
startup, binding, focus, lifecycle, and authority checks. No new persistent
measurement is needed to prove these behaviors.

## Open decisions

Automatic activation covers Copilot sessions in which the SDLC skill runs,
not every unrelated Copilot session. The maintainer assigned the
responsibility to the SDLC skill, which defines that scope.

| Decision | Owner | Blocks approval | Resolution |
|---|---|---|---|
| Separate-feature boundary | Maintainer | no | Resolved: this PRD is separate from, and does not supersede, staged-execution-orchestration v3. |
| Automatic activation scope | Maintainer | no | Resolved 2026-11-20: Copilot sessions in which the SDLC skill runs, initiated by the skill. |
| Qualify session attachment host support | Maintainer | no | Required before attachment support claims: verify native VS Code and Copilot SDK integrations independently. |
| Select the first external adapter, if any, after native API qualification | Maintainer | no | Deferred to M2 external adapter selection. |
| Define exact provider qualification evidence and host support matrix | Maintainer | no | Required before provider qualification claims. |
| Approve any persistent usage or quality measurement beyond existing consent | Maintainer | no | Deferred to M4 measurement; automatic UI attachment does not enable it. |

## Requirement revision history

- Version 1 was explicitly approved by the maintainer in the conversation on
  2026-11-19, with its implementation plan separately approved that day.
- Version 2 responds to the 2026-11-20 request for skill-owned automatic
  Command Center activation. It adds FR-21 and AC-33 through AC-38 and
  supersedes the manual-start scenario as the normal supported-session path.
  Existing FR-1 through FR-20 and AC-1 through AC-32 are retained.
- The maintainer explicitly directed this behavior on 2026-11-20 and assigned
  it to the SDLC skill; version 2 is approved on that basis. The
  implementation plan was reconciled to version 2. External-provider
  selection remains open; publication and release are not authorized.

## Approval

- Status: Approved
- Approver: Maintainer
- Evidence: Explicit conversation direction on 2026-11-20 that the SDLC skill must activate the Command Center automatically during an active Copilot session, following the approved version 1.
- Approved version: 2
