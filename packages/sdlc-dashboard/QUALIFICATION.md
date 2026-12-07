# Dashboard qualification

## Sidebar navigation correction, 2026-12-01

Dashboard 0.4.1 keeps all eight native Command Center sections visible without
a selected manager execution. Overview exposes Open Repository Board as a
named, keyboard-accessible tree row and a native title-toolbar action, using
the existing editor-board command. Existing empty states and manager
selection remain authoritative; opening the board does not inspect or
dispatch manager work.

Two focused regressions failed before implementation: the manifest hid
native sections behind manager selection, and Overview had no board title
action. After correction, all 130 dashboard tests and syntax checks passed.
The host seam exercises the real Overview provider and registered command
before and after manager selection, including editor-panel reuse and no
manager inspection when opening the board. Both packaging tests and public
repository validation passed, and the 0.4.1 VSIX was built.

The focused navigation delta was reviewed directly for scope, empty states,
command wiring, accessibility names and manager-authority preservation.
No new dependency, schema, data source, worker or polling behavior is added.
The earlier board-content runtime evidence below remains applicable to the
unchanged webview, but does not qualify the new native sidebar actions.
After developer approval, 0.4.1 was installed into VS Code Insiders and its
installed version was confirmed through that edition's CLI. Installed
extension, Command Center and board JavaScript matched the public source
byte for byte. The installed manifest matched after excluding only VS Code's
added `__metadata` installation field.

The native Restart Extensions action completed after its open-editor
confirmation. The main editor board opened, but the window retained stale
sidebar contributions. A subsequent Developer: Reload Window attempt was
interrupted by user input and was not forced. A full window reload and
verification of the new native sidebar launcher remain outstanding. Do not
treat installation or the earlier webview evidence as proof of that flow.
Installations must target the running IDE edition and profile: Stable and
Insiders use separate extension stores.

## Repository board editor, 2026-12-01

Dashboard 0.4.0 moves the board from its sidebar WebviewView to one
repository-bound editor WebviewPanel. The version-1 skill attachment and
activity snapshot formats are unchanged. The separate local-history reader
has real-filesystem coverage for conservative completion extraction, all
supported source families, ISO-date ordering, combined provenance, invalid
UTF-8, source and discovery bounds, linked parents, and stale source actions.
No product runtime dependency was added.

Red-before-green tests demonstrated the missing editor-panel behavior,
history reader, independent history interface and bounded directory
discovery. The dashboard suite passed 129 tests, including the existing
manager regressions, and syntax checks passed. Sixteen focused Python tests
covered the unchanged publishers and public repository boundary. Repository
validation and the two extension-package staging tests passed.

A dedicated Stable VS Code 1.131.0 Windows extension-development host used a
disposable Git repository, isolated user-data and extension directories, and
disabled telemetry and updates. Native API assertions established:

- The board is a single editor tab and is reused rather than duplicated.
- Hiding it stops polling; subsequent same-session attachment requests
  preserve the active text editor.
- Closing it stops polling and leaves it closed on follow-up attachment.
  The explicit open command creates a new board.
- All six plan statuses and four documented historical outcomes appear
  without selecting or mutating a manager execution.

Rendered checks confirmed that Explorer remained selected alongside the board.
Tab moved focus from a status group to its activity, and Enter on a history
source button opened the local changelog at line 7. A script-shaped documented
title remained literal text and did not execute. Real fixture changes proved
that invalid and missing plans preserve history, and that empty history,
invalid UTF-8 diagnostics and recovery render correctly.

At emulated host viewports 1900, 1440 and 1000 CSS pixels, the actual webview
viewports were 1252, 792 and 352 pixels and the board used four, two and one
columns respectively. Each webview's client and scroll widths matched, all
source actions remained present, and reduced-motion emulation was active.
These are actual embedded-content viewport checks, not native OS-window
resizing or screen-reader qualification.

