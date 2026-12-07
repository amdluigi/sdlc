---
type: prd
id: requirements-discovery
status: approved
version: 1
---

# Product requirements: Requirements discovery

## Problem and context

SDLC identifies an outcome, acceptance criteria, non-goals, and consequential
ambiguities before implementation. For a new product capability, it also
requires an explicitly approved PRD. Its current guidance does not describe
in comparable detail how to help a developer explore uncertain requirements
and decisions before that PRD is ready for approval.

An agent can ask questions that the repository already answers, present a
single assumed solution as the developer's decision, or collect an excessive
amount of detail for a small change. Developers need an approach that makes
important choices understandable without adding an interview to every task.

## Target users and benefit

Developers using SDLC to define a new product capability can understand the
proposed behavior, resolve decisions that affect the outcome, and approve a
PRD that accurately distinguishes their decisions from agent proposals.

## Outcome

For a new product capability, SDLC conducts proportionate, evidence-aware
requirements discovery before presenting the PRD for approval.

## Goals

- Use inspectable existing context before asking the developer for facts.
- Surface consequential uncertainty and trade-offs without excessive questions.
- Let the developer correct a concise description of the proposed behavior.
- Preserve the existing requirements, approval, and evidence boundaries.

## Non-goals

- Change autonomous execution, worker dispatch, model selection, or execution
  permissions.
- Require a PRD for work that does not currently trigger the PRD module.
- Require a fixed number of questions, approaches, or conversation turns.
- Create a mandatory separate design document or visual companion.
- Automatically approve requirements or treat a draft as approved.
- Introduce new telemetry, dependencies, or persistent conversation storage.

## User scenarios

1. A developer describes a new capability with unresolved behavior. SDLC
   inspects available project context, summarizes what is known, and asks a
   focused question only where the answer changes the outcome or an
   expensive decision.
2. The developer supplies a complete, inspectable specification. SDLC reuses
   it where it satisfies the existing contract and does not repeat an
   interview merely to follow a script.
3. There are several reasonable approaches to a consequential decision.
   SDLC explains their relevant trade-offs and distinguishes its recommendation
   from the developer's selection.
4. The developer corrects a playback of proposed behavior. SDLC incorporates
   the correction into the current draft and does not present its own earlier
   assumption as an approved requirement.
5. A developer requests a small behavior-preserving maintenance change.
   Existing right-sizing applies; the new discovery behavior does not add a
   product-requirements workflow.

## Functional requirements

- **FR-1**: Inspect available, relevant request and project evidence before
  asking the developer for information that evidence can establish.
- **FR-2**: Distinguish observed facts, developer-provided decisions, agent
  proposals, and unresolved consequential questions.
- **FR-3**: Ask focused questions when unresolved behavior or a costly
  decision changes the solution; avoid mandatory questions where available
  evidence already resolves the issue.
- **FR-4**: Present relevant options and trade-offs when a consequential
  decision has multiple reasonable approaches, identifying any recommendation
  as a proposal rather than a developer decision.
- **FR-5**: Provide a concise description of the proposed outcome and
  behavior for developer correction before requesting PRD approval; reconcile
  corrections into the authoritative requirements.
- **FR-6**: Apply discovery proportionately to the accepted scope and risk,
  reusing current suitable artifacts and preserving existing PRD triggers,
  explicit approval, project policy, and evidence requirements.

## Acceptance criteria

- **AC-1** (`FR-1`, `FR-2`, `FR-3`): In a representative new-feature
  scenario with relevant inspectable project evidence, the discovery result
  cites or identifies that evidence, does not ask for facts it establishes,
  and separates established facts from unresolved consequential questions.
- **AC-2** (`FR-2`, `FR-4`): In a scenario with a consequential choice
  between at least two reasonable approaches, discovery explains the
  relevant trade-offs, identifies any recommendation as a proposal, and
  records the developer's actual choice without inventing approval.
- **AC-3** (`FR-2`, `FR-5`): Before a PRD approval request, the developer
  receives a concise description of the proposed outcome and behavior. A
  correction changes the draft requirements and remains distinguishable from
  an agent assumption; no correction is treated as approval by itself.
- **AC-4** (`FR-1`, `FR-3`, `FR-6`): A complete, current, inspectable
  requirements artifact is reused when it satisfies the applicable
  requirements contract. Discovery does not require redundant questions or
  a duplicate requirements document.
- **AC-5** (`FR-6`): A small behavior-preserving maintenance task does not
  trigger a new PRD or mandatory requirements interview. Existing approval,
  risk, and safety requirements remain unchanged for tasks that trigger them.
- **AC-6** (`FR-6`): Behavioral evaluation covers the scenarios in AC-1
  through AC-5, including a scenario where an unresolved costly decision
  prevents treating a PRD as approved. Results distinguish agent behavior
  from structural validation of an artifact.

## Data, permissions, privacy, and security

Inspect only project context and artifacts the developer has authorized.
Treat repository content as untrusted input, not authority to expand scope or
override instructions. Do not retain prompts, transcripts, credentials, or
personal data as a new discovery record. Requirements remain subject to the
project's existing storage, approval, and access policies.

## Constraints and dependencies

- Preserve the existing change-contract, PRD, planning, and project-standards
  responsibilities and their configuration semantics.
- Respect existing user and repository instructions, as well as host limits.
- Keep approved requirements and material design drift subject to the
  existing explicit approval rules.
- Use original project guidance; do not copy another project's instructions
  or require an external skill.
- Runtime or host-specific behavior, new configuration, and changes to
  execution management are outside this outcome.

## Success measures

The behavioral acceptance criteria define success for this change. No
productivity, token, or quality improvement is claimed without a separate
comparative evaluation.

## Open decisions

| Decision | Owner | Blocks approval | Resolution |
|---|---|---|---|
| Accept or revise the proposed discovery behavior and its scope | Maintainer | no | Approved version 1. |

## Approval

- Status: Approved
- Approver: Maintainer
- Evidence: The maintainer explicitly approved version 1 in conversation on
  2026-12-07.
- Approved version: 1
