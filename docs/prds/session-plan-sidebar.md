---
type: prd
id: session-plan-sidebar
status: approved
version: 1
---

# Product requirements: Session plan in the Command Center sidebar

## Problem and context

The Command Center sidebar currently exposes eight manager-oriented views even
when no manager execution is selected. Its repository board separately shows
the current SDLC session's plan, but that real plan progress is not projected
into the sidebar. Developers see mostly empty placeholders while work is
underway and may incorrectly infer that there is no progress.

The maintainer clarified that a separate manager execution must not be required
to see current session-plan progress. The previous sidebar correction required
all eight sections to remain visible without a manager selection; this
proposal supersedes that presentation choice while retaining the capabilities.
Session-reported progress is not independently verified manager acceptance.

## Target users and benefit

Developers using SDLC in a trusted local project can see their current session
and its actual plan progress at a glance, open the repository board, and reach
advanced manager tools without navigating a default stack of empty views.

## Outcome

The Command Center sidebar prioritizes real current-session plan progress and
provides a clear path to the board and advanced tools, without requiring a
manager execution or weakening manager authority.

## Goals

- Show current session-plan activity and meaningful status counts in the sidebar.
- Keep the board launcher easy to find.
- Reduce default empty manager-oriented sections and use vertical space
  efficiently while preserving advanced functions and explicit diagnostics.
- Clearly distinguish session-reported status from manager acceptance.
- Preserve trustworthy empty, stale, unavailable and error states.

## Non-goals

- Infer activity from chat, prompts, arbitrary files, or manager history.
- Automatically create, select, approve, dispatch, or accept a manager
  execution, enable telemetry, or start provider discovery.
- Remove advanced manager commands or suppress their errors.
- Replace the main editor board, its history, or its separate task-detail
  enhancement.
- Claim that a completed session activity is independently accepted work.

## User scenarios

1. A trusted attached session publishes an in-progress plan without any
   manager execution. The sidebar displays the current plan's activity and
   counts and links to the board.
2. The plan is missing, loading, stale, invalid, or the workspace loses trust.
   The sidebar identifies the actual state rather than showing previous
   progress or an empty success.
3. A developer needs provider, workflow, execution, history, timeline, or
   monitoring tools. An explicit advanced entry reveals those existing views
   and their diagnostics without starting work or provider discovery.
4. A manager execution is selected. Its state remains clearly labeled as
   manager-owned, distinct from the current session plan, and its existing
   commands remain available.

## Functional requirements

- **FR-1**: Project the validated current-session activity snapshot in the
  sidebar, including plan identity, activity statuses and status counts,
  without requiring a manager execution.
- **FR-2**: Update the sidebar as current-session plan state changes, including
  when the editor board is closed, while respecting workspace trust and
  clearing obsolete state on session or repository changes.
- **FR-3**: Provide a discoverable board launcher and simplify the default
  sidebar by not displaying empty manager-oriented sections by default.
- **FR-4**: Provide an accessible explicit path to existing advanced manager,
  provider, workflow, execution, history, timeline, and monitoring
  capabilities and their errors; preserve existing commands and authority.
- **FR-5**: Identify session-reported progress separately from independent
  manager acceptance and distinguish loading, missing, stale, invalid,
  inaccessible, and untrusted states.
- **FR-6**: Preserve version-1 plan publisher compatibility and existing
  read-only board, manager execution, navigation, and privacy boundaries.
- **FR-7**: Keep the default session overview compact in typical and narrow
  sidebar viewports. Show a bounded list of active activities, disclose any
  additional activity count and provide the board for the complete plan,
  without hiding current errors or making advanced tools inaccessible.

## Acceptance criteria

- **AC-1** (`FR-1`, `FR-2`, `FR-5`, `FR-7`): With an attached session, valid
  plan, and no manager execution, the sidebar shows the actual plan ID, up
  to three active activities, the number of additional active activities,
  and exact counts by status. Updates appear when the board is
  open or closed and are labeled session-reported, not manager acceptance.
- **AC-2** (`FR-2`, `FR-5`): No session, no plan, loading, stale, malformed,
  inaccessible, and untrusted states are distinguishable; session switch,
  detach, and trust loss clear previous progress.
- **AC-3** (`FR-3`, `FR-4`): The default sidebar has a working board launcher
  and does not display a stack of empty manager views. An accessible advanced
  action reveals the preserved manager capabilities and diagnostics, including
  when no execution is selected; it does not start work or discovery.
