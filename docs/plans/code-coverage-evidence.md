---
type: implementation-plan
prd-path: docs/prds/code-coverage-evidence.md
prd-id: code-coverage-evidence
prd-version: 1
---

# Code-coverage evidence implementation plan

## Outcome and boundaries

Give an SDLC developer an explicit, advisory assessment of a selected local
Node LCOV line-coverage report against their selected project policy. Preserve
behavioral test requirements and existing lifecycle-module coverage. The
assessment must not install or run a coverage tool, modify CI or policy,
persist evidence, or transmit data. Changed-code and other tool formats are
out of scope.

The approved PRD's implementation assumptions describe the narrow first
format. A comparison is conditional on the operator's provenance
attestation; comparing a declared revision with Git HEAD does not independently
prove that a report was generated at that revision. Report that limitation
even when the selected policy is met.

## Approach

Add a Python-standard-library CLI to consume a local JSON evidence descriptor
and selected LCOV file. The descriptor identifies the tool, full revision,
project-relative expected source files and exclusions, and selected policy
source and inclusive line threshold. The descriptor is supplied by the
operator; it is not an authoritative or verified policy registry.

The helper validates inputs, confines selected files to the project root,
rejects duplicate or malformed LCOV line records and inconsistent totals,
requires a nonzero denominator and an exact match between the declared source
scope and reported files, and checks Git HEAD and a clean working tree. Git
is used only for read-only inspection, including verifying that declared
sources are tracked at the selected revision. Missing fields, absent policy,
unsupported data, malformed reports, stale revision, incomplete scope and
dirty state must be explicit unavailable or limited results, not a pass.
Use bounded input reads and no arbitrary command execution. A passing
comparison means only that the declared report meets the selected threshold,
not that the measurement, exclusions, source completeness or tests have been
independently verified.

### Initial local contract

The explicit `validate_artifacts.py assess-code-coverage` CLI takes
`--project-root` and `--descriptor` paths. The
UTF-8 JSON descriptor is a strict version-1 object with exactly:

- `schemaVersion`: integer `1`.
- `report`: project-relative path to the LCOV file.
- `tool`: operator-provided `Node.js built-in test coverage` or short alias
  `Node.js`; other tool declarations are unavailable.
- `revision`: full Git HEAD object ID claimed by the operator.
- `sources`: non-empty list of project-relative covered source file paths.
- `exclusions`: list of non-empty operator-provided exclusion descriptions.
- `policy`: null when absent, otherwise an object containing `source`
  (non-empty policy reference) and `minimumLinePercent` (number from 0 to
  100 inclusive, with at most 18 fractional digits and a decimal exponent
  between -18 and 18).

The report contains LCOV `SF`, `DA`, `LF`, `LH`, and `end_of_record`
records. Only line data is assessed; unrelated standard LCOV fields are
ignored. Duplicate source records or line entries, inconsistent counts,
invalid values, unsupported or empty data are unavailable. Paths must be
regular files resolving inside the selected project. Expected source paths
must match the report exactly after confined normalization.

The JSON response labels `code-coverage`, identifies the descriptor and
report as operator-selected, and reports `status` as `meets-policy`,
`below-policy`, or `unavailable`, with a stable `reason` for unavailable
results. It includes known tool, revision, scope, exclusions, line counts,
percentage, policy and the explicit `operator-declared` provenance label
where available. The response represents the policy threshold as a decimal
string so its exact value is preserved. Invalid or unavailable input exits nonzero; an eligible
below-threshold advisory result remains a successful assessment rather than
enforcing a quality gate. Never print raw descriptor or report content in
errors.

Update the testing and handoff guidance to explain explicit invocation and
the distinction from lifecycle-module coverage. The existing handoff schema
is not changed: include the resulting evidence and limitations in its
human-readable acceptance evidence rather than inventing a second authority.

| Task | PRD refs | Outcome | Prerequisites | Consumes | Produces | Execution | Verification |
|------|----------|---------|---------------|----------|----------|-----------|--------------|
| lcov-assessment | FR-1, FR-2, FR-3, FR-4, FR-6, AC-1, AC-2, AC-3, AC-5 | Read and assess selected LCOV evidence conservatively | none | none | coverage-assessment | sequential | Red/green real-filesystem and Git tests for thresholds, revision, completeness, errors, path confinement, and zero denominator |
| handoff-guidance | FR-1, FR-2, FR-4, FR-5, FR-6, AC-1, AC-2, AC-3, AC-4, AC-5 | Guide explicit reporting without conflating code and lifecycle coverage | lcov-assessment | coverage-assessment | coverage-guidance | sequential | Inspect usage examples and guidance for every mapped acceptance criterion |
| verification | FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, AC-1, AC-2, AC-3, AC-4, AC-5 | Verify the complete outcome with a real report and current regression checks | handoff-guidance | coverage-assessment, coverage-guidance | verified-coverage | sequential | Focused tests, real Node LCOV report with identified scope, repository validation, review and manifest verification |

