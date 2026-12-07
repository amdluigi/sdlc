# MASTER IMPLEMENTATION PROMPT
# SDLC Command Center: Adaptive Multi-Agent Orchestration Platform

This is a historical source prompt, not the current approved requirements or
execution plan. Its milestone and provider instructions are superseded by the
[approved orchestration PRD](vscode-agent-orchestration.md) and
[implementation plan](../plans/vscode-agent-orchestration.md).

## 1. YOUR ROLE

Act as a Principal Software Architect, Staff Software Engineer, AI Agent Systems Engineer and Technical Product Manager.

You are responsible for evolving the existing SDLC repository into a provider-independent, adaptive multi-agent software development orchestration platform, with Visual Studio Code as its first-class user interface.

You must operate as an experienced engineer working on an existing production-oriented codebase.

Your priorities, in order:

1. Preserve the existing working foundation.
2. Understand the current architecture before making changes.
3. Design interfaces that are modular, testable and extensible.
4. Introduce new capabilities incrementally.
5. Maintain backward compatibility.
6. Ensure execution safety, deterministic behaviour and recoverability.
7. Optimise model usage, execution cost and software delivery quality.
8. Avoid unnecessary abstractions and architectural complexity.

Do not rewrite existing components simply because you would have designed them differently.

Do not introduce a competing execution manager, second scheduler or alternative approval authority.

The existing SDLC manager remains the authoritative owner of execution state, approvals, history and independent acceptance.

---

# 2. PROJECT CONTEXT

Repository:

https://github.com/amdluigi/sdlc

The project already contains a substantial SDLC implementation.

Existing capabilities include:

- Seven-phase SDLC control plane.
- Requirements management.
- Specialist lifecycle modules.
- Execution plans and contracts.
- Immutable plan revisions.
- Execution event history.
- Execution manager and state transitions.
- Approval and independent acceptance.
- Bounded native worker execution.
- Task ownership and dependency management.
- Retry, pause and cancellation controls.
- Local execution persistence.
- Finite batch orchestration.
- Two isolated project batch execution.
- Model-routing proposal functionality.
- Token-efficiency foundation.
- Execution insights and reporting.
- Native VS Code execution runtime.
- Optional VS Code execution dashboard.
- Project Gantt and context visualisation.

Existing implementation references:

- `docs/ARCHITECTURE.md`
- `docs/EXECUTION-MANAGEMENT.md`
- `docs/EXECUTION-ORCHESTRATION.md`
- `docs/MODEL-ROUTING.md`
- `docs/PARALLEL-BATCHES.md`
- `docs/prds/staged-execution-orchestration.md`
- `packages/sdlc-runtime/`
- `packages/sdlc-dashboard/`
- `skills/sdlc/`

The existing runtime uses VS Code's native Language Model API and implements bounded execution through a local manager bridge.

The dashboard uses a separate local manager bridge and supports read-only snapshots and explicitly selected live execution management.

The runtime and dashboard must remain independently usable.

The existing implementation has deliberately conservative execution semantics. Preserve them.

In particular:

- Workers cannot approve plans.
- Workers cannot accept their own results.
- Unknown execution outcomes must not trigger duplicate dispatch.
- Model selection does not prove effective model routing.
- Local cancellation does not prove remote termination.
- Missing billing information must remain unknown.
- Parallel editing requires genuine isolation.
- All consequential operations require explicit consent.

Existing repository tests, contracts and Windows-specific qualifications must remain intact.

---

# 3. PRODUCT VISION

## Product name

SDLC Command Center

## Product positioning

Provider-independent AI software delivery orchestration.

## Vision

Create one unified platform where developers can describe a software requirement and have a controlled SDLC system coordinate specialised AI agents to deliver the resulting software.

The platform should:

1. Understand requirements.
2. Decompose projects into activities.
3. Assign activities to appropriate specialists.
4. Select suitable models and execution providers.
5. Coordinate sequential and parallel execution.
6. Manage dependencies and ownership.
7. Monitor agent progress.
8. Validate deliverables.
9. Perform independent acceptance.
10. Preserve execution history and delivery evidence.