An axe-core 4.12.1 WCAG 2 A/AA audit of the actual webview content initially
found transparent-background contrast failures and an unnamed-role issue.
After setting the theme editor background explicitly and assigning the
columns a group role, the audit reported zero violations, zero incomplete
checks and 19 passing rules. The surrounding host-owned outer iframe still
has no accessible name in this VS Code build and produces a `frame-title`
violation; no extension API for naming that outer frame was established.
This native-host limitation remains open and is not concealed by the clean
content audit. The preferred browser CLI could inspect the workbench but
could not address its out-of-process webview accessibility frame, so scoped
content checks used the isolated host's own loopback CDP target.

Independent correctness, security/confinement, compatibility and concurrency
review found two false-completion cases: negated completion headings and
ordinary descendants of unchecked tasks. A failing regression reproduced
both. Extraction now excludes negated sections and suppresses unchecked-task
descendants unless a descendant has its own checked completion marker.

A large local fixture with 57 release-note sources and 12,596,027 bytes
returned 50 bounded entries with truncation reported. Five steady runs took
718 to 1048 ms on Node 24.19.0. Earlier runs concurrent with VS Code startup
took up to 4735 ms. The two-second polling interval is not a read-latency
deadline: a pending refresh skips overlapping polls, with a deterministic
20-refresh regression proving single-flight behavior and stale-session
rejection. No network request or persistent history cache is involved.

The VSIX is built locally with the existing package tool. No installation in
the user's editor, publication, provider call or release is claimed.
The final reviewed VSIX was extracted into isolated session storage and used
as an extension-development-host input. Its shipped JavaScript and manifest
matched the public source byte for byte. The host repeated the tab lifecycle,
content audit, four/two/one-column reflow, empty/error recovery and keyboard
source-line checks. Negated and nested unchecked fixture outcomes stayed
excluded. This qualifies the packaged contents in a development host, not
normal installed-extension activation.

The host evidence below was observed on 2026-11-01 and applies only to the
export viewer. The live manager dashboard was added on 2026-11-02 and now has
focused automated evidence plus a bounded actual-host run documented below.
The current branch extends its live contract with bounded context and a
project Gantt. The older host evidence does not qualify those new live rows.
This file does not claim activation or completion for supervised or autonomous
workers. Independent parent integration/review and CI remain separate gates.

## Exact owned files

```text
packages\sdlc-dashboard\
  package.json
  extension.js
  manager.js
  manager_bridge.py
  manager_provider.js
  snapshot.js
  provider.js
  activity_plan.js
  plan_board.js
  README.md
  QUALIFICATION.md
  test\
    fixture.js
    snapshot.test.js
    io.test.js
    provider.test.js
    extension.test.js
    activity-plan.test.js
    plan-board.test.js
    live-view.test.js
    manager-provider.test.js
    host.js
```

This optional package has no runtime dependency beyond the host-provided VS
Code API and Node built-ins. The larger orchestration change also updates the
project-level bridge, manager, shared contracts, qualification inventory and
documentation outside this package.

## Host and transport

- Actual installed VS Code **1.131.0**, build
  `e4c7e7b1d6d060162f4aa7f8225271b67ce1df75`, Windows x64.
- Actual extension-host Node **24.18.0**, Electron **42.7.0**.
- Package tests ran with Node **24.19.0**.
- Standalone package staging passed 2/2 tests. VSCE 4.1.1 built the
  0.1.0 runtime (266,958 bytes) and dashboard (274,860 bytes) VSIX files
  (106 and 110 entries), and archive inspection confirmed
  their manager helpers, schemas, provider registry/dashboard bridge, license
  and VSIX metadata while excluding tests and qualification files. The Stable
  VS Code 1.131.0 CLI installed both into isolated Windows profile
  directories; runtime 0.1.1 was then installed over 0.1.0 and reinstalled.
  The isolated CLI listed runtime 0.1.1 and dashboard 0.1.0. No provider was
  invoked. This does not qualify activation from an installed VSIX.
- The updated dashboard 0.1.0 VSIX was rebuilt after the Command Center
  capability, empty-state, specialist-assignment and timeline changes. An
  isolated Windows VS Code Insiders 1.148.0 extension-development host used
  the installed VSIX directory as its development path. It activated the
  packaged extension and checked all eight providers and the updated rows
  using synthetic registry and manager data, with zero provider calls.
  This does not establish normal installed-extension activation, GUI
  navigation, or screen-reader behavior.
