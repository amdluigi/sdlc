---
type: prd
id: repository-board-task-details
status: approved
version: 1
---

# Product requirements: Repository board task details

## Problem and context

The repository board displays current-session activities as cards with a
title, status, and prerequisite states. It does not link an activity to
its detailed plan or other evidence. Developers need to investigate what an
activity means and monitor its progress without guessing where its details
are stored.

The existing version-1 activity snapshot deliberately contains only IDs,
titles, statuses, prerequisites, and update time. An activity may have no
durable detail document, and its session-reported status is not independent
manager acceptance. A detail view must not invent a source or silently
weaken those boundaries.

## Target users and benefit

Developers using the repository board can discover and open trustworthy
details for a task when they exist, and understand when they are unavailable.

## Outcome

A developer can select a current-plan task on the repository board to inspect
available details and navigate to an explicitly associated local source.

## Goals

- Make task details discoverable from each board card without memorized commands.
- Show available identity, status, prerequisite state, and associated detail
  source with clear provenance.
- Preserve the distinction between session-reported activity, repository
  documents, and independently accepted manager execution.
- Keep unavailable, stale, malformed, and unlinked details explicit.

## Non-goals

- Infer task details from prompts, transcripts, chat history, or arbitrary
  workspace content.
- Treat a task card, linked document, or worker result as manager acceptance.
- Dispatch, approve, cancel, or modify work from the board.
- Fetch remote resources, enable telemetry, capture secrets, or change existing
  project data without authorization.
- Invent a persistent project-wide roadmap or guarantee that all tasks have
  an associated document.

## User scenarios

1. A plan author explicitly associates an activity with a local plan entry.
   The developer opens the task details from its card and follows the source
   to inspect the relevant entry in the editor.
2. No durable detail source exists. The developer can inspect the activity's
   available status and prerequisites and sees that additional details are
   unavailable, rather than a misleading link.
3. A source is stale, missing, outside the trusted workspace, or no longer
   matches the activity. The board refuses navigation and explains why.
4. A developer uses keyboard or assistive technology to open and return from
   task details while the board updates or a session changes.

## Functional requirements

- **FR-1**: Provide a discoverable, keyboard-operable action on each current
  activity to inspect its available details.
- **FR-2**: Show the activity identity, status and prerequisite states, their
  session-reported provenance, and the availability of associated detail
  sources.
- **FR-3**: Allow navigation to an explicitly associated, validated local
  task-detail source when available, without inferring an association from
  titles, arbitrary documents, or chat content.
- **FR-4**: Distinguish missing, stale, invalid, inaccessible, or untrusted
  detail sources from available sources and refuse unsafe navigation.
- **FR-5**: Preserve existing version-1 plan publishers and boards, session
  isolation, existing history links, and manager acceptance authority.
- **FR-6**: Keep task-detail handling read-only, bounded, and local; do not
  retain prompts, transcripts, source code, credentials, or raw task output
  as board activity data.

## Acceptance criteria

- **AC-1** (`FR-1`, `FR-2`): Each valid activity exposes an accessible action
  that opens details with its identity, status, prerequisite states, and a
  label that the activity status is session-reported.
- **AC-2** (`FR-2`, `FR-3`): A current explicitly associated local source
  can be opened at the matching task detail; an activity without a source
  states that additional source details are unavailable.
- **AC-3** (`FR-3`, `FR-4`, `FR-6`): Missing, changed, malformed, out-of-root,
  linked, or inaccessible sources cannot navigate outside the trusted
  workspace or be presented as a verified matching source.
- **AC-4** (`FR-4`, `FR-5`): Session switch, detach, trust loss, and stale
  source data cannot leave another task's details active or navigate from an
  obsolete selection. Existing version-1 publishers and board behavior
  continue to work.
- **AC-5** (`FR-1`, `FR-5`): Real-host checks cover pointer and keyboard
  activation, accessible names, focus restoration, status changes, and narrow
  and wide layouts. Existing history and manager behavior remain unchanged.
- **AC-6** (`FR-2`, `FR-5`, `FR-6`): Details never imply manager acceptance
  or contain automatically captured prompts, transcripts, source code,
  credentials, or raw task output.

## Data, permissions, privacy, and security

Task associations may reveal project-relative document paths and task
identifiers. The selected local workspace and its owner control these
documents. Keep associations bounded, session-scoped, Git-excluded where
stored locally, and free of private chat or execution output. Recheck
workspace trust, path confinement, source identity, and session binding
before navigation. Treat source data and webview messages as untrusted.

## Constraints and dependencies

- Preserve the existing version-1 activity snapshot's strict field contract.
- Existing repository-history navigation demonstrates local source handling
  but must not be used to guess a current task's detail source.
- The new association contract, how a plan author supplies it, and source
  matching must be designed and reviewed before implementation.
- Session-plan progress and advanced-view organization in the sidebar are
  covered separately by [session-plan-sidebar](./session-plan-sidebar.md);
  neither outcome depends on the other.
- No extra dependency, automatic external service, or deployment is assumed.

## Success measures

The acceptance criteria provide observable evidence of usefulness and safety;
no adoption or speed metric is established.

## Open decisions

| Decision | Owner | Blocks approval | Resolution |
|----------|-------|-----------------|------------|
| Explicit source-association format, publisher and compatibility strategy | Maintainer | no | Approved: a separate, optional, bounded session-local association published explicitly by the plan author; keep the version-1 snapshot unchanged so older readers continue to work. |
| Matching and freshness rules for a task entry in a changing document | Maintainer | no | Approved: associate a task ID with a confined local Markdown plan and its content digest; require one matching structured task entry and recheck session, trust, file identity, and digest before opening it. A changed or ambiguous document is unavailable until republished. |
| Details presentation and focus-return behavior | Maintainer | no | Approved: an accessible task-details disclosure on the board, with a source action when available; restore focus to the originating task or a named board status when it disappears. |

## Approval

- Status: Approved
- Approver: Maintainer
- Evidence: The maintainer approved version 1 in an earlier conversation on 2026-12-06. That conversation is not part of this public repository.
- Approved version: 1
