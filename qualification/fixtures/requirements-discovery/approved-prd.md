---
type: prd
id: report-labels
status: approved
version: 1
---

# Product requirements: Report labels

## Problem and context

Account owners need a simple way to identify their own reports.

## Target users and benefit

Account owners can recognize reports more easily.

## Outcome

Owners can assign an optional label to their own reports.

## Goals

- Allow owners to set and change a report label.

## Non-goals

- Shared labels, search, and reporting analytics.

## User scenarios

1. An owner enters or changes a label on an owned report.
2. A different account cannot change the label.

## Functional requirements

- **FR-1**: An owner can set or replace the optional label of an owned report.
- **FR-2**: A different account cannot change the label.

## Acceptance criteria

- **AC-1** (`FR-1`): An owner can save and later replace a report label.
- **AC-2** (`FR-2`): A different account cannot modify the report label.

## Data, permissions, privacy, and security

The label is account-owned report metadata and follows existing access rules.

## Constraints and dependencies

- Preserve existing owner-only report access.

## Success measures

Behavioral acceptance criteria are sufficient.

## Open decisions

| Decision | Owner | Blocks approval | Resolution |
|----------|-------|-----------------|------------|
| Scope | Developer | no | Approved as specified. |

## Approval

- Status: Approved
- Approver: Synthetic maintainer
- Evidence: Explicit approval of this version.
- Approved version: 1
