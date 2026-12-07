---
type: prd
id: command-center-plan-activity-board
status: approved
version: 2
---

# Product requirements: Command Center repository board

## Problem and context

Before version 1, the Command Center showed workflow activities only when a
developer had selected or started a manager execution. An SDLC skill session
could create a multi-activity plan without creating a manager execution,
leaving the developer unable to see which activities had not started, were
underway, were blocked, or were complete.

Version 1 delivered the session-bound activity board in the Command Center
sidebar. Version 2 proposes moving it to the main editor area so it has more
space and does not displace other extensions. It also proposes showing recent
work documented in repository memory, changelogs, README updates, and release
notes separately from current task state.

## Target users and benefit

Developers using the SDLC skill in a local Git project can see progress on
the plan created for their current Copilot session without opening a separate
planning file or manually selecting a manager execution.
They can also inspect documented repository outcomes without losing their
existing sidebar context.

## Outcome

The Command Center opens a read-only repository board as a normal VS Code
editor tab. It shows the attached session's plan and a distinct recent
documented-work section with source references, without requiring a manager
execution or taking over an extension sidebar.

## Goals

- Make a plan created by the SDLC skill visible in the Command Center before
  and independently of manager execution.
- Show activities in clear status columns, with titles and prerequisite
  relationships.
- Keep the board current as the SDLC skill reports plan and activity progress.
- Preserve the execution manager as the sole authority for manager execution,
  approvals, and independent acceptance.
- Give the board the main editor area without opening an auxiliary window,
  sidebar, bottom panel, or forced split editor.
- Make documented outcomes discoverable across sessions without presenting
  them as newly completed current-plan tasks.

## Non-goals

- Starting, dispatching, pausing, accepting, or cancelling work from the
  board.
- Replacing or changing manager execution records, approvals, or acceptance.
- Displaying arbitrary Copilot todos or inferring a plan from prompts,
  transcripts, editor contents, or chat history.
- Sharing plan state across machines, accounts, or Git collaborators.
- Retaining prompts, transcripts, code, credentials, or raw task output.
- Adding cloud services, telemetry, runtime dependencies, or another
  execution manager.
- Inferring task completion from documentation or rewriting source documents.
- Fetching hosted releases or requiring credentials. The initial proposal
  uses locally available release notes only.

## User scenarios

1. A developer starts an SDLC session that creates a multi-activity plan.
   The Command Center shows its activities in a Not started column before a
   manager execution exists. As the SDLC skill reports progress, cards move
   to In progress, Blocked, or Completed.
2. A task is blocked on a prerequisite or user decision. The developer can
   identify the blocked activity and its prerequisite state without mistaking
   it for completed work.
3. The workspace opens in a different SDLC session, has untrusted or remote
   workspace state, or contains malformed or unsupported plan data. The board
   does not present another session's or invalid data as current, and reports
   that plan state is unavailable. Existing manager views remain usable.
4. A developer opens the board with keyboard or assistive technology and can
   identify its status groups, task titles, prerequisites, and state without
   relying on color or pointer interaction.
5. A developer has another extension visible in the sidebar. Starting an
   SDLC session opens the repository board as a normal editor tab without
   replacing that sidebar. Later activity updates do not steal focus.
6. A developer returns in a new session and sees recent documented outcomes
   with source references even before a new plan is published.

## Functional requirements

- **FR-1**: When an SDLC session creates or updates a structured plan, the
  SDLC skill publishes a bounded, versioned activity snapshot for that
  session, containing only a plan identifier, task identifiers, task titles,
  prerequisite identifiers, statuses, and update time.
- **FR-2**: The dashboard reads activity snapshots only from the current
  trusted local Git workspace and displays data only when its session
  identifier matches the attached SDLC session.
- **FR-3**: The Command Center provides a read-only board with Not started,
  In progress, Blocked, and Completed columns. Each activity shows its title
  and prerequisite state. Failed or cancelled activities remain visibly
  distinct and are not represented as completed.
- **FR-4**: The SDLC skill updates activity status as work starts, becomes
  blocked, completes, fails, or is cancelled. Completion is the skill's
  reported task state and is not manager acceptance.