- After workflow and cost-report changes, the dashboard VSIX was rebuilt
  and its installed JavaScript and bridge files matched the public source.
  The same isolated Insiders host checked synthetic workflow rows and
  refreshed the cost report against a real local accepted-task manager
  fixture. Unknown usage remained unknown, telemetry was not enabled, and
  no provider was invoked. This is extension-development-host evidence,
  not normal activation or assistive-input qualification.
- A subsequent isolated Windows VS Code Insiders 1.148.0 run installed the
  rebuilt dashboard VSIX normally, opened its Command Center, and used
  keyboard input to select a disposable manager execution, expand Workflow
  and Timeline rows, and refresh the Monitoring cost report. The accepted
  task's unavailable cost remained unknown. Installed dashboard JavaScript
  and bridge files matched the source. Scoped axe-core 4.12.1 audits of all
  eight populated native trees found zero violations and zero incomplete
  checks. At 1440 x 902 and an emulated 800 x 600 viewport, the document had
  no horizontal overflow; reduced-motion emulation was active at the latter.
  This is bounded evidence for these paths on this host, not a screen-reader
  audit or proof that all consequential actions are keyboard-operable.
- The later explicit blocker-report refresh has manager and simulated-host
  regression coverage. An isolated Insiders 1.148.0 extension-development
  host loaded the rebuilt installed VSIX, ran the actual refresh command
  through the real bridge against a disposable blocked manager execution,
  and inspected native item labels with zero provider calls. This does not
  qualify rendered keyboard, visual-state or assistive-input behavior.
- After provider-contract hardening, an isolated extension-development host
  loaded the rebuilt dashboard VSIX, displayed a valid synthetic registry,
  and rejected a model descriptor claiming workspace edits. It made no
  provider calls; this is contract integration evidence, not provider or
  full accessibility qualification.
- The qualification-label correction received a failing regression before
  implementation and passed the dashboard suite afterward. An isolated
  Insiders 1.148.0 extension-development host loaded the rebuilt dashboard
  VSIX and checked that synthetic model and agent accessible labels mark
  qualification as an unverified declaration, with no provider calls.
  This does not resolve the native sticky-tree or screen-reader limitations.
- A separate isolated normal installed-VSIX host opened the blocked
  execution, expanded Workflow, refreshed the blocker row with End and
  Enter, and expanded its detail with Right Arrow. The tree retained its
  selected blocker row and exposed the literal reason and detail in the
  accessibility tree. With other sections collapsed, scoped axe-core 4.12.1
  found zero violations and zero incomplete checks at the desktop viewport
  and an emulated 800 x 600 viewport with reduced motion. Before collapsing
  sections, axe reported a critical `aria-required-children` violation on
  VS Code's focusable `monaco-tree-sticky-container` and two incomplete
  contrast checks for rows overlapped by that native container. The finding
  remains open; collapsing sections is not a product fix. In the emulated
  narrow viewport, document `scrollWidth` remained 1440 at `innerWidth` 800;
  this emulation did not establish actual window-resize reflow. No screen
  reader was used.
- On 2026-11-20, an isolated normal installed-VSIX Stable VS Code 1.131.0
  Windows x64 host opened a disposable blocked manager execution without
  dispatch or provider calls. Keyboard navigation selected the Workflow
  blocker, refreshed it, and expanded its detail to expose
  `Block reason: Waiting for review` and its child detail. With all Command
  Center sections expanded, scoped axe-core 4.12.1 found one critical
  `aria-required-children` violation on Workflow's native tree, where VS Code
  inserts a focusable `monaco-tree-sticky-container`, and three nodes with
  incomplete contrast checks under that overlay. After collapsing the other
  sections, the same audit reported zero violations and zero incomplete
  checks. This comparison does not fix the issue; it remains open. No screen
  reader was used.
