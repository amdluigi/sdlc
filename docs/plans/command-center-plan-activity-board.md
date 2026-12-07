---
type: implementation-plan
prd-path: docs/prds/command-center-plan-activity-board.md
prd-id: command-center-plan-activity-board
prd-version: 2
---

# Command Center repository board implementation plan

Implement approved PRD `command-center-plan-activity-board` version 2.
This plan supersedes the version-1 sidebar implementation plan, not its
snapshot format or manager-authority boundaries.

## Approach and scope

Reuse `PlanBoardProvider`, its text-only webview, session attachment,
snapshot reader, two-second visible-only polling, and existing Node tests.
Replace the sidebar WebviewView with a repository-bound WebviewPanel in
the active editor group. Preserve all eight manager trees.

Add one dependency-free `repository_history.js` reader because the existing
`activity_plan.js` only validates strict session JSON and cannot discover
Markdown outcomes. Keep source discovery, extraction, bounds and navigation
validation together. History has no persistence or network boundary.

The board shows repository identity, the existing four status columns, and
a separate source-linked Recent completed work section. Use VS Code theme
tokens, semantic headings, visible keyboard focus, responsive columns, and
explicit loading, no-plan, no-history and source-error states.

| Task | PRD refs | Outcome | Prerequisites | Consumes | Produces | Execution | Verification |
|------|----------|---------|---------------|----------|----------|-----------|--------------|
| editor-board | FR-2, FR-3, FR-5, FR-6, FR-7, FR-8, AC-2, AC-3, AC-4, AC-5, AC-6, AC-8 | Open one repository board editor tab without changing the sidebar; reopen explicitly; stop on hide or close | none | none | editor-board | sequential | Red/green Node host-seam tests for panel creation, reuse, focus, detach, trust, and unchanged manager behavior |
| local-history | FR-9, FR-10, FR-11, AC-9, AC-10, AC-11 | Read bounded local Markdown outcomes with provenance, stable ordering, deduplication, and source diagnostics | editor-board | editor-board | repository-history | sequential | Red/green real-filesystem tests for every source type, explicit completion, dates, duplicates, malformed UTF-8, links, bounds, and missing sources |
| history-interface | FR-5, FR-6, FR-7, FR-9, FR-10, FR-11, AC-4, AC-5, AC-6, AC-9, AC-10, AC-11, AC-12 | Render independent plan/history states and validated local source actions without restoring stale data | local-history | repository-history | repository-board | sequential | Red/green DOM and provider tests for inert text, keyboard actions, unavailable states, current-source validation, and late reads after switching or closing |
| qualification | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, FR-7, FR-8, FR-9, FR-10, FR-11, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-8, AC-9, AC-10, AC-11, AC-12 | Document behavior and compatibility; verify the complete board and manager regression surface | history-interface | repository-board | verified-board | sequential | Dashboard tests/check, portable helper tests, packaging, repository/artifact validation, actual isolated VS Code host and rendered keyboard/reflow checks; independent review |

## Contracts and boundaries

- Attachment and plan snapshot schema version 1 remain unchanged. Old
  publishers keep working. New command `sdlc.commandCenter.openBoard` opens
  the attached repository or explicitly picks a trusted workspace folder.
- Keep `sdlc.commandCenter.planBoard.focus` as a compatibility alias for
  clients of the previous view command. The sidebar view contribution is
  intentionally removed; the manager tree contributions remain.
- Each open repository gets at most one panel. Session data remains isolated;
  detaching clears plan and history and invalidates pending reads. Closing a
  panel disposes its poller and handlers. Subsequent requests in the same
  session must not reopen a closed tab or steal focus.
- History entries carry an opaque ID, title, explicit date or null, and
  source-relative path/line references. Source messages carry only an ID
  and reference index, never caller-selected paths, URIs or commands.
- Recheck trust, open workspace membership, file confinement and current
  entry content before source navigation. Use VS Code text-document APIs,
  never arbitrary URI or command execution.
- Bound history to 64 shallow-discovered sources, 256 KiB each, and 50
  displayed deduplicated entries. Report source errors, discovery overflow
  and display truncation. Refresh plan and history independently so one
  failure cannot hide the other.
- Preserve visible-only polling and single-flight reads. Test session
  replacement, detach, close/reopen, hidden tabs and trust loss while reads
  or source actions are in flight. Read work is bounded, not a background
  repository crawler.

## Verification, review and rollback

The host API is the declared external seam; Markdown parsing and filesystem
tests use real inputs and real temporary repositories. Map tests to AC-1
through AC-12 and preserve existing helper tests for the unchanged snapshot.
Review correctness, security/confinement, compatibility, accessibility and
concurrency. Record actual-host limitations honestly.

No dependency, data migration, telemetry, release, or production operation
is involved. Revert this focused change to restore sidebar placement; stored
session snapshots and manager records require no rewrite. Package the new
dashboard independently and do not install into the user's editor or publish
without authorization. Preserve public context in this PRD, plan and
architecture, not development `.sdlc/` memory.

## Sidebar navigation correction

Historical direction: the later
[session-plan sidebar specification](../prds/session-plan-sidebar.md)
supersedes the instruction below to show all eight sections by default.
Manager-dependent sections now require an explicit selection.

The developer clarified that moving the board must not leave the Command
Center sidebar looking like a board-only extension or require remembering a
Command Palette action. This corrects discoverability under FR-7 and FR-8;
the approved board placement, data contracts and manager authority do not
change.

- Keep all eight native sections visible before a manager execution is
  selected. Reuse their existing honest empty and not-refreshed states.
- Add an accessible Open Repository Board row and native title-toolbar action
  in Overview, both using the existing editor-board command. Selecting a
  manager execution must not remove the launcher.
- Prove the visibility and launcher regressions red before implementation.
  Run dashboard tests and syntax checks, qualify the actual native sidebar
  flow, review the focused delta, rebuild, and install into the running IDE
  channel. These checks extend AC-6, AC-8 and AC-12 evidence.
- Do not add a sidebar webview, automatic manager selection, background work,
  a new data source, or another execution authority.
