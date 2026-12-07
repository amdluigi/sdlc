---
type: prd
id: code-coverage-evidence
status: approved
version: 1
---

# Product requirements: Code-coverage evidence

## Problem and context

SDLC asks developers to verify acceptance and regression behavior, but it
does not establish an inspectable numerical code-coverage result for a
project. The existing SDLC module coverage report concerns lifecycle
capabilities, not executed lines or branches. Developers need to understand
whether a project's own tests meet its chosen coverage policy without
mistaking a percentage for proof of correctness.

Different projects use different languages, tools, baselines, exclusions,
and release policies. The product must not impose one universal threshold or
pretend that an unavailable measurement is a passing result.

## Target users and benefit

Developers using SDLC on an existing software project and maintainers
reviewing a change can inspect the project's coverage evidence and understand
its limits alongside ordinary acceptance and regression evidence.

## Outcome

An SDLC-guided change can report an attributable code-coverage measurement
against an explicitly selected project policy, or state clearly why that
measurement is unavailable.

## Goals

- Use the project's chosen coverage tool and policy.
- Make the measured revision, scope, metric, exclusions, and outcome clear.
- Preserve project-specific thresholds and meaningful behavior tests.
- Distinguish missing, incomplete, and stale evidence from a passing result.

## Non-goals

- Require every project to meet an identical coverage percentage.
- Cap test coverage at 70%, or treat a numerical result as proof of quality.
- Install tools, modify project policy or CI, run arbitrary commands, or
  transmit coverage data without the applicable developer authorization.
- Replace acceptance, regression, security, or risk-based testing.
- Support every language or coverage format in an initial release.
- Change the meaning of SDLC's existing lifecycle coverage report.

## User scenarios

1. A developer has a current coverage report and project-defined threshold.
   The SDLC handoff identifies the measured scope, percentage and threshold,
   links the evidence, and explains whether the policy is met.
2. A project has no supported tool or current report. The developer sees an
   unavailable result and an actionable explanation, not a fictional 0% or
   a pass.
3. A coverage report is from an older revision, has no usable denominator,
   or excludes important files. The handoff identifies the limitation rather
   than presenting the measurement as complete current coverage.
4. A developer proposes a threshold appropriate to an existing baseline.
   The project owner chooses whether to adopt or enforce it. A suggested 50%
   initial floor and 70% aspiration are examples, not mandatory defaults.

## Functional requirements

- **FR-1**: Identify the project's explicit coverage policy or report that
  a policy is not established.
- **FR-2**: Present a coverage measurement with its tool, revision, metric,
  measured scope, denominator, percentage, and known exclusions when those
  fields are available from the selected evidence.
- **FR-3**: Compare an eligible measurement with the applicable
  project-defined threshold and distinguish meeting it from falling short.
- **FR-4**: Report missing, malformed, incomplete, stale, unsupported, or
  zero-denominator evidence as unavailable or limited, with its reason.
- **FR-5**: Identify code coverage separately from lifecycle-module coverage
  and preserve the requirement for behavior-focused test evidence.
- **FR-6**: Respect existing project policy and explicit authorization for
  tool execution, installation, data retention, and policy changes.

## Acceptance criteria

- **AC-1** (`FR-1`, `FR-2`, `FR-3`): For an explicitly selected, current,
  supported report and project threshold, the result identifies the source,
  tool, revision, metric, scope, denominator, percentage, known exclusions
  and threshold, and correctly reports whether the threshold is met.
- **AC-2** (`FR-1`, `FR-4`): Missing policy, missing tool or report, malformed
  report, unsupported metric, stale revision, incomplete scope and zero
  denominator are each distinguishable from a current passing result.
  Unknown values are not silently replaced with zero or a success.
- **AC-3** (`FR-3`, `FR-5`): Threshold-boundary tests distinguish values
  below, at and above the chosen threshold. Coverage above 70% is never
  rejected solely for being above 70%, and the handoff does not imply that
  reaching a percentage proves behavioral correctness.
- **AC-4** (`FR-5`): The code-coverage result is labeled separately from
  SDLC lifecycle-module coverage; missing acceptance or critical-path tests
  remain visible even if a numerical threshold is met.
- **AC-5** (`FR-6`): Inspecting or reporting evidence does not install a
  tool, change a threshold, rewrite CI, enable telemetry, or transmit
  project data. Any proposed policy or tool change remains a separately
  authorized action.

## Data, permissions, privacy, and security

Coverage reports may contain project paths and other sensitive metadata.
Treat report contents as untrusted; do not execute report content or send it
to an external service. Respect workspace boundaries and project access
permissions. Any persistent storage, sharing, or automatic collection needs
an explicit approved contract. Preserve unavailable and unknown fields.

## Constraints and dependencies

- Project standards own project-specific commands, thresholds and exclusions.
- Preserve existing SDLC configuration, reporting and testing behavior.
- Reuse installed project tooling where it can provide reliable evidence.
- Initially support LCOV line records from Node's built-in test coverage
  reporter; unsupported evidence is explicitly unavailable.
- The supported declared tool names are `Node.js built-in test coverage`
  and `Node.js`. The declaration remains operator-provided, not authenticated.
- Tool installation and changes to dependencies require separate review and
  authorization.

## Success measures

Acceptance criteria establish whether the outcome is usable and honest.
Any project-specific percentage is measured under that project's chosen
denominator and policy; it is not a product-wide success metric.

## Open decisions

The initial implementation uses these conservative choices within the
approved requirements. They are implementation assumptions, not individual
choices attributed to the maintainer.

| Decision | Owner | Blocks approval | Resolution |
|----------|-------|-----------------|------------|
| Initial evidence format and supported toolchain | Maintainer | no | LCOV line records emitted by Node's built-in test coverage reporter; other formats and metrics are unavailable. |
| Policy location, threshold semantics, and existing baselines | Project owner | no | Explicitly select an existing project policy and its minimum line-coverage threshold for each assessment; no default or automatic policy change. A threshold is inclusive and never a ceiling. |
| Required measurement fields, revision binding, and freshness proof | Maintainer | no | Require the selected report, tool, declared revision, explicit source scope, exclusions, counts, and threshold for comparison. Compare the declared revision to the current project revision, but identify provenance and freshness as operator-declared, not independently proven by LCOV. Missing, mismatched, dirty, or incomplete evidence cannot be a current passing result. |
| Advisory versus enforcement and CI integration | Maintainer | no | Advisory reporting only; do not modify CI or block delivery based on a percentage. |
| Changed-code coverage in the first scope | Maintainer | no | Deferred; report the explicitly selected total line scope only. |

## Approval

- Status: Approved
- Approver: Maintainer
- Evidence: The maintainer explicitly approved version 1 in conversation on
  2026-12-06. The implementation assumptions above resolve the prior open
  decisions without asserting that the maintainer separately selected them.
- Approved version: 1
