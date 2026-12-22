# SDLC

**Stop letting AI coding agents declare victory after one green happy path.**

[![MIT License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Agent Skills compatible](https://img.shields.io/badge/Agent%20Skills-compatible-7c3aed.svg)](https://agentskills.io)
[![Zero Telemetry](https://img.shields.io/badge/Telemetry-zero%20by%20default-2ea44f.svg)](#why-sdlc)
[![Supported Hosts](https://img.shields.io/badge/Hosts-Claude%20Code%20%7C%20Copilot%20%7C%20Cursor%20%7C%20Codex-555.svg)](#quick-install)

[`sdlc`](skills/sdlc) is a portable [Agent Skill](https://agentskills.io)
that gives your coding agent senior-engineer delivery discipline without
repeating your process in every prompt. It guides a request to one
reviewable, verified change across seven delivery phases: inception, triage,
design, implementation, verification, delivery, and operate.

## Quick install

```bash
npx skills add amdluigi/sdlc --skill '*'
```

Works with Claude Code, VS Code Copilot, Cursor, and Codex. For
[offline/plugin alternatives](#offline-plugin-alternatives), see the install
options below.

<!-- TODO: Replace with real VS Code Command Center screenshot/GIF -->
```text
  SDLC Repository Board (read-only, auto-attaches to your active session)
  ┌─────────────────┬─────────────────┬─────────────────┬─────────────────┐
  │ Not started     │ In progress     │ Blocked         │ Completed       │
  ├─────────────────┼─────────────────┼─────────────────┼─────────────────┤
  │ • Add docs      │ • Implement API │ • (none)        │ • Lock contract │
  │ • Final review  │   (deps met)    │                 │ • Write failing │
  │                 │                 │                 │   tests (red)   │
  └─────────────────┴─────────────────┴─────────────────┴─────────────────┘
  Recent completed work: local README, memory, changelog, or release records
```

## Why SDLC?

- **Risk-scaled depth:** Across 22 capabilities and 7 phases, small changes
  stay light; API changes, migrations, auth changes, and new features get
  deeper planning and checks.
- **Non-replaceable gates:** `change-contract`, `review`,
  `operational-readiness`, and `pr-handoff` cannot be replaced by external
  skills.
- **Version-controlled policy:** Commit `.sdlc/config.json` and
  `.sdlc/memory/`; prompts cannot bypass configured safeguards.
- **Evidence reuse:** Reuses current specs, CI runs, diffs, and work from
  humans or other skills; loads modules only to close actual gaps.
- **Zero telemetry by default:** No phone-home beacons or hidden hooks.
  Optional measurement, run records, and execution management stay off unless
  explicitly enabled.

[![Development managed by SDLC across seven delivery phases: inception, triage, design, implementation, verification, delivery, and operate. Verification can return the change to an earlier phase when evidence changes.](docs/images/sdlc-development-flow/01-development-lifecycle.svg)](docs/SDLC-DEVELOPMENT-FLOW.md)

## Choose your path

| Goal | Start here |
|------|------------|
| New to SDLC? Install and run your first task | [Quick start](#quick-start) |
| Visualize live AI session progress on a VS Code Kanban board | [Live Kanban board in VS Code](#live-kanban-board-in-vs-code-optional-recommended) |
| See prompt examples, operating commands, and troubleshooting | [Use SDLC](#use-sdlc) |
| Customize modules, swap providers, or add extensions | [Configure or extend SDLC](#configure-or-extend-sdlc) |
| Explore optional execution manager, runtime, and CLI tools | [Optional tools and artifact commands](#optional-tools-and-artifact-commands) |
| Contribute to SDLC or prepare a release | [Maintain and release SDLC](#maintain-and-release-sdlc) |

## Quick start

### 1. Prerequisites

- An Agent Skills-compatible host (Claude Code, VS Code Copilot, Copilot CLI,
  Codex, Cursor, Antigravity, or similar).
- **Python 3** on your `PATH` (used by local helper scripts; standard library
  only, no packages to install).
- **Node.js / `npx`** only if you install via the Skills CLI.

### 2. Install SDLC for your environment

The `sdlc` control plane binds 22 `sdlc-*` implementation skills beside it,
so install the full suite (installing `--skill sdlc` alone leaves those
capabilities missing).

**Fastest path (Skills CLI, project-local or `-g` for global):**

```bash
npx skills add amdluigi/sdlc --skill '*'
```

This installs `sdlc`, all 22 bundled implementations, and the standalone
`sdlc-evaluator` skill (which runs only when explicitly invoked). You can
also install a single implementation standalone (for example
`npx skills add amdluigi/sdlc --skill sdlc-testing`) without the control
plane's gates.

> **Windows note:** If `npx skills add` fails to clone with a
> `core.fsmonitor` error, expand **Repository installer (offline copy or
> symlink)** below and install from a Git clone instead.

<a id="offline-plugin-alternatives"></a>
Prefer a native plugin, offline installer, or manual copy? Pick your tool:

<details>
<summary><b>Claude Code (native plugin)</b></summary>

```text
/plugin marketplace add amdluigi/sdlc
/plugin install amdluigi-sdlc@amdluigi
```

Installs the `sdlc` control plane, all 22 bundled implementations, and the
`/sdlc-init`, `/sdlc-check`, and `/sdlc-download` slash commands in one step.

</details>

<details>
<summary><b>VS Code Copilot and Copilot CLI</b></summary>

Use the Skills CLI above, the Claude-compatible plugin flow in Copilot CLI,
or the repository installer with profile `copilot-vscode`:

```powershell
git clone https://github.com/amdluigi/sdlc.git
Set-Location sdlc
# Project-local install (.github/skills/):
.\scripts\install.ps1 -Profile copilot-vscode -Scope project -Mode copy -TargetProject C:\dev\my-app
# Or user-global install (requires explicit -HomeRoot):
.\scripts\install.ps1 -Profile copilot-vscode -Scope global -Mode copy -HomeRoot $HOME
```

</details>

<details>
<summary><b>Codex</b></summary>

Register this repository as a marketplace:

```text
codex plugin marketplace add amdluigi/sdlc
```

Then open the plugin directory, select marketplace `amdluigi`, and install
`amdluigi-sdlc`. For a local checkout, register its root directory instead.

</details>

<details>
<summary><b>Cursor</b></summary>

Import this repository through Cursor's plugin flow (reads
[`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json) and discovers
`./skills/`), or install with the Skills CLI / manual copy into
`.cursor/skills/`.

</details>

<details>
<summary><b>Antigravity</b></summary>

```text
agy plugin install https://github.com/amdluigi/sdlc
```

See [host packaging notes](docs/ADVANCED-USAGE.md#host-packaging-and-support-levels)
for Antigravity 1.1.10 validator caveats; fall back to the Skills CLI or
manual copy if your version does not load `.antigravity-plugin/plugin.json`.

</details>

<details>
<summary><b>Repository installer (offline copy or symlink, PowerShell / Bash)</b></summary>

Clone once and run `install.ps1` or `install.sh`. Supported profiles are
`copilot-vscode`, `claude-code`, and `generic-agent-skills`. Add
`-DryRun -Json` or `--dry-run --json` to preview destinations first.

```powershell
# PowerShell (project-local copy)
git clone https://github.com/amdluigi/sdlc.git
Set-Location sdlc
.\scripts\install.ps1 -Profile copilot-vscode -Scope project -Mode copy -TargetProject C:\dev\my-app

# PowerShell (user-global copy; -HomeRoot is required)
.\scripts\install.ps1 -Profile copilot-vscode -Scope global -Mode copy -HomeRoot $HOME
```

```bash
# Bash (project-local symlink)
git clone https://github.com/amdluigi/sdlc.git
cd sdlc
./scripts/install.sh ~/dev/my-app --profile claude-code --scope project --mode link

# Bash (user-global copy; --home-root is required)
./scripts/install.sh --profile claude-code --scope global --mode copy --home-root "$HOME"
```

</details>

<details>
<summary><b>Manual copy</b></summary>

Copy [`skills/sdlc`](skills/sdlc) and all 22 bundled `skills/sdlc-*`
directories listed in [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json)
into the same skills root (not only `SKILL.md`):

| Host | Typical project-local skills root |
|------|-----------------------------------|
| Claude Code | `.claude/skills/` |
| VS Code Copilot / Copilot CLI | `.github/skills/` |
| Cursor Agent | `.cursor/skills/` |
| Agent Skills-compatible host | `.agents/skills/` |

</details>

### 3. Reload your host and start a fresh chat

Reload your IDE or restart your CLI, then open a **new chat session** in your
target project. Existing chat sessions retain the skill instructions they
loaded earlier.

### 4. Run your first task and commit project setup

Give your agent a normal engineering request:

> Use SDLC to add a validated settings endpoint.

You never invoke lifecycle modules by hand. On your first non-trivial task,
SDLC creates `.sdlc/config.json` (and `.sdlc/memory/` when needed) in your
project. Review and commit those files so teammates and future sessions share
the same delivery policy and durable context.

> **Updating later:** Pulling or merging a newer version of this repository
> does not update copied installations. Run
> `npx skills update --source amdluigi/sdlc` (add `-g` for global installs)
> or rerun the repository installer, then start a fresh chat.

## Live Kanban board in VS Code (optional, recommended)

SDLC works completely from the skills alone, but if you use VS Code,
installing the companion **SDLC Kanban Board** extension
([`packages/sdlc-dashboard`](packages/sdlc-dashboard/README.md)) turns your
AI session into a live, visual Kanban board right in your editor:

- **Zero manual setup per session:** When SDLC starts in a trusted local Git
  workspace, the board opens automatically once per session and follows your
  active plan updates in real time.
- **See prerequisites and blockers at a glance:** Track what is done, what is
  in progress, what is blocked, and which prerequisites each task depends on,
  alongside a separate **Recent completed work** section for the repository.
- **Strictly read-only and private:** No prompts, transcripts, or source code
  are written to the board, and it never approves plans, dispatches workers,
  or enables telemetry.

### Install the Kanban board extension

Install [SDLC Kanban Board from the VS Code Marketplace](https://marketplace.visualstudio.com/items?itemName=amdluigi.sdlc-dashboard),
or run:

```bash
code --install-extension amdluigi.sdlc-dashboard
```

Marketplace installation requires VS Code 1.85+; it does not require cloning
this repository or installing Node.js.

If you previously installed `sdlc.sdlc-dashboard` from a VSIX, uninstall it
first. VS Code treats it and `amdluigi.sdlc-dashboard` as separate extensions.

- Using **VS Code Insiders**? Replace `code` with `code-insiders` (or install
  the `.vsix` from the UI via **Extensions -> `...` -> Install from VSIX...**).
- Reload VS Code, start a fresh chat in a trusted local Git repository, and
  ask SDLC to work on a planned task. See the
  [SDLC Kanban Board guide](packages/sdlc-dashboard/README.md) for all views,
  sidebar controls, and troubleshooting.

#### Build a VSIX from source (optional)

Building the self-contained `.vsix` locally requires Node 22+ (no runtime
dependencies are installed):

```bash
git clone https://github.com/amdluigi/sdlc.git
cd sdlc
npm --prefix packages ci --ignore-scripts
npm --prefix packages run package:dashboard
code --install-extension packages/dist/amdluigi.sdlc-dashboard-0.5.7.vsix
```

## How it works

When you ask your agent to build, fix, or review something, SDLC steps in
before code is written:

1. **Triage and contract first:** It inspects callers, schemas, tests, and
   existing evidence before asking questions or editing files, locking one
   coherent outcome and its boundaries.
2. **Proportional depth:** Only modules whose triggers apply are loaded. A
   backend change does not load browser guidance; an already-current CI run
   or approved spec is reused instead of repeated.
3. **Test-first, minimal slice:** For changed behavior and bug fixes, SDLC
   requires an observed failing test, the minimum implementation to make it
   pass, and refactoring while green.
4. **Fresh verification and handoff:** Every fix invalidates stale evidence.
   Before calling work ready, SDLC verifies the final revision and produces a
   human-readable coverage report and readiness decision.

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

For the visual walkthrough of the lifecycle, evidence gate, and risk scaling,
see [SDLC development flow](docs/SDLC-DEVELOPMENT-FLOW.md).

### Concrete example: payment retries

A retry around a payment call can look green on the happy path while charging
a customer twice after a timeout. With SDLC, the agent first inspects the
caller, provider adapter, persistence model, webhook path, and retry policy.
Before writing code, it locks the idempotency-key scope, payload matching,
replay response, timeout reconciliation, and error schema. Tests prove replay
behavior, mismatched-payload rejection, timeout reconciliation, and
concurrent conflicts before the smallest complete fix lands.

### What SDLC reports at the end of a task

Instead of "Done, tests pass," SDLC closes non-trivial work with a compact
coverage report and explicit policy disclosure:

```text
| Module          | Status         | Recognized evidence or gap                  | Action    |
|-----------------|----------------|---------------------------------------------|-----------|
| change-contract | satisfied      | Scoped to settings endpoint; non-goals set  | completed |
| tdd             | satisfied      | Observed red on invalid payload, then green | completed |
| testing         | satisfied      | Focused endpoint suite passed on final diff | completed |
| review          | satisfied      | Independent diff review: no blockers        | completed |
| data-migration  | not-applicable | No durable schema or backfill change        | skipped   |

Configured-disabled modules: none
```

## What's inside

SDLC organizes 22 core capabilities across seven delivery phases defined in
the [module registry](skills/sdlc/modules/registry.json). Click any module to
inspect its `SKILL.md`:

| Phase | Purpose | Modules |
|-------|---------|---------|
| `inception` | Establish memory, standards, requirements, and a plan | [`project-memory`](skills/sdlc-project-memory/SKILL.md), [`project-standards`](skills/sdlc-project-standards/SKILL.md), [`prd`](skills/sdlc-prd/SKILL.md), [`planning`](skills/sdlc-planning/SKILL.md) |
| `triage` | Fix scope, invariants, and root cause before building | [`change-contract`](skills/sdlc-change-contract/SKILL.md), [`debugging`](skills/sdlc-debugging/SKILL.md) |
| `design` | Lock contracts and qualify specialist risk (trigger-lazy) | [`api-compatibility`](skills/sdlc-api-compatibility/SKILL.md), [`data-migration`](skills/sdlc-data-migration/SKILL.md), [`security-auth`](skills/sdlc-security-auth/SKILL.md), [`performance-concurrency`](skills/sdlc-performance-concurrency/SKILL.md), [`accessibility-browser`](skills/sdlc-accessibility-browser/SKILL.md), [`dependency-supply-chain`](skills/sdlc-dependency-supply-chain/SKILL.md), [`observability`](skills/sdlc-observability/SKILL.md) |
| `implementation` | Build thin, test-first, verified slices | [`tdd`](skills/sdlc-tdd/SKILL.md), [`implementation`](skills/sdlc-implementation/SKILL.md) |
| `verification` | Prove acceptance, readiness, and independent review | [`testing`](skills/sdlc-testing/SKILL.md), [`review`](skills/sdlc-review/SKILL.md), [`operational-readiness`](skills/sdlc-operational-readiness/SKILL.md) |
| `delivery` | Decide the release and hand off a reviewable change | [`pr-handoff`](skills/sdlc-pr-handoff/SKILL.md), [`release-launch`](skills/sdlc-release-launch/SKILL.md) |
| `operate` | Contain production harm and turn gaps into improvements | [`incident-response`](skills/sdlc-incident-response/SKILL.md), [`continuous-improvement`](skills/sdlc-continuous-improvement/SKILL.md) |

`inception` and `operate` sit outside the per-change state machine (they have
no phase-level entry gate, though module prerequisites such as PRD approval
still apply). See [the generated delivery profile](docs/DELIVERY-PROFILE.md)
for the default capability-to-implementation map, or inspect your project's
configured bindings with `delivery_profile.py` (documented in
[Configuration and providers](docs/CONFIGURATION-AND-PROVIDERS.md#inspecting-a-projects-delivery-profile)).

## Use SDLC

Follow [Quick start](#quick-start) to install the suite, then ask for the
engineering outcome you want:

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
Use SDLC to review this branch for security, correctness, test coverage, and
operational risks. Do not change code unless I approve a fix.
```

```text
Use SDLC to prepare version 1.2.0 for release. Verify the release criteria,
rollback posture, rollout signals, and post-release checks before declaring it
ready.
```

### Project setup

On the first non-trivial task, SDLC creates `.sdlc/config.json` from the
[configuration template](skills/sdlc/assets/sdlc-config.template.json) if it
is missing (never overwriting an existing file). With defaults:

- all 22 core modules are enabled and loaded lazily only when triggered;
- project memory lives under `.sdlc/memory/` when needed;
- project standards can propose a `PROJECT-STANDARDS.md` file;
- local aggregate measurement and evaluator run records are disabled.

Commit `.sdlc/config.json` and `.sdlc/memory/` so your team shares the same
policy and context. Never store secrets, credentials, or customer data there.

### Operating commands

Three commands manage the installation itself. In Claude Code they are slash
commands; in other hosts run `scripts/manage_install.py` directly.

| Command | Does | Never |
|---|---|---|
| `/sdlc-init` | Creates `.sdlc/config.json` from the template | Overwrites an existing configuration |
| `/sdlc-check` | Reports every capability as `ok`, `MISSING`, `disabled`, or `choose` | Contacts the network or creates missing config |
| `/sdlc-download` | Proposes (or with `--run`, installs) missing bundled implementations | Installs anything without your approval |

Direct Python invocation for hosts without slash commands (adjust
`SDLC_SKILLS_ROOT` and `SDLC_VERSION` for your installation):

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

### Verify it works and troubleshooting

- **Quick smoke test:** Start a fresh chat and ask *"Use SDLC to review my
  uncommitted changes without editing code."* A working install checks
  repository state first and ends with a coverage summary and
  `Configured-disabled modules: ...`.
- **Agent does not see `sdlc` after install:** Reload the IDE/CLI and open a
  **new** chat. Confirm the skills root contains both `sdlc/` and the 22
  `sdlc-*/` directories.
- **Missing implementation warning:** Run `/sdlc-check` (or
  `manage_install.py check`). SDLC never installs silently; it prints the
  exact command to restore missing bundled skills and asks before running it.
- **Windows `npx skills add` fails with `core.fsmonitor`:** Clone with Git
  and use `.\scripts\install.ps1` from [Quick start](#quick-start).

## Configure or extend SDLC

Edit `.sdlc/config.json` to enable, disable, or replace individual modules
under their delivery phase:

```json
{
  "schemaVersion": 4,
  "phases": {
    "verification": {
      "testing": { "replaceWith": "acme-testing" },
      "review": true,
      "operational-readiness": true
    }
  }
}
```

- **Module values:** `true` (bundled default), `false` (disabled and
  disclosed), `{"provider": "bundled"}` (explicitly kept),
  `{"replaceWith": "<skill-id>"}` (external provider), or
  `{"replaceWith": ["<id-a>", "<id-b>"]}` (shortlist).
- **Non-replaceable gates:** `change-contract`, `review`,
  `operational-readiness`, and `pr-handoff` accept only `true` or `false` so
  an external provider cannot authorize its own progression.
- **Adaptive extensions:** Recurring process gaps can be captured as inactive
  project-local extensions under `.sdlc/extensions/`. They cannot disable
  safeguards or run scripts, and activate only after explicit review and a
  committed config change.

Read the full guides for details:

- [Configuration and replacement providers](docs/CONFIGURATION-AND-PROVIDERS.md):
  full schema-4 template, 3-step external provider setup, candidate
  shortlists, and dependency checking.
- [Advanced usage](docs/ADVANCED-USAGE.md): PRDs and external specification
  reconciliation, execution cursors, adaptive extensions, local measurement,
  `sdlc-evaluator`, and host packaging notes.
- [Architecture](docs/ARCHITECTURE.md): runtime flow, evidence ledger, and
  trust boundaries.

## Optional tools and artifact commands

Everything below is strictly optional and disabled by default:

| Capability | Guide |
|---|---|
| VS Code Kanban board and advanced views | [SDLC Kanban Board](packages/sdlc-dashboard/README.md) |
| Try SDLC and the manual execution manager in a disposable repo | [Execution tryout](docs/EXECUTION-TRYOUT.md) |
| Opt-in supervised native execution preview | [Native execution](docs/NATIVE-EXECUTION.md) |
| Opt-in retry, pause, and cancellation-intent controls | [Execution controls](docs/EXECUTION-CONTROLS.md) |
| Separately consented local execution observations | [Execution telemetry](docs/EXECUTION-TELEMETRY.md) |
| Execution history analysis and inactive estimate proposals | [Execution insights](docs/EXECUTION-INSIGHTS.md) |
| Node line-coverage evidence assessment | [Code-coverage evidence](skills/sdlc-testing/references/code-coverage.md) |
| Post-execution audit of completed runs | [`sdlc-evaluator`](skills/sdlc-evaluator/SKILL.md) |

### Local artifact validation and handoff rendering

The bundled helper validates SDLC artifacts and renders local forge handoff
Markdown without contacting any remote service or running Git:

```powershell
python .agents\skills\sdlc\scripts\validate_artifacts.py explain --input .sdlc\operator-state.json --detail normal
python .agents\skills\sdlc\scripts\validate_artifacts.py preview --input .sdlc\operator-state.json --detail concise
python .agents\skills\sdlc\scripts\validate_artifacts.py render-coverage --input .sdlc\operator-state.json --detail detailed
python .agents\skills\sdlc\scripts\validate_artifacts.py validate-prd docs\prds\FEATURE_ID.md
python .agents\skills\sdlc\scripts\validate_artifacts.py validate-plan docs\plans\FEATURE_ID.md --project-root .
python .agents\skills\sdlc\scripts\validate_artifacts.py validate-handoff .sdlc\handoff.json --project-root .
python .agents\skills\sdlc\scripts\validate_artifacts.py render-handoff .sdlc\handoff.json --forge github
```

## Maintain and release SDLC

Read [Contributing](CONTRIBUTING.md) before changing the skill. It covers the
public pull request flow, validation commands, and release preparation
without requiring private maintainer material.

The bundle version is synchronized across all host plugin manifests, the
Claude marketplace, core skill, and qualification manifest. Every new
content-changing commit advances it with `python -B scripts/version.py bump`;
see the [version policy](CONTRIBUTING.md#version-every-content-commit).

## Public code authority

The `sdlc` repository is the public code authority for its product code,
tests, documentation, CI, releases, and contributions. Public changes are
reviewed and merged through ordinary pull requests.

The current public Git history begins with a source snapshot. Earlier
revision identifiers and pull-request references in historical plans or
qualification records describe their original context; they may not resolve
in this repository and do not establish current release qualification.

## Documentation

### Core guides

- [SDLC development flow](docs/SDLC-DEVELOPMENT-FLOW.md): visual lifecycle,
  evidence gate, and risk scaling.
- [Configuration and replacement providers](docs/CONFIGURATION-AND-PROVIDERS.md):
  `.sdlc/config.json`, external providers, shortlists, and dependency checks.
- [Advanced usage](docs/ADVANCED-USAGE.md): PRDs, reconciliation, cursors,
  extensions, measurement, `sdlc-evaluator`, and host support levels.
- [Delivery profile](docs/DELIVERY-PROFILE.md): generated map of every
  capability, delivery phase, and default bundled implementation.
- [Architecture](docs/ARCHITECTURE.md): orchestrator, configuration, modules,
  evidence, extensions, and helper boundaries.
- [Repository charter](docs/REPOSITORY-CHARTER.md): mission, product
  boundaries, and stability promises.
- [Canonical language](CONTEXT.md): repository-specific terms.
- [Contributing](CONTRIBUTING.md): how to propose a focused public change.
- [Host qualification policy](qualification/HOST-QUALIFICATION.md): evidence
  levels and packaging notes for supported hosts.

### Optional execution, dashboard, and benchmark guides

- [Execution tryout](docs/EXECUTION-TRYOUT.md): manual preview in a
  disposable repository.
- [SDLC Kanban Board](packages/sdlc-dashboard/README.md): optional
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

## License

MIT, see [LICENSE](LICENSE).