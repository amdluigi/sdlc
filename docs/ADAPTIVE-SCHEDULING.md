# Adaptive scheduling proposal

**Status:** Approved design for M3 implementation. Scheduling decisions
remain proposals; the existing execution manager remains authoritative for
state, approval, ownership, dispatch control, and independent acceptance.

## Current behavior

The execution plan already expresses task dependencies, assignments,
ownership, estimates, and parallel groups. The manager checks prerequisites
and ownership. The finite batch controller is serial by default; an approved
version-2 read-only batch can dispatch manager-reserved waves of at most two
tasks. The separate two-project command can run two independent serial
controllers in non-overlapping project roots. These mechanisms are not a
general same-project adaptive scheduler.

The scheduler proposed here must extend the existing execution path. It must
not add another manager, event store, approval mechanism, or acceptance
authority.

## M3 implementation boundary

The batch preview returns a deterministic `schedulingProposal`. It is
read-only and advisory: it does not reserve ownership, approve work, or
dispatch. A separate, explicitly approved version-2 read-only batch can
dispatch manager-reserved waves; a preview alone never authorizes them.

Tasks in a declared parallel group are proposed in waves of at most two only
when every non-accepted group member is in the batch, every prerequisite is
already accepted, no member claims mutable ownership, and every attempt is
limited to read and search actions. Otherwise eligible members remain serial
with a reason code. Tasks with unknown in-flight outcomes, pending
cancellation, pause, or unaccepted prerequisites are blocked. Every decision
includes current batch-approval state and each attempt's limits alongside the
batch limits.

Pending cancellation is a project-wide start barrier: an unresolved request
in any execution blocks preview eligibility until it is reconciled. The
preview does not infer that a requested stop has completed.
An unresolved task in another execution also blocks eligibility with
`other-execution-unresolved`, matching the manager's existing start barrier.
This project-wide check reads the same manager records as the start check;
invalid records fail the preview rather than being ignored.
Batch advancement also returns `other-execution-unresolved` without dispatch
while unfinished batch tasks have an unresolved peer execution. Fully accepted
batches can still report completion.
Unfinished batches also stop on project-wide pause or pending cancellation in
both batch and autonomous modes, consistent with the manager's start checks.
Unconfirmed native work in any revision blocks preview and unfinished batch
advancement with `unconfirmed-native-work` even if current task states appear
resolved. A manual state transition is not evidence that a provider stopped.
In both modes, a running or blocked task blocks other tasks in the same
execution with `other-task-unresolved`. With batch controls, a different
reported task also blocks until its independent judgment; autonomous controls
retain their existing ability to continue independent tasks after a report.
Batch advancement mirrors these barriers.
Preview results are observations, not reservations: state can change after
inspection, and the manager still rechecks its barriers before starting work.

For a failed reported receipt, preview and advancement use the same
receipt-attribution, retryability, accounting and ordered-attempt checks.
A permitted retry is displayed with its next model and
`preapproved-retry`, remains serial, and still requires the current exact
batch approval. Unverified failures and exhausted attempts are blocked with
explicit reasons. The version-1 decision shape is unchanged; consumers that
exhaustively enumerate reason codes must recognize the additional values.

The manager validates the proposed start events before the bounded runtime
creates its active runtime record. A rejected state transition therefore does
not leave an active runtime solely because event validation happened later.
A failure while persisting the manager record after runtime creation can still
require explicit inspection and reconciliation; the two files are not an
atomic transaction.

An optional capability-constrained preview uses the existing version-1 or
version-2 [model capability constraints](MODEL-ROUTING.md). Its separate
version-2 scheduling proposal binds the constraints digest and identifies
missing declared capabilities for each selected attempt model. Every batch
task and every model in its ordered attempts must have a declaration; extra
models are allowed. A mismatch blocks the advisory decision with
`capability-declaration-missing` before parallel waves are assigned. The
preview uses the actual next retry model when one is eligible. Version-2
registry-derived constraints also display the supplied provider and vendor
identities and registry digest.

Both operator and registry declarations remain unverified. A match is not
proof of current availability, independent provider qualification, effective
model identity, or permission to dispatch. The constraints digest is not part
of batch approval and these declarations are not enforced during dispatch.
The existing version-1 preview and exact batch approval are unchanged.

The proposal itself does not qualify actual same-project concurrency,
isolated edits, provider suitability, or cost-based routing. A proposal marked
`parallel` is not evidence that concurrent work ran.

## Scheduling inputs

