# Code-coverage evidence

Code coverage supplements behavior-focused testing. It is not SDLC's
lifecycle-module coverage, a proof of correctness, or a universal quality
threshold. A project owner chooses the policy and any exclusions.

When the `sdlc` control plane is also installed, its optional
`assess-code-coverage` command compares an explicitly selected
Node.js LCOV line report with an explicitly selected project policy. It does
not run tests or coverage tools, install packages, change policy or CI,
persist results, or transmit data. Other formats, branch thresholds, and
changed-code coverage are not supported.
The supported operator-declared tool names are `Node.js built-in test
coverage` and its short alias `Node.js`. Other declarations produce
`unavailable: tool-unsupported`; this allowlist does not authenticate a
report's producer.

## Prepare evidence

Run the project's authorized test and coverage command from the project root.
For Node.js, its built-in test runner can emit LCOV to a file, for example:

```text
node --test --experimental-test-coverage --test-reporter=lcov --test-reporter-destination=coverage/lcov.info TEST_FILES
```

The destination directory must already exist. Choose the test files and
coverage include options appropriate for the project. Inspect the
resulting `SF` records: Node may report only loaded files. An empty aggregate,
missing source files, or a large percentage is not proof of complete coverage.

Place the report and descriptor in already-ignored files inside the Git
project root. The descriptor argument and the descriptor's report and source
paths must be relative to that root, not absolute paths. The command requires
a clean working tree, including untracked
files; it does not add ignore rules. The descriptor is UTF-8 JSON:

```json
{
  "schemaVersion": 1,
  "report": "coverage/lcov.info",
  "tool": "Node.js built-in test coverage",
  "revision": "0123456789abcdef0123456789abcdef01234567",
  "sources": ["src/example.js"],
  "exclusions": ["tests and generated files, per project policy"],
  "policy": {
    "source": "PROJECT-STANDARDS.md, Code coverage",
    "minimumLinePercent": 50
  }
}
```

Replace every illustrative value with the actual report, full Git HEAD
revision, expected project-relative source paths, known exclusions, and
existing policy. The 50% value is an example, not a default. Use `[]` for no
known exclusions; use `null` for `policy` when none exists. The numeric
threshold may have at most 18 fractional digits and a decimal exponent
between -18 and 18. The declared
sources must exactly match all report `SF` paths, which must be relative to
the project root. Normalize or regenerate a report that uses a different
working directory; do not omit a missing file merely to obtain a pass.
Every declared source must be tracked by Git at the selected revision.
Use actual project policy when selecting scope and deciding whether an
exclusion is appropriate.

```text
python PATH_TO_SDLC/scripts/validate_artifacts.py assess-code-coverage --project-root PROJECT_ROOT --descriptor coverage/evidence.json
```

The command prints JSON with a `code-coverage` label, counts, percentage,
selected threshold, scope, exclusions, report reference, tool, revision, and
operator-declared provenance when available. It returns `meets-policy` or
`below-policy` for an eligible comparison. The output expresses the
threshold as an exact decimal string. The threshold is inclusive and
70% is never a ceiling. Both comparisons exit zero because this is advisory,
not a CI enforcement gate. Unavailable evidence exits nonzero and includes a
reason; this includes a missing report or policy, invalid input, zero
denominator, scope mismatch, stale revision, or dirty working tree.

Git HEAD and cleanliness checks detect some mismatches, but LCOV does not
prove when or how a report was generated, the completeness of the declared
scope or exclusions, or the quality of the tests. Even a `meets-policy`
result depends on the operator's declaration. Include the result, its source,
and those limitations in the handoff alongside acceptance and critical-path
test evidence; never infer that those tests passed from a percentage.