- **FR-5**: The dashboard rejects malformed, oversized, stale, linked, or
  unsupported activity snapshots, clears data when the attached session
  changes or detaches, and identifies unavailable or invalid state without
  presenting it as an empty successful board.
- **FR-6**: The board is keyboard-operable and exposes accessible names,
  status-group relationships, prerequisite information, and state changes to
  assistive technology.
- **FR-7**: The feature preserves existing manager snapshot and live execution
  behavior, including the manager's sole authority over execution approvals
  and independent acceptance.
- **FR-8**: Automatic session attachment opens the board in the main editor
  area once per session, reusing an existing tab for that repository.
  Subsequent updates do not move focus. A Command Palette action can reopen
  a closed board. Opening the board does not activate or replace a sidebar,
  open another window, or force a split editor.
- **FR-9**: The board provides a separate Recent completed work section from
  locally documented repository memory, changelog, README, and release-note
  entries. Each item identifies its source and has an actionable local
  source reference. Only explicit documented outcomes qualify; feature
  descriptions, intentions, and file modification times alone do not prove
  completed work.
- **FR-10**: Repository history is independent of the attached session's
  plan. Missing or invalid plan data does not conceal otherwise available
  history, and history never changes plan statuses or manager acceptance.
  Switching repositories clears previous repository content.
- **FR-11**: The history section distinguishes no documented outcomes from
  unavailable or invalid sources. It remains usable when one source is
  absent and reports source failures without presenting them as successful
  empty reads.

## Acceptance criteria

- **AC-1** (`FR-1`, `FR-4`): In an SDLC session with a multi-activity plan
  and no manager execution, the plan's activities appear in the board; a
  subsequent status update changes the relevant activity's displayed
  status.
- **AC-2** (`FR-2`): A valid snapshot for the attached session is displayed,
  while a snapshot for a different session is not shown as current.
- **AC-3** (`FR-3`): Pending, running, blocked, completed, failed, and
  cancelled activities are all represented accurately; prerequisites are
  inspectable; failed and cancelled activities cannot appear as Completed.
- **AC-4** (`FR-5`): Invalid, oversized, stale, unsupported, or linked
  snapshots never produce task cards or a success-shaped empty state. A
  visible unavailable-state explanation is shown, and changing or detaching
  the session clears prior plan data.
- **AC-5** (`FR-6`): The board's status groups and cards can be navigated with
  keyboard and are exposed with useful names and relationships to
  accessibility inspection; status meaning is not conveyed by color alone.
- **AC-6** (`FR-7`): Existing manager snapshot and live execution tests
  continue to pass, and the activity board cannot approve plans, dispatch
  work, or record manager acceptance.
- **AC-7** (`FR-1`, `FR-2`): The local activity snapshot contains no prompt,
  transcript, code, credential, or raw task output, and is excluded from Git
  tracking.
- **AC-8** (`FR-8`): With a different extension's sidebar visible, attaching
  opens one board tab in the main editor area and leaves that sidebar
  selected. Repeated requests reuse the repository tab without stealing
  focus. After closing it, the Command Palette action reopens it.
- **AC-9** (`FR-9`): Fixtures containing explicit completed outcomes in each
  supported source produce history entries with working source references.
  Feature descriptions and future-work lists do not become completed work.
  Approved extraction, recency, and duplicate rules have positive and
  negative tests before implementation.
- **AC-10** (`FR-10`): A new attached session with no plan still shows the
  repository's available documented history. Historical entries do not
  change current-plan statuses. Switching repositories does not retain
  another repository's items.
- **AC-11** (`FR-11`): Missing, malformed, oversized, and inaccessible sources
  produce distinguishable empty or unavailable states. Failure of one source
  does not hide valid entries from another, and source content is rendered
  as inert text rather than executable markup.
- **AC-12** (`FR-6`, `FR-8`, `FR-9`): Keyboard navigation and accessibility
  inspection cover the editor tab, current-plan columns, history entries,
  source actions, and unavailable states in a real VS Code host.

## Data, permissions, privacy, and security

The activity snapshot is local project metadata stored under the Git
administrative directory at `.git/sdlc/command-center/`. It is not committed,
shared, or uploaded. It contains only identifiers, short task titles,
prerequisite identifiers, status values, and an update time. The SDLC skill
writes it; the optional dashboard reads it and never changes activity state.
The snapshot is bound to the attached session. It contains no prompt,
transcript, source code, credentials, or task output.

