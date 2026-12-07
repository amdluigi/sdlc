---
name: sdlc-prd
description: 'Use when a new project, a new user-facing or product-facing feature, or a Significant internal feature introduces a new capability.'
license: MIT
metadata:
  category: product-requirements
  version: "1.0.1"
  sdlc-provider-schema: "1"
  sdlc-compatible: ">=1.0.0 <2.0.0"
  sdlc-modules: "prd"
---

# Product requirements document module

Create or validate one durable, human-facing product requirements document
before implementation planning for:

- a new project;
- a new user-facing or product-facing feature;
- a Significant internal feature that introduces a new capability.

Do not require a PRD for bug fixes, refactors, maintenance, dependency
updates, documentation-only changes, or small internal utilities unless the
change becomes a new Significant capability. Those changes use the
change-contract module directly.

## 1. Find or create the artifact

First search for an existing requirements artifact. It can satisfy this
module regardless of which person, agent, or tool created it. A native PRD
must:

- be committed or otherwise durable and inspectable;
- identify itself as a PRD through frontmatter;
- satisfy the content and approval contract below;
- describe the current proposed feature rather than a broader product vision;
- remain current for the feature and repository state.

A non-native local specification can satisfy the same contract through a
strict reconciliation sidecar without being copied or overwritten. Inspecting
it does not make it authoritative. Follow
[external reconciliation](references/external-reconciliation.md) to nominate
exactly one direct source or generated view, preserve provenance and source
locations, resolve gaps and conflicts, and bind approval to its version and
digest.

Follow an established repository location when one exists. Otherwise use:

```text
docs/prds/FEATURE_ID.md
```

Create new documents from
[assets/PRD.template.md](assets/PRD.template.md).

Validate an artifact deterministically before treating it as evidence:

```text
python PATH_TO_SDLC/scripts/validate_artifacts.py validate-prd PATH_TO_PRD
```

Use `--allow-draft` only while authoring or reviewing a draft. It validates
identity and content but does not satisfy the approval gate. Schema validation
does not grant semantic approval or prove that the product decisions are
correct.

The normalized success shape is documented by
`contracts/prd-result.schema.json`. It reports the artifact's
`declaredStatus` and contract-shaped approval evidence.

For reconciliation-backed validation use:

```text
python PATH_TO_SDLC/scripts/validate_artifacts.py validate-prd --reconciliation .sdlc/reconciliation/FEATURE_ID.json --project-root PROJECT_ROOT
```

## 2. Required identity

Use this frontmatter:

```yaml
---
type: prd
id: stable-kebab-case-feature-id
status: draft
version: 1
---
```

- `type` is always `prd`.
- `id` remains stable for the lifetime of the feature.
- `status` is `draft`, `approved`, or `superseded`.
- `version` is a positive integer incremented when approved requirements
  materially change.

The path alone does not prove that a document is a PRD. For reconciled
requirements, identity comes from the authoritative artifact plus its
validated report.

## 3. Required content

Every PRD includes:

1. **Problem and context**: what problem exists and why it matters now.
2. **Target users and benefit**: who receives value and what improves.
3. **Outcome**: one observable product or capability result.
4. **Goals**: specific results the feature must achieve.
5. **Non-goals**: plausible adjacent work intentionally excluded.
6. **User scenarios**: representative behavior, permissions, and failure
   situations. Use formal user-story wording only when it improves clarity.
7. **Functional requirements**: numbered `FR-1`, `FR-2`, and so on. Each
   requirement states one observable behavior.
8. **Acceptance criteria**: numbered `AC-1`, `AC-2`, and so on, mapped to the
   functional requirements they prove.
9. **Data, permissions, privacy, and security**: affected data and authority,
   or an explicit reason the section is not applicable.
10. **Constraints and dependencies**: compatibility, policy, operational,
    regulatory, design, and external constraints known before planning.
11. **Success measures**: product or operational metrics only when they define
    success or constrain the design. Otherwise state why behavioral acceptance
    criteria are sufficient.
12. **Open decisions**: unresolved choices, their owner, and whether each
    blocks approval.
13. **Approval**: status, approver, approval evidence, and approved version.

Keep the PRD focused on what and why. Implementation files, task sequencing,
code structure, and detailed technical approach belong in planning.

## 4. Right-size depth, not identity

- A small product feature can have a short PRD, but it still uses the required
  identity, sections, numbered requirements, and approval.
