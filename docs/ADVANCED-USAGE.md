# Advanced Usage

This guide covers PRDs and external specification reconciliation, test-first
plans and execution cursors, adaptive extensions, local measurement, run
records for `sdlc-evaluator`, artifact commands, and host packaging details.

## New capabilities and PRDs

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

## Test-first plans and execution continuity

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

## Adaptive extensions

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

## Privacy and local aggregate measurement

SDLC does not enable telemetry by default. Existing optional aggregate
measurement stores only closed aggregate counters locally after an explicit,
committed configuration change. It does not collect prompts, code,
credentials, paths, repository names, task identifiers, model identifiers,
timestamps, or exact durations.

[Detailed execution observations](EXECUTION-TELEMETRY.md) have separate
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

## Run records and `sdlc-evaluator`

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

Run records exist to feed [`sdlc-evaluator`](../skills/sdlc-evaluator), a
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

## Artifact commands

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

## Host packaging and support levels

| Host or profile | Repository installation path |
|---|---|
| VS Code Copilot | Repository installer profile `copilot-vscode` |
| Claude Code | Plugin, Skills CLI, or installer profile `claude-code` |
| Agent Skills-compatible host | Generic installer profile (`generic-agent-skills`) |
| Codex | Native plugin catalog, Skills CLI, or manual copy |
| Cursor / Antigravity | Native plugin manifest, Skills CLI, or manual copy |
| Other compatible hosts | Skills CLI or manual copy |

The first three profiles are defined in the qualification manifest. A
defined profile or successful structural check is not a live-host
qualification claim. Qualification requires the current release gate to
pass with its required deterministic and live evidence; see the
[host qualification policy](../qualification/HOST-QUALIFICATION.md).

### Native plugin discovery notes

The host manifests resolve components from the repository root and reuse
[`skills/`](../skills) without host-specific copies:

| Host | Discovery metadata | Installation path |
|---|---|---|
| Codex | [Catalog](../.agents/plugins/marketplace.json) and [plugin manifest](../.codex-plugin/plugin.json) | Add this repository as a marketplace, then select `amdluigi-sdlc` |
| Cursor | [Plugin manifest](../.cursor-plugin/plugin.json) | Import this repository through the host's supported plugin flow |
| Antigravity | [Plugin manifest](../.antigravity-plugin/plugin.json) | Install directly from this repository |
| Copilot CLI / VS Code Copilot | Existing [Claude-compatible plugin manifest](../.claude-plugin/plugin.json) | Use the host's Claude-compatible plugin flow or the repository installer |

Codex and Cursor explicitly discover `./skills/`; Antigravity discovers that
directory by convention. These directory-based paths expose the complete
suite and the separate `sdlc-evaluator`, which remains explicitly invoked
only. Claude's explicit skill list continues to install just the suite.
The added manifests introduce no hooks, MCP servers, automatic installation,
or telemetry.

Antigravity's installed 1.1.10 validator only checks root `plugin.json` and
cannot validate the documented `.antigravity-plugin` layout; its manifest is
schema-checked, but native loading on that version is unverified. Use the
Skills CLI or manual installation if your host does not recognize its native
manifest. Schema and discovery references:
[Codex](https://developers.openai.com/plugins/build/plugins),
[Cursor](https://cursor.com/docs/reference/plugins),
[Antigravity](https://antigravity.google/docs/build-plugins), and
[Copilot](https://docs.github.com/en/copilot/reference/plugin-and-marketplace-reference).

To generate a one-off prompt or launch an agent with the Skills CLI:

```bash
npx skills use amdluigi/sdlc --skill sdlc --agent claude-code
```
