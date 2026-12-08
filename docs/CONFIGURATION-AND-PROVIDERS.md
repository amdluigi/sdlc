# Configuration and Replacement Providers

This guide covers `.sdlc/config.json`, module activation policy, replacing a
bundled capability with an external skill, candidate shortlists, and how SDLC
checks installed dependencies.

## Module policy (`.sdlc/config.json`)

`.sdlc/config.json` controls which safeguards are active in your repository.
A prompt to skip a module does not override committed configuration; disabling
a module is an explicit project policy decision and is always disclosed in
SDLC's final report.

The file is shaped by the seven delivery phases. Every module sits under the
phase that invokes it:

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

Which phase a module belongs to is owned by the
[module registry](../skills/sdlc/modules/registry.json), not by this file.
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
`sdlc-testing` serves `testing`. To see the default binding for every
interface, read [the delivery profile](DELIVERY-PROFILE.md). The `sdlc-`
prefix is reserved, so no external skill can claim a bundled name.

`change-contract`, `review`, `operational-readiness`, and `pr-handoff` accept
only `true` or `false`. Each renders the judgment that permits a change to
advance, so delegating one would let a provider authorize its own
progression.

If you already have a configuration written before schema 4 existed, SDLC
upgrades it in place the next time it reads it. Schema versions 1 through 3
are still accepted, your decisions are preserved, and the file is rewritten
under `phases`. There is nothing to run manually.

### Inspecting a project's delivery profile

[docs/DELIVERY-PROFILE.md](DELIVERY-PROFILE.md) is generated from the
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
or eligibility. Use the provider survey below to inspect those. Passing no
`--config` shows defaults.

## Replace a bundled module with an external skill

SDLC ships its own implementation for every capability and depends on no
external skill. Installing other workflow skills changes nothing on its own:
they are not candidates to serve a module unless they declare themselves, so
no configuration, prompting, or conflict arises from their presence.

Replacing a module takes three steps. In these examples, set `SDLC_SKILL_DIR`
to the installed control-plane directory and `SDLC_SKILLS_ROOT` to a
directory containing installed skills.

### Step 1: The skill declares what it serves

Its author ships `sdlc-capability.json` beside its skill document. A bundled
implementation has exactly this shape, because it is an ordinary skill too,
so the shortest route is to copy one:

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
[module registry](../skills/sdlc/modules/registry.json) declares (`web`,
`mobile`, `desktop`, `cli`, `api`, `library`, `generic`); an unlisted value
is rejected. Omit the field and your skill is domain-agnostic, the default.
`generic` is not a wildcard: it means a skill written for a project that
fits none of the named domains, not one that applies to every project (that
is what omitting `appliesTo` already does). This field only ever selects
among specialists for the same capability; it never lets two providers
jointly serve one capability at once, so the one-provider-per-module rule
still applies.

As of this version, `appliesTo` is validated and recorded but SDLC does not
yet read a project's own domain to filter candidates by it, so declaring it
does not change which providers are offered today. It exists so specialist
skills can start declaring their domain now, ahead of that resolution logic
landing.

`capability` must name a registered module. `id` is your skill's own
identity and may not begin with `sdlc-`, which is reserved for the
implementations the bundle ships. The declaration cannot name a phase: the
registry decides where a module is gated, so a provider cannot move itself
somewhere the lifecycle checks less.

### Step 2: Ask SDLC what it can see

The survey never adopts a skill, but loading an existing project
configuration may normalize it to the current schema. Set `SDLC_VERSION` to
the installed control-plane skill's `metadata.version` before running:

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
[module registry](../skills/sdlc/modules/registry.json), never from the
skill. The full shape of an entry is
[contracts/provider-survey.schema.json](../skills/sdlc/contracts/provider-survey.schema.json).

### Step 3: Record your decision

Edit that module under its phase in `.sdlc/config.json`. `testing` runs in
`verification`, which the survey just told you:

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

## Choosing between two or more candidate skills

Sometimes you know you want a module replaced but not which of several
installed skills should do it, for example specialists for `testing` written
for different project domains. Configure a shortlist instead of a single ID:

```json
      "testing": { "replaceWith": ["acme-testing", "beta-testing"] },
```

A shortlist is not a fourth kind of decision; it is `replaceWith` still,
just not yet narrowed to one ID. Resolution reads it against what is
actually installed:

- exactly one shortlisted skill installed and eligible: SDLC binds it, no
  question asked;
- none installed: SDLC reports the module as unavailable, the same as
  configuring a single skill ID that is not installed. There is nothing to
  choose between yet, only something to install;
- more than one installed and eligible: SDLC cannot guess, so it asks you.

The survey reports a genuine tie under `decision: "developer-choice-required"`,
with `active` carrying `candidates` (the tied IDs) instead of `id`:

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

Once you decide, collapse the array back down to the single winning ID:

```json
      "testing": { "replaceWith": "acme-testing" },
```

`resolve_providers.py resolve`, the step that actually binds a provider for
real work, never prompts for input itself; a shortlist that is still tied
at resolution time fails closed with `provider-choice-required` instead,
naming the tied candidates, so the agent running SDLC can ask you and record
the answer.

A replacement changes only the instructions for that module. The first-party
core declaration retains the trigger and evidence contract, while the
registry retains placement and replacement eligibility. The orchestrator
retains freshness and readiness decisions. Providers resolve by exact
declared identity and bind to an immutable instruction snapshot; ambiguous,
unavailable, or incompatible providers block rather than silently falling
back to different instructions.

Work produced by any other skill is assessed on its merits regardless of
whether it was selected as a provider. An artifact satisfies a module when it
meets that module's evidence contract and does not contradict evidence
already accepted for another enabled module. Producing an artifact never
grants authority over whether a change may advance.

## How SDLC checks its own dependencies

SDLC checks at the start of a session rather than trusting the install, by
running the same `/sdlc-check` operation you can run yourself. The check is
driven by your configuration, not by the registry:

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
SDLC may run `download --run` only after you accept it. When the gap is an
external provider named in your configuration, there is no command to offer:
SDLC reports the provider by name, because it cannot know where a third
party publishes.