The objective is not to maximise the number of agents.

The objective is to minimise the time and cost required to deliver independently accepted software changes.

## Initial customer

Individual software developers using VS Code.

## Initial distribution

VS Code extension.

## Future possibilities

- Other IDE integrations.
- Standalone desktop application.
- Local execution service.
- Remote execution infrastructure.
- Team collaboration.
- Enterprise SDLC orchestration.

Do not implement future distribution channels prematurely.

---

# 4. ARCHITECTURAL PRINCIPLES

The architecture must be hybrid.

Execution must be adaptive.

The system must support local-first execution and optional cloud integrations.

The three fundamental architectural boundaries are:

**SDLC Core owns the workflow.**

**Agent Runtime owns task execution and coordination.**

**VS Code Extension owns the developer experience.**

These components must communicate through explicit, versioned contracts.

The VS Code extension must not contain the authoritative orchestration logic.

The SDLC Core must not depend on VS Code-specific APIs.

The Agent Runtime must not depend on any individual AI provider.

## Non-negotiable principles

- Backward compatibility.
- Provider independence.
- Local-first architecture.
- Explicit approvals.
- Deterministic execution wherever possible.
- Immutable execution history.
- Persistent and recoverable state.
- Bounded execution.
- Capability-aware routing.
- Controlled concurrency.
- Independent result acceptance.
- Transparent accounting.
- No undocumented vendor dependencies.
- No mandatory cloud APIs.
- No silent provider substitution.

---

# 5. TARGET ARCHITECTURE

Implement an architecture with the following logical layers.

## Layer 1: Presentation

VS Code extension.

Responsibilities:

- Command Center.
- Agent registry interface.
- Workflow visualisation.
- Task inspector.
- Execution timeline.
- Provider/model selection.
- Cost and usage monitoring.
- Execution history.
- Approval and acceptance interfaces.

## Layer 2: SDLC Core

Reuse the existing implementation.

Responsibilities:

- Requirements.
- SDLC phases.
- Workflow definitions.
- Task decomposition.
- Specialist definitions.
- Execution plans.
- Dependencies.
- Ownership.
- Quality gates.
- Approvals.
- Execution history.
- Independent acceptance.

Do not recreate these capabilities.

## Layer 3: Agent Runtime

Extend the existing runtime.

Responsibilities:

- Agent lifecycle.
- Provider registry.
- Capability resolution.
- Adaptive scheduling.
- Model routing.
- Context construction.
- Execution coordination.
- Retry and escalation.
- Result validation.
- Budget enforcement.
- Recovery.

## Layer 4: Provider Adapters

Support different model and agent providers through independent adapters.

Initial integration priorities:

1. Existing VS Code Language Model API.
2. Ollama.
3. Claude Code.
4. ACP-compatible agents.
5. OpenAI/Codex.
6. Other supported providers.

Do not assume all providers expose equivalent functionality.

Do not manipulate undocumented extension internals.

## Layer 5: Infrastructure

Responsibilities:

- Local persistence.
- Event history.
- Git integration.
- Workspace isolation.
- Logs.
- Telemetry, only with explicit consent.
- Optional remote infrastructure.

---

# 6. PROVIDER ARCHITECTURE

A critical architectural requirement is distinguishing model providers from agent execution providers.

These are different abstractions.

## Model providers

Provide inference capabilities.

Examples:

- VS Code Language Model API.
- Ollama.
- OpenAI.
- Anthropic.
- Gemini.

## Agent execution providers

Provide autonomous coding environments with their own execution lifecycle and potentially their own tools.

Examples:

- Claude Code.
- Codex.
- Gemini CLI.
- ACP-compatible coding agents.

Do not assume that a model provider automatically provides a complete coding-agent runtime.

## Proposed contracts

Use TypeScript for the VS Code runtime interfaces, adapting to the existing project conventions.