- A separate normal installed-VSIX Insiders 1.148.0 host opened a populated
  disposable execution and resized its actual Windows window to 800 x 600.
  The resulting renderer was 786 x 594 CSS pixels, with document client and
  scroll widths both 786. All eight expanded section names and their rows
  remained in the accessibility tree, and the lower Monitoring section was
  reachable by scrolling. Long native tree labels were visually truncated;
  the sampled Monitoring progress row exposed its full text in both its
  accessible name and its hover tooltip. This is a bounded resize and
  discoverability observation, not an axe rerun, screen-reader test, or
  resolution of the sticky-tree finding above.
- A minimal disposable extension-development host qualified file transport
  and `TreeView` **before production UI implementation**. The probe was
  inactive before its explicit command; `workspace.fs.readFile` consumed
  57 local bytes, and a native tree rendered the literal label
  `Transport qualified: plain <script> Ω 😀` with accessible read-only
  naming, selection and focus.
- The probe exposed a real API requirement: `reveal` requires `getParent`.
  This was corrected and requalified in the probe before production.
- All hosts used distinct isolated user-data/extension directories and a
  disposable workspace. No global extension install or user-editor
  attachment occurred. Named agent-browser sessions attached only to
  explicitly launched loopback CDP endpoints.
- Subsequent isolated profiles disabled editor auto-update/extension-update
  and telemetry settings. Initial host logs did show the editor's own
  background update check/download; no download or installation command was
  used to qualify the package. This incidental host behavior is not package
  network behavior or an offline-host qualification claim.

## Current executable evidence

The accepted-task quality Monitoring refresh has simulated-host coverage for
explicit loading, provenance labels, empty evidence, invalid reports and
selection changes including change-and-revert while a refresh is in flight.
Real-manager bridge tests cover empty and accepted reports and stale
snapshots without changing project files. A separate disposable-manager
regression changes an acceptance judgment without changing the visible view
and proves that the selected record digest rejects the stale refresh.
The inspected digest is additive outside the existing live-view schema;
a missing digest prevents quality refresh. Refresh-action accessible names
have focused unit evidence. The rebuilt dashboard VSIX
contains the matching JavaScript and bridge files. A separate isolated
Insiders extension-development-host attempt did not start because the shared
editor update mutex was held. It supplies no runtime, keyboard, screen-reader
or accessibility evidence for this new flow; the existing sticky-tree and
contrast findings remain open.

The registry-backed routing constraints command has simulated-host coverage
for explicit selections, cancellation, stale execution and registry state,
overlapping refreshes, ambiguous identities, and altered converter output.
The real converter is exercised without a model request. A Stable VS Code
1.131.0 extension-development host loaded the rebuilt installed VSIX contents
in an isolated profile, activated both extensions, and converted a synthetic
registry. Keyboard navigation opened the Agents routing action, selected a
model and task, and reached the named capability picker. Before the final
confirmation, Escape returned focus to the Agents tree and avoided a system
clipboard write. An earlier host run also selected a capability. The original
capability instruction was ambiguous; a red-before-green regression corrected
it to "leave empty for none", and the corrected accessible name was observed
in the rebuilt host. The full copy path, normal installed-extension picker,
screen-reader use, narrow viewport and automated accessibility checks for
this picker remain unqualified. An Insiders host was blocked by the shared
update mutex; no unrelated process was terminated.

```powershell
npm --prefix packages\sdlc-dashboard test
npm --prefix packages\sdlc-dashboard run check
npm --prefix packages\sdlc-dashboard run qualify
```

**104 tests pass, 0 failures, 0 skips.** Syntax checks pass. No install,
third-party dependency, TypeScript build or downloaded test host is needed.
The current native-host seam additionally verifies that an explicit live
poller stops when the manager view becomes hidden, the selected execution
changes, or refresh fails; that unchanged polls during a confirmation do not
invalidate it; that real manager state changes are rejected under the writer
and refreshed; that a changed selection invalidates the pending action; that a
poll racing a successful write reports no false failure; and that bounded
batch results are accepted only with digest-bound independent validation,
and that version-2 snapshots and live views show that recorded acceptance
basis without presenting it as worker verification.
These are simulated-host checks; live manager
interaction and polling remain unqualified in VS Code.

Before implementation, the test set failed for missing validator/provider
implementation; an explicit assertion reported **Missing read-only snapshot
validator**. After implementation the set passed. A real-host finding about
an error-shaped view description surviving recovery received a separately
observed failing regression test and a verified fix.

