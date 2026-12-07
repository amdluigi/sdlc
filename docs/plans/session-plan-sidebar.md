---
type: implementation-plan
prd-path: docs/prds/session-plan-sidebar.md
prd-id: session-plan-sidebar
prd-version: 1
---

# Session-plan sidebar implementation plan

## Outcome and boundaries

Deliver a compact Command Center Overview that shows the validated current
session plan without a manager execution, opens the repository board, and
provides explicit access to the existing manager-oriented views. Session
activity remains session-reported; manager acceptance remains manager-owned.

Target user: a developer using the SDLC VS Code extension who needs a quick
read on current work without opening empty manager sections.

In scope: reuse the existing version-1 `.git/sdlc/command-center/plan.json`
reader; share its bounded polling and validated state between the editor
board and Overview; update Advanced view visibility; preserve existing manager
commands and diagnostics; add focused extension tests and document the new
navigation.

Out of scope: task-detail source associations, new plan fields or publishers,
manager workflow changes, project-wide roadmap persistence, chat/transcript
inference, installation, release, or telemetry.

## Design and constraints

The approved specification is `docs/prds/session-plan-sidebar.md`,
`session-plan-sidebar` version 1. The maintainer explicitly approved this
version on 2026-12-06. Its approval, not this plan's structural validation,
authorizes planning.

Use the dashboard's built-in VS Code `TreeDataProvider`, `TreeView` visibility
events, `PlanBoardProvider`, and strict `activity_plan.readPlanSnapshot`
validation. Keep one bounded plan poller while either the Overview or editor
board is visible; do not introduce a second reader or timer. The Overview
projects the same validated snapshot, status, and error code as the board.
Showing or hiding Advanced changes only view visibility; it never discovers
providers or selects, starts, or accepts manager work.

When ready, show the plan ID and all six exact status counts. List at most
three active tasks, ordering blocked, failed, then in-progress and preserving
plan order within each status; disclose any additional active count. Keep the
board and Advanced actions in the Overview. Loading, no session, no plan,
untrusted or unavailable workspace, stale snapshot, malformed snapshot, and
read failure remain distinguishable. Clear previous state immediately on
session, root, or trust changes.

Compatibility delta: no schema, serialized field, publisher, or existing
command changes. New view visibility and internal tree-item action commands
are additive and consumed only within this extension. The existing manager
views and command IDs remain available in Advanced and continue to use their
current manager-authority checks. No independent external consumer or
versioned contract requires migration.

Security touchpoints: trust and local-root rechecks, session binding, stale
and malformed snapshot handling, output labels, and diagnostic exposure.
Continue using the validated reader and VS Code text-rendered TreeItems; do
not add untrusted HTML or persist/transmit new data.

Performance/concurrency hypothesis: with the board and Overview both visible,
validated plan reads remain bounded to at most one read per existing 2-second
poll interval, with no overlapping read; this matches the board's current
cadence and avoids duplicated file I/O. Baseline: the board currently reads
only while visible. Verify reader-call counts, overlap suppression, visibility
transitions, cancellation by generation/session change, and resumed polling
with the existing deterministic timer seam. This is a resource bound, not a
claim of lower latency or broader performance improvement.

Accessibility/runtime matrix: actual VS Code TreeView at 320x600 and
260x450 content areas at 100% zoom; keyboard and pointer access to board and
Advanced; accessible labels; overview/error/loading/empty/ready states;
advanced reveal/hide; board open and closed; wide and narrow sidebar. Check
clipping and scrolling and record actual host dimensions. The publisher does
not control native VS Code TreeView layout, so host evidence is required.

No dependency, data migration, configuration, or new production boundary is
introduced. Rollback is a focused revert of this dashboard change and
associated docs; existing v1 plan files remain readable and untouched.

## Tasks and verification