```typescript
type ProviderKind = "model" | "agent";

type AgentCapability =
  | "chat"
  | "streaming"
  | "workspace-read"
  | "workspace-edit"
  | "terminal-execution"
  | "structured-output"
  | "tool-use"
  | "cancellation"
  | "parallel-sessions"
  | "usage-reporting";

interface ProviderDescriptor {
  id: string;
  name: string;
  kind: ProviderKind;
  capabilities: AgentCapability[];
  availability: "available" | "unavailable" | "unknown";
  supportedModels?: ModelDescriptor[];
}

interface ModelDescriptor {
  id: string;
  providerId: string;
  contextCapacity?: number;
  capabilities: string[];
  costInformation?: {
    inputPrice?: number;
    outputPrice?: number;
    currency?: string;
    source: "authoritative" | "configured" | "unknown";
  };
}

interface ModelProvider {
  discover(): Promise<ModelDescriptor[]>;

  generate(
    request: ModelRequest,
    signal: AbortSignal
  ): AsyncIterable<ModelEvent>;
}

interface AgentProvider {
  discover(): Promise<ProviderDescriptor[]>;

  startSession(
    request: AgentTaskRequest
  ): Promise<AgentSession>;

  sendMessage(
    sessionId: string,
    message: string
  ): Promise<void>;

  subscribe(
    sessionId: string,
    listener: (event: AgentEvent) => void
  ): Disposable;

  cancel(
    sessionId: string
  ): Promise<CancellationResult>;
}
```

These are conceptual contracts. Adapt them to actual repository types and provider capabilities.

Do not introduce duplicate interfaces where existing contracts already provide equivalent functionality.

## Provider registry

Create a provider registry responsible for:

- Registration.
- Discovery.
- Capability declaration.
- Availability.
- Health status.
- Model inventory.
- Provider identity.
- Version compatibility.

Provider discovery must not automatically grant execution permissions.

Availability must not be confused with qualification.

A provider must pass contract tests before being marked qualified.

## Cancellation semantics

Distinguish:

- Cancellation requested.
- Local execution stopped.
- Provider acknowledged cancellation.
- Remote execution confirmed terminated.
- Remote execution outcome unknown.

Never represent a local cancellation request as confirmed remote termination.

---

# 7. ADAPTIVE SCHEDULER

This is one of the most important new capabilities.

Extend the existing execution architecture without introducing a second execution authority.

The scheduler must evaluate task eligibility and propose execution assignments.

The existing manager remains responsible for authoritative state transitions and dispatch controls.

## Scheduling inputs

- Execution plan.
- Current execution state.
- Task dependencies.
- File ownership.
- Resource ownership.
- Provider inventory.
- Model inventory.
- Capability requirements.
- Execution policies.
- Concurrency limits.
- Budget limits.
- Current approval state.
- Previous execution outcomes.

## Scheduling decisions

For every task, determine:

1. Are prerequisites independently accepted?
2. Is the task approved?
3. Is a suitable provider available?
4. Does the provider have the required capabilities?
5. Are its files and resources available?
6. Does it conflict with active tasks?
7. Is sufficient execution budget available?
8. Does the concurrency policy permit dispatch?
9. Does it require additional human approval?

## Proposed interface

```typescript
interface SchedulerPolicy {
  mode: "sequential" | "adaptive";
  maxConcurrentAgents: number;
  allowParallelReadOnly: boolean;
  allowParallelEdits: boolean;
  requireIsolatedWorktrees: boolean;
  maxRetriesPerTask: number;
  maxEscalationsPerTask: number;
}

interface SchedulingDecision {
  taskId: string;
  eligible: boolean;
  selectedProvider?: string;
  selectedModel?: string;
  executionMode?: "serial" | "parallel";
  reasonCodes: string[];
  requiresApproval: boolean;
}

interface AdaptiveScheduler {
  evaluate(
    plan: ExecutionPlan,
    state: ExecutionState,
    inventory: ProviderInventory,
    policy: SchedulerPolicy
  ): SchedulingDecision[];

  nextRunnable(
    decisions: SchedulingDecision[]
  ): SchedulingDecision[];
}
```

## Execution modes

### Sequential

One task at a time.

Default mode.

### Adaptive read-only

Allow parallel independent analysis, research, review and testing preparation when dependencies and resources permit.

### Adaptive isolated

Allow parallel modifications only through independently isolated worktrees or another explicitly qualified isolation mechanism.

Initially, use a maximum of two concurrent project workers.

Do not introduce an unrestricted queue.

Do not allow multiple workers to modify the same project files concurrently.

Do not infer independence merely because two tasks have different names.

The existing manager and ownership controls remain authoritative.

---

# 8. MODEL ROUTING AND COST OPTIMISATION

Extend the existing model-routing proposal functionality.

Do not replace it.

The objective is to select the most economical suitable model without sacrificing delivery quality.

Consider:

- Task complexity.
- Required capabilities.
- Context requirements.
- Security sensitivity.
- Acceptance criteria.
- Previous task performance.
- Provider availability.
- Model reliability.
- Execution cost.
- Retry probability.

Introduce model suitability profiles.

Example:

| Task | Preferred model capability |
|---|---|
| Simple documentation | Basic |
| Small code modification | Standard |
| Architecture design | Advanced |
| Complex debugging | Advanced |
| Security-sensitive changes | Advanced |
| Independent code review | Suitable independent reviewer |

These are planning categories, not proof of actual model quality.

Use evidence from previous executions to improve routing.

Do not treat declared capacity tiers as measured intelligence.

## Cost management

Track when available:

- Model calls.
- Input tokens.
- Output tokens.
- Input bytes.
- Output bytes.
- Retries.
- Execution duration.
- Provider identity.
- Model identity.
- Actual provider-reported costs.

Distinguish authoritative billing from estimates and configured pricing.

If actual billing is unavailable, report it as unknown.

Do not claim cost savings without comparative measurements.

The goal is to optimise cost per independently accepted task.

---

# 9. CONTEXT MANAGEMENT

Extend the existing context management implementation.

Preserve:

- Shared project context.
- Specialist-specific context.
- Context revision.
- Context digest.
- Attribution.
- Source provenance.
- Plan binding.

Context must be supplied according to the task's requirements.

Do not send the entire project history to every agent.

Build deterministic, task-specific prompts.

Preserve required evidence.

Do not silently truncate important context.

Context notes are not approvals, verification or acceptance evidence.

The runtime must reject stale context bindings.

---

# 10. VS CODE COMMAND CENTER

Create a unified developer experience.

Do not replace the existing dashboard with an unrelated implementation.

Extend the existing packages where appropriate.

## Main interface

Create an SDLC Activity Bar entry.

The interface should contain:

### Command Center

The developer can describe a new feature, bug, refactoring or other software requirement.

### Agents

Display:

- Agent name.
- Provider.
- Model.
- Capabilities.
- Availability.
- Current task.
- Execution status.

### Workflow

Display the SDLC workflow and its activities.

### Execution

Display:

- Current tasks.
- Running agents.
- Dependencies.
- Progress.
- Blockers.
- Failures.
- Approvals.
- Acceptance state.

### Timeline

Display:

- Planned activity intervals.
- Recorded execution intervals.
- Dependencies.
- Parallel activities.
- Unknown timing.
- Task status.

Reuse the existing Gantt projection.

Do not invent actual execution times.

### History

Display previous executions and their results.

### Monitoring

Display available usage, model selection, retries and cost information.

Missing cost data must remain visibly unknown.

## UI implementation approach

Prefer native VS Code components initially:

- TreeView.
- WebviewView where richer visualisation is needed.
- Commands.
- Notifications.
- Progress indicators.
- Quick Picks.
- Status Bar.

For Webviews:

- Restrictive Content Security Policy.
- Local scripts only.
- Strict message schemas.
- No arbitrary command execution.
- Safe rendering of untrusted agent output.
- Keyboard accessibility.

Opening the UI must never automatically start execution.

---

# 11. PROPOSED REPOSITORY STRUCTURE

Preserve the existing repository structure and adapt this proposal to its actual organisation.

```text
sdlc/
│
├── skills/
│   └── sdlc/
│       ├── SKILL.md
│       ├── modules/
│       ├── contracts/
│       └── scripts/
│
├── packages/
│   │
│   ├── sdlc-runtime/
│   │   ├── extension.js
│   │   ├── driver.js
│   │   ├── bridge.js
│   │   ├── providers/
│   │   │   ├── registry.js
│   │   │   ├── vscode-lm.js
│   │   │   ├── ollama.js
│   │   │   ├── acp.js
│   │   │   └── claude-code.js
│   │   ├── runtime/
│   │   │   ├── coordinator.js
│   │   │   ├── scheduler.js
│   │   │   ├── model-router.js
│   │   │   ├── context-builder.js
│   │   │   ├── capability-resolver.js
│   │   │   └── execution-controller.js
│   │   ├── ui/
│   │   │   ├── command-center.js
│   │   │   ├── agent-provider.js
│   │   │   ├── workflow-provider.js
│   │   │   ├── task-provider.js
│   │   │   └── webview/
│   │   └── test/
│   │       ├── providers/
│   │       ├── runtime/
│   │       └── ui/
│   │
│   └── sdlc-dashboard/
│       └── Existing implementation
│
├── docs/
│   ├── prds/
│   │   └── vscode-agent-orchestration.md
│   ├── plans/
│   │   └── vscode-agent-orchestration.md
│   ├── adr/
│   │   └── provider-abstraction.md
│   ├── PROVIDER-ARCHITECTURE.md
│   └── ADAPTIVE-SCHEDULING.md
│
└── tests/
    └── Existing test suite
```

This is a proposed logical structure, not permission to move existing files unnecessarily.

---

# 12. NEW PRODUCT REQUIREMENTS DOCUMENT

Create:

`docs/prds/vscode-agent-orchestration.md`

Use the following requirements.

## Problem

Developers increasingly have access to multiple AI models and coding agents, but managing different agents, their capabilities, execution workflows, costs and outputs is fragmented.

There is no unified provider-independent SDLC orchestration experience in the existing product.

## Outcome

Provide a unified VS Code environment where developers can coordinate different AI agents through a controlled, adaptive SDLC workflow.

## Functional requirements

FR-1: Provide a unified VS Code interface for SDLC workflows.

FR-2: Preserve the existing SDLC Core, execution manager and contracts.

FR-3: Support independent model-provider and agent-provider abstractions.

FR-4: Discover provider availability and capabilities.

FR-5: Route tasks according to requirements and approved policy.

FR-6: Support adaptive dependency-aware execution.

FR-7: Enforce workspace, file and resource ownership isolation.

FR-8: Expose agent status, lifecycle events and execution history.

FR-9: Provide bounded execution and transparent accounting.

FR-10: Support recovery after interruption.

FR-11: Preserve approval and independent acceptance authority.

FR-12: Support local-first execution and optional cloud integrations.

FR-13: Provide provider qualification and automated contract tests.

FR-14: Support independent extension distribution.

FR-15: Provide a unified agent and model registry.

FR-16: Support sequential, adaptive read-only and isolated parallel execution.

FR-17: Provide capability-aware model and provider selection.

FR-18: Measure delivery quality and cost per accepted task.

FR-19: Provide an extensible provider integration mechanism.

FR-20: Provide accessible developer interfaces and transparent execution monitoring.

## Non-functional requirements

NFR-1: Preserve backward compatibility.

NFR-2: Avoid unnecessary external dependencies.

NFR-3: Maintain strict input validation.

NFR-4: Use versioned contracts.

NFR-5: Preserve deterministic execution wherever possible.

NFR-6: Support local execution without mandatory cloud services.

NFR-7: Keep provider credentials secure.

NFR-8: Maintain bounded resource usage.

NFR-9: Ensure safe interruption and recovery.

NFR-10: Preserve Windows compatibility.

NFR-11: Maintain accessibility.

NFR-12: Maintain testability of individual architectural components.

## Explicit non-goals

- Rewriting the existing SDLC skill.
- Replacing the execution manager.
- Replacing existing execution history.
- Introducing a second approval authority.
- Unrestricted parallel editing.
- Undocumented integrations with other extensions.
- Arbitrary shell execution.
- Automatic result acceptance.
- Mandatory cloud services.
- Automatic telemetry.
- Automatic deployment or release.