The initial red run had seven failures and 24 passing negative assertions.
Those negative assertions could pass on a missing-module exception and are
not counted as behavioral red evidence. The final tests resolve the real
parser before entering rejection assertions, preventing that false-positive
path. The explicit missing-feature assertion and positive contract/provider
failures are the recorded initial red evidence; later boundary additions are
coverage, not retroactive test-first evidence.

`test\host.js` also passed in the installed isolated extension-development
host on the final implementation. It verifies:

- inactive until the explicit refresh command, followed by exactly the two
  registered extension commands;
- actual local Node filesystem transport and native TreeView construction;
- literal Unicode task text and accessible waiting/read-only names;
- a surviving selected task on refresh;
- failed reloads discard both data and selection;
- an unconfined selected file is rejected;
- view descriptions follow validation failure and recovery.

### Final overlapping-refresh native qualification

The parent-owned overlap fix received a bounded installed-host rerun on
2026-11-01 using a distinct disposable profile and the same actual Python
Unicode/int64 export. Update, extension-update and telemetry settings were
disabled **before** this host launched. The finite native test suite returned
successfully; no GUI exploration, browser attachment, package installation
or new download was required.

`test\host.js` wraps the original production `readSnapshot` function, verified
by function identity, and gates only completion after each actual filesystem
read. It does not fabricate snapshot values or replace native commands.
Two overlapping registered `sdlc.execution.refreshSnapshot` commands:

1. Perform two real reads while displayed data is cleared and the pending
   root/file/binding remains available.
2. Observe actual native loading invalidation clear the TreeView selection.
3. Complete the newer read first and prove its exact result object is
   promoted, pending selection clears, and the original task selection
   survives through the native command path.
4. Complete the older read and prove it cannot replace the promoted result
   or alter the restored task selection.

A second pair performs two more real reads: an older valid export read is
held while the actual disposable file is corrupted for the newer read.
The newer real parse failure clears data, active selection and pending
selection. Releasing the older valid completion cannot resurrect any of
them. All gates and waits are bounded, the original reader/file are restored
in `finally`, and the suite reports **four real reads total**.

Final actual host evidence records `concurrentRefresh.realReads=4`,
`overlapReads=2`, native loading-selection invalidation, newest-result
promotion, selected-task preservation, stale-success rejection, latest real
corruption failure and stale-completion non-resurrection. The unchanged
native semantics and viewport evidence below are reused, not relabelled as a
new broad GUI audit. Existing screen-reader, all-reparse-tag and exact
focused-child limitations remain unchanged.

The first native suite run found a test assumption error: querying registered
commands before extension activation is not proof of contributed command
availability. The corrected suite invokes the actual contributed command
first, then checks the registered commands. It was rerun successfully, not
replaced by a mock.

### Python interoperability

The actual `build_snapshot` manager output used a real disposable Git
project, an explicitly imported execution plan, title
`Plain <script> Ω 😀 and quoted "metadata"` and estimate
`9223372036854775807`. Python and the production Node parser both produced:

```text
sha256:600667b11a019208d1d370969e25f6b231731603724d367b224c79f0309f0b47
```

The production entry point for independently rerunning interoperability is:

```javascript
const {parseSnapshot, canonical} = require('./packages/sdlc-dashboard/snapshot');
const snapshot = parseSnapshot(require('node:fs').readFileSync(snapshotPath));
```

The standalone parser has no VS Code dependency. It preserves BigInt values
above JS's safe-integer ceiling and Python's sorted compact ASCII escaping.

## Real rendered UI and accessibility evidence

Actual Electron GUI automation used the installed agent-browser CLI, not
provider mocks, for:

