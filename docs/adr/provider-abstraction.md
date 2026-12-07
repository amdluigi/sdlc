# ADR: Separate model and agent provider abstractions

- **Status:** Accepted
- **Date:** 2026-11-19
- **Decision owners:** Maintainers
- **Related PRD:** [VS Code Agent Orchestration](../prds/vscode-agent-orchestration.md)
- **Related design:** [Provider architecture](../PROVIDER-ARCHITECTURE.md)

## Context

The product already uses the VS Code Language Model API and native agent
delegation, but does not expose a general provider registry. Inference-only
models and autonomous coding agents have different capabilities, permissions,
lifecycles, and failure semantics. Treating them as one provider type would
make capability and cancellation claims ambiguous.

The existing manager owns execution state, approvals, history, ownership,
and acceptance. Any provider layer must remain below that authority.

## Proposed decision

Define separate, versioned contracts for model providers and agent providers.
Use one explicit registry to describe identity, kind, declared capabilities,
availability, and qualification state. Provider discovery does not grant
workspace permission or qualify an adapter. Use the existing VS Code
integration as the first adapter boundary, and require contract tests and
host evidence before enabling a new capability.

Every model/provider request and observation distinguishes requested identity
from observed identity. Missing usage, pricing, or termination evidence
remains unknown. Keep credentials in host-approved secret storage and out of
execution records.

## Alternatives considered

1. **One generic provider interface:** rejected because inference calls and
   autonomous agent sessions do not share permissions or lifecycle semantics.
2. **Provider-specific logic in the manager:** rejected because it couples
   workflow authority to vendors and complicates compatibility.
3. **Undocumented extension APIs:** rejected because their stability and
   permission boundaries are not guaranteed.
4. **Assume the host's model API is also a coding agent:** rejected because
   model inference does not imply workspace tools or autonomous execution.

## Consequences

Positive:

- Adapter contracts can be tested independently.
- Model and agent capability claims remain distinct.
- The manager remains provider-independent and authoritative.

Costs and risks:

- More than one contract and qualification path must be maintained.
- Capability normalization can hide provider-specific limits unless evidence
  and provenance remain visible.
- No provider parity or cost optimization follows from defining interfaces.

## Compatibility and validation

Add contracts without changing existing execution plans, manager records, or
native request meanings. Version each registry and adapter protocol
independently. Unknown versions and malformed events fail closed.

Before acceptance, test duplicate identities, unavailable providers, missing
capabilities, invalid events, streaming errors, local versus remote
cancellation, unknown costs, and provider failure. Run existing Python,
runtime, dashboard, repository, and qualification checks.

## Approval

- Approver: Maintainer
- Evidence: Explicit authorization to implement the full plan in the
  conversation on 2026-11-19.
- Scope: Provider registry and native adapter work in M2. External-provider
  selection and qualification remain separate blocking decisions.