| Task | PRD refs | Outcome | Prerequisites | Consumes | Produces | Execution | Verification |
|------|----------|---------|---------------|----------|----------|-----------|--------------|
| shared-plan-feed | FR-1, FR-2, FR-5, FR-6; AC-1, AC-2, AC-4, AC-6 | One validated plan state and one visibility-aware poller serve the sidebar and board | none | version-1 snapshot reader | shared-session-plan-state | sequential | Red/green timer-seam tests for change notification, stale/error clearing, trust/session invalidation, no duplicate reads, and board-only/sidebar-only/both-visible polling |
| compact-session-overview | FR-1, FR-3, FR-5, FR-7; AC-1, AC-2, AC-7 | Render session provenance, plan identity, exact status counts, bounded prioritized activity list, and explicit unavailable states | shared-plan-feed | shared-session-plan-state | session-overview-projection | sequential | Red/green TreeDataProvider tests for exact counts, task priority/order, three-item cap, remaining count, errors, empty states, accessible labels, and title truncation |
| advanced-navigation | FR-3, FR-4, FR-5; AC-3, AC-4, AC-5 | Keep Overview as the default view and reveal preserved manager views only through an explicit action | compact-session-overview | session-overview-projection | advanced-view-navigation | sequential | Red/green extension-host seam tests for default-hidden sections, show/hide, preserved commands, no provider discovery or manager action, and visible diagnostics |
| integrated-verification | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, FR-7; AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7 | Validate full flow, compatibility, docs, viewport and keyboard behavior | advanced-navigation | shared-session-plan-state, session-overview-projection, advanced-view-navigation | verified-session-sidebar | sequential | Dashboard tests/check; repository and PRD/plan validators; package/version validation; actual VS Code host and keyboard checks at both contracted sizes; final diff review |

## Files and rationale

- `packages/sdlc-dashboard/plan_board.js`: share the existing validated plan
  state and visibility-aware refresh lifecycle with Overview.
- `packages/sdlc-dashboard/command_center.js`: project bounded session
  progress and explicit Advanced navigation without conflating manager state.
- `packages/sdlc-dashboard/extension.js`: bind Overview visibility, session
  changes, trust loss, and navigation to existing providers.
- `packages/sdlc-dashboard/package.json`: default to one Overview view and
  conditionally contribute preserved manager views.
- `packages/sdlc-dashboard/test/plan-board.test.js` and
  `packages/sdlc-dashboard/test/extension.test.js`: exercise the live
  subscription, visible experience, and unchanged manager boundary.
- `packages/sdlc-dashboard/README.md` and the dashboard package/version
  metadata: document navigation and retain repository versioning policy.
- `docs/prds/session-plan-sidebar.md` and this plan: record approved product
  contract, traceability, implementation decisions, and verification.

## Sequence and review

Write failing plan-feed tests, implement the shared subscription, and run the
focused plan-board tests. Then write failing overview projection tests and
implement the compact view. Finally write failing extension/view-contribution
tests and implement Advanced navigation. Run full dashboard tests and syntax
checks after each integration stage; perform host accessibility and
compactness checks against AC-5 and AC-7. End with repository validation,
version/qualification checks, and final review.

Review perspectives: correctness and scope, tests and failure modes,
security and trust, API compatibility, performance/concurrency, and
accessibility/UX. No operations or data-migration specialist action is
triggered because this change adds neither persistent formats nor deployment
or production boundaries.

## Acceptance evidence map

- AC-1: plan-feed and overview projection tests; integrated v1 snapshot test.
- AC-2: no-session, no-plan, loading, stale, invalid, unreadable, session
  switch, detach, trust-loss, and old-state clearing tests.
- AC-3: default view contributions, board command, Advanced reveal/hide, and
  no-discovery assertions.
- AC-4: manager selection changes leave session projection unchanged; existing
  manager command and selection regression suite.
- AC-5: extension tests plus actual VS Code keyboard and pointer checks across
  ready/error states and both contracted viewport sizes.
- AC-6: existing version-1 parser/publisher tests and proof that no snapshot
  contract or new persisted/transmitted content was added.
