# Provider architecture proposal

**Status:** Approved design for M2 implementation. External providers remain
unselected and unqualified until separately chosen and tested.

## Purpose and current boundary

The SDLC control plane owns workflow, requirements, approvals, manager state,
history, and independent acceptance. The runtime owns execution mechanics.
The VS Code extension owns the developer experience. Providers are replaceable
execution capabilities, not workflow authorities.

The public implementation already has a VS Code Language Model API path, a
native VS Code agent-delegation path, and a manager-owned runtime bridge. It
does not have a general provider registry or external provider adapter set.
Extend the existing paths instead of replacing the manager or creating a
second scheduler.

## Provider kinds

**Model provider:** produces inference output for a request. It does not imply
workspace editing, tools, or an autonomous coding-agent lifecycle.

**Agent provider:** owns an autonomous session that may use tools and modify
workspace content. Its capabilities, permission boundary, and lifecycle must
be qualified separately.

A model provider must never be treated as an agent provider merely because
its model can generate code. Agent-provider selection must not silently
substitute a model-provider call.

## Proposed version-1 contracts

These are conceptual TypeScript shapes. M2 must adapt them to existing
repository conventions and reuse equivalent types where available.

```ts
type ProviderKind = "model" | "agent";

type ProviderCapability =
  | "chat"
  | "streaming"
  | "workspace-read"
  | "workspace-edit"
  | "terminal-execution"
  | "structured-output"
  | "tool-use"
  | "cancellation"
  | "parallel-sessions"
  | "usage-reporting";

interface ProviderDescriptor {
  id: string;
  name: string;
  kind: ProviderKind;
  contractVersion: number;
  sdlcCompatibility: string;
  capabilities: ProviderCapability[];
  availability: "available" | "unavailable" | "unknown";
  qualification: "unqualified" | "qualified" | "experimental";
  models?: ModelDescriptor[];
}

interface ModelDescriptor {
  id: string;
  providerId: string;
  contextCapacity?: number;
  capabilities: string[];
  costInformation?: {
    inputPrice?: number;
    outputPrice?: number;
    currency?: string;
    source: "authoritative" | "configured" | "unknown";
  };
}

interface ModelProvider {
  discover(signal: AbortSignal): Promise<ModelDescriptor[]>;
  generate(request: ModelRequest, signal: AbortSignal):
    AsyncIterable<ModelEvent>;
}

interface AgentProvider {
  discover(signal: AbortSignal): Promise<ProviderDescriptor[]>;
  startSession(request: AgentTaskRequest): Promise<AgentSession>;
  sendMessage(sessionId: string, message: string): Promise<void>;
  subscribe(
    sessionId: string,
    listener: (event: AgentEvent) => void
  ): Disposable;
  cancel(sessionId: string): Promise<CancellationResult>;
}
```

The public registry record must be strict and versioned. Unknown versions,
duplicate provider or model identities, invalid capability values, and
malformed events fail explicitly. Availability is an observation, not
qualification. Qualification binds the adapter implementation and tested
capability set to a compatible contract version.

The version-1 registry rejects autonomous `workspace-read`, `workspace-edit`,
`terminal-execution`, and `parallel-sessions` claims on both model providers
and their model descriptors. Agent providers may declare those capabilities,
but declaration alone never qualifies them or grants workspace permission.
This closes a validation gap; a previously accepted registry making such a
model claim now fails explicitly instead of being displayed as usable data.
Valid existing registry records and the native language-model adapter retain
their shape and behavior. The registry is discovered in memory, not persisted;
older installed consumers must be upgraded separately to enforce this check.
Adapter kind checks also reject operations of the other kind when inherited
from a prototype; valid same-kind class methods remain supported. Adapter
registration requires an explicit `contractVersion: 1`; missing and
unsupported versions fail with `E_PROVIDER_CONTRACT`. Older consumers cannot
enforce that check until updated, and previously accepted adapters without a
version must declare the supported version.

## Proposed registry responsibilities

The registry owns registration, explicit discovery, capability declarations,
availability snapshots, provider identity, supported model inventory, and
qualification evidence references. It does not own user consent, workspace
permissions, execution state, retry policy, approvals, or acceptance.