- Immutable execution plan and revision.
- Current manager-projected execution state and accepted prerequisites.
- Exact file and resource ownership claims.
- Explicit provider and model inventory with qualification state.
- Task capability requirements and security sensitivity.
- Approved execution and scheduling policies.
- Current approval and digest bindings.
- Concurrency, time, tool, input/output, and budget limits.
- Previous outcomes only when attributable and compatible with the current
  task and provider.

An input is usable only when its source, freshness, and binding are known.
Missing information is a blocker or an explicit unknown, not an inferred
default.

## Proposed policy

```ts
interface SchedulerPolicy {
  mode: "sequential" | "adaptive";
  maxConcurrentAgents: number;
  allowParallelReadOnly: boolean;
  allowParallelEdits: boolean;
  requireIsolatedWorktrees: boolean;
  maxRetriesPerTask: number;
  maxEscalationsPerTask: number;
}
```

Policy is explicit, versioned, and bound to the approved plan. The safe
default is sequential, `maxConcurrentAgents: 1`, and parallel edits disabled.
The initial adaptive ceiling is two concurrent project workers. No
unrestricted queue is permitted.

## Proposed decision

```ts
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

The scheduler must be a deterministic proposal function for the same
plan/state/inventory/policy inputs. `nextRunnable` must not mutate state,
reserve ownership, approve work, or dispatch a provider. The manager must
revalidate the decision and perform every state transition.

## Eligibility checks

For every candidate task, evaluate:

1. Every prerequisite has an independent manager acceptance.
2. The exact plan revision and all required approvals remain current.
3. A qualified and available provider satisfies required capabilities.
4. The selected model satisfies task, security, and policy requirements.
5. Files and shared resources are not claimed by conflicting active work.
6. The chosen execution mode is allowed by policy and qualified isolation.
7. Time, resource, and any authoritative budget limits have remaining
   capacity.
8. The task is within retry and escalation limits.
9. No pause, cancellation, or unresolved unknown-work barrier blocks dispatch.
10. Any required additional human approval is clearly identified.

Use closed reason codes such as `prerequisite-unaccepted`,
`approval-stale`, `provider-unavailable`, `capability-missing`,
`ownership-conflict`, `isolation-unqualified`, `budget-unknown`,
`limit-exhausted`, and `unknown-outcome`. Messages may add context but cannot
replace machine-readable codes.

## Execution modes

### Sequential

Default mode. The manager dispatches at most one task at a time using its
current serial flow. This preserves current behavior.

### Adaptive read-only

Permit parallel analysis, research, review, or test preparation only when
tasks are dependency-independent, all required capabilities are qualified,
the policy explicitly enables this mode, and no shared mutable resource is
claimed. Results remain unaccepted until independently reviewed.

### Adaptive isolated edits

Permit edits only when each worker has a separately qualified worktree or
equivalent isolation boundary, exact file/resource claims are disjoint, and
the integration step is explicit and reviewed. Different task names do not
prove independence. The manager owns the isolation and conflict decision.

## Retry, escalation, cancellation, and recovery

Retries and escalations are finite, preapproved, and recorded in the existing
manager history. A failure result may be retryable only when the manager has
validated a complete result for that exact attempt and policy permits another
attempt. Timeouts, cancellation, provider exceptions, malformed receipts,
and unknown outcomes are barriers, never automatic retry signals.

Cancellation intent is not provider acknowledgement. On restart, inspect and
reconcile the current manager record. Never redispatch an unresolved call
automatically. Keep prior attempts and unknown outcomes in immutable history.

## Model selection and economics

Suitability may consider declared task complexity, required capabilities,
context needs, sensitivity, accepted prior performance, availability, and
authoritative cost. Capacity tiers and labels are planning hints, not measured
intelligence. A model selection is not evidence that the host used that model.
Missing quality, usage, or cost evidence remains unknown. Optimize only against
independently accepted outcomes and comparable observations.

## Testing and verification

Unit tests must cover deterministic eligibility, dependency acceptance,
ownership conflicts, unqualified capabilities, concurrency and budget limits,
approval drift, retry exhaustion, unknown outcomes, and the `nextRunnable`
ordering. Contract tests must reject malformed inventories, decisions, and
provider events. Integration tests must prove the manager revalidates
proposals under its existing writer. Windows tests must exercise the selected
isolation mechanism and interruption behavior before parallel edits are
qualified.

No scheduler test may treat worker-reported completion as acceptance.

## Decision record

The scheduling and execution-authority boundary is approved in
[ADR: adaptive execution](adr/adaptive-execution.md). Implement scheduling
proposals only after M2 provider contracts are qualified. This design does
not authorize dispatch outside the existing manager.
