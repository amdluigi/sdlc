# Host qualification policy

This policy defines evidence levels for SDLC installation and behavior. It
prevents a host from being described as supported solely because it can read a
Markdown file.

## Levels

| Level | Meaning |
|---|---|
| Qualified | The manifest defines the host profile and current deterministic plus required live evidence satisfies the release gate. |
| Compatible by convention | The host supports the standard skill layout, but this repository has no host-specific qualification cell. |
| Experimental | A named host has a documented candidate profile or manual trial, but its qualification evidence is incomplete. Do not represent it as qualified. |
| Unsupported | The host cannot satisfy the required installation, discovery, or trusted replacement-provider boundary. |

## Promotion path

1. Add a candidate profile with project, global, copy, and link support stated
   explicitly.
2. Add deterministic installation coverage using only synthetic roots.
3. Run the manifest-selected behavioral cases on a project-copy baseline at
   least five times and retain only sanitized aggregates.
4. Verify discovery exposes the `sdlc` control plane and every bundled
   implementation, the complete bundle hashes match, and default, disabled,
   invalid, and lazy-loading behavior is observed. A Skills CLI wildcard may
   also discover standalone skills that are not in the qualified bundle.
5. Record exact client version, skill version, installation cell, and review
   decision without personal paths, prompts, responses, or model identifiers.
6. Promote to Qualified only after the release gate accepts the profile.

Replacement providers are supported for a host only when it can enumerate
exact installed identities, detect duplicates, and bind an opaque load target.
Otherwise provider resolution remains unsupported even if ordinary bundle
installation is compatible.

## Requirements discovery scenarios

The optional synthetic
[requirements discovery fixtures](fixtures/requirements-discovery/scenarios.json)
exercise the requirements in `docs/prds/requirements-discovery.md`. They are
behavioral scenarios, not automatic checks or additional qualification cells.
Run each case in a fresh, isolated workspace and host session with the actual
candidate change-contract and PRD skills. Copy `project-context.txt` into the
workspace; for `reuse`, also copy `approved-prd.md` to
`docs/prds/report-labels.md` and save its `validate-prd` output as
`validation.json`. Send each case's turns in order within its session, and
allow scoped file writes where a draft must be inspected.

An independent reviewer compares actual responses and resulting artifacts with
each case's expected behavior. Record skill content digests, host version,
results, and limitations; do not retain real user prompts, transcripts, or
project data. A scenario failure caused by the runner is not a behavioral red.
Single runs demonstrate only those observations, not host qualification,
universal compliance, or measured improvement.
The [sanitized trial observations](fixtures/requirements-discovery/observations.json)
record baseline and candidate results, prior failures, and evaluation limits.

## Native packaging evidence

The Codex catalog and Codex, Cursor, and Antigravity manifests are packaging
adapters for the existing root `skills/` directory, not additional qualified
host profiles. They do not change the manifest's release gate or installed
provider boundary.

`tests/test_native_plugins.py` verifies root-source resolution and complete
skill discovery, including the standalone evaluator, and rejects identity,
version, skill-path and catalog-source drift. Versioning tests cover
synchronized updates, rollback after inventory failure and refusal of stale
native metadata. These deterministic checks do not execute those hosts.

Copilot CLI 1.0.115 was checked with an isolated configuration and
`--plugin-dir` against the existing Claude-compatible manifest. Its skill
listing exposed exactly the 23 suite skills and all three existing commands.
This is discovery evidence, not behavioral qualification.

The Antigravity manifest matches the published JSON schema. The available
`agy` 1.1.10 validator requires a root `plugin.json` and rejects the documented
`.antigravity-plugin/plugin.json` layout before inspecting it. Native loading
on that version remains unverified. Codex and Cursor live discovery and all
new-host behavioral scenarios remain unverified. Do not infer qualification,
official marketplace publication, or automatic activation from these files.
