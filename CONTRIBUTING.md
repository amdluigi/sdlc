# Contributing

## Public contribution flow

The public `sdlc` repository is the authoritative code repository.

1. Fork `amdluigi/sdlc`.
2. Create one focused branch.
3. Implement one coherent outcome.
4. Run the validation commands documented below.
5. Open a pull request against public `main`.
6. Address public CI and review findings.
7. Merge after the required checks pass.

## Version every content commit

Every new content-changing commit, including documentation and follow-up
fixes, must advance the bundle's stable `major.minor.patch` version. This
policy starts with the commit that introduces `scripts/version.py`; it does
not rewrite historical commits. Before staging each commit, run:

```powershell
python -B scripts\version.py bump
```

The default is a patch bump. Use `bump --part minor` for a backward-compatible
capability. Major changes require a separate compatibility decision and
coordinated metadata/consumer changes; the helper does not automate those.
The helper synchronizes all host plugin manifests, the Claude marketplace,
core skill and qualification manifest, and refreshes the bundle hashes.
Native discovery metadata must keep pointing to the shared root `skills/`
directory; do not maintain host-specific skill copies.
The helper does not stage, commit, tag,
publish, modify Git hooks, update installed copies or grant release readiness.
Review and stage all generated metadata with the change. After committing,
verify the resulting commit:

```powershell
python -B scripts\version.py check --base HEAD^ --head HEAD
```

CI checks every commit in the push or PR range, not just its final version.
An identical-tree merge or empty commit can retain the tested version but
cannot decrease it. A merge with new conflict-resolution content requires a
version newer than every parent. Bring an outdated branch up to date before
merging, and resolve competing version bumps explicitly.

The bundle version identifies the complete installable suite. Individual
implementation skills, standalone skills and optional VS Code packages keep
their own component versions, bumped when their behavior changes. JSON
`schemaVersion` values change only when their data contracts change.
Version bumps do not imply publication, host requalification or measured
efficiency. Reinstall copied skills and start a fresh chat to consume them;
existing sessions may retain previously loaded instructions.

Do not include private correspondence, raw transcripts, local machine paths,
credentials, or proprietary evaluation data. Contributions must be
reviewable from the public repository alone.

Contributions should improve one coherent SDLC capability without making the
bundle project-specific or harder to trust.

Read these sources before changing behavior:

- [Repository charter](docs/REPOSITORY-CHARTER.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Canonical language](CONTEXT.md)
- [Contributor-agent rules](AGENTS.md)
- [Core module registry](skills/sdlc/modules/registry.json)

## Choose the Right Change Type

### Edit an existing module

Use this when the capability already has the correct trigger and exit signal.
Keep the module's responsibility stable and add the minimum missing guidance.

### Add a core module

Use this when the capability:

- is broadly useful across repositories;
- has a distinct trigger and evidence contract;
- is safe to enable by default;
- cannot fit cleanly into an existing module.

### Add or propose an extension

Use an extension when the capability is useful but not proven as a universal
default. Extensions augment core behavior and remain approval-gated.

### Update project standards or memory

Do not create a module for one repository's command, threshold, compliance
rule, architecture decision, correction, or domain term.

## Changing a Core Module

1. Define the behavioral gap and one coherent outcome.
2. Check the charter and existing registry for overlap.
3. Update the applicable `skills/sdlc-MODULE_ID/SKILL.md`.
4. Update `REFERENCE.md` or module assets only when progressive detail is
   necessary.
5. Update the implementation's `sdlc-capability.json` when its trigger, exit
   signal, or evidence contract changes. Change the registry only when its
   placement or replacement metadata changes.
6. Add positive, negative, counterexample, and pressure evaluations.
7. Add deterministic unit coverage for script behavior.
8. Update README and architecture documentation when public behavior changes.
9. Bump the changed component version and use the per-commit bundle version
   helper above.
10. Run the complete validation sequence.

## Adding a Core Module

A module is an interface. Serving it means adding an implementation skill
beside the control plane:

```text
skills/sdlc-MODULE_ID/
├── SKILL.md
└── sdlc-capability.json
```

Optional detail belongs beside it:

```text
skills/sdlc-MODULE_ID/
├── SKILL.md
├── REFERENCE.md
└── assets/
```

Then update:

