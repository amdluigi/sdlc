# SDLC

[`sdlc`](skills/sdlc) is one portable [Agent Skill](https://agentskills.io)
for AI-assisted software delivery. It guides an agent from a request to one
reviewable change using current, inspectable evidence across seven delivery
phases: inception, triage, design, implementation, verification, delivery,
and operate.

The repository ships a suite: one control plane skill named `sdlc`, and one
implementation skill per lifecycle capability, named `sdlc-<capability>`. The
control plane binds each capability to an implementation and loads it only
when its task triggers apply. Installing the suite gives you all of them.
Installing a single implementation on its own is also supported, and gives you
that discipline without the gates the control plane enforces.

[![Development managed by SDLC across seven delivery phases: inception, triage, design, implementation, verification, delivery, and operate. Verification can return the change to an earlier phase when evidence changes.](docs/images/sdlc-development-flow/01-development-lifecycle.svg)](docs/SDLC-DEVELOPMENT-FLOW.md)

## Choose your path

| Goal | Start here |
|------|------------|
| Use SDLC in a project | [Use SDLC](#use-sdlc) |
| Check or repair the installation | [Operating commands](#operating-commands) |
| Configure modules or organization behavior | [Configure or extend SDLC](#configure-or-extend-sdlc) |
| Inspect the opt-in supervised execution preview | [Native execution](docs/NATIVE-EXECUTION.md) |
| Inspect opt-in retry, pause and cancellation-intent controls | [Execution controls](docs/EXECUTION-CONTROLS.md) |
| Record separately consented, explicitly supplied execution observations | [Execution telemetry](docs/EXECUTION-TELEMETRY.md) |
| Assess selected Node line-coverage evidence | [Code-coverage evidence](skills/sdlc-testing/references/code-coverage.md) |
| Analyze selected execution history and review inactive estimate proposals | [Execution insights](docs/EXECUTION-INSIGHTS.md) |
| View an explicitly exported snapshot in an optional native VS Code tree | [Snapshot dashboard](packages/sdlc-dashboard/README.md) |
| Contribute to the skill or prepare a release | [Maintain and release SDLC](#maintain-and-release-sdlc) |

## Start here

The bundle version is synchronized across the plugin, marketplace, core skill
and qualification manifest. Every new content-changing commit advances it;
see the [version policy](CONTRIBUTING.md#version-every-content-commit).
Merging a new version does not update previously installed copies.

Install SDLC in the project where your agent works:

```bash
npx skills add amdluigi/sdlc --skill '*'
```

This installs the `sdlc` control plane and the implementations it binds. The
control plane does not contain them, so installing `--skill sdlc` on its own
gives you an orchestrator with nothing to orchestrate. See
[Install SDLC](#install-sdlc) for the plugin and for installing a single
implementation on its own.

Then make a normal request, for example:

> Use SDLC to add a validated settings endpoint.

The agent evaluates the request and the repository before loading the
applicable internal guidance. You do not invoke lifecycle modules yourself.
For the first non-trivial task, review and commit the project resources
described in [Project setup](#project-setup).

## What SDLC does

SDLC helps agents avoid treating a successful happy path as proof that a
change is ready. It:

- defines one coherent outcome and identifies the affected boundaries;
- reuses current evidence from people, CI, other agents, or other workflows;
- establishes contracts before implementation when contracts are at risk;
- applies test-first implementation to changed behavior;
- evaluates specialist concerns such as accessibility, compatibility, data,
  security, observability, performance, and dependencies only when relevant;
- verifies the final revision and prepares a human-readable handoff.

The amount of process scales with risk. A small behavior-preserving change
stays light. A public API change, migration, authentication change, or
user-facing feature receives stronger planning, verification, and review.

```mermaid
stateDiagram-v2
    [*] --> Triage
    Triage --> Blocked: critical ambiguity
    Triage --> Contract: scope and invariants understood
    Contract --> Assertions: interfaces and schemas agreed
    Assertions --> Implement: failure assertions ready
    Implement --> Verify: minimal slice complete
    Verify --> HumanGate: evidence current
    HumanGate --> Implement: revision needs fixes
    HumanGate --> [*]: handoff ready
    Contract --> Triage: scope changes
    Implement --> Triage: blast radius expands
    Verify --> Triage: evidence stale or regression found
    Blocked --> [*]
```

Human decisions remain authoritative. SDLC asks for clarification or approval
when an ambiguity, product decision, or risk cannot be resolved from
inspectable repository evidence.

For the complete visual explanation, see the
[SDLC development flow](docs/SDLC-DEVELOPMENT-FLOW.md).

## Delivery phases

Every module belongs to a category, and every category belongs to one of
seven delivery phases. The grouping is declared in the
[module registry](skills/sdlc/modules/registry.json) and is machine readable.

| Phase | Purpose |
|-------|---------|
| `inception` | Establish memory, standards, requirements, and a plan |
| `triage` | Fix scope, invariants, and root cause before building |
| `design` | Lock contracts and qualify specialist risk |
| `implementation` | Build thin, test-first, verified slices |
| `verification` | Prove acceptance, readiness, and independent review |
| `delivery` | Decide the release and hand off a reviewable change |
| `operate` | Contain production harm and convert gaps into improvements |

A phase gate is the entry gate, meaning the earliest evidence gate at which
the phase participates. `inception` and `operate` declare no gate, because
they sit outside the per-change state machine and therefore carry no
blocking authority over a single change.

Phase is a grouping and presentation layer. Module resolution happens per
capability, so a phase never binds a provider on its own.

[docs/DELIVERY-PROFILE.md](docs/DELIVERY-PROFILE.md) is generated from the
registry and shows which provider currently serves each capability.
Regenerate it after changing configuration:

```bash
python skills/sdlc/scripts/delivery_profile.py render \
  --registry skills/sdlc/modules/registry.json \
  --output docs/DELIVERY-PROFILE.md
```

## What SDLC provides

`sdlc` is a compact orchestrator backed by internal modules. Each one belongs
to a delivery phase, so you can see which part of the lifecycle it serves:

| Phase | Module | Responsibility |
|-------|--------|----------------|
| `inception` | `project-memory` | Preserve architecture, decisions, rules, active context, and terminology |
| `inception` | `project-standards` | Apply repository-specific stack and delivery policy |
| `inception` | `prd` | Require an approved, traceable product requirements document for new capabilities |
| `inception` | `planning` | Plan the minimum complete change |
| `triage` | `change-contract` | Define one coherent outcome, acceptance criteria, non-goals, impact, and PR boundary |
| `triage` | `debugging` | Reproduce, localize, and fix root causes |
| `design` | `api-compatibility` | Classify consumer-visible contract changes and prove transition behavior |
| `design` | `data-migration` | Prove safe migration sequencing, integrity, resumability, and recovery |
| `design` | `security-auth` | Check security, authentication, and authorization risks |
| `design` | `performance-concurrency` | Establish performance, contention, resource, and load-correctness evidence |
| `design` | `accessibility-browser` | Qualify changed rendered flows, interaction states, and accessibility behavior |
| `design` | `dependency-supply-chain` | Assess third-party necessity, provenance, reproducibility, advisories, and licenses |
| `design` | `observability` | Design and validate bounded, privacy-aware logs, metrics, traces, and alerts |
| `implementation` | `tdd` | Enforce red, minimal green, and refactor for changed behavior |
| `implementation` | `implementation` | Deliver thin, verified, safe, reversible slices |
| `verification` | `testing` | Own final acceptance coverage and verification |
| `verification` | `review` | Run risk-scaled independent review perspectives |
| `verification` | `operational-readiness` | Plan reversibility, rollout, observability, and post-change validation |
| `delivery` | `pr-handoff` | Inspect the final diff and prepare a human-readable readiness decision |
| `delivery` | `release-launch` | Make an evidence-backed release decision and verify post-release state |
| `operate` | `incident-response` | Contain production harm, preserve evidence, verify recovery, and track corrective actions |
| `operate` | `continuous-improvement` | Turn recurring process gaps into inactive, reviewable extension candidates |

`.sdlc/config.json` lists these modules in this same order, so the file reads
top to bottom as the lifecycle.

A module is an interface. The skill serving it is an implementation, shipped
as `sdlc-<capability>` beside the control plane. The orchestrator uses the
[module registry](skills/sdlc/modules/registry.json) to evaluate triggers,
evidence contracts, and existing evidence before loading only the unresolved
guidance. The domain modules remain trigger-lazy, so a backend-only change
does not automatically load browser guidance and an unchanged locked
dependency does not automatically trigger supply-chain work.

If an implementation skill is not installed, SDLC does not fail. It reports
the capability as missing, names the skill that would restore it, and
continues without that phase.

## Use SDLC

Follow [Start here](#start-here) to install the skill, then give the agent a
normal feature, fix, refactor, or review request. See
[Install SDLC](#install-sdlc) for host-specific installation options.

### Examples

Ask for the engineering outcome. SDLC selects the relevant internal modules
and evidence gates for the task:

```text
Use SDLC to add a validated settings endpoint. Preserve existing API
compatibility and include focused tests.
```

```text
Use SDLC to diagnose why duplicate webhook deliveries create two invoices.
Reproduce the issue, identify the root cause, add a regression test, and
implement the smallest safe fix.
```

```text
Use SDLC to add pagination to the orders API. Identify current consumers,
define the transition contract, and verify backward compatibility.
```

```text
Use SDLC to review this branch for security, correctness, test coverage, and
operational risks. Do not change code unless I approve a fix.
```

```text
Use SDLC to prepare version 1.2.0 for release. Verify the release criteria,
rollback posture, rollout signals, and post-release checks before declaring it
ready.
```

SDLC uses project configuration and task evidence to right-size the work. It
does not run every module merely because the request mentions SDLC.

## Example: payment retries

A retry around a payment call can look correct while charging a customer
twice after a timeout. With SDLC, the agent first inspects the caller,
provider adapter, persistence model, webhook path, retry policy, and existing
idempotency behavior.

Before implementation, it makes the critical boundaries explicit: the
idempotency-key format and scope, payload matching, provider correlation,
replay response, persistence boundary, retry window, timeout ambiguity, and
error schema. Tests then cover replaying the same request, rejecting a
different payload under the same key, reconciling a provider timeout without
a second charge, and concurrent persistence conflicts. Only then does the
agent make the smallest complete implementation change and verify the
resulting data path and operational signals.

## Project setup

On the first non-trivial task, SDLC creates `.sdlc/config.json` from the
bundled
[configuration template](skills/sdlc/assets/sdlc-config.template.json) when
it is missing. You can also create it yourself at any time with
[`/sdlc-init`](#operating-commands). Either way it is never overwritten once
it exists, because it records decisions you made. With the default
configuration:

- all core modules are enabled but are loaded only when their triggers apply;
- project memory is created under `.sdlc/memory/` when needed;
- project standards can propose a `PROJECT-STANDARDS.md` file;
- private local aggregate measurement is disabled.

Review and commit the project-owned files so teammates and agents share the
same delivery policy and durable context. Do not place secrets, credentials,
customer data, or raw sensitive material in project memory or configuration.

## Operating commands

Three operations manage the installation itself. SDLC runs them when it
needs to, and you can run them directly.

| Command | Does | Never |
|---|---|---|
| `/sdlc-init` | creates `.sdlc/config.json` from the template | overwrites an existing configuration |
| `/sdlc-check` | reports every capability under its delivery phase as `ok`, `MISSING`, or `disabled` | touches the network or changes a file |
| `/sdlc-download` | installs the bundled implementations a check found missing | installs anything you have not accepted |

A check reads as the lifecycle:

```text
verification (enters at gate 5)
  ok       operational-readiness      bundled
  disabled review                     disabled in configuration
  MISSING  testing                    install sdlc-testing

22 capabilities: 19 ok, 2 missing, 1 disabled

to complete this installation:
  npx skills add amdluigi/sdlc --skill sdlc-testing
```

Slash commands exist in the Claude Code plugin. Everywhere else the same
three operations run as a script, with identical behavior:

```bash
python scripts/manage_install.py init --project-root .
python scripts/manage_install.py check --project-root . \
  --registry modules/registry.json --sdlc-version 1.0.0 \
  --provider-root <skills directory> --host-profile filesystem
python scripts/manage_install.py download --project-root . ... [--run]
```

`check` exits 0 when the installation is whole and 1 when something enabled
has no implementation, so it also works as a CI guard.

## Configure or extend SDLC

Use the bundled [configuration template](skills/sdlc/assets/sdlc-config.template.json)
to make an explicit project policy decision about module activation.

Configuration controls which safeguards are active. A request to skip a
module does not override the committed configuration. Disabling a module is
an explicit project policy decision and is disclosed in SDLC's final report.

The skill supports approved replacement instruction providers for individual
core modules and project-local extensions for organization-specific behavior.
Extensions augment the core skill; they cannot disable enabled safeguards,
execute arbitrary scripts, or activate without explicit review and a
committed configuration change.

For the module model, triggers, evidence contracts, provider boundary, and
extension lifecycle, see [Architecture](docs/ARCHITECTURE.md). The
[module registry](skills/sdlc/modules/registry.json) is the authoritative
list of internal modules and their responsibilities.

### Module policy

`.sdlc/config.json` is the file you edit, and it is shaped by the lifecycle.
Every module sits under the delivery phase that invokes it, so the phase
names are in the file itself:

```json
{
  "schemaVersion": 4,
  "phases": {
    "inception": {
      "project-memory": true,
      "project-standards": true,
      "prd": true,
      "planning": true
    },
    "triage": {
      "change-contract": true,
      "debugging": true
    },
    "design": {
      "api-compatibility": true,
      "data-migration": true,
      "security-auth": true,
      "performance-concurrency": true,
      "accessibility-browser": true,
      "dependency-supply-chain": true,
      "observability": true
    },
    "implementation": {
      "tdd": true,
      "implementation": true
    },
    "verification": {
      "testing": true,
      "review": true,
      "operational-readiness": true
    },
    "delivery": {
      "pr-handoff": true,
      "release-launch": true
    },
    "operate": {
      "incident-response": true,
      "continuous-improvement": true
    }
  },
  "extensions": {
    "project": {},
    "global": {}
  },
  "measurement": {
    "enabled": false
  }
}
```

These are the same seven phases as the
[delivery phases table](#what-sdlc-provides) and the lifecycle diagram, in
the same order. To change how a phase is served, find the phase and edit the
module under it.

Which phase a module belongs to is owned by the
[module registry](skills/sdlc/modules/registry.json), not by this file.
Moving a module to another phase is rejected:

```text
phases.operate.testing belongs to delivery phase verification; module
placement is owned by the registry and may not be changed by configuration
```

Without that rule a module could be moved to a phase that is checked later
or not gated at all, which would let configuration weaken a safeguard
instead of turning it off in the open.

Each module takes one of four values:

| Value | Meaning |
|-------|---------|
| `true` | Use the bundled implementation. You have not decided, so SDLC may raise a competing installed skill with you |
| `false` | Disable the module. Disclosed in SDLC's final report |
| `{"provider": "bundled"}` | Keep the bundled implementation, decided. SDLC stops asking |
| `{"replaceWith": "<skill-id>"}` | An external skill serves this module |
| `{"replaceWith": ["<skill-id>", "<skill-id>", ...]}` | You have committed to replacing this module but not yet to which of two or more candidates should do it |

`true` and `{"provider": "bundled"}` run identical instructions. They differ
only in whether you have made a decision.

A module is an interface, and the skill that serves it is an implementation.
Each bundled implementation is named after the interface it serves, so
`sdlc-testing` serves `testing`. To see which implementation every interface
is currently bound to, read
[the delivery profile](docs/DELIVERY-PROFILE.md). The `sdlc-` prefix is
reserved, so no external skill can claim a bundled name.

`change-contract`, `review`, `operational-readiness`, and `pr-handoff` accept
only `true` or `false`. Each renders the judgment that permits a change to
advance, so delegating one would let a provider authorize its own
progression.

If you already have a configuration written before this shape existed,
SDLC upgrades it in place the next time it reads it. Schema versions 1
through 3 are still accepted, your decisions are preserved, and the file is
rewritten under `phases`. There is nothing to run.

### Replace a bundled module with an external skill

SDLC ships its own implementation for every capability and depends on no
external skill. Installing other workflow skills changes nothing on its own:
they are not candidates to serve a module unless they declare themselves, so
no configuration, prompting, or conflict arises from their presence.

Replacing a module takes three steps.

**Step 1. The skill declares what it serves.** Its author ships
`sdlc-capability.json` beside its skill document. A bundled implementation has
exactly this shape, because it is an ordinary skill too, so the shortest route
is to copy one:

```bash
cp -r skills/sdlc-testing ./acme-testing
```

You now have a working skill: a `SKILL.md` with Agent Skill frontmatter and a
declaration beside it. Change `name` in the frontmatter, then change `id` to
match, set `mode` to `replace`, and add `evaluations`:

```json
{
  "schemaVersion": 1,
  "id": "acme-testing",
  "capability": "testing",
  "mode": "replace",
  "instructions": "SKILL.md",
  "trigger": "When behavior changes.",
  "exitSignal": "The acme suite passes.",
  "evidence": ["The acme suite reported a result for the change."],
  "evaluations": "evals.json",
  "compatibleSdlc": ">=1.0.0 <2.0.0"
}
```

**Optional: declare which project domain you specialize for.** If your
skill only makes sense for one kind of project, for example a `testing`
implementation written for mobile app conventions, add `appliesTo`:

```json
{
  "capability": "testing",
  "appliesTo": ["mobile"],
  "mode": "replace"
}
```

`appliesTo` draws from the closed domain vocabulary the
[module registry](skills/sdlc/modules/registry.json) declares (`web`,
`mobile`, `desktop`, `cli`, `api`, `library`, `generic`); an unlisted value
is rejected. Omit the field and your skill is domain-agnostic, the default.
`generic` is not a wildcard: it means a skill written for a project that
fits none of the named domains, not one that applies to every project (that
is what omitting `appliesTo` already does). This field only ever selects
among specialists for the same capability; it never lets two providers
jointly serve one capability at once, so the one-provider-per-module rule
below still applies.

As of this version, `appliesTo` is validated and recorded but SDLC does not
yet read a project's own domain to filter candidates by it, so declaring it
does not change which providers are offered today. It exists so specialist
skills can start declaring their domain now, ahead of that resolution logic
landing.

`capability` must name a module from the table above. `id` is your skill's own
identity and may not begin with `sdlc-`, which is reserved for the
implementations the bundle ships. The declaration cannot name a phase: the
registry decides where a module is gated, so a provider cannot move itself
somewhere the lifecycle checks less.

**Step 2. Ask SDLC what it can see.** This command reads only; it changes
nothing and never adopts a skill:

```bash
python skills/sdlc/scripts/resolve_providers.py survey \
  --project-root . \
  --registry skills/sdlc/modules/registry.json \
  --sdlc-version 1.0.0 \
  --provider-root ~/.agent-skills
```

SDLC prints a `capabilities` list with one entry per module. The entry for
the example above:

```json
{
  "active": {
    "type": "bundled"
  },
  "alternatives": [
    {
      "eligible": true,
      "id": "acme-testing",
      "mode": "replace"
    }
  ],
  "capability": "testing",
  "category": "verification",
  "decision": "developer-choice-required",
  "deliveryPhase": "verification",
  "entryGate": 5,
  "explicit": false,
  "replaceable": true,
  "state": "enabled"
}
```

Read it as: the `testing` module runs in the `verification` phase, the
bundled module is serving it, `acme-testing` could serve it instead, and you
have not decided. `deliveryPhase` and `entryGate` come from the
[module registry](skills/sdlc/modules/registry.json), never from the skill.
The full shape of an entry is
[contracts/provider-survey.schema.json](skills/sdlc/contracts/provider-survey.schema.json).

**Step 3. Record your decision** by editing that module under its phase in
`.sdlc/config.json`. `testing` runs in `verification`, which the survey just
told you:

```json
    "verification": {
      "testing": { "replaceWith": "acme-testing" },
      "review": true,
      "operational-readiness": true
    },
```

Or keep the bundled module and stop being asked:

```json
      "testing": { "provider": "bundled" },
```

Re-run the survey to confirm; `decision` becomes `settled`. Until you record
one, SDLC keeps using its own module and raises the choice rather than
switching by itself.

### Choosing between two or more candidate skills

Sometimes you know you want a module replaced but not which of several
installed skills should do it, for example three specialists for `testing`
written for different project domains. Configure a shortlist instead of a
single ID:

```json
      "testing": { "replaceWith": ["acme-testing", "beta-testing"] },
```

A shortlist is not a fourth kind of decision alongside the three above; it
is `replaceWith` still, just not yet narrowed to one ID. Resolution reads it
against what is actually installed:

- exactly one shortlisted skill installed and eligible: SDLC binds it, no
  question asked;
- none installed: SDLC reports the module as unavailable, the same as
  configuring a single skill ID that is not installed. There is nothing to
  choose between yet, only something to install;
- more than one installed and eligible: SDLC cannot guess, so it asks you.

The survey reports a genuine tie the same way it reports any other open
decision, under `decision: "developer-choice-required"`, with `active`
carrying `candidates` (the tied IDs) instead of `id`:

```json
{
  "active": {
    "candidates": ["acme-testing", "beta-testing"],
    "type": "replacement"
  },
  "decision": "developer-choice-required"
}
```

When none of the shortlisted skills are installed, the survey instead
reports `decision: "settled"`, exactly as a single configured ID that is
not installed does, since there is no choice to make until something is
installed; the survey's `missing` list still names the gap.

Once you decide, record the answer by collapsing the array back down to the
single winning ID, the same field, now settled:

```json
      "testing": { "replaceWith": "acme-testing" },
```

`resolve_providers.py resolve`, the step that actually binds a provider for
real work, never prompts for input itself; a shortlist that is still tied
at resolution time fails closed with `provider-choice-required` instead,
naming the tied candidates, so the agent running SDLC can ask you and record
the answer exactly as it would for `survey`.

A replacement changes only the instructions for that module. The SDLC
registry still owns its trigger, evidence contract, freshness, and readiness
decision. Providers resolve by exact declared identity and bind to an
immutable instruction snapshot; ambiguous, unavailable, or incompatible
providers block rather than silently falling back to different instructions.

Work produced by any other skill is assessed on its merits regardless of
whether it was selected as a provider. An artifact satisfies a module when it
meets that module's evidence contract and does not contradict evidence
already accepted for another enabled module. Producing an artifact never
grants authority over whether a change may advance.

## Advanced usage

### New capabilities and PRDs

New projects, new user-facing or product-facing features, and Significant
internal capabilities require an explicitly approved PRD before planning or
implementation. Bug fixes, refactors, maintenance, and small internal tools
use the lighter change-contract path unless they introduce a new capability.

When the project has no established convention, create a PRD at:

```text
docs/prds/FEATURE_ID.md
```

A PRD identifies its stable feature ID, approved status, and version. It
defines the problem, intended users and benefit, goals and non-goals,
requirements, acceptance criteria, constraints, decisions, and approval
evidence. Validate its structure with:

```powershell
python .agents\skills\sdlc\scripts\validate_artifacts.py validate-prd docs\prds\FEATURE_ID.md
```

SDLC can also use an existing local specification without creating a competing
PRD. Inspect it first, then explicitly reconcile it to one authoritative
source:

```powershell
python .agents\skills\sdlc\scripts\reconcile_artifacts.py inspect --project-root . --source docs\specifications\FEATURE_ID.md --kind generic-spec
python .agents\skills\sdlc\scripts\reconcile_artifacts.py reconcile --project-root . --source docs\specifications\FEATURE_ID.md --kind generic-spec --report .sdlc\reconciliation\FEATURE_ID.json
python .agents\skills\sdlc\scripts\reconcile_artifacts.py validate --project-root . --report .sdlc\reconciliation\FEATURE_ID.json --require-approved
```

Reconciliation is local and does not infer requirements or approval. Source
drift, conflicts, unmapped fields, and stale approval block planning until
they are resolved.

### Test-first plans and execution continuity

For new behavior and bug fixes, SDLC requires an observed failing test, the
minimum implementation that makes it pass, and refactoring only while green.
Tests exercise real behavior; mocks are limited to genuine external seams.

For Standard and Significant work, plans describe the affected scope,
sequencing, verification, risks, and deferred work. Plans tied to a PRD map
their tasks and acceptance evidence to its requirements. Validate a plan
before implementation:

```powershell
python .agents\skills\sdlc\scripts\validate_artifacts.py validate-plan docs\plans\FEATURE_ID.md --project-root .
```

Long-running work can use a small, untracked execution cursor:

```powershell
python .agents\skills\sdlc\scripts\validate_artifacts.py cursor docs\plans\FEATURE_ID.md --project-root . --task TASK_ID --complete PREVIOUS_TASK_ID
python .agents\skills\sdlc\scripts\validate_artifacts.py cursor-status docs\plans\FEATURE_ID.md --project-root .
```

### Adaptive extensions

SDLC can propose an extension when a reusable process gap recurs across
tasks. It does not learn code fixes, arbitrary commands, or every developer
correction. Draft extensions remain inactive until a developer reviews both
the extension and the configuration change that enables it.

Project-owned extension data stays separate from the installed skill:

```text
.sdlc/
├── learning/
│   └── candidates.json
└── extensions/
    └── <extension-id>/
        ├── extension.json
        ├── MODULE.md
        └── evals.json
```

Use the installed helper to inspect candidates, validate a draft, record a
rejection, or activate an approved extension:

```powershell
$manage = ".agents\skills\sdlc\scripts\manage_extensions.py"
$extension = "verify-generated-output"

python $manage list-candidates --project-root .
python $manage validate-extension --project-root . --extension $extension
python $manage reject --project-root . --candidate $extension --reason "Covered by existing project policy"
python $manage activate --project-root . --extension $extension
python $manage resolve --project-root .
```

Extensions cannot disable enabled safeguards, execute scripts, or mutate the
installed core skill. They must exclude secrets, personal data, proprietary
code, raw prompts, and unnecessary project identifiers.

### Privacy

SDLC does not enable telemetry by default. Existing optional aggregate measurement stores only
closed aggregate counters locally after an explicit, committed configuration
change. It does not collect prompts, code, credentials, paths, repository
names, task identifiers, model identifiers, timestamps, or exact durations.

[Detailed execution observations](docs/EXECUTION-TELEMETRY.md) have separate
explicit local consent. They retain selected execution/task/attempt identity
and supplied timing, nullable model, usage and pricing data under private,
bounded project storage. They do not collect anything automatically or change
aggregate measurement consent. Explicit deletion and revocation are separate
operations; no prompts, transcripts, code or environment dumps are accepted.

To manage local measurement explicitly:

```powershell
$metrics = ".agents\skills\sdlc\scripts\manage_metrics.py"

python $metrics status --project-root .
python $metrics configure --project-root . --enabled true
python $metrics inspect --project-root . --json
python $metrics reset --project-root .
python $metrics configure --project-root . --enabled false
python $metrics delete --project-root .
```

Commit the configuration change after enabling or disabling measurement.
Disabling stops new writes but retains existing local aggregates for
inspection, reset, or deletion. To stop and erase measurement, disable it
first and then delete the store.

### Run records and sdlc-evaluator

SDLC does not write run records by default. Optional `evaluation` support
stores one project-local record per task after an explicit, committed
configuration change. A record captures the same closed-enum module and
blocker shape as an operator state, plus the turn-end self-check result and,
once known, the task outcome. It never stores prompts, code, credentials, or
timestamps.

```powershell
$runs = ".agents\skills\sdlc\scripts\manage_runs.py"

python $runs record --project-root . --input .sdlc\run-record-draft.json
python $runs set-outcome --project-root . --task <task-id> --human-corrected false
python $runs list --project-root .
```

Run records exist to feed [`sdlc-evaluator`](skills/sdlc-evaluator), a
separate, standalone skill that audits completed runs for control-plane
routing failures and specialized-skill execution failures, and proposes
targeted diffs to the affected skills. It is not part of the `sdlc` bundle
and is not installed by `--skill '*'`; install it on its own when you want
post-execution audits:

```bash
npx skills add amdluigi/sdlc --skill sdlc-evaluator
```

### Artifact commands

The bundled helper validates SDLC artifacts and renders local handoff text.
These commands operate on local files only; they do not contact a forge,
inspect remotes, publish, or merge work.

```powershell
# Explain or render an already-created operator state.
python .agents\skills\sdlc\scripts\validate_artifacts.py explain --input .sdlc\operator-state.json --detail normal
python .agents\skills\sdlc\scripts\validate_artifacts.py preview --input .sdlc\operator-state.json --detail concise
python .agents\skills\sdlc\scripts\validate_artifacts.py render-coverage --input .sdlc\operator-state.json --detail detailed

# Validate approved planning and handoff artifacts.
python .agents\skills\sdlc\scripts\validate_artifacts.py validate-prd docs\prds\FEATURE_ID.md
python .agents\skills\sdlc\scripts\validate_artifacts.py validate-plan docs\plans\FEATURE_ID.md --project-root .
python .agents\skills\sdlc\scripts\validate_artifacts.py validate-handoff .sdlc\handoff.json --project-root .

# Render a validated handoff for a forge without publishing it.
python .agents\skills\sdlc\scripts\validate_artifacts.py render-handoff .sdlc\handoff.json --forge github
```

## Install SDLC

`sdlc` requires its implementations. They do not require `sdlc`. The Agent
Skills format has no field for declaring that, and no installer resolves skill
dependencies, so the suite has to be installed as a suite. The plugin and the
repository installers do that for you. With the Skills CLI, ask for it.

### Skills CLI

```bash
# Install the whole suite. This is the one you want.
npx skills add amdluigi/sdlc --skill '*'

# Install a single implementation, standalone and without the control plane.
npx skills add amdluigi/sdlc --skill sdlc-testing

# Install globally for selected agents.
npx skills add amdluigi/sdlc --skill '*' -g -a claude-code -a codex

# Inspect the repository without installing.
npx skills add amdluigi/sdlc --list

# Update an existing installation.
npx skills update amdluigi/sdlc
```

Installing `--skill sdlc` on its own gives you a control plane with no
implementations. It runs, reports every capability as missing, and offers the
command that restores them, but it cannot deliver any phase until you accept.

### How SDLC checks its own dependencies

SDLC checks at the start of a session rather than trusting the install, by
running the same [`/sdlc-check`](#operating-commands) you can run yourself.
The check is driven by your configuration, not by the registry:

- a capability you disabled requires nothing, and is never reported;
- a capability you replaced with an external provider requires that provider,
  not the bundled skill;
- everything else requires its bundled `sdlc-*` implementation.

With no configuration the defaults apply and the whole suite is expected. A
missing configuration file is not treated as an uninitialized install, so the
common healthy case never triggers a download.

The check costs two file reads and at most one directory check per capability.
It never contacts the network. When it finds a gap in a bundled implementation
it prints one `npx skills add` line, shows it to you, and runs it only if you
say yes. When the gap is an external provider named in your configuration,
there is no command to offer: SDLC reports the provider by name, because it
cannot know where a third party publishes.

To generate a one-off prompt or launch an agent:

```bash
npx skills use amdluigi/sdlc --skill sdlc --agent claude-code
```

### Claude Code plugin

```text
/plugin marketplace add amdluigi/sdlc
/plugin install amdluigi-sdlc@amdluigi
```

The plugin installs the full suite in one step: the `sdlc` control plane and
every `sdlc-*` implementation.

### Manual installation

Copy [`skills/sdlc`](skills/sdlc) and every `skills/sdlc-*` directory into
the same skills root, not only `SKILL.md`. The control plane needs its
registry, contracts, scripts, and templates beside its entry point, and it
finds implementations through the host by name.

You may install a single implementation on its own. It will run as an
ordinary skill, without the control plane's phase ordering, gates, or
evidence contracts.

When the control plane is installed and an implementation is not, SDLC
reports that capability as missing, shows the single command that restores
everything missing, and asks whether to run it. It runs that command only if
you say yes. If you decline, it continues without that phase and tells you
which gate is no longer enforced. SDLC never installs anything without
asking.

Common project-local locations are:

| Host | Location |
|------|----------|
| Claude Code | `.claude/skills/` |
| VS Code Copilot / Copilot CLI | `.github/skills/` |
| Cursor Agent | `.cursor/skills/` or the configured skill directory |
| Agent Skills-compatible host | `.agents/skills/` |

### Support levels

| Host or profile | Support level | Installation path |
|---|---|---|
| VS Code Copilot | Qualified | Repository installer profile `copilot-vscode` |
| Claude Code | Qualified | Plugin, Skills CLI, or installer profile `claude-code` |
| Agent Skills-compatible host | Qualified | Generic installer profile |
| Codex | Experimental | Skills CLI or manual copy |
| Other hosts | Compatible by convention | Skills CLI or manual copy when the host supports Agent Skills |

“Qualified” describes repository-owned installation evidence, not every agent
that can read Markdown. See the
[host qualification policy](qualification/HOST-QUALIFICATION.md) for the
meaning of each support level.

### Repository installers

Use the repository installers when developing or when you need an explicit
copy or link installation:

```powershell
.\scripts\install.ps1 -Profile copilot-vscode -Scope project -Mode copy -TargetProject C:\dev\my-app
```

```bash
./scripts/install.sh ~/dev/my-app --profile claude-code --scope project --mode link
```

Use `-DryRun -Json` or `--dry-run --json` to inspect installer resolution
without changing files.

## Maintain and release SDLC

Read [Contributing](CONTRIBUTING.md) before changing the skill. It describes
the public pull request flow, validation expectations, and release
preparation without requiring private maintainer material.

## Public code authority

The `sdlc` repository is the public code authority for its product code,
tests, documentation, CI, releases, and contributions. Public changes are
reviewed and merged through ordinary pull requests.

## Documentation

The public repository contains the material needed to install, use, evaluate,
and contribute to SDLC:

- [SDLC development flow](docs/SDLC-DEVELOPMENT-FLOW.md): visual lifecycle,
  evidence gate, and risk scaling.
- [Architecture](docs/ARCHITECTURE.md): orchestrator, configuration, modules,
  evidence, extensions, and helper boundaries.
- [Repository charter](docs/REPOSITORY-CHARTER.md): mission, product
  boundaries, and stability promises.
- [Canonical language](CONTEXT.md): repository-specific terms.
- [Contributing](CONTRIBUTING.md): how to propose a focused public change.

Repository development artifacts and maintainer context are not required to
install or use the skill.

## License

MIT, see [LICENSE](LICENSE).