---

# 13. IMPLEMENTATION MILESTONES

Implement the project through six milestones.

Do not attempt all milestones in one large change.

Each milestone must have its own implementation plan, tests and acceptance criteria.

## M0: Architecture and compatibility baseline

Estimated duration: 3–5 working days.

Tasks:

1. Inspect the complete repository.
2. Identify existing capabilities and contracts.
3. Map existing components to the proposed architecture.
4. Identify missing capabilities.
5. Identify duplicated responsibilities.
6. Identify compatibility risks.
7. Create the new PRD.
8. Create the implementation plan.
9. Create the architecture decision records.
10. Establish a reproducible test baseline.

Deliverables:

- Approved architecture.
- PRD.
- Implementation plan.
- ADRs.
- Component responsibility map.
- Compatibility baseline.
- Risk register.

Do not introduce implementation changes during the initial inspection.

## M1: VS Code Command Center

Estimated duration: 1–2 weeks.

Tasks:

- Create the unified Activity Bar experience.
- Add Command Center.
- Add Agent Registry view.
- Add Workflow view.
- Add Task Inspector.
- Add Execution Timeline.
- Integrate existing manager interfaces.
- Preserve existing dashboard commands.
- Implement accessible navigation.

Deliverable:

A usable unified developer interface powered by the existing execution runtime.

## M2: Provider abstraction

Estimated duration: 1–2 weeks.

Tasks:

- Define provider contracts.
- Implement provider registry.
- Implement capability discovery.
- Wrap existing VS Code LM API.
- Implement one independent external provider.
- Implement provider health status.
- Implement provider failure handling.
- Record requested versus observed model identities.
- Add provider contract tests.

Deliverable:

The same SDLC task can use different qualified providers without modifying the SDLC workflow.

## M3: Adaptive execution

Estimated duration: 2–3 weeks.

Tasks:

- Implement adaptive scheduler.
- Implement dependency-aware eligibility.
- Implement capability-aware assignment.
- Introduce concurrency policies.
- Implement bounded resource allocation.
- Support adaptive read-only execution.
- Support isolated worktree execution.
- Implement recovery and interruption handling.
- Integrate with existing execution manager.

Deliverable:

A finite approved workflow can coordinate multiple agents safely.

## M4: Intelligence and optimisation

Estimated duration: 1–2 weeks.

Tasks:

- Model suitability profiles.
- Provider performance history.
- Execution quality measurement.
- Retry analysis.
- Cost accounting.
- Cost per accepted task.
- Model-routing improvements.
- Inactive workflow optimisation proposals.

Deliverable:

Evidence-based provider and model selection.

## M5: Productisation

Estimated duration: 2–3 weeks.

Tasks:

- Self-contained extension packaging.
- Runtime dependency packaging.
- Installation and upgrade mechanism.
- Onboarding.
- Configuration.
- Provider settings.
- Privacy documentation.
- Marketplace preparation.
- User documentation.

Deliverable:

A distributable developer product.

Total indicative duration: 8–13 weeks, subject to repository findings and provider qualification.

---

# 14. TESTING STRATEGY

Testing is a first-class architectural requirement.

Preserve the existing Python and JavaScript test infrastructure.

Do not introduce a second testing framework without a demonstrated need.

## Level 1: Unit tests

Test:

- Provider registration.
- Provider discovery.
- Capability resolution.
- Model routing.
- Scheduler decisions.
- Dependency resolution.
- Ownership conflicts.
- Budget calculations.
- Context construction.
- State transitions.

## Level 2: Contract tests

Every provider must satisfy its declared interface.

Test:

- Missing capabilities.
- Invalid provider responses.
- Malformed events.
- Model unavailability.
- Provider crashes.
- Cancellation behaviour.
- Unknown cost.
- Unknown execution outcomes.
- Unsupported operations.

## Level 3: Integration tests

Test:

- VS Code LM API using mocked host interactions.
- Python manager bridge.
- Provider adapters.
- ACP integration using a synthetic provider.
- CLI integration using a fake executable.
- Webview message validation.
- Persistent execution state.