- `skills/sdlc/modules/registry.json`;
- `skills/sdlc/assets/sdlc-config.template.json`;
- `.claude-plugin/plugin.json`;
- `qualification/manifest.json` via `python scripts/qualify.py refresh-manifest --bundle skills/sdlc`;
- `scripts/validate.py`;
- `skills/sdlc/scripts/validate_artifacts.py`;
- `README.md`;
- `docs/ARCHITECTURE.md`;
- plugin version metadata.

Module IDs are stable kebab-case. Registry order values are unique and
contiguous. The registry declares placement and replacement eligibility; the
implementation declaration supplies the trigger, instruction path, exit
signal, and non-empty evidence contract.

## Contributing an Extension

An extension bundle contains exactly:

```text
EXTENSION_ID/
├── extension.json
├── MODULE.md
└── evals.json
```

Extensions:

- use a stable kebab-case ID;
- use `mode: "augment"`;
- declare a compatible SDLC version range;
- define one bounded responsibility;
- provide an observable trigger and inspectable exit evidence;
- contain at least one positive and one negative evaluation;
- contain no scripts;
- remain inactive until explicitly approved and configured.

Before proposing an extension upstream, explain:

- the generalized recurring problem;
- why configuration, standards, memory, and existing modules are insufficient;
- the occurrence count and sanitized evidence;
- expected runtime and context cost;
- safety review results;
- rollback behavior;
- whether the capability should become core or remain an extension example.

Do not include secrets, personal data, proprietary code, raw prompts,
absolute paths, repository names, customer identifiers, or unnecessary task
history.

## Deterministic Tests

Runtime helpers use the Python standard library. Add focused tests under
`tests/` for:

- strict schemas and duplicate keys;
- state transitions;
- path and reparse-point confinement;
- immutable snapshots and content digests;
- compatibility;
- sanitization;
- transaction rollback;
- conflict behavior;
- absence of network, publication, and global mutation side effects.

A behavior-changing bug fix needs regression sensitivity: observe the test
fail for the expected reason before the fix when technically safe.

## Validation

Run:

```powershell
python -B -m unittest -q
python scripts\validate.py
& "C:\Program Files\Git\bin\bash.exe" -n scripts/install.sh
git --no-pager diff --check
```

Before release, also:

1. Review the canonical hash diff after an explicit refresh:

   ```powershell
   python scripts\qualify.py refresh-manifest --bundle skills\sdlc
   python scripts\qualify.py verify-manifest
   ```

2. Run every required installation cell in repository-local synthetic project
   and home roots. Never use the operator's actual home for qualification.
   Follow [host qualification policy](qualification/HOST-QUALIFICATION.md)
   before adding or promoting a host profile.
3. Run the manifest-selected live cases five times on a project-copy baseline
   for each required profile, plus at least one manifest-supported link cell.
4. Keep raw verdicts under ignored `qualification/raw/`, sanitize them, then
   delete the raw material after review:

   ```powershell
   python scripts\qualify.py sanitize-live --input qualification\raw\verdict.json --output C:\reviewed-results\PROFILE.project-copy.live.json
   ```

5. Have a maintainer review every generated hash change and each sanitized
   summary and behavioral scorecard. The summary contains no prompts, responses, logs, project code,
   paths, user or machine identifiers, timestamps, secrets, or model IDs.
6. Run the complete release gate and final checks:

   ```powershell
   $release = (Get-Content .claude-plugin\plugin.json -Raw | ConvertFrom-Json).version
   python scripts\qualify.py gate --release $release
   python -m unittest -q
   python scripts\validate.py
   & "C:\Program Files\Git\bin\bash.exe" -n scripts/install.sh
   git --no-pager diff --check
   ```

Routine `scripts/validate.py` validates product structure without requiring
live results. Only `qualify.py gate` enforces release evidence completeness.

## Pull Requests

A pull request should:

- deliver one coherent outcome;
- explain non-goals and deferred work;
- map acceptance criteria to evidence;
- identify affected modules and public contracts;
- disclose compatibility, migration, security, and rollback concerns;
- include evaluation and test results;
- avoid unrelated cleanup;
- contain no generated caches, temporary plans, or sensitive content.

Do not add `Co-authored-by` trailers to commits in this repository.

Use repository-owned or generic names in public examples and documentation.
Provider examples use placeholders such as `custom-prd-provider`. Add a named
provider only through a separately approved adapter.