## Affected files and safety

Expected surfaces: `skills/sdlc/scripts/` for the helper,
`skills/sdlc-testing/SKILL.md` and `skills/sdlc-pr-handoff/SKILL.md` for
guidance, `tests/` for focused real-boundary tests, and public documentation
for usage and limits. Follow repository version and qualification rules.
The existing artifact validator validates SDLC lifecycle artifacts, not LCOV,
and does not provide this source-scope or Git check.

Treat descriptor and LCOV content as untrusted. Do not follow paths outside
the selected project, execute input, follow output links, or include secrets
or raw report contents in diagnostics. Use explicit error results. Preserve
existing handoff contracts and keep all new behavior explicitly invoked.

## Verification, review and rollback

Write focused tests first and observe their expected failure before each
behavior is implemented. Test boundary values below, at and above the chosen
threshold, including above 70%, missing or invalid fields, malformed and
empty reports, zero lines, mismatched source scope, stale and dirty Git state,
and confinement failures. Test without mocks for parser and real temporary
Git repositories. Exercise the selected report produced by the actual Node
tool and state omitted files rather than claiming whole-project coverage.

Review parser correctness, untrusted input handling, project boundaries,
compatibility, privacy, error reporting, and truthful provenance. No data
migration, new dependency, deployment, or automatic rollout is involved.
Revert the additive helper and guidance to roll back; there is no persisted
state to migrate.

## Development evidence

- Final merge qualification: all 15 focused coverage tests pass, including
  the real Node LCOV producer. Repository, approved PRD/plan, qualification
  manifest, shell syntax and both package staging tests pass for bundle
  1.2.7. Independent review's unsupported-tool finding is fixed.
- The fresh full run executed 941 tests: 940 passed and one unchanged
  execution-insights test encountered Windows `WinError 5` during profile
  directory promotion. That exact test passed immediately on isolated retry,
  and the entire 31-test execution-insights module then passed unchanged.
  The root cause of the intermittent filesystem denial is not established;
  do not report the original full command as passing or add speculative
  profile-install fixes to this coverage change.
- GitHub Validate is intentionally skipped under the existing repository
  visibility condition. Local qualification is reported separately, not as
  passing CI. No workflow condition or repository visibility was changed.

- Final independent merge review identified that unsupported tool
  declarations could receive `meets-policy`. A focused regression reproduced
  that success, then declaration validation was limited to the documented
  Node built-in coverage name and its short alias. Unsupported declarations
  now return `unavailable: tool-unsupported` with nonzero exit. This is a
  declared-tool check, not independent report authentication.

- The first `python -m unittest tests.test_code_coverage_evidence` run failed
  because the existing artifact CLI did not recognize `assess-code-coverage`.
  The new command and LCOV assessment made the contract cases pass.
- Focused red tests exposed missing-report classification, imprecise threshold
  comparison, oversized numeric input, and ignored sources attributed to a
  Git revision. The corresponding fixes made those tests pass. Decimal
  threshold comparisons use exact arithmetic rather than a rounded percentage.
- The final focused suite includes a real Node test-runner LCOV report from
  a temporary committed project, as well as policy, malformed report, source
  scope, dirty state, stale revision, zero-denominator and threshold cases.
  The report's provenance remains an operator declaration.
- `python -B -m unittest tests.test_code_coverage_evidence
  tests.test_artifact_contracts tests.test_handoff_renderers
  tests.test_qualification` passed 96 tests. The documented Node destination
  was subsequently checked again in its focused real-Node test. The final
  `python -B -m unittest` run passed 939 tests with Git Bash first on PATH
  and Python bytecode disabled.
- A clean local copy of SDLC at `56bada34bab2994480b0d7aef16f65d750b9c776`
  produced a real dashboard LCOV report with Node's test runner. Comparing
  it against all ten top-level dashboard JavaScript files returned
  `unavailable: scope-incomplete`: the report omitted `extension.js` and
  `manager.js`. Restricting the explicitly declared demonstration scope to
  the eight reported files gave 2,244 of 2,274 lines (98.68%) and
  `meets-policy` against a hypothetical 50% threshold. That threshold and
  exclusion are not project policy and the result is not whole-dashboard
  coverage. Setting the policy to null returned `unavailable: policy-missing`.