| Flow/state | Observed evidence |
|------------|-------------------|
| Explicit open | Command Palette, confining workspace picker, VS Code's simple local file picker, valid export and focused binding row |
| Keyboard | End, Up/Down, Left/Right and Enter navigate, expand/collapse and select actual native tree rows |
| Refresh | Keyboard-selected task survives refresh; enclosing native tree retains keyboard focus |
| Invalid reload | After corrupting only the disposable export, refresh renders one accessible unavailable/invalid row and no previous task or binding |
| Cancel | Escape from the workspace picker renders a plain no-local-workspace-selected state |
| Recovery | Explicitly reopening the restored export renders validated snapshot data again |
| Desktop | Actual rendered viewport 1440 x 902; native scrollable tree and plain labels |
| Narrow | Actual emulated rendered viewport 800 x 600; no document horizontal overflow, accessible names retained, native ellipsis/scroll behavior |
| Reduced motion | Actual renderer media query reports reduced motion; the package adds no animation |
| Semantics | Native `tree` role, `tabindex=0`, named `treeitem` states, selected rows, literal metadata, theme icons and string tooltips |

The isolated file picker used `files.simpleDialog.enable=true`. The OS-native
file dialog was not instrumented. Screenshots, accessibility snapshots,
host logs, command results and generated fixtures were retained only in
disposable qualification artifacts, not committed or copied into the skill
bundle.

## Real versus simulated coverage

- **Real:** installed native APIs, Node filesystem reads, Windows junction
  rejection, actual Python export, native open/refresh/cancel/error/recovery,
  keyboard navigation and selected-node restoration.
- **Simulated seam:** Node provider and command-flow tests supply a declared
  minimal `vscode` API implementation. They exercise the real production
  provider/controller/extension logic; they do not qualify native semantics.
- **Synthetic data:** malformed schemas, duplicate keys, all status values,
  integer limits and empty task lists are bounded contract fixtures.
  Actual exported native UI evidence used one waiting task, disabled
  controls, missing attempt/report/model/interval and no approval.

## Remaining limitations and readiness

- **All arbitrary Windows reparse tags are not qualified.** Node's documented
  APIs do not expose every reparse attribute/tag. Actual junction rejection
  and realpath/identity checks do not prove rejection of every cloud/
  application-defined tag or hostile concurrent directory substitution.
  Strict all-tag environments must not enable this package.
- **Freshness is an export limitation, not a live success claim.** The fixed
  schema cannot identify an initially selected old export, and no watcher
  notices a subsequent file change until explicit refresh. Known revision
  rollback, execution changes and same-revision plan-digest rewriting are
  rejected. Digest consistency does not prove authenticity or current policy.
- **Focus restoration is bounded by the native API.** Selection and enclosing
  tree focus were observed to survive refresh. The renderer's active
  descendant may reset and expanded descendants may collapse after the
  mandatory loading invalidation; exact focused-but-unselected child-row
  restoration is not guaranteed. Refresh uses `focus:false` rather than
  stealing focus from another editor surface.
- **No actual screen reader, switch device, live-announcement capture,
  high-contrast theme, touch target, OS-native picker or verified 200% zoom
  qualification was available.** Native accessible semantics/keyboard and
  two viewport classes were observed, not full assistive-technology
  certification. Zoom-key input attempts were not accepted as zoom evidence.
- Minimum VS Code 1.85/Node 20 engines are declared, not runtime-qualified
  here. Only the listed installed Windows host was tested.
- The new VSIX packages have local isolated install/upgrade evidence, but no
  Marketplace release or global installation qualification. The dashboard's
  installed-VSIX activation is qualified only for the bounded host paths
  above; complete runtime behavior and minimum VS Code 1.85/Node 20 engines
  remain unqualified.
- **Native sticky-tree accessibility is an accepted platform limitation.**
  On 2026-11-22 the maintainer accepted the expanded
  `monaco-tree-sticky-container` `aria-required-children` violation as a
  VS Code TreeView limitation to report upstream. No webview migration or
  global sticky-scroll setting change was made, and the missing screen-reader
  evidence remains a recorded gap rather than a pass.

**Readiness: bounded native transport and package behavior qualified;
full AC-15/all-reparse and assistive-technology certification remain partial.**
The export viewer stays optional and command-activated. The live view only
mediates existing local manager APIs and adds no worker authority. Independent
review and final integrated CI belong to the parent change. Rollback is
removal of this optional package or closure of its isolated development host;
manager state is untouched.

## Automatic session attachment evidence