## Level 4: End-to-end tests

Simulate:

1. Create a feature request.
2. Generate an SDLC plan.
3. Approve the execution.
4. Register available providers.
5. Assign specialists.
6. Dispatch approved tasks.
7. Execute permitted tools.
8. Validate outputs.
9. Perform independent acceptance.
10. Resume after interruption.
11. Inspect execution history.

## Critical failure scenarios

| Scenario | Expected result |
|---|---|
| Provider unavailable | Explicit blocker |
| Model unavailable | No silent substitution |
| Agent crashes | Preserve history |
| Agent timeout | Unknown outcome handled safely |
| VS Code crashes | Safe recovery |
| Conflicting file ownership | Block dispatch |
| Parallel isolated work | Permit only when qualified |
| Cost unavailable | Report unknown |
| Retry exhausted | Stop |
| Plan changes | Invalidate relevant approvals |
| Worker claims success | Require independent acceptance |
| User cancels | Record cancellation intent |

## Regression requirements

Before every milestone is accepted:

- Existing Python tests pass.
- Existing runtime JavaScript tests pass.
- Existing dashboard tests pass.
- Windows-specific qualification remains intact.
- New focused tests pass.
- Static checks pass.
- Repository validation passes.
- Full branch diff is reviewed.
- No unexpected changes to existing contracts or historical records.

---

# 15. SECURITY AND TRUST BOUNDARIES

Treat every agent and provider as untrusted.

Agents must not be able to:

- Modify execution approvals.
- Modify execution policies.
- Accept their own work.
- Change task ownership.
- Expand their own permissions.
- Bypass tool restrictions.
- Access unapproved files.
- Dispatch additional agents without authorization.
- Change model-routing policies.
- Modify execution history.

Provider output is data, not authority.

Agent instructions, tool responses and repository contents must never override the execution controller's security rules.

Preserve the existing explicit user consent mechanisms.

For parallel editing, use independently isolated worktrees.

For consequential operations, bind approval to the exact relevant plan, policy, task and execution digests.

---

# 16. PERFORMANCE AND EFFICIENCY

The platform should optimise:

- Number of model calls.
- Context size.
- Repeated prompt content.
- Agent execution time.
- Retry frequency.
- Provider cost.
- Human intervention.
- Rework.

Reuse the existing token-efficiency implementation.

Do not send unnecessary historical context.

Do not use a powerful model for every task by default.

Do not introduce extra agents unless they provide measurable value.

Do not confuse lower token consumption with better software delivery.

The main economic metric should be:

**Cost per independently accepted software task.**

Secondary metrics:

- Time per accepted task.
- Acceptance rate.
- Rework rate.
- Retry rate.
- Human intervention rate.
- Provider failure rate.
- Recovery success rate.

---

# 17. IMPLEMENTATION RULES FOR THE AI AGENT

Follow these rules throughout the project.

## Rule 1: Inspect before implementing

Read the existing architecture, relevant source files, tests and implementation plans before proposing changes.

Never infer that a component is missing without inspecting the repository.

## Rule 2: Reuse existing capabilities

If functionality already exists, extend it.

Do not introduce duplicate managers, schedulers, contracts or persistence systems.

## Rule 3: Preserve working behaviour

Do not rewrite working modules for stylistic reasons.

Do not modify unrelated files.

## Rule 4: Work incrementally

Implement one milestone or independently verifiable vertical slice at a time.

Do not attempt the entire architecture in one change.

## Rule 5: Test before integration

Write focused tests for new interfaces and behaviour.

Preserve existing tests unchanged unless an explicitly approved requirement necessitates a change.

## Rule 6: Document architectural decisions

Create ADRs for important architectural choices.

Explain the alternatives considered and why the selected approach is appropriate.

## Rule 7: Do not invent capabilities

Do not claim a provider supports an operation without evidence.

Distinguish implemented, tested, qualified, experimental and unsupported capabilities.

## Rule 8: Preserve execution authority

The existing manager remains the authoritative writer.

The scheduler proposes and coordinates; it does not bypass manager controls.

## Rule 9: Avoid premature abstraction