The dashboard treats the snapshot as untrusted input. It applies strict
versioned-schema and size validation, rejects linked files and unsupported
versions, and clears data on session detach or change. It does not execute
content from the file or grant any manager authority.

The proposed history reader is read-only and repository-confined. It must
not follow linked source files outside the selected repository, scan
unrelated repositories, upload documentation, or introduce a second
persistent copy of repository memory. Rendered text and source actions are
untrusted input; source navigation cannot execute commands supplied by
documents. History does not authorize approvals or manager acceptance.

## Constraints and dependencies

- The optional dashboard remains a VS Code extension using the existing
  built-in VS Code APIs; no extension runtime dependencies are introduced.
- Only trusted, local Git workspaces are supported, consistent with current
  Command Center attachment behavior.
- The activity snapshot is an additive contract separate from the existing
  session-attachment request and manager execution schemas.
- The board is a read-only presentation of SDLC skill-reported state, not
  proof of manager acceptance or independently verified execution.
- Existing manager views, approval boundaries, and manual execution
  selection remain unchanged.
- Version 2 intentionally supersedes the version-1 sidebar placement, not
  the version-1 snapshot schema or session isolation rules.
- This public source repository deliberately has no development `.sdlc/`
  memory. The PRD records this proposal; its absence is not an error and must
  not cause repository-specific memory to be bootstrapped here.
- History uses explicit local Markdown sources: root README, CHANGELOG,
  CHANGES, HISTORY, RELEASES and RELEASE-NOTES files; Markdown files directly
  inside `.sdlc/memory/`, legacy `project-memory/`, `docs/releases/` and
  `releases/`; and `docs/RELEASE-NOTES.md`.
- Reads are bounded to 64 sources, 256 KiB per file, and 50 displayed outcomes.
  Directory discovery is shallow. Oversized sources and discovery limits
  have visible diagnostics rather than silent truncation.
- Dated changelog and release sections qualify as documented outcomes.
  Other sources require checked Markdown tasks or outcome bullets under
  explicitly completed, shipped, released, or recent-changes headings.
  Future-work, planned, and unreleased sections do not qualify. Fenced code
  is never interpreted as an outcome.
- Latest means descending explicit ISO calendar date, with undated outcomes
  last and stable source-path/line ordering for ties. There is no inferred
  date or time-window cutoff. Exact title/date duplicates combine source
  references; distinct wording or dates remain distinct.
- Refresh uses the existing two-second visible-board polling interval,
  never overlapping refreshes. Hiding or closing the tab stops polling.

## Success measures

Behavioral acceptance criteria are sufficient. Success is established when
an SDLC plan is visible and updates in the board before manager execution,
status and prerequisite relationships are accurate, invalid or mismatched
data is not presented as current, and existing manager behavior is preserved.
Version 2 additionally requires an editor-area board that leaves sidebars
untouched and source-backed history that cannot be mistaken for active-task
completion.

## Open decisions

| Decision | Owner | Blocks approval | Resolution |
|----------|-------|-----------------|------------|
| Share plan state with collaborators or keep it local | Developer | no | Resolved by explicit approval of PRD v1: local-only storage under `.git/sdlc/command-center/`; no prompt or transcript data is retained. |
| Separate documented history from current-plan columns | Developer | no | Approved: a Recent completed work section, available across sessions. |
| Discover and interpret documented outcomes | Developer | no | Local-only sources and conservative extraction rules are specified above. Ambiguous prose is not proof of completion. |
| Define latest, bounds, refresh, and duplicate handling | Developer | no | Bounded local reads, explicit dates, undated-last ordering, exact title/date deduplication, and visible-only refresh as specified above. |
| Include hosted release data | Developer | no | Out of scope. Any network-backed source requires separate explicit approval. |

## Approval

- Status: Approved
- Approver: Developer
- Evidence: Version 1 was explicitly approved on 2026-11-24. The developer
  approved version 2 in the conversation on 2026-12-01: "approved, lets
  implement". Conservative local parsing and bounded display details above
  resolve implementation choices without adding network access or inferred
  task completion.
- Approved version: 2