- **AC-4** (`FR-4`, `FR-5`, `FR-6`): Selecting or clearing a manager execution
  cannot replace or mislabel the session plan. Existing manager operations,
  explicit refresh, error states, and independent acceptance remain intact.
- **AC-5** (`FR-1`, `FR-3`, `FR-4`, `FR-6`): A supported VS Code host is
  exercised with keyboard and pointer navigation, accessible labels and focus,
  narrow and wide layouts, board open/closed, plan changes and invalid states.
  Existing board and manager regression checks pass.
- **AC-6** (`FR-2`, `FR-6`): Version-1 snapshots and publishers remain
  compatible, and no new prompt, transcript, code, secret, or raw task output
  is persisted or transmitted.
- **AC-7** (`FR-3`, `FR-4`, `FR-5`, `FR-7`): In an actual VS Code host at
  100% zoom, verify sidebar content areas approximately 320 by 600 pixels and
  260 by 450 pixels, recording actual dimensions. With three representative
  active activity titles of at most 40 characters, the default overview's
  plan identity, status counts, activity list, board action, and Advanced
  action are visible without vertical scrolling. Verify a current diagnostic
  remains visible in its error state, and that additional activities and
  expanded advanced sections remain reachable by normal scrolling or the
  board. Record measured dimensions, clipping and keyboard navigation.

## Data, permissions, privacy, and security

Use the existing session-bound, bounded, Git-excluded plan snapshot as the
only source of session activity. Show only its existing metadata. Recheck
trusted local workspace and session binding, reject malformed or stale
snapshots, and do not retain or transmit private content. Manager data remains
manager-owned and is accessed only through existing explicit workflows.

## Constraints and dependencies

- Preserve the version-1 activity snapshot and old publishers.
- The board and sidebar must agree on source identity and unavailable states
  without inferring completion or independently accepting a task.
- For the compact activity list, active means `in_progress`, `blocked`, or
  `failed`; present blocked and failed items before in-progress items and
  preserve plan order within each status. Show all six status counts,
  including cancelled and not-started, without merging failed into completed.
- Current polling is tied to editor-board visibility; the sidebar needs a
  bounded, lifecycle-safe subscription that also works with the board closed.
- The task-detail source-association feature is a separate outcome and can be
  delivered independently.
- Preserve existing manager and provider commands, saved data, and useful
  error reporting; presentation visibility may intentionally change.

## Success measures

The acceptance criteria provide measurable progress and navigation checks.
No general adoption, speed, or user-satisfaction metric is established.

## Open decisions

| Decision | Owner | Blocks approval | Resolution |
|----------|-------|-----------------|------------|
| Default versus advanced view organization | Maintainer | no | Approved: a session-focused Overview remains visible; manager-oriented sections are available through an explicit Advanced action, while existing commands remain available. |
| Shared plan subscription and update lifecycle | Maintainer | no | Approved: share one validated session-plan source, updating while a relevant consumer is visible; clear stale state immediately and avoid duplicate polling. |
| Interaction with a selected manager execution | Maintainer | no | Approved: display session and manager information as distinct labeled sources, never treat one source as evidence for the other. |
| Compactness and overflow | Maintainer | no | Approved: display at most three active tasks with an explicit remaining count; keep the board and Advanced actions and current diagnostic visible, with normal scrolling for expanded content. |

## Approval

### Approved usability refinement

The follow-up "lets do it" on 2026-12-06 approved completing explicit
per-source guidance, narrow-layout labels and the remaining verification
and PR workflow. Guidance must not imply ordinary chat creates manager
records; setup is optional and preserves explicit policy/plan operations.

On 2026-12-06, after reporting that expanded Advanced views still displayed
mostly empty sections, the maintainer requested "lets finalize the improvements
then" in response to the proposed compact setup and selected-execution gating.
Advanced now exposes a compact setup entry with explicit execution selection
and purpose guidance. Manager-dependent sections require a selected execution;
the independent Agents provider view remains reachable. Preserve diagnostics
in setup when manager data is unavailable, and never create an execution just
to populate the sidebar. This refines FR-3, FR-4 and AC-3 without changing the
activity snapshot or manager authority.

- Status: Approved
- Approver: Maintainer
- Evidence: The maintainer approved this version 1 proposal in an earlier Command Center sidebar conversation on 2026-12-06. That conversation is not part of this public repository.
- Approved version: 1
