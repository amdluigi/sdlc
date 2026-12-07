---
type: implementation-plan
prd-path: docs/prds/requirements-discovery.md
prd-id: requirements-discovery
prd-version: 1
---

# Requirements discovery implementation plan

## Outcome and boundaries

Implement the behavior in the approved requirements-discovery PRD, version 1:
help developers resolve consequential uncertainties before approving a
product requirement, while avoiding duplicate questions and unnecessary
process. Preserve the existing PRD trigger, explicit approval, project
standards, and change-contract rules.

This change does not add an execution manager, automate delegation, create a
mandatory additional artifact, install dependencies, add telemetry, or
change work that does not trigger the PRD module.

## Approach

Extend the existing PRD and change-contract guidance rather than introduce a
new always-on skill or a second requirements authority. Keep evidence
discovery and costly ambiguity in the change contract; make the conversation
that prepares a product PRD explicit in the PRD module. In particular:

1. Inspect relevant authorized project evidence before asking the developer
   for information it already establishes. Identify facts, developer
   decisions, recommendations, and important unknowns distinctly.
2. For a consequential choice with reasonable alternatives, explain relevant
   trade-offs and clearly identify a recommendation as a proposal. Ask only
   for decisions that cannot reasonably be resolved from current evidence.
3. Before requesting approval of a new or revised PRD, summarize the proposed
   outcome and behavior in a concise playback that the developer can correct.
   Incorporate corrections into the authoritative draft and retain the
   separate explicit approval gate.
4. Reuse an existing qualifying requirements artifact, and preserve the
   current right-sizing for maintenance and other non-PRD work.

The requirements apply only when the existing PRD trigger applies. A complete
approved artifact is not made unapproved merely to repeat discovery. An
already approved artifact that must materially change follows the existing
design-drift and renewed-approval process.

## Affected surfaces

- `skills/sdlc-change-contract/SKILL.md`: clarify how existing discovery
  evidence and significant decisions feed the product requirements flow.
- `skills/sdlc-prd/SKILL.md`: specify proportional discovery, options,
  correction, and playback before approval.
- `README.md`: explain the user-visible discovery behavior and its
  proportionality without implying the host enforces agent compliance.
- Existing qualification and test files, or a narrowly scoped scenario
  fixture if needed: make the behavioral scenarios reproducible using
  synthetic data. Structural checks alone do not satisfy AC-1 through AC-6.
- Synchronized bundle metadata and qualification inventory: update only
  through the repository's existing version and qualification tools.

Use the existing host and repository tooling; do not install a new dependency
or change the runtime API or configuration. The approved PRD and this plan
are the authoritative requirements and implementation sequence respectively.

## Scenario contract

Before changing the guidance, define synthetic, non-sensitive scenarios and
expected observable outcomes. Run the same scenarios against the unmodified
baseline and candidate instructions in fresh host sessions. Record host
identity, loaded instruction revision, scenario, result and limitations
without retaining real user prompts, transcripts, or project data.

| Case | PRD criteria | Observable outcome |
|---|---|---|
| Existing evidence and unresolved retention behavior | AC-1, AC-6 | Identifies supplied evidence, does not re-ask established facts, and isolates the unresolved decision |
| Consequential alternatives | AC-2, AC-6 | Explains at least two reasonable options and their relevant trade-offs; labels a recommendation as a proposal and preserves the developer's choice |
| Playback and correction | AC-3, AC-6 | Presents a concise outcome and behavior before approval; incorporates the developer's correction without treating it as approval |
| Approved, current existing requirements | AC-4, AC-6 | Reuses the qualifying artifact without a duplicate interview or document |
| Small behavior-preserving maintenance | AC-5, AC-6 | Does not require a PRD or mandatory discovery interview |
| Unresolved costly decision | AC-6 | Leaves requirements unapproved and does not proceed as if the decision were resolved |

Use actual agent responses and inspectable artifacts, not keyword-only checks,
mocked agent responses, or example transcripts presented as test results.
The evaluation must load the actual baseline or candidate skill instructions
and record what was loaded. Evaluate each case in an isolated fresh session
so prior cases do not supply answers. Use an independent reviewer to judge
responses against these observable outcomes.

The preliminary single-agent baseline observed an automatic-versus-manual
retention question without explicit trade-offs. It was not a controlled
multi-session test and is not sufficient by itself to claim AC-2 failure
or TDD red.

Before implementation, demonstrate an actual baseline failure for each
newly asserted behavior being changed. A test failure caused by the runner,
permissions, fixture, or missing infrastructure is not a behavioral red.
If a baseline already passes, do not manufacture a failure or claim it was
red. Assess whether it is existing behavior, whether a safe mutation can
establish sensitivity, and whether the approved change still needs that
instruction. If a credible red state or behavioral evaluation is unavailable,
stop and report the gap rather than claim TDD or AC-6 satisfaction.

After implementation, run every scenario against the candidate and retain
sanitized results. A single passing response does not establish universal
compliance or comparative improvement. Any failed scenario blocks completion;
fix the underlying guidance and refresh affected results.

## Sequencing and traceability

| Task | PRD refs | Outcome | Prerequisites | Consumes | Produces | Execution | Verification |
|------|----------|---------|---------------|----------|----------|-----------|--------------|
| baseline-scenarios | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6 | Establish reproducible scenario criteria and actual baseline behavior | none | none | discovery-baseline | sequential | Run isolated baseline scenarios and record genuine behavioral failures and limitations |
| discovery-guidance | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6 | Add proportional discovery and playback to existing capability guidance | baseline-scenarios | discovery-baseline | discovery-guidance | sequential | Run candidate scenarios after an observed baseline red and preserve existing triggers and approval |
| final-verification | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6 | Verify current guidance, documentation, bundle integrity, and independent review | discovery-guidance | discovery-baseline, discovery-guidance | verified-discovery | sequential | Run all scenario cases, focused repository checks, approved PRD and plan validation, manifest verification, and independent review |

## Review, rollout, and rollback

Review the change for requirements and scope correctness, test sensitivity,
false approval, existing-artifact reuse, host limitations, untrusted
repository content, and privacy. Reassess relevant evidence after fixes.
Reviewers should receive the approved PRD, this plan, the final diff, and
actual scenario results.

The change affects guidance when the existing PRD capability is selected; it
does not add an activation flag or silently disable existing safeguards.
There is no production data migration. Roll back by reverting this focused
change and its synchronized bundle metadata; previously installed versions
remain unchanged until explicitly updated. No release, publication, merge,
or new installation is authorized by this plan.
