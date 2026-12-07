# ADR: Adaptive execution remains subordinate to the manager

- **Status:** Accepted
- **Date:** 2026-11-19
- **Decision owners:** Maintainers
- **Related PRD:** [VS Code Agent Orchestration](../prds/vscode-agent-orchestration.md)
- **Related design:** [Adaptive scheduling](../ADAPTIVE-SCHEDULING.md)

## Context

The current execution plan and manager provide dependency-aware, serial,
finite execution with explicit approvals, ownership, history, and independent
acceptance. The proposed feature adds scheduling choices for qualified
providers and bounded parallel work. A separate scheduler or unqualified
parallel dispatcher would duplicate authority and weaken recovery behavior.

## Proposed decision

Implement scheduling as a deterministic, side-effect-free proposal over the
current plan, manager state, provider inventory, and explicit policy. The
existing manager validates every proposal and remains the only component that
can transition authoritative execution state or dispatch approved work.

Sequential execution remains the default. Adaptive read-only parallelism is
opt-in and bounded. Parallel edits require qualified worktree isolation,
disjoint ownership, current approvals, and an explicit integration step. The
initial concurrency ceiling is two project workers.

An unaccepted prerequisite, stale approval, ownership conflict, unsupported
capability, exhausted limit, cancellation uncertainty, or unknown outcome
blocks dispatch. Unknown work is never retried automatically.

## Alternatives considered

1. **Replace the current manager with a scheduler:** rejected because it
   duplicates durable state, approval, history, and acceptance.
2. **Dispatch directly from scheduling decisions:** rejected because a pure
   proposal cannot authorize state transitions.
3. **Parallelize all independent task names:** rejected because task labels
   do not establish file, resource, or workflow independence.
4. **Allow shared-worktree edits with declared ownership only:** rejected
   because declarations do not isolate concurrent filesystem mutation.
5. **Use unlimited queues or automatic retries:** rejected because they
   weaken boundedness and can duplicate unresolved operations.

## Consequences

Positive:

- Existing manager contracts and acceptance authority remain intact.
- Scheduling can be tested deterministically before any dispatch integration.
- Unknown outcomes and provider limitations stay explicit.

Costs and risks:

- The manager must revalidate all scheduler proposals under its existing
  writer boundary.
- Parallel edit qualification and worktree lifecycle add platform-specific
  complexity, especially on Windows.
- Conservative barriers may reduce throughput when provider outcomes are
  ambiguous.

## Compatibility and validation

Do not alter existing record semantics or silently reinterpret historical
events. Any policy or event additions require strict, additive versioning and
regression tests. Validate dependency acceptance, stale bindings, conflicting
ownership, concurrency bounds, pause/cancel state, unknown outcomes, recovery,
and Windows isolation. Provider capability or billing declarations cannot
serve as independent evidence.

## Approval

- Approver: Maintainer
- Evidence: Explicit authorization to implement the full plan in the
  conversation on 2026-11-19.
- Scope: M3 scheduling proposals, subordinate to the manager and after M2
  provider qualification. No independent dispatch authority is approved.
