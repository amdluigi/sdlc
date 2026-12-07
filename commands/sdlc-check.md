---
name: sdlc-check
description: Report which SDLC delivery phases have an implementation and which are missing. Use at the start of SDLC work, before relying on a lifecycle phase, or whenever a capability appears unavailable.
---

Report the health of this SDLC installation with `manage_install.py check`.

Use this when SDLC work begins, before depending on a phase, or when a
capability seems absent. SDLC runs it without being asked; a developer can
also run it directly. It does not contact the network or create a missing
configuration. Loading an existing configuration may normalize it to the
current schema.

Run from the target project root after setting `SDLC_SKILL_DIR` to the
installed control-plane directory, `SDLC_SKILLS_ROOT` to a directory of
installed skills, and `SDLC_VERSION` to the control-plane's metadata version:

```bash
python "$SDLC_SKILL_DIR/scripts/manage_install.py" check \
  --project-root . \
  --registry "$SDLC_SKILL_DIR/modules/registry.json" \
  --sdlc-version "$SDLC_VERSION" \
  --provider-root "$SDLC_SKILLS_ROOT" \
  --host-profile filesystem
```

The report lists every capability under its delivery phase and marks it
`ok`, `MISSING`, `disabled`, or `choose`. Configuration decides what is
required: a disabled capability is never reported missing, and a capability
replaced by another skill requires that skill rather than the bundled one.

Exit code 0 means no enabled capability is missing; 1 means one is missing.
The report may still identify an outstanding provider choice or skipped
provider when the exit code is 0.

Show the report as printed; it is already grouped and ordered for reading.
When something is missing, name the affected phase and entry gate when one
exists, or the missing prerequisite when it does not. Then offer
`/sdlc-download`. Do not quietly continue without a capability the developer
expects to run.
