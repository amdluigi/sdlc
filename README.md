# SDLC

[`sdlc`](skills/sdlc) is a portable [Agent Skill](https://agentskills.io)
that gives AI coding agents a structured software delivery workflow. Instead
of repeating engineering expectations in every prompt, you install SDLC once
and let it guide the agent from request to reviewable change using current,
inspectable evidence across seven delivery phases: inception, triage, design,
implementation, verification, delivery, and operate.

The repository ships a suite: one control plane skill named `sdlc`, and 22
implementation skills named `sdlc-<capability>` (one per lifecycle
capability). The control plane selects and loads only the capabilities that
apply to your task. Installing the full suite gives you the complete
gated workflow; installing a single `sdlc-<capability>` skill on its own is
also supported if you only want that standalone discipline without the
control plane's gates.

[![Development managed by SDLC across seven delivery phases: inception, triage, design, implementation, verification, delivery, and operate. Verification can return the change to an earlier phase when evidence changes.](docs/images/sdlc-development-flow/01-development-lifecycle.svg)](docs/SDLC-DEVELOPMENT-FLOW.md)

## Choose your path

| Goal | Start here |
|------|------------|
| New to SDLC? Install and run your first task | [Quick start (step by step)](#quick-start-step-by-step) |
| Use SDLC day to day (prompts, project files, examples) | [Use SDLC](#use-sdlc) |
| Install for a specific IDE, CLI, or offline setup | [Install SDLC](#install-sdlc) |
| Check or repair an existing installation | [Operating commands](#operating-commands) |
| Configure modules, replacement providers, or extensions | [Configure or extend SDLC](#configure-or-extend-sdlc) |
| Contribute to SDLC or prepare a release | [Maintain and release SDLC](#maintain-and-release-sdlc) |

Optional and advanced guides:

| Optional capability | Guide |
|---------------------|-------|
| Inspect session progress and optional manager data in VS Code | [Command Center and dashboard](packages/sdlc-dashboard/README.md) |
| Try SDLC and the manual execution manager in a disposable repo | [Execution tryout](docs/EXECUTION-TRYOUT.md) |
| Inspect the opt-in supervised execution preview | [Native execution](docs/NATIVE-EXECUTION.md) |
| Inspect opt-in retry, pause, and cancellation-intent controls | [Execution controls](docs/EXECUTION-CONTROLS.md) |
| Record separately consented, explicitly supplied execution observations | [Execution telemetry](docs/EXECUTION-TELEMETRY.md) |
| Analyze selected execution history and review inactive estimate proposals | [Execution insights](docs/EXECUTION-INSIGHTS.md) |
| Assess selected Node line-coverage evidence | [Code-coverage evidence](skills/sdlc-testing/references/code-coverage.md) |

## Quick start (step by step)

Follow these five steps to install SDLC in your environment and run your
first task.

### Step 1: Check prerequisites

- **An Agent Skills-compatible host** such as Claude Code, VS Code Copilot,
  Copilot CLI, Codex, Cursor, or Antigravity.
- **Python 3** on your `PATH` (used by the bundled local helper scripts; no
  third-party Python packages are required).
- **Node.js / `npx`** if you install with the Skills CLI (not required for
  native plugins or the repository installers).

### Step 2: Install SDLC in your environment

Pick the option that matches your tool. The `sdlc` control plane needs its
22 `sdlc-*` implementation skills installed beside it, so install the full
suite rather than `--skill sdlc` alone.

#### Option A: Skills CLI (recommended for most hosts)

Run inside your project root (add `-g` to install globally for your user):

```bash
npx skills add amdluigi/sdlc --skill '*'
```

This installs the `sdlc` control plane, all 22 bundled implementations, and
the separate `sdlc-evaluator` skill (which runs only when you explicitly
invoke it after completed work).

> **Windows note:** If `npx skills add` fails to clone with a
> `core.fsmonitor` error, use **Option C** below to clone with Git and run
> the repository installer instead.

#### Option B: Native host plugin or marketplace

- **Claude Code:**
  ```text
  /plugin marketplace add amdluigi/sdlc
  /plugin install amdluigi-sdlc@amdluigi
  ```
- **Codex:**
  ```text
  codex plugin marketplace add amdluigi/sdlc
  ```
  Then open the plugin directory, select marketplace `amdluigi`, and install
  `amdluigi-sdlc`.
- **Antigravity:**
  ```text
  agy plugin install https://github.com/amdluigi/sdlc
  ```
- **Cursor / Copilot CLI / VS Code Copilot:** see
  [Native discovery for other agents](#native-discovery-for-other-agents) or
  use Option A or Option C.

#### Option C: Repository installer (copy or symlink, works offline)

Clone this repository once, then install into your target project (or global
home directory):

```powershell
# PowerShell (example: VS Code Copilot, project-local copy)
git clone https://github.com/amdluigi/sdlc.git
Set-Location sdlc
.\scripts\install.ps1 -Profile copilot-vscode -Scope project -Mode copy -TargetProject C:\dev\my-app
```

```bash
# Bash (example: Claude Code, project-local symlink)
git clone https://github.com/amdluigi/sdlc.git
cd sdlc
./scripts/install.sh ~/dev/my-app --profile claude-code --scope project --mode link
```

Supported profiles are `copilot-vscode`, `claude-code`, and
`generic-agent-skills`. Pass `-DryRun -Json` (PowerShell) or
`--dry-run --json` (Bash) to preview destinations before writing files. See
[Install SDLC](#install-sdlc) for global installs, manual copy locations,
and host support levels.

### Step 3: Reload your host and start a fresh chat

Reload your IDE or restart your CLI, then open a **new chat session** in
your target project. Existing chat sessions keep the skill instructions they
loaded earlier. Confirm that `sdlc` and its `sdlc-*` skills are visible to
the agent.

### Step 4: Verify the installation (optional)

- In **Claude Code**, run `/sdlc-check`.
- In other hosts, run the bundled `manage_install.py check` helper shown in
  [Operating commands](#operating-commands).

SDLC also runs this check automatically when a session starts and will tell
you if any enabled implementation skill is missing.

### Step 5: Run your first SDLC task and commit project setup

Give your agent a normal engineering request:

> Use SDLC to add a validated settings endpoint.

You do not invoke individual lifecycle modules yourself. SDLC inspects the
request and repository, loads only the modules whose triggers apply, and
scales the process to the risk of the change.

On your first non-trivial task, SDLC creates `.sdlc/config.json` (and
`.sdlc/memory/` when needed) inside your project. Review and commit those
files so teammates and future sessions share the same delivery policy and
project context. See [Project setup](#project-setup) for details.

> **Updating later:** Pulling or merging a newer version of this repository
> does not update copied installations. Re-run `npx skills update --source amdluigi/sdlc`
> (with `-g` for global installs) or re-run the repository installer, then
> start a fresh chat.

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
they sit outside the per-change state machine. They have no phase-level
entry gate; applicable module prerequisites, such as PRD approval, still
apply.

Phase is a grouping and presentation layer. Module resolution happens per
capability, so a phase never binds a provider on its own.

[docs/DELIVERY-PROFILE.md](docs/DELIVERY-PROFILE.md) is generated from the
registry with default configuration; it is not a live view of a project's
providers. To inspect an existing project configuration, set
`SDLC_SKILL_DIR` to the installed `sdlc` directory and run from the project
root:

```bash
python "$SDLC_SKILL_DIR/scripts/delivery_profile.py" show \
  --registry "$SDLC_SKILL_DIR/modules/registry.json" \
  --config .sdlc/config.json
```

The profile shows configured decisions, not installed-provider availability
or eligibility. Use the [provider survey](#replace-a-bundled-module-with-an-external-skill)
to inspect those. Passing no `--config` shows defaults.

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
as `sdlc-<capability>` beside the control plane. The
[module registry](skills/sdlc/modules/registry.json) owns placement and
replacement eligibility; each bundled implementation's
`sdlc-capability.json` declares its trigger, exit signal, and evidence. The
orchestrator assesses those core contracts and existing evidence before
loading only the unresolved guidance. The domain modules remain trigger-lazy,
so a backend-only change
does not automatically load browser guidance and an unchanged locked
dependency does not automatically trigger supply-chain work.

If an implementation skill is not installed, SDLC does not fail. It reports
the capability as missing, names the skill that would restore it, and
continues without that phase.

## Use SDLC

Follow [Quick start (step by step)](#quick-start-step-by-step) to install
the skill, then give the agent a normal feature, fix, refactor, or review
request. See [Install SDLC](#install-sdlc) for host-specific installation
options.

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
[`/sdlc-init`](#operating-commands). Initialization never overwrites an
existing configuration. Some commands normalize an existing configuration
when loading it, including migration to the current schema. With the default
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
| `/sdlc-check` | reports every capability under its delivery phase as `ok`, `MISSING`, `disabled`, or `choose`; may normalize existing configuration | contacts the network or creates a missing configuration |
| `/sdlc-download` | proposes or installs missing bundled implementations; may normalize existing configuration | installs anything you have not accepted |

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

Slash commands exist in the Claude Code plugin. Other hosts can run the
installed helper directly. From the project being configured, set the paths
to the directory containing the installed `sdlc` skill and its sibling
skills, and set the version to the installed `sdlc` frontmatter version.
For example, for a project-local generic Agent Skills installation:

```bash
SDLC_SKILLS_ROOT="$PWD/.agents/skills"
SDLC_SKILL_DIR="$SDLC_SKILLS_ROOT/sdlc"
SDLC_VERSION="<installed-sdlc-version>"

python "$SDLC_SKILL_DIR/scripts/manage_install.py" init --project-root .
python "$SDLC_SKILL_DIR/scripts/manage_install.py" check --project-root . \
  --registry "$SDLC_SKILL_DIR/modules/registry.json" --sdlc-version "$SDLC_VERSION" \
  --provider-root "$SDLC_SKILLS_ROOT" --host-profile filesystem
python "$SDLC_SKILL_DIR/scripts/manage_install.py" download --project-root . \
  --registry "$SDLC_SKILL_DIR/modules/registry.json" --sdlc-version "$SDLC_VERSION" \
  --provider-root "$SDLC_SKILLS_ROOT" --host-profile filesystem
```

For other hosts or global installs, change `SDLC_SKILLS_ROOT` to the actual
skills root. Replace the version placeholder before running the commands.
`download` only prints a proposal unless you explicitly add `--run`.

`check` exits 0 when no enabled capability is missing and 1 when one is
missing. A zero exit code can still accompany an outstanding provider choice
or skipped provider, so review the report as well.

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
  },
  "evaluation": {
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

Each module accepts one of five value forms:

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

Replacing a module takes three steps. In these examples, set `SDLC_SKILL_DIR`
to the installed control-plane directory and `SDLC_SKILLS_ROOT` to a
directory containing installed skills.

**Step 1. The skill declares what it serves.** Its author ships
`sdlc-capability.json` beside its skill document. A bundled implementation has
exactly this shape, because it is an ordinary skill too, so the shortest route
is to copy one:

```bash
cp -r "$SDLC_SKILLS_ROOT/sdlc-testing" ./acme-testing
```

This is a starting point, not yet a valid replacement. Change `name` in the
frontmatter and `id` in the declaration to the new skill ID, set `mode` to
`replace`, and add `evaluations`. The frontmatter's `sdlc-provider-schema`,
`sdlc-compatible`, and `sdlc-modules` metadata must match the declaration.
Write the declared evaluation file and supply evidence of parity with the
core capability. Install the resulting skill under `SDLC_SKILLS_ROOT` before
surveying it:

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

**Step 2. Ask SDLC what it can see.** The survey never adopts a skill, but
loading an existing project configuration may normalize it to the current
schema. Set `SDLC_VERSION` to the installed control-plane skill's
`metadata.version` before running:

```bash
python "$SDLC_SKILL_DIR/scripts/resolve_providers.py" survey \
  --project-root . \
  --registry "$SDLC_SKILL_DIR/modules/registry.json" \
  --sdlc-version "$SDLC_VERSION" \
  --provider-root "$SDLC_SKILLS_ROOT"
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

A replacement changes only the instructions for that module. The first-party
core declaration retains the trigger and evidence contract, while the
registry retains placement and replacement eligibility. The orchestrator
retains freshness and readiness decisions. Providers resolve by exact
declared identity and bind to an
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

For a new capability, SDLC guidance calls for using relevant existing evidence
before asking questions, explaining trade-offs for consequential choices, and
playing back the proposed behavior for correction before requesting explicit
PRD approval. A qualifying current approved requirements artifact is reused
without a duplicate interview. Agent behavior depends on the host and model.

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
targeted diffs to the affected skills. It is not part of the qualified
`sdlc` bundle or repository-installer suite, but Skills CLI's `--skill '*'`
also selects it. If needed, install it separately:

```bash
npx skills add amdluigi/sdlc --skill sdlc-evaluator
```

The evaluator uses scripts from the sibling `sdlc` skill, so install the
control plane alongside it. Installing the evaluator alone does not install
that dependency.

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
# Install the whole suite and the separate evaluator.
npx skills add amdluigi/sdlc --skill '*'

# Install a single implementation, standalone and without the control plane.
npx skills add amdluigi/sdlc --skill sdlc-testing

# Install globally for selected agents.
npx skills add amdluigi/sdlc --skill '*' -g -a claude-code -a codex

# Inspect the repository without installing.
npx skills add amdluigi/sdlc --list

# Update Skills CLI-tracked skills from this repository.
npx skills update --source amdluigi/sdlc
```

Use `-g` with `skills update` for global Skills CLI installations. The
repository installers produce copies or links independently of the Skills CLI
lock; rerun the same repository installer to update those installations.

On one Windows environment, Skills CLI 1.10.1 failed to clone this repository
with a `core.fsmonitor` safety error. If a remote Skills CLI install fails,
clone with Git and use the [repository installers](#repository-installers)
instead. Local Skills CLI discovery succeeded in that environment; this is
not a claim about every host or CLI version.

Installing `--skill sdlc` on its own gives you a control plane without its
bundled implementations. With the default configuration, the check reports
those capabilities as missing and offers a command to install them.

### How SDLC checks its own dependencies

SDLC checks at the start of a session rather than trusting the install, by
running the same [`/sdlc-check`](#operating-commands) you can run yourself.
The check is driven by your configuration, not by the registry:

- a capability you disabled requires nothing and is reported as disabled;
- a capability you replaced with an external provider requires that provider,
  not the bundled skill;
- everything else requires its bundled `sdlc-*` implementation.

With no configuration the defaults apply and the whole suite is expected. A
missing configuration file is not treated as an uninitialized install, so the
common healthy case never triggers a download.

The check reads project configuration, core declarations, and any supplied
provider roots; it never contacts the network. When it finds a gap in a
bundled implementation, the report includes an `npx skills add` proposal.
SDLC may run `download --run` after you accept it. When the gap is an external
provider named in your configuration, there is no command to offer: SDLC
reports the provider by name, because it cannot know where a third party
publishes.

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

### Native discovery for other agents

The host manifests resolve components from this repository's root. They
reuse the existing [skills directory](skills), not host-specific copies.

| Host | Discovery metadata | Installation path |
|---|---|---|
| Codex | [Catalog](.agents/plugins/marketplace.json) and [plugin manifest](.codex-plugin/plugin.json) | Add this repository as a marketplace, then select SDLC |
| Cursor | [Plugin manifest](.cursor-plugin/plugin.json) | Import this repository through the host's supported plugin flow |
| Antigravity | [Plugin manifest](.antigravity-plugin/plugin.json) | Install directly from this repository |
| Copilot CLI / VS Code Copilot | Existing [Claude-compatible plugin manifest](.claude-plugin/plugin.json) | Use the host's Claude-compatible plugin flow or the repository installer |

For Codex, register the repository catalog:

```text
codex plugin marketplace add amdluigi/sdlc
```

In the plugin directory, select marketplace `amdluigi` and install
`amdluigi-sdlc`. For a local checkout, register its root directory instead.
The catalog uses a local `./` source resolved against the marketplace root,
not against the nested `.agents/plugins` directory.

For Antigravity:

```text
agy plugin install https://github.com/amdluigi/sdlc
```

Codex and Cursor explicitly discover `./skills/`; Antigravity discovers that
directory by convention. These directory-based paths expose the complete
suite and the separate `sdlc-evaluator`, which remains explicitly invoked
only. Claude's explicit skill list continues to install just the suite.
The added manifests introduce no hooks, MCP servers, automatic installation,
or telemetry. Native discovery still requires the developer to install or
enable the plugin in the host; it is not an official marketplace listing.

These are packaging paths, not live-host qualification claims. See the
[host qualification policy](qualification/HOST-QUALIFICATION.md) before
describing a particular host/version as qualified. Antigravity's installed
1.1.10 validator only checks root `plugin.json` and cannot validate the
documented `.antigravity-plugin` layout; its manifest is schema-checked,
but native loading on that version is unverified. Use the Skills CLI or
manual installation if your host does not recognize its native manifest.
Schema and discovery
references: [Codex](https://developers.openai.com/plugins/build/plugins),
[Cursor](https://cursor.com/docs/reference/plugins),
[Antigravity](https://antigravity.google/docs/build-plugins), and
[Copilot](https://docs.github.com/en/copilot/reference/plugin-and-marketplace-reference).

### Manual installation

Copy [`skills/sdlc`](skills/sdlc) and the 22 bundled implementation
directories listed in [the plugin manifest](.claude-plugin/plugin.json) into
the same skills root, not only `SKILL.md`. The control plane needs its
registry, contracts, scripts, and templates beside its entry point, and it
finds implementations through the host by name. `sdlc-evaluator` is separate
and is not required by the control plane.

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

| Host or profile | Repository installation path |
|---|---|
| VS Code Copilot | Repository installer profile `copilot-vscode` |
| Claude Code | Plugin, Skills CLI, or installer profile `claude-code` |
| Agent Skills-compatible host | Generic installer profile |
| Codex | Native plugin catalog, Skills CLI or manual copy |
| Cursor / Antigravity | Native plugin manifest, Skills CLI or manual copy |
| Other compatible hosts | Skills CLI or manual copy |

The first three profiles are defined in the qualification manifest. A
defined profile or successful structural check is not a live-host
qualification claim. Qualification requires the current release gate to
pass with its required deterministic and live evidence; see the
[host qualification policy](qualification/HOST-QUALIFICATION.md).

### Repository installers

Clone the repository with Git, then run its installers when you need an
explicit copy or link installation. Supported profiles are
`copilot-vscode`, `claude-code`, and `generic-agent-skills`.

Project-local install (copies or links into the target repository):

```powershell
git clone https://github.com/amdluigi/sdlc.git
Set-Location sdlc
.\scripts\install.ps1 -Profile copilot-vscode -Scope project -Mode copy -TargetProject C:\dev\my-app
```

```bash
./scripts/install.sh ~/dev/my-app --profile claude-code --scope project --mode link
```

User-global install (requires an explicit `-HomeRoot` / `--home-root` so the
installer never writes to your home directory implicitly):

```powershell
.\scripts\install.ps1 -Profile copilot-vscode -Scope global -Mode copy -HomeRoot $HOME
```

```bash
./scripts/install.sh --profile claude-code --scope global --mode copy --home-root "$HOME"
```

Use `-DryRun -Json` or `--dry-run --json` to inspect installer resolution
without changing files.

## Maintain and release SDLC

Read [Contributing](CONTRIBUTING.md) before changing the skill. It describes
the public pull request flow, validation expectations, and release
preparation without requiring private maintainer material.

The bundle version is synchronized across all host plugin manifests, the
Claude marketplace, core skill, and qualification manifest. Every new
content-changing commit advances it; see the
[version policy](CONTRIBUTING.md#version-every-content-commit).

## Public code authority

The `sdlc` repository is the public code authority for its product code,
tests, documentation, CI, releases, and contributions. Public changes are
reviewed and merged through ordinary pull requests.

The current public Git history begins with a source snapshot. Earlier
revision identifiers and pull-request references in historical plans or
qualification records describe their original context; they may not resolve
in this repository and do not establish current release qualification.

## Documentation

The public repository contains the material needed to install, use, evaluate,
and contribute to SDLC.

### Core guides

- [SDLC development flow](docs/SDLC-DEVELOPMENT-FLOW.md): visual lifecycle,
  evidence gate, and risk scaling.
- [Delivery profile](docs/DELIVERY-PROFILE.md): generated view of every
  capability, its delivery phase, and its default bundled implementation.
- [Architecture](docs/ARCHITECTURE.md): orchestrator, configuration, modules,
  evidence, extensions, and helper boundaries.
- [Repository charter](docs/REPOSITORY-CHARTER.md): mission, product
  boundaries, and stability promises.
- [Canonical language](CONTEXT.md): repository-specific terms.
- [Contributing](CONTRIBUTING.md): how to propose a focused public change.
- [Host qualification policy](qualification/HOST-QUALIFICATION.md): evidence
  levels and packaging notes for supported hosts.

### Optional execution, dashboard, and benchmark guides

- [Execution tryout](docs/EXECUTION-TRYOUT.md): step-by-step manual preview
  in a disposable repository.
- [Command Center and dashboard](packages/sdlc-dashboard/README.md): optional
  VS Code extension for session progress and manager views.
- [Bounded worker runtime](packages/sdlc-runtime/README.md): optional VS Code
  extension for bounded native LM execution.
- [Execution management](docs/EXECUTION-MANAGEMENT.md),
  [contracts](docs/EXECUTION-CONTRACTS.md),
  [controls](docs/EXECUTION-CONTROLS.md),
  [telemetry](docs/EXECUTION-TELEMETRY.md),
  [insights](docs/EXECUTION-INSIGHTS.md),
  [model routing](docs/MODEL-ROUTING.md), and
  [parallel batches](docs/PARALLEL-BATCHES.md).
- [Offline efficiency baseline tooling](benchmarks/README.md): workload
  manifest validation and observation reporting.

Repository development artifacts and maintainer context are not required to
install or use the skill.

## License

MIT, see [LICENSE](LICENSE).