Discovery must be limited to configured or built-in providers. It must not
load arbitrary extension code, request credentials, or infer permission from
provider metadata. Capability claims remain unavailable for scheduling until
the adapter contract tests and relevant host qualification pass.

## Ownership and consumers

| Contract | Why it is needed | Existing equivalent | Owner | Consumer | Versioning and tests |
|---|---|---|---|---|---|
| Provider descriptor | Normalize identity, capability, availability, and qualification. | Current model inventory and host observations cover subsets. | Runtime registry | Command Center, router, scheduler | Strict schema version; contract tests for malformed and duplicate entries. |
| Model provider | Separate inference from agent execution. | Existing VS Code LM call path. | Runtime adapter | Bounded runtime and model router | Adapter contract version; streaming, abort, failure, and unknown usage tests. |
| Agent provider | Normalize autonomous session lifecycle. | Existing native VS Code delegation path. | Runtime adapter | Coordinator | Adapter contract version; event, receipt, cancellation, and unknown outcome tests. |
| Cancellation result | Avoid conflating request, local stop, provider acknowledgement, and remote termination. | Existing controls preserve local cancellation intent and unknown state. | Adapter plus manager receipt | Execution manager and UI | Closed versioned enum; test all distinctions and lost acknowledgements. |

The execution manager remains the consumer of consequential actions and the
only authority for state transitions. The runtime may propose and execute
within an already approved boundary, but it cannot approve, accept, change
task ownership, or widen policy.

## Identity, usage, and costs

Record requested and observed model/provider identities separately. A
requested model is not proof of effective routing. Store usage only when the
provider reports it with verifiable provenance. Distinguish provider-reported
cost from configured estimates. Missing token counts, billing, or attribution
remain unknown, never zero.

Do not store provider credentials in registry entries or execution history.
Use host-approved secret storage only when an adapter requires credentials.
Prompts, transcripts, source code, and raw provider output are not provider
registry data.

## Cancellation and unknown outcomes

Represent these as distinct states:

1. Cancellation requested.
2. Local execution stopped.
3. Provider acknowledged cancellation.
4. Remote execution confirmed terminated.
5. Remote outcome unknown.

Only direct provider evidence may establish provider acknowledgement or
remote termination. Local cancellation, elapsed timeout, UI closure, or a
thrown adapter call does not prove remote termination. Unknown outcomes block
redispatch until manager reconciliation.

## Adapter priorities and qualification

The proposal's priority is the existing VS Code Language Model API, then
Ollama, Claude Code, ACP-compatible agents, OpenAI/Codex, and other providers.
The list is a research order, not a support claim. Each adapter requires an
approved scope, documented API source, capability-specific contract tests,
Windows qualification where relevant, and explicit limitations.

The reviewed public VS Code extension APIs support direct language-model
requests and tools or plugins that extend agent mode. They do not expose a
general extension API for starting, observing, and cancelling arbitrary
autonomous agent sessions. See the official
[AI extensibility overview](https://code.visualstudio.com/api/extension-guides/ai/ai-extensibility-overview)
and [VS Code API reference](https://code.visualstudio.com/api/references/vscode-api).
M2 can qualify the existing VS Code Language Model adapter, but must report
the autonomous agent-session integration as unavailable and unqualified.
Do not treat the active host's native delegation tool as an extension API.

Do not manipulate undocumented extension internals or infer that model and
agent products from one vendor are the same provider.

## Compatibility and security

- Preserve the current manager, native execution request, execution plan, and
  record contracts. Any additions are independently versioned and additive.
- Keep the dashboard and runtime independently usable.
- Keep provider network access optional and explicit.
- Treat provider output and workspace content as untrusted.
- Never allow provider output to change approval, policy, permissions, manager
  history, or acceptance state.
- Keep credentials outside plans, prompts, logs, and persisted manager data.

## Decision record

The separation between model and agent providers is approved in
[ADR: provider abstraction](adr/provider-abstraction.md). Implement the
registry and native adapter first. Do not integrate an external adapter
until its provider, official API, and qualification scope are explicitly
selected.