The dashboard activates on `onStartupFinished` so a skill-written attach
request can open the Command Center without a manual command. Earlier
inactive-until-command host results describe the previous manifest and are
historical. Current evidence is deterministic and host-simulated:

- `test/extension.test.js` proves that a valid request focuses
  `workbench.view.extension.sdlcCommandCenter` exactly once per session
  without any registered command being invoked, shows the attached session
  before any manager execution exists without bridge calls, loads the exact
  requested execution, clears a previous session's execution on a new
  session, ignores malformed, unknown-field, stale, future and untrusted
  requests, and detaches when the project closes. A request read while
  another poll is in flight is coalesced rather than dropped.
- `test/session-attach.test.js` runs the real Python helper and parses its
  output with the real extension reader, and rejects oversized and non-file
  requests on the real filesystem.
- `tests/test_command_center_attach.py` proves that the helper writes only
  the minimal fields inside `.git`, reuses session IDs, and blocks on
  gitfile, non-Git and unsafe identifiers without writing.

An isolated Visual Studio Code 1.131.0 development host (separate user-data
and extensions directories, workspace trust disabled for the run, Windows)
opened a disposable Git workspace after the real helper had written a request.
Without any command, the extension activated, attached session
`host-session-1` to that workspace root, rendered `Attached to SDLC session
host-session-1 in ws` with the no-execution-yet row, and selected no
execution. Code - Insiders could not be used because an update held its
installer lock.

Not yet qualified: an installed-VSIX run with a real Copilot session invoking
the skill, observed keyboard focus movement, and screen reader announcement
of the attached state.

## Plan Board status

The plan snapshot reader and board provider have focused automated coverage in
`test/activity-plan.test.js` and `test/plan-board.test.js`. The tests cover
session binding, invalid and stale snapshots, all six task statuses, explicit
loading and unavailable states, safe text rendering, accessible status-group
and card names, update announcements, focus retention across status-column
moves, visible-only polling, and clearing on detach.
`test/extension.test.js` verifies that the webview is registered separately
from manager-backed views and introduces no manager bridge or command side
effects. The Python publisher tests cover session mismatch, failed atomic
replacement preserving the prior snapshot, temporary-file cleanup, and that
running the publisher writes no bytecode cache into the skill bundle. A
Node integration test invokes the publisher and confirms the dashboard reader
accepts its output; linked plan-directory rejection is also covered.

An isolated source extension-development host has now qualified registration,
first render, a session-bound snapshot update, and narrow-sidebar layout.
This does not qualify installed-VSIX activation, complete keyboard traversal,
screen-reader behavior, or the full focus order. Existing TreeView evidence
does not qualify this webview.

On 2026-11-24, a fresh isolated Code - Insiders 1.148.0 development-host
attempt did not expose its requested CDP endpoint, and Computer Use could
not be enabled in the unattended session. No Plan Board webview evidence was
collected. Keyboard, screen-reader, focus-order and narrow-sidebar
qualification remain outstanding.

An interactive check of the open Code - Insiders window found the Plan Board
view displaying "There is no data provider registered that can provide view
data." The installed dashboard package is 0.3.0 and contains the webview
contribution, provider module and registration call, but the live view did
not render the board. UI actions were interrupted by active user input, so
the extension host could not be reloaded. Subsequent extension-host logs show
the package activating on the Plan Board view, followed by a TypeError in its
visibility callback. The exact callback defect is now reproduced and fixed
below; whether it caused the specific missing-provider placeholder still
requires a post-fix host check.

Later on 2026-11-24, an isolated Stable VS Code 1.147.0 extension-development
host loaded the source package from `packages/sdlc-dashboard` in a dedicated
profile and disposable Git workspace. The Plan Board provider resolved and
rendered the attached five-activity snapshot, including prerequisite states
and all four status groups, without a manager execution. Its 372-logical-pixel
sidebar stacked the groups vertically and exposed the remaining activities
through vertical scrolling, with no horizontal clipping visible. Publishing
an updated snapshot through `command_center_plan.py` moved one activity from
In progress to Blocked and updated the visible count and prerequisite state;
restoring the snapshot moved it back. After the moved card disappeared, a
visible focus outline remained on its In progress group. A keyboard Tab
dispatch was interrupted by a foreground-app change and reported
unverified, so complete keyboard traversal and focus order are not claimed.
The host accessibility tree exposed the webview as an `AXDocument` without
its DOM descendants, and no screen reader was used. This confirms source
extension-development-host rendering on Stable 1.147.0; it does not explain
the missing-provider result in the active Insiders host. A callback defect
was later found in its logs and fixed, but its relationship to that
placeholder remains unconfirmed. Installed-VSIX and assistive-technology
qualification remain outstanding.