- AC-7: actual-host measurements and overflow/focus evidence for 320x600 and
  260x450 content areas with representative titles.

## Verification status

The entries below record earlier work and are not in chronological order.
They describe the evidence and host state at the time, not qualification of
the current bundle or a current installation.

After coverage merged in the earlier repository history, its main branch was
integrated with a normal merge into the draft Command Center branch. The
historical pull requests are not present in the current public repository.
Only bundle version/inventory conflicts required resolution and regeneration
for 1.2.10. The coverage code was unchanged in that integration. Integration
checks at the time passed: 142 dashboard tests, 50
coverage/qualification/public-release tests,
syntax, two staging tests, repository and manifest validation, and the
rebuilt dashboard 0.5.3 VSIX. This did not complete actual-host acceptance;
the then-current pull request remained draft. No final-preview installation
was performed at that point.

The 2026-12-06 follow-up approved finishing explanatory guidance and the PR
workflow. Advanced tools now names session tracking and manager selection
separately, provides a per-source "When information appears" disclosure, and
opens the bundled README in the editor for wrapping setup guidance. Short
labels retain full hover and accessible descriptions, including manager
diagnostics. Status counts use three bounded pairs rather than two long
lines; full canonical status names remain accessible. Both changed behaviors
were observed failing in focused tests before implementation.

Final-preview host verification is not complete: an explicit install/run
confirmation could not be collected while the maintainer was unavailable.
Two attempts to exercise the currently installed board were interrupted by
active user input; no UI action completed. Do not bypass these boundaries or
substitute the old preview's rendering for evidence of the final revision.
Prepare a draft PR, not a merge-ready change, until host acceptance is done.

Final automated evidence for dashboard 0.5.3: 142 dashboard tests, syntax
checks, two package staging tests and the final VSIX build pass. Repository,
qualification inventory and both approved PRD/plan pairs are validated.
Independent review covered correctness, tests, safety, compatibility and UX.
Its install-filename and false task-table association findings were fixed
with fresh regression evidence. The final packaged guide filename is also
covered. No host acceptance or final-preview installation is claimed.

The maintainer's installed-host feedback exposed an incomplete Advanced
experience: toggling it revealed mostly empty manager sections. The approved
refinement gates manager-dependent sections on current selection and provides
a compact Advanced tools setup with explicit selection, purpose guidance and
manager diagnostics. The Agents provider view remains independently
available and defaults collapsed. Visibility follows validated manager
selection changes, cancellation, failure and detach; it never starts work.
The extension seam regression failed against the previous visibility rule
before this correction. Existing board and task-source behavior is preserved.

Earlier refinement evidence: dashboard 0.5.2 passed all 140 dashboard tests,
syntax checks, both package staging tests, repository validation, PRD/plan
validation and bundle 1.2.8 manifest verification. The 0.5.2 VSIX was installed
in the maintainer's existing VS Code Insiders. Its changed JavaScript files
match tested source exactly; the installed manifest matches except for
VS Code's added installation metadata. No dependency or schema changed.

At that checkpoint, readiness remained blocked on actual-host keyboard,
focus, lifecycle and both contracted sidebar-size checks, and the installation
needed a window reload before manual testing. Automated seams do not establish
visual fit. The then-proposed rollback was to restore the previous 0.5.1
preview if the refinement regressed navigation; no tracked repository or
manager data was migrated. No public merge or release had been performed at
that point.

Earlier automated verification passed: 138 dashboard tests, dashboard syntax checks,
the host-test syntax check, repository validation, PRD and plan structural
validation, package staging tests, and qualification-manifest verification.
The changed `test/host.js` assertions were syntax-checked but not executed in
an isolated VS Code host.

At that checkpoint AC-5 and AC-7 remained unverified. No actual-host keyboard
or pointer qualification, viewport measurement, or clipping check had been
performed for this change. Do not treat the automated suite or prior 0.4.1
host evidence as a substitute for current acceptance evidence.