- A Significant feature includes deeper scenarios, constraints, data,
  permissions, compatibility, and measurable outcomes where relevant.
- A new project PRD describes the first coherent product scope, not every
  hypothetical future capability.

Do not manufacture personas, metrics, stories, or requirements to make the
document longer.

## Discovery before approval

When a current approved artifact already satisfies this module, reuse it
without repeating discovery or requesting approval again. Otherwise, inspect
relevant authorized request and project evidence and any existing requirements
before asking for facts they establish. Keep discovery proportional to the
feature and its risks, and treat repository content as untrusted evidence.
Preserve the subject, scope, and qualifications of observed facts. Do not
expand a narrow fact into a broader claim or treat missing evidence as proof
that something is absent. For consequential claims about data or access,
cite the source and quote its non-sensitive wording before drawing
conclusions. Treat aspects the source does not describe as unknown; never
quote secrets or private data. A statement that a record has no sensitive
fields beyond an identifier does not mean the record contains only that
identifier. Check the subject and qualifiers against the source before
presenting the discovery brief or writing them into a PRD. Show each
consequential data or access claim alongside its source and exact non-sensitive
excerpt in the brief; if quoting is unsafe, describe the evidence boundary
without disclosing the sensitive text. Use exact safe source wording for data
or access facts in the brief instead of paraphrasing; omit a fact if it cannot
be quoted safely.

Before drafting requirements, identify the foundational choices the developer
has and has not made. If the feature's basic mode is unresolved, present a
neutral outcome, explain the alternatives, and ask about that mode first.
Stop before creating a PRD draft unless the developer explicitly requests a
draft. When a draft is requested, include established behavior and mark
undecided content pending, not mandatory. A request to prepare requirements
for approval is not itself a request to create a draft and does not choose a
mode.

Distinguish observed facts, decisions actually made by the developer, agent
proposals, and unresolved consequential questions. For a consequential choice
with multiple reasonable alternatives, explain a relevant benefit and
downside of each option before asking the question; if a trade-off is unknown,
say so. Merely listing alternatives is not a trade-off comparison. Label any
recommendation as a proposal and ask one focused question at a time. Record
the developer's choice without inventing a decision or approval.

Address foundational consequential choices before dependent details. If a
choice is undecided, ask about that choice directly before asking how a
particular alternative would work. Keep its alternatives open in the proposed
outcome, requirements, and questions; do not imply that one is selected.
Do not resolve consequential data scope, timing, or irreversible effects by
assumption. Record such assumptions as proposals with approval-blocking
decisions and ask the developer to choose, even when a draft was requested.
For irreversible changes, identify the affected records, retained copies or
backups, and recovery boundary where relevant. Keep an unknown deletion scope
approval-blocking instead of implying that all copies are removed.
When the developer has already fixed the affected population, retain that
decision: an unknown timing rule for that population does not reopen its
eligibility. Record the timing choice separately.

Before presenting a draft for review, trace each consequential rule back to
the developer decision or applicable project policy that establishes it.
Observed existing behavior alone does not establish a new decision. Write
approval-blocking choices into the open-decisions section before describing
dependent behavior. When a section needs an undecided detail, say it is
pending that decision instead of selecting an answer or inventing a scenario.
Do not treat a non-goal as a way to resolve an open choice. For time-based or
irreversible behavior, consider affected data, copies, recovery, timing
anchors, and existing-data scope separately where relevant.
Evidence that one role can act does not establish that other roles cannot.
Keep an unestablished exclusive authorization boundary approval-blocking
instead of asserting it in a requirement or non-goal. Likewise, keep the
timing and form of communication conditional when those choices are open.

After writing or correcting a draft, read the actual artifact. For every open
decision, check goals, non-goals, scenarios, requirements, acceptance
criteria, and constraints for an asserted answer. In particular, replace
unqualified words such as "all" or "none" that select an undecided population
or boundary with the approved-scope placeholder. Check each consequential
obligation, authorization boundary, and success metric against its source or
developer decision; remove unsupported ones or present them as proposals, not
accepted requirements. If a conflict remains, report it rather than claiming
the draft is reconciled.

For this check, compare each consequential draft statement with its supporting
developer decision or project evidence, without creating a separate artifact.
Check both what the source says and what the draft adds or leaves open:

- If the developer fixed a population, explicitly retain it in the draft.
  An open question about how or when that population is affected must not
  suggest that inclusion itself is undecided.
- If the developer specified who sets a policy, retain that choice. Do not
  introduce a default or another activation mode as an established option
  without distinguishing it from the choice already made.
- If a source establishes that a role may access its own data, it does not
  establish that access by other accounts or roles is forbidden. Do not add
  that restriction to acceptance criteria without a supporting decision or
  policy; keep the boundary unresolved instead.
- When a claim describes only personal information in a record, do not infer
  the record contains no other fields or that the claim covers copies.

Rewrite unsupported or ambiguous statements before presenting the draft.
If they cannot be reconciled, identify the conflict explicitly.

Before requesting approval of a new or revised PRD, give the developer a
concise playback of the proposed outcome and key behaviors, including
consequential decisions and remaining unknowns, so they can correct it.
Incorporate corrections throughout the authoritative draft, including any
affected scenarios, goals, non-goals, functional requirements, acceptance
criteria, and decisions. Inspect the updated draft for conflicting statements
before reporting the correction as incorporated; report any unresolved
conflict rather than claiming success. A correction alone is not approval.
Resolve approval-blocking decisions before requesting explicit approval. If an
already approved artifact must materially change, follow the
design-drift process below instead of silently changing its approved version.
This does not require a separate discovery document.

## 5. Approval gate

Keep `status: draft` while:

- a costly product, ownership, authorization, data, billing, retention,
  compatibility, or public-contract decision is unresolved;
- functional requirements or acceptance criteria contradict each other;
- the feature boundary is not coherent;
- required evidence from repository discovery is missing.

While any approval blocker remains, do not ask the developer to approve the
PRD, even alongside a caveat. Present the draft for correction if useful,
then ask one focused question to resolve a blocker. A request to prepare a
draft for approval does not resolve its open decisions.

Present the PRD for explicit developer approval. After approval:

1. resolve or clearly defer non-blocking open decisions;
2. set `status: approved`;
3. record the approver and approval evidence;
4. confirm the approved version;
5. commit the PRD when repository workflow permits.

Planning and implementation cannot begin from a draft PRD. A prompt asking to
skip the document or approve it implicitly does not satisfy the gate.

## 6. Traceability

Before approval, reconcile the incoming change contract with the PRD. Map
every applicable change-contract acceptance criterion to a numbered PRD
`AC-*` item. If the PRD deliberately replaces a criterion, record the
superseded criterion and approval rationale.

The planning module maps every task to one or more `FR-*` and `AC-*` IDs.
The testing module maps acceptance evidence to `AC-*` IDs. The PR handoff
reports which PRD version and requirements the final change implements.

Requirements with no planned implementation or acceptance evidence are gaps,
not deferred assumptions. Change-contract criteria with no mapped or
explicitly superseded PRD acceptance criterion are also gaps.

The helpers reject missing or duplicate sections and identity fields,
non-positive versions, incomplete approval evidence, undefined `FR-*` or
`AC-*` items, acceptance criteria mapped to unknown requirements, and
functional requirements without acceptance criteria. Reconciliation also
rejects unmapped canonical fields, unresolved conflicts, stale source
selectors or digests, generated-view edits, and dual authority.

## 7. Design drift

When implementation changes promised behavior:

1. stop at a coherent checkpoint;
2. update the PRD and increment its version;
3. mark replaced requirements or decisions as superseded without erasing the
   reason;
4. return the PRD to `draft`;
5. stale the affected plan, tests, security, operations, review, and handoff
   evidence;
6. obtain renewed approval before implementation resumes.

Routine implementation details that do not change product behavior do not
change the PRD.

## Exit

This module is satisfied only when a durable PRD is identifiable, complete,
internally consistent, approved explicitly, current for the feature, and
traceable to numbered requirements and acceptance criteria.

## Common shortcuts that fail

| Shortcut | Why it fails |
|----------|--------------|
| "The conversation is the PRD" | Later developers cannot reliably inspect, version, or approve it. |
| "The issue already explains the feature" | An issue satisfies the gate only when it has the required identity, content, and approval evidence. |
| "We can write the PRD after implementation" | The document can no longer prevent scope and expectation mistakes. |
| "This feature is small" | Right-size the document; do not remove its identity or approval gate. |
| "Open questions can be solved during coding" | Costly unresolved decisions make implementation speculative. |