A second isolated Stable 1.147.0 development host loaded the installed 0.3.0
extension directory and rendered the same board. Its `extension.js`,
`plan_board.js`, `activity_plan.js`, and activation/view metadata match the
source. A disposable VSIX build also contains the Plan Board code and
activation event. Neither development-host run proves normal installed-VSIX
activation, which remains untested.

The Insiders API declaration specifies `WebviewView.onDidChangeVisibility` as
`Event<void>`. Logs from two Insiders windows show that the previous callback
destructured `{visible}` from the undefined event argument. A regression test
was changed to dispatch the documented no-argument event, failed with the same
TypeError, then passed after the provider began reading `view.visible`.
Dashboard 0.3.1 packaging tests passed, and archive inspection confirmed the
rebuilt VSIX includes the corrected callback.

### Installed 0.3.1 qualification

On 2026-11-24 the 0.3.1 VSIX was installed with `--install-extension` into a
dedicated Stable VS Code 1.147.0 profile and extensions directory, then opened
on a disposable Git workspace containing a skill-written attach request and a
four-activity plan snapshot. No development-host flag or manual command was
used. Observed through the Chrome DevTools Protocol:

| Check | Result |
|---|---|
| Activation | `onStartupFinished`; extension-host log has no errors or TypeError |
| Auto-attach | The Plan Board webview opened from the attach request alone |
| Render | Four status regions with counts, cards, and prerequisite states |
| Keyboard | Tab visits each status group then its card, left to right, then leaves the webview; Shift+Tab returns; focus outline is visible |
| Accessibility tree | `main` landmark, polite `status` live region with the summary, named `region`, `heading`, `list`, and `article` nodes for every activity |
| Live update | A republished snapshot updated the visible board within one poll |
| Hide and re-show | Hiding the view disposed the webview without error; re-showing rendered a snapshot published while hidden, and later updates still applied |

The same package was installed into the user's Code - Insiders profile
alongside the running 0.3.0 window; that window needs a reload to load it.
An isolated Insiders 1.148.0 instance again exited before exposing its window,
so the installed-package run used Stable. No physical screen reader was
operated; the accessibility tree is the evidence for assistive-technology
exposure.

Independent review then found that every unchanged poll replaced the live
announcement with a detail-free "updated" message, so screen-reader users
heard false updates and lost the real change detail after one poll. A
provider test reproduced it, and the provider now keeps the last announcement
when the plan ID and tasks are unchanged. Dashboard 0.3.2 contains the fix.
Installed into a fresh isolated Stable 1.147.0 profile, its live region kept
"Plan ... available" across three unchanged polls, and after a status change
kept the change detail across later polls; the extension-host log had no
errors. 0.3.2 was also installed into the user's Insiders profile.

## Live manager dashboard status

An isolated Visual Studio Code Insiders 1.145.0 host loaded a disposable
manager execution through the dashboard's live controller and rendered the
native manager TreeView. The host showed a two-activity Project Gantt, shared
context, and specialist context. The accessibility snapshot exposed the
manager as a `tree` with labeled `treeitem` rows; direct selection of the
Gantt row and native TreeView selection of a specialist-context row were
observed. This confirms live data loading and presentation in that host, not
the broader live interaction contract.

Explicit polling, stale-action rejection, confirmation flows, keyboard
navigation of the manager tree, screen-reader announcements, and other
assistive-technology behaviors were not exercised in this host run. The
separate export-viewer keyboard observations above do not qualify manager-tree
keyboard behavior. Autonomous model/provider execution, authoritative spend
limits, and remote host cancellation remain unsupported or unqualified.
