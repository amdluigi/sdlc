# ADR: Manager-owned admission for bounded parallel execution

- **Status:** Accepted for implementation and qualification
- **Date:** 2026-11-20
- **Decision owners:** Maintainers
- **Related PRD:** [VS Code Agent Orchestration](../prds/vscode-agent-orchestration.md)
- **Related plan:** [VS Code Agent Orchestration](../plans/vscode-agent-orchestration.md)
- **Related ADR:** [Adaptive execution](adaptive-execution.md)

## Context

The approved PRD requires sequential, adaptive read-only, and isolated
parallel execution, with the manager retaining approval, state, ownership and
acceptance authority. The current bounded runtime stores one
`bounded-runtime.json`; its native start path and manager replay serialize
attempts. Parallel callers therefore cannot safely reuse that path or bypass
the manager's serial checks.

The current execution manager already serializes project record writes with
one exclusive project lock. Execution history is strict and versioned.
Runtime files and manager records are separate atomic replacements, not one
filesystem transaction. Existing events and legacy batches must remain
readable without reinterpretation.

## Decision

### Opt-in contract

- Batch version 1 retains its existing sequential behavior and schema.
- Batch version 2 adds an exact execution mode, initially `sequential` or
  `read-only-parallel`, and a digest-bound capability snapshot. Sequential is
  the default for newly prepared work.
- The parallel worker ceiling is fixed at two. It is not inferred from
  declared provider capacity.
- A read-only parallel wave must be complete, dependency eligible, have no
  mutable ownership, and permit only the fixed `read` and `search` actions.
  Model/provider declarations cannot authorize it.
- The UI requires explicit consent to the exact version-2 batch digest.
  Existing version-1 confirmation behavior remains unchanged.

### Admission and durable state

- Admission is manager-owned and occurs under the existing project writer.
- A new strict controller-event version records each reservation with exact
  batch, task, attempt, model, brief and resource-limit bindings. Replaying
  the record derives active reservations and enforces the two-worker cap.
- Existing unresolved work in another execution remains a project-wide
  barrier. No second scheduler or manager store is introduced.
- Each admitted attempt has its own runtime record addressed by a digest of
  its execution, batch, task and attempt identities. Version-1 and serial
  batches retain the current runtime path.
- After a read-only wave is accounted, its tasks may remain reported while a
  later wave in that exact approved batch and parallel group is dispatched.
  Replay ignores such a peer only when its matching batch, digest, task and
  attempt were already accounted. Running, blocked, unaccounted or differently
  bound peers remain barriers.
- After interruption, a wave may be offered for explicit resume only when
  every active reservation matches the exact next approved wave, no task-start
  event exists, and no attempt runtime record exists. The manager rechecks
  these conditions before returning the wave for dispatch. Declining changes
  no state. Any started, active, mismatched or ambiguous reservation remains
  blocked and is not automatically released.
- Manager and runtime persistence cannot be made atomic by the existing
  filesystem APIs. Recovery compares their durable bindings. Any mismatch,
  abandoned reservation, missing runtime, partial write or unknown provider
  outcome blocks further dispatch. No timeout or automatic cleanup releases
  it; explicit inspection/reconciliation is required.
- A runtime result is never acceptance. The existing independent manager
  acceptance remains authoritative.

### Isolation stages

1. Implement and qualify read-only parallel execution first, bounded to two
   workers and the host-controlled read/search tool boundary.
2. Keep isolated edit mode unreachable until a separate reviewed design and
   supported-Windows qualification prove actual distinct filesystem
   isolation, source/result binding, crash recovery, user-data preservation,
   and explicit integration/rollback.

Provider capability declarations, synthetic tests and scheduling proposals
are not isolation qualification.

## Compatibility, rollout and rollback

Version-1 batches and existing execution records are not rewritten. New
reservation events use a strict new controller-event version. Older manager
consumers refuse the new event explicitly; they must not silently downgrade.
The feature remains opt-in.

After a new event is persisted, reverting to a consumer that does not
understand it is not a supported rollback. Restore a compatible updated
consumer and inspect the manager/runtime pair; do not delete, retry or
automatically release unresolved work. No backfill is required.

## Alternatives rejected

- Parallel calls to the current serial controller: cannot reserve distinct
  work or enforce the manager barrier.
- Shared-worktree parallel edits: declared ownership is not filesystem
  isolation.
- A second manager/admission database: duplicates authority and adds a
  cross-store transaction problem.
- Time-based reservation expiry: cannot distinguish a dead worker from an
  unknown provider call.
- Automatic worktree or runtime cleanup: could remove user work or erase
  recovery evidence.
- Capability declarations as qualification: declarations do not prove
  effective routing or confinement.

## Acceptance evidence

Implementation must add red-before-green strict contract, manager,
concurrency, interruption/recovery, competing-process and Windows-host
tests. Repeated one/two-worker synthetic runs measure latency and resource
use only as engineering evidence, not product savings. Release readiness
also requires accessible keyboard operation, current host evidence and
independent review against the final implementation.

## Approval

- Approver: Maintainer
- Evidence: Explicit approval to continue all previously proposed M3 work in
  the conversation on 2026-11-20.
- Scope: Implement the sequential-default, two-worker read-only path and
  separately qualify isolated edits. This does not authorize default-on
  dispatch, external-provider selection, telemetry or release.