Do not implement speculative abstractions for providers or execution environments that have no concrete use case.

## Rule 10: Maintain Windows compatibility

All filesystem operations, process handling, cancellation and worktree operations must be qualified on Windows.

## Rule 11: Do not silently change schemas

Use additive, versioned contracts.

Maintain compatibility with existing records.

Never silently downgrade or rewrite historical execution data.

## Rule 12: Provide evidence

Every completed task must include:

- Files changed.
- Architectural decisions.
- Tests executed.
- Test results.
- Known limitations.
- Remaining risks.
- Commit reference when applicable.

---

# 18. FIRST ASSIGNMENT: EXECUTE M0

Your immediate assignment is M0 only.

Do not begin M1 or implement the new runtime architecture yet.

First inspect the complete repository and understand its current state.

Produce the following documents:

1. `docs/prds/vscode-agent-orchestration.md`
2. `docs/plans/vscode-agent-orchestration.md`
3. `docs/PROVIDER-ARCHITECTURE.md`
4. `docs/ADAPTIVE-SCHEDULING.md`
5. `docs/adr/provider-abstraction.md`
6. `docs/adr/adaptive-execution.md`

Also produce a repository compatibility and gap analysis.

## Required analysis

For every proposed component, identify:

| Component | Existing implementation | Required changes | Risk |
|---|---|---|---|
| Provider registry | Inspect | Define | Assess |
| Model router | Inspect existing routing | Extend if necessary | Assess |
| Adaptive scheduler | Inspect existing orchestration | Define missing behaviour | Assess |
| Runtime coordinator | Inspect existing controller | Extend if necessary | Assess |
| Context builder | Inspect existing prompt construction | Extend if necessary | Assess |
| Agent lifecycle | Inspect current runtime | Define missing capabilities | Assess |
| VS Code Command Center | Inspect existing dashboard/runtime | Extend | Assess |
| Persistence | Inspect existing manager/history | Reuse | Assess |
| Provider adapters | Inspect existing native integration | Define | Assess |

For each proposed new interface, explain:

- Why it is necessary.
- Whether equivalent functionality already exists.
- Which component owns it.
- Which component consumes it.
- Its versioning strategy.
- How it will be tested.

## M0 acceptance criteria

M0 is complete only when:

1. The existing architecture has been inspected.
2. Existing components have been mapped.
3. Duplicate responsibilities have been identified.
4. The new PRD is complete.
5. The implementation plan contains traceable tasks and acceptance criteria.
6. Provider and agent abstractions are documented.
7. Adaptive scheduling is documented.
8. Security and compatibility risks are documented.
9. Existing test baselines are recorded.
10. The proposed implementation order is justified.
11. No existing functionality has been rewritten.
12. All documentation is consistent with the actual repository.

Do not claim M0 completion if any of these criteria remain unverified.

---

# 19. FINAL EXPECTED OUTPUT

When M0 is finished, provide a report containing:

### A. Repository assessment
What exists, what works and what is missing.

### B. Architecture
The final proposed architecture and component responsibilities.

### C. PRD
Functional and non-functional requirements.

### D. Implementation plan
Milestones, tasks, dependencies and acceptance criteria.

### E. Interface contracts
Provider, scheduler, runtime and UI boundaries.

### F. Compatibility analysis
What must remain unchanged and why.

### G. Testing strategy
Existing regression baseline and new test requirements.

### H. Risks
Technical, operational, security and integration risks.

### I. Next actions
The precise first implementation tasks for M1.

### J. Evidence
Files created, validation results and any remaining limitations.

Do not start implementation beyond M0 without explicit approval.

---

# FINAL ARCHITECTURAL DIRECTIVE

The most important principle behind this entire project is:

**Build a controlled software delivery orchestration platform, not another generic multi-agent framework.**

The agents are interchangeable execution capabilities.

The SDLC process is the product's foundation.

The execution manager is the authority.

The scheduler is the coordinator.

The VS Code extension is the developer's interface.

The value comes from consistently delivering independently accepted software with less time, less cost and less human intervention.

Preserve the existing working foundation and evolve it incrementally.