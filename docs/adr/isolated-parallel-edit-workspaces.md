# ADR: Isolated parallel edit workspaces

- **Status:** Accepted for implementation and qualification; edit dispatch remains disabled
- **Date:** 2026-11-20
- **Decision owners:** Maintainers
- **Related PRD:** [VS Code Agent Orchestration](../prds/vscode-agent-orchestration.md)
- **Related plan:** [VS Code Agent Orchestration](../plans/vscode-agent-orchestration.md)
- **Related ADR:** [Manager-owned admission](parallel-execution-admission.md)

## Context

The approved PRD requires isolated parallel edits while preserving manager
approval and acceptance. The current manager, native request, and bounded
runtime all bind manager state and workspace file operations to one project
root. Pointing a worker at another Git worktree would also point manager
storage and approval checks at that worktree, creating a second authority.

The manager already provides confined path checks, strict versioned records,
and a project-wide writer. Git for Windows accepted a detached worktree
under `.git/sdlc/worktrees/` in a disposable repository probe. That probe
establishes only that Git permits the location; it does not qualify path
isolation, crashes, cleanup, or editor behavior.

## Decision

The conservative worktree design below is accepted for implementation and
qualification. On 2026-11-20, the maintainer delegated the design choice and
directed the assistant to select the pragmatic option if the maintainer was
unavailable. The selected option preserves a clean primary checkout, retains
isolated worktrees, requires exact-content manual integration, and keeps edit
dispatch disabled until qualification passes.

This decision authorizes implementation and qualification only. It does not
authorize provider selection, telemetry, publication, merge, or release.

## Architecture

### Separate control and workspace roots

- Keep the selected project root as the sole control root for plans,
  approvals, reservations, execution history, and acceptance.
- Give each admitted edit attempt an opaque manager-owned `workspaceId`.
  The manager resolves that identity to a worktree path from the reservation.
  Callers and model requests cannot supply an arbitrary workspace path.
- Resolve every file operation from the manager-approved workspace identity.
  Continue resolving approvals, context, task state, and results from the
  control root.
- Apply protected-path checks relative to the control root even when file
  operations target a detached worktree, so relocating file access does not
  expose trusted runtime implementation paths.
- Send only project-relative paths to the worker. Never expose the absolute
  worktree path in the worker context.

The module interface is an execution and attempt identity plus a
manager-approved workspace identity. It owns path resolution, worktree
validation, and file-operation confinement behind the seam. It does not
become another manager or grant the worker direct filesystem access.

### Worktree lifetime and source binding

- For the first supported profile, require a clean primary worktree and index,
  a regular `.git` directory, and a committed `HEAD`. Refuse linked-worktree
  roots, submodules, dirty worktrees, active Git content filters, and
  repositories without Git metadata.
- Create each worktree detached at the exact approved `HEAD` under
  `.git/sdlc/worktrees/<workspace-digest>`. Derive the path only from the
  validated execution, task, and attempt identities. Refuse an existing or
  unsafe target; never reuse an orphan path.
- Bind the reservation and runtime request to the source commit, source tree
  digest, ownership digest, and workspace identity. Revalidate the Git
  worktree registration and source binding before each file operation and
  before reporting results.
- Keep the worker's allowed paths within its manager-approved ownership.
  Continue to deny manager storage, profiles, Git metadata, and execution
  controls. A worktree is filesystem separation between attempts, not an
  operating-system sandbox.

The clean-tree precondition avoids copying, stashing, committing, or
overwriting user changes. Existing user changes remain in the primary
worktree, untouched.

### Result, integration, and acceptance

- A worker result binds the source commit, final worktree tree digest,
  changed-path set, and patch digest. Store digests and metadata only, not a
  raw patch or transcript in manager history.
- Do not automatically cherry-pick, merge, copy, or delete worktree content.
  The operator reviews and integrates changes explicitly in the primary
  worktree.
- Require every peer result in the reserved wave to be reported before
  recording the first integration fact. Require the primary `HEAD` commit and
  tree to remain at the reserved source binding through independent acceptance.
  Verify each changed path against the exact worker result, including its
  content, deletion, and Git mode/type, without changing the primary Git
  index. Use a temporary index to capture the resulting primary tree and
  require it to contain only the reserved source tree plus the current worker
  result over the previous integration tree. This refuses unreported primary
  changes while allowing already-recorded disjoint peer integrations.
- Record a separate manager-owned integration fact binding the exact worker
  result to the resulting primary tree and changed-path digests. Manager
  acceptance remains a later, independent action and revalidates the reserved
  workspace result, source binding, and primary changed paths before accepting.
- The initial supported integration path requires the integrated contents of
  every worker-owned changed path to match the reported worktree result.
  Conflict-resolved or otherwise changed content remains outside this path
  until a separately reviewed reconciliation contract exists.

Worktrees are retained after completion. No automatic cleanup is permitted.
Any future cleanup action must identify the exact workspace, refuse dirty or
unregistered worktrees, and require explicit operator confirmation. It must
never use a force-removal path.

### Versioning and recovery

- Preserve existing sequential batches, read-only batches, runtime records,
  and manager events. Introduce new strict batch, reservation-event, and
  native-request versions for isolated workspaces; never add fields to an
  already versioned contract.
- Use batch version 3 for `isolated-edit-parallel`, retaining the exact
  capability snapshot and digest binding required by version 2. Callers do
  not supply source commits or workspace IDs. The manager derives a
  `sourceBinding` from current `HEAD`, tree, and deterministic per-attempt
  workspace IDs, returns it for review, includes it in a new batch-digest
  format, and rechecks it before reservation and start.
- Use controller-event version 7 for reservation and integration facts, and
  execution-record version 5 to admit those events. Use native-request
  version 3, bounded-runtime envelope version 4, and task-result version 3
  to carry only opaque workspace identity and Git source/result bindings.
  Keep bounded-runtime store version 5: its existing envelope and request
  digests bind the workspace identity without storing an absolute path.
- Reservation facts bind batch, task, attempt, model, limits, wave,
  workspace identity, source commit/tree, and ownership digest. Integration
  facts bind the exact worker result to the resulting primary tree and
  changed-path digest. Neither fact contains a raw patch, prompt, transcript,
  or absolute worktree path.
- Workspace IDs are deterministic opaque `ws-` identifiers derived from the
  execution, batch, task, and attempt identities. Task-result version 3
  includes the workspace ID, source commit/tree, final Git tree, sorted
  changed paths, and patch digest. Changed paths must match the declared
  ownership and artifact paths.
- New readers accept the existing supported record and request versions.
  Readers that do not support execution-record version 5 must fail closed.
  Do not write version-5 records until the new reader is installed. There is
  no backfill or transformation of old records; once a version-5 record is
  written, recovery requires a compatible updated consumer.
- Keep sequential mode as the default. Isolated edit mode remains unavailable
  until its supported-Windows filesystem tests and host qualification pass.
- A partial worktree creation, missing or orphan worktree, changed source
  binding, uncertain worker outcome, or manager/runtime mismatch blocks
  further dispatch. Reservations do not expire and are never released by
  timeout.
- Recovery inspection is read-only. It may report exact manager and
  worktree identities and digests, but it does not repair state, delete
  worktrees, or authorize a retry.
- After a versioned reservation is written, rollback means restoring a
  compatible consumer and inspecting the manager/worktree state. Reverting
  to a consumer that cannot read the new version is not a supported rollback.

## Qualification gate before edit dispatch

1. Windows tests use actual Git worktrees and filesystem operations to prove
   distinct checkout and index state, path confinement, ownership enforcement,
   and rejection of junctions, reparse points, traversal, tampering, and
   linked-worktree roots.
2. Restart and fault-injection tests cover failure before and after each
   manager reservation, worktree creation, runtime initialization, result
   report, and integration record. Orphans remain inspectable and are never
   automatically removed or reused.
3. Competing processes cannot provision duplicate workspaces or exceed the
   manager's worker cap. Stale approvals, source drift, dirty primary
   worktrees, conflicting ownership, and unknown outcomes block before start.
4. Version-matrix tests prove that the new reader accepts all supported old
   records, the old reader rejects version 5, and neither reader silently
   downgrades or mutates unsupported data.
5. End-to-end tests prove result-to-source binding, explicit integration,
   independent acceptance, and rollback without overwriting user work.
6. A rendered VS Code host check covers the opt-in consent, status, error,
   recovery, and integration flow with keyboard and accessible names. No
   external provider call is required for qualification.

## Alternatives rejected

- Concurrent edits in the primary worktree: path ownership alone is not
  filesystem isolation.
- Treating a worktree path as the project root: it separates manager state
  from the existing authority.
- Temporary copies without Git worktree metadata: source identity and result
  binding become harder to validate.
- Automatic stash, commit, cherry-pick, merge, cleanup, or reservation expiry:
  each can change or erase user work or misclassify an unknown attempt.
- Provider capability declarations as isolation evidence: declarations do
  not prove which files the worker can reach or change.

## Accepted decisions

- Require a clean primary worktree and a regular `.git` directory for the
  first isolated-edit profile.
- Create detached worktrees under `.git/sdlc/worktrees/` and retain them.
- Use exact-content manual integration first; defer conflict-resolved
  integration.
- Add strict versions for isolated-edit batch, reservation, and native
  request contracts, plus an independent integration fact.

Until the qualification evidence passes, isolated edit dispatch remains
unavailable.
