---
type: implementation-plan
prd-path: docs/prds/repository-board-task-details.md
prd-id: repository-board-task-details
prd-version: 1
---

# Repository board task details

## Outcome and boundaries

Each card exposes a native details disclosure with session-reported identity,
status and prerequisites. An optional explicit source association links a task
to one uniquely matching Markdown task-table row in the trusted repository.
Unassociated tasks state that no source is available. No chat inference,
manager acceptance, remote navigation, or task mutation is introduced.

The maintainer approved version 1 of the PRD in an earlier conversation that
is not part of this public repository. This is
the separate task-detail outcome, layered over the sidebar for a combined local
preview only. No merge, commit, or public release is authorized by that preview.

The subsequent 2026-12-06 follow-up authorizes completion and the public PR
workflow for the combined change. Merge remains gated on actual-host
acceptance; the preview approval alone did not grant that authority.

## Interface and invariants

Preserve the version-1 activity snapshot. A separate optional
`.git/sdlc/command-center/task-details.json` contains a version, kind,
session ID, plan ID, timestamp and bounded associations with task ID,
repository-relative Markdown path, row number and SHA-256 source digest.
The explicit publisher accepts an implementation plan path, not arbitrary
URLs. The digest covers UTF-8 content without an optional BOM. Require exactly
one matching task-table row outside code fences. Recheck source confinement,
digest, row, task membership, session and workspace trust before navigation.
Limit sources and associations; errors remain visible on the corresponding card.

Reuse the repository-history confined file reader, retaining its original
history-source allowlist in the history wrapper. It cannot directly read
implementation plans because that allowlist intentionally excludes them.
Do not duplicate its safe file-open and identity checks.

Reuse the existing one visibility-aware refresh lifecycle. Only resolve detail
sources when the board is visible, not for the compact sidebar. Cache nothing
on disk except explicit associations; source body text never enters board data.
Keep the details disclosure and source-button focus through refresh and move
focus to the board status if a task disappears or session changes.

## Tasks and verification

| Task | PRD refs | Outcome | Prerequisites | Consumes | Produces | Execution | Verification |
|------|----------|---------|---------------|----------|----------|-----------|--------------|
| detail-contract | FR-3, FR-4, FR-5, FR-6; AC-2, AC-3, AC-4, AC-6 | Bound associations and safe source resolution | none | v1 activity snapshot | task-detail-contract | sequential | Red/green source tests for matching, changed, linked, missing, malformed, wrong-session and escaping paths |
| detail-disclosure | FR-1, FR-2, FR-4, FR-5; AC-1, AC-2, AC-4, AC-5 | Accessible card details and safe navigation | detail-contract | task-detail-contract | card-details | sequential | Native disclosure/action tests, refresh focus, trust recheck and session isolation |
| detail-verification | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6; AC-1, AC-2, AC-3, AC-4, AC-5, AC-6 | Verified local preview | detail-disclosure | card-details | verified-preview | sequential | Dashboard tests/check, publisher tests, validators, packaging and user host check |

## Rollout and rollback

Preview audience is the maintainer's VS Code Insiders installation only.
Keep the previous local VSIX for rollback. Failure signals are missing cards,
unsafe navigation, stale selections or lost focus. Actual-host acceptance
remains pending until observed; automated tests are not UI certification.

## Verification and preview status

Final independent review found that a pipe-prefixed note could be mistaken
for a task-table row. A regression reproduced the erroneous publication;
matching now requires a header, Markdown separator and matching column
count outside fences. Notes after blank lines, fenced examples and isolated
pipe-prefixed text cannot produce task links. Duplicate real rows remain
ambiguous. The documented install filename now matches the package version.

Final packaging inspection also found VSCE lowercases the bundled README
filename. A red/green command regression covers the source and packaged
guide names so the new guide action works on case-sensitive filesystems.

The 140-test dashboard suite, syntax checks, two package staging tests and
repository validator pass. Source and disclosure regressions were observed
failing before implementation. Independent review found that an already-open
editor could contain unsaved content different from the source digest; a
failing regression confirmed it and navigation now checks the opened document
identity and text before showing it.

The maintainer requested installation into the current VS Code Insiders
installation for manual testing. The local preview retains the sidebar update
and includes task details. The active sidebar plan was republished as three
completed implementation activities and one blocked host-verification
activity. Its explicit source association uses a Git-local copy of the
existing public implementation plan, not inferred content or private material.
This avoids editing the separate coverage feature checkout's tracked files.

Actual-host acceptance remains pending. No public release or merge is claimed.
