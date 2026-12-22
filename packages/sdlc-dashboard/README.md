<a id="sdlc-execution-dashboard"></a>
# SDLC Kanban Board

An optional CommonJS JavaScript VS Code extension, separate from the portable
Python skill bundle. It uses the host-provided `vscode` API, Node built-ins
and one fixed local Python bridge to the existing execution manager. There
are no extension runtime dependencies, background collectors or global
configuration changes. The optional VSIX packaging tool is build-only.

## Install from the VS Code Marketplace

Install [SDLC Kanban Board](https://marketplace.visualstudio.com/items?itemName=amdluigi.sdlc-dashboard)
in VS Code 1.85+, or run:

```bash
code --install-extension amdluigi.sdlc-dashboard
```

Marketplace installation does not require a repository clone or Node.js. Use
`code-insiders` instead of `code` for VS Code Insiders.

If you installed `sdlc.sdlc-dashboard` from an earlier VSIX, uninstall it
before installing `amdluigi.sdlc-dashboard`. VS Code treats them as separate
extensions.

## Build and install an optional VSIX

The package embeds the first-party manager scripts and contracts it needs.
Node 22 or newer is required for packaging. From the public repository root:

```bash
npm --prefix packages ci --ignore-scripts
npm --prefix packages run package:dashboard
code --install-extension packages/dist/amdluigi.sdlc-dashboard-0.5.6.vsix
```

Using **VS Code Insiders**? Replace `code` with `code-insiders`, or install
the `.vsix` from the Extensions view menu (**`...` -> Install from VSIX...**).
If multiple VS Code channels are installed and `code` is not on your `PATH`,
invoke the exact executable for the IDE channel you currently run:

```powershell
$SdlcCheckout = (Get-Location).Path
$CurrentIde = "C:\absolute\path\to\the\currently-running-IDE\Code.exe"
& $CurrentIde --install-extension "$SdlcCheckout\packages\dist\amdluigi.sdlc-dashboard-0.5.6.vsix"
```

The local package build does not need VSCE's signing-helper postinstall
download, so keep dependency lifecycle scripts disabled. Packaging is local
and does not publish or install the extension automatically.

<a id="sdlc-command-center"></a>
## SDLC Kanban Board

The read-only repository board opens as a normal tab in the main editor area,
not a sidebar, bottom panel, split editor or separate window. It shows the
current session plan and a separate Recent completed work section, leaving
other extensions' sidebars untouched. In the **SDLC Kanban Board** sidebar,
expand **Overview** and select **Open Repository Board**, or use the board
icon in Overview's title toolbar. **SDLC: Open Repository Board** is also
available in the Command Palette. One board tab follows the attached repository;
switching repositories clears the previous repository's content.
The default sidebar keeps one compact **Overview** visible. With a trusted
attached SDLC session, it shows the session-reported plan ID, all six status
counts, and up to three prioritized active activities. Additional activity is
disclosed, and the board provides the complete plan. Loading, missing and
unavailable plan states remain explicit. A selected manager execution never
replaces or verifies session-reported progress.

Select **Show Advanced SDLC Views** in Overview for a compact **Advanced
tools** setup entry and the independently usable Agents provider view.
**When information appears** explains each data source with short labels and
full hover/accessible descriptions. **Read setup guide** opens this document
in the editor, where guidance can wrap normally rather than being clipped.
Expand Advanced tools for **Select manager execution** and guidance. Managed
execution is optional: normal session progress does not require it.
Requirements, Workflow, Execution, Timeline, History and Monitoring appear
only while an execution is selected, not as empty placeholders. Clearing or
failing a selection hides those sections again, while the manager diagnostic
remains accessible in Advanced tools. This only changes visibility; it does
not select or inspect manager data, discover providers, start a worker, or
enable polling.

### When more information appears

Session tracking and managed execution are separate workflows:

| Information | Trigger |
| --- | --- |
| Overview tasks and counts | The SDLC skill publishes a session plan, then publishes progress updates during work. To do means not started, Active means in progress, and Done means completed; full status names remain in tooltips and accessible labels. |
| Repository board history | Supported local README, memory, changelog or release documentation records completed outcomes. Planned work is not completion evidence. |
| Requirements, Workflow and Execution | An existing managed execution is explicitly selected. A session plan is not a managed execution. |
| Timeline and History | The selected manager records execution activity. Chat messages are not manager events. |
| Monitoring | Explicit quality or cost refresh retrieves evidence for the selected execution. Missing evidence remains unknown. |
| Agents | Explicit provider refresh discovers capabilities. This inventory is not a list of agents currently working. |

If selection reports **no managed execution records**, waiting or continuing
ordinary chat will not fill the manager views. You can use session tracking
and the repository board without any managed execution.

To opt into managed execution, use the SDLC execution manager's existing
setup flow: review an execution policy, explicitly configure it, and import a
valid execution plan with `manage_execution.py configure` and
`manage_execution.py import`. These require their respective validated JSON
inputs and do not accept the session activity snapshot as an execution plan.
The helper is installed under the SDLC skill's `scripts` directory; run
`python PATH_TO_SDLC/scripts/manage_execution.py --help` for supported
operations. Ask your SDLC assistant to prepare those inputs for review
instead of fabricating records to populate the sidebar.

After importing, use **Select manager execution**. Selection is read-only and
does not approve or start work. Plan approval and task actions remain explicit
manager operations, and acceptance still requires independent evidence.
Without this opt-in setup, **Manager: not selected** is expected, not a
failure of session tracking.

Existing
commands remain in the Command Palette. Use **SDLC: Open Live Execution
Manager** to explicitly select an execution. The Agents view discovers
providers only when explicitly refreshed. Provider and model entries expose
declared capabilities, availability and qualification; unknown cost and
unsupported autonomous agent-session integration remain explicit. Timeline
rows show relative planned intervals and manager-event start offsets and
durations, not host execution timing. The existing snapshot and manager
views and commands remain available in Explorer and the Command Palette.
When a compatible execution is selected, the Agents view also shows
manager-recorded specialist assignments and requested models; neither
establishes an observed provider or model.
Provider qualification and model cost-source labels are unverified
declarations, not independent qualification or billing.
With a trusted execution selected and a refreshed registry, use **SDLC: Copy
Model Routing Constraints** or the Agents view row to select every model in
the routing policy, every task in the finite batch, and each task's required
capabilities. The command copies a version-2 JSON document only after those
selections. Save it as UTF-8 JSON and inspect it before using the optional
offline routing commands described in
[model routing](https://github.com/amdluigi/sdlc/blob/main/docs/MODEL-ROUTING.md).
Cancellation, changed execution or registry, ambiguous identities, and
conversion errors leave the clipboard unchanged. The copied declarations
are unverified and do not enforce requirements at dispatch, qualify a
provider, approve a policy, or start a worker.
Workflow rows show current prerequisite and approval states, independent
acceptance, and whether a task is blocked. For a selected execution, use
**SDLC: Refresh Workflow Blockers** or activate a blocked task's reason row to
read its latest manager-recorded block reason. This explicit read-only report
is bound to the selected snapshot and cleared when the view changes. It does
not start work; refresh the manager view and retry if the report is stale.

After selecting an execution, use **SDLC: Refresh Accepted-Task Cost Report**
or the Monitoring view's refresh row to inspect the local report. This is an
explicit read-only request; it does not enable telemetry, call providers, or
dispatch work. The report is bound to the selected manager snapshot and is
cleared when that snapshot changes. A report describes data at refresh time:
refresh again to see later telemetry changes. Unknown usage or cost stays
unknown. Known amounts are calculations from supplied usage and quoted rates
in currency minor units, not provider bills or savings. Expand report and
task rows for digest, acceptance, call-count, model and pricing provenance.

Use **SDLC: Refresh Accepted-Task Quality Evidence** or the Monitoring
refresh row to inspect accepted tasks' current-revision manager evidence.
Expand each task for acceptance basis, result and judgment digests, attempt
IDs, and counts. This explicit read-only report is cleared when the selected
manager snapshot or inspected record changes; it does not call providers,
enable telemetry, or dispatch work. Counts and acceptance are not a quality
score or a provider comparison. Refresh the manager view, then the report, to
inspect current evidence.

## Automatic session attachment

You do not open SDLC Kanban Board manually during SDLC work. When the SDLC
skill starts in a Copilot session, it runs
`skills/sdlc/scripts/command_center_attach.py`, which writes a small request
to `.git/sdlc/command-center/attach.json` in the project. The request holds
only a session ID, a random request ID, a UTC timestamp and, once the workflow
has one, an exact manager execution ID. It never holds prompts or chat
content.

The extension activates on `onStartupFinished` and checks each open, trusted,
local workspace folder for that file every two seconds. For a new valid
request it:

- opens and focuses the repository board editor tab once per session, reusing
  an existing board tab without activating a sidebar; later requests from the
  same session update the board without moving focus or reopening a closed tab;
- updates Overview from the validated session plan, even when no manager
  execution exists; manager state remains separate in Advanced views;
- loads the exact requested execution when one is named, without a picker;
- clears data from a previous session when a different session attaches.

Malformed, oversized, linked, unknown-field, future-dated, or requests older
than 12 hours are ignored. Untrusted, remote, gitfile-worktree and non-Git
projects never attach; the helper reports `attach-location-unsupported` for
the last two. Closing the project or losing trust detaches and clears its
manager data. Attachment never writes files, approves plans, dispatches
workers, accepts results, calls providers or enables telemetry. **SDLC: Open
Live Execution Manager** remains available for manual selection.

<a id="when-the-command-center-never-opens"></a>
### When SDLC Kanban Board never opens

Automatic attachment needs both ends to be current. Merging a new version
updates neither installed copy:

1. Install this extension, version 0.4.0 or newer, into the IDE channel you
   actually run (Stable and Insiders keep separate extension sets), then
   reload the window. Confirm with `--list-extensions --show-versions`.
2. Reinstall the SDLC skill from the same checkout, for example
   `.\scripts\install.ps1 -Profile copilot-vscode -Scope global -Mode copy
   -HomeRoot $HOME`, so the installed copy contains
   `scripts/command_center_attach.py`.
3. Start a new chat. Existing chats keep the skill instructions they loaded.
4. Trust the workspace and use a local Git checkout that is not a linked
   worktree.

If `.git/sdlc/command-center/attach.json` exists but nothing opens, the
extension is missing or outdated. If the file does not exist, the session did
not load the current skill or the helper reported `blocked`.

## Plan activity board

The Current plan section displays only the structured plan snapshot published
by the SDLC skill for the currently attached session. It reads
`.git/sdlc/command-center/plan.json` and shows Not started, In progress,
Blocked and Completed columns, with prerequisite states on each activity.
Failed and cancelled activities stay in Blocked with their exact labels.
Completion is the skill-reported task state, not manager acceptance.

### Task details

Every activity has a keyboard-operable **View task details** disclosure with
its task ID and session-reported status. Prerequisite states remain on its
card. Where the plan author explicitly associates a source, **Open task
source** opens that document at the matching task-table row. No association
means additional source details are explicitly unavailable.

To associate the current published plan with an explicit local Markdown
implementation plan, run from the public checkout:

```powershell
node packages\sdlc-dashboard\task_details.js --project-root C:\path\to\project --plan docs/plans/feature.md
```

The plan must have one unique table row whose first cell is the activity's
stable task ID. The publisher writes a separate, bounded Git-local
`task-details.json`, leaving version-1 activity snapshots unchanged. Paths
inside this association use `/` separators. Source text is not copied into
board data. A changed source requires explicit republishing; missing,
linked, malformed, stale and mismatched sources cannot be opened. Navigation
rechecks current session, trust, confinement, source digest and matching row.
No titles, chat content or arbitrary documents are searched for associations.

### Recent completed work

The separate history section reads explicit documented outcomes from these
local Markdown sources:

- Root `README.md`, `CHANGELOG.md`, `CHANGES.md`, `HISTORY.md`, `RELEASES.md`
  and `RELEASE-NOTES.md`, plus `docs/RELEASE-NOTES.md`.
- Markdown files directly inside `.sdlc/memory/`, legacy `project-memory/`,
  `docs/releases/` and `releases/`.

Dated changelog and release sections qualify. README and memory sources need
checked Markdown tasks or outcome bullets under Completed, Done, Shipped,
Released or Recent changes headings. Planned, future, next, roadmap and
unreleased or negated-completion sections, unchecked tasks and their
descendants without independent completion evidence, fenced code and general feature
descriptions do not qualify. Only explicit ISO calendar dates determine
recency, newest first; undated entries appear last. Source path and line
break ties. Exact title/date duplicates combine source references.

History remains available when the current session has no plan or an invalid
plan. It never completes plan tasks or establishes manager acceptance.
Source buttons open the local document at the recorded line after rechecking
workspace trust, confinement and current content. Source content is inert
text, not HTML or executable commands.

Reads are shallow and bounded to 64 sources, 256 directory entries per
directory, 256 KiB per file and 50 displayed outcomes. The board explicitly
reports source failures, discovery limits and additional undisplayed
outcomes. Missing sources are normal; unavailable sources are not reported as
an empty success. One shared plan poller runs every two seconds while either
the board or Overview is visible, and stops when both are hidden or on detach
or trust loss. No hosted releases,
remote APIs, telemetry, credentials or history cache are involved.

The public SDLC source repository deliberately has no development memory or
local changelog/release-note sources. Without explicit completed-outcome
sections in its README, its history section correctly reports no documented
outcomes; it does not fabricate history from feature descriptions or fetch
GitHub releases.

The board and Overview show explicit loading, no-session, no-plan or
unavailable states rather than treating unread or invalid data as an empty
successful plan. Both clear when the session detaches or changes, and read
only while either is visible in a trusted local workspace. The view is
keyboard navigable and uses text-only rendering. It has no controls for
dispatch, approval, acceptance or manager state changes.

## Exported snapshot workflow

1. Explicitly export one execution snapshot using the portable manager CLI:

   ```powershell
   $json = python -B skills\sdlc\scripts\manage_insights.py snapshot --project-root $project --execution-id example
   if ($LASTEXITCODE -ne 0) { throw 'Execution snapshot export failed' }
   [IO.File]::WriteAllText((Join-Path $project 'execution-snapshot.json'), ($json -join "`n"), [Text.UTF8Encoding]::new($false))
   ```

   Check the CLI exit status before writing its stdout. The extension never
   runs this command, discovers histories, changes telemetry consent, or
   modifies manager state.

2. In a trusted local workspace, invoke **SDLC: Open Execution Snapshot** from
   the Command Palette. Choose the confining workspace folder, then its
   exported JSON file. No directory search or automatic selection occurs.
3. Navigate **SDLC Execution Snapshot** in Explorer with Up/Down and
   Left/Right. The tree exposes state names, native focus semantics and theme
   icons. All task text is plain metadata, not markup or executable content.
4. Re-export explicitly and invoke **SDLC: Refresh Execution Snapshot**.
   Refresh retains a surviving selected node without requesting keyboard
   focus. Loading, cancellation, invalid input and failed refresh clear the
   previous validated view.
   Overlapping refreshes retain only the in-flight source/binding, not displayed
   data; only the newest validated result can restore the view.

The exported snapshot remains read-only. Its open and refresh commands retain
their existing behavior and never contact the execution manager.

<a id="live-manager-workflow"></a>
## Optional: live execution manager

The live execution manager is an advanced feature of SDLC Kanban Board, not
a separate extension. It is not needed for the board or automatic session
tracking. Use it to inspect an existing manager-owned execution.

1. In a trusted local workspace, invoke **SDLC: Open Live Execution Manager**.
   Choose one currently open local project and one manager-owned execution.
   The command reads only the selected project's execution records.
2. Navigate **SDLC Execution Manager** for current task details, status
   filters, aggregate progress and recent manager events. Opening the view
   performs one read-only inspection. It does not start a worker, resume
   autonomous dispatch or enable polling.
   The view also exposes one project Gantt and the recorded shared and
   specialist context. Expand **Project Gantt** for each activity's relative
   planned interval, manager-event interval, dependencies and unknown timing.
   Expand **Project context** to read bounded notes with source, author,
   revision and digest provenance. Notes and task names are plain text in
   native TreeView items; they are not instructions, approval or accepted
   evidence. The view is read-only for context; update notes through the
   manager's explicit `context-update` operation.
3. Use **SDLC: Refresh Live Execution Manager** for one explicit refresh.
   Live updates are off by default. **SDLC: Start Live Manager Updates**
   enables three-second reads for that selected execution; use **Stop Live
   Manager Updates** to turn them off. Hiding the manager view also stops
   polling; changing the selected execution or losing a refresh stops it too.
   Showing the view again does not restart polling automatically. Start
   updates explicitly while the view is visible.
4. Plan approval, controls approval, independent acceptance, pause/resume and
   cancellation intent are separate commands. Each shows an explicit modal
   confirmation that shows the selected project, execution, plan revision and
   the full current plan, execution policy, controls policy and controls state
   digests, plus the selected task, attempt and result where relevant. The
   confirmation is bound to those values, and the manager rechecks the exact binding under its writer before
   changing state. Acceptance requires user-entered revision, command and
   verification summary, and never accepts a worker declaration by itself.
   A bounded batch or autonomous result is accepted only through
   independent operator validation bound to its exact result digest, which
   the modal and task details show; worker verification is never treated as
   passed, and a worker-reported failure needs a new attempt.
   Live polling is suspended while a confirmation or acceptance input is open
   and while the write runs, so an unchanged refresh never invalidates the
   confirmation and a successful write never reports a false failure.
   Afterwards polling resumes only if it was enabled and the view is still
   visible, starting with one current refresh. A real state change is still
   rejected by the manager writer and then refreshed; changing the selected
   execution invalidates the pending action.
   Cancellation records local intent only; this host has no qualified remote
   stop operation.

The bridge invokes only the package's fixed `manager_bridge.py` with
`python -B -I`, JSON stdin, no shell and a closed operation allowlist. It does not
accept caller-supplied scripts, discover other histories, call the network,
or expose prompts, transcripts or raw task output. Manager event refresh is
read-only and is never an autonomous dispatch trigger.

Exported snapshot and manager data remain context-hidden until their
corresponding open command is used. Advanced manager sections appear only
after the explicit Overview toggle. The Plan Board is a separate read-only
WebviewView.
Native views use no MarkdownString tooltips or command URIs. VS Code commands
are explicit palette actions; opening a view does not silently approve policy
or control changes.

## Snapshot contract and trust boundary

- Exact version 1 or 2, kind `sdlc-execution-snapshot`, required closed fields
  at every level. Version 2 requires task `acceptanceBasis`, non-null exactly
  for accepted tasks, and the tree shows it as recorded provenance
  (independent operator validation is never shown as worker verification
  passing). Live manager views carry the same task field. Task IDs are
  unique, with at most 256 tasks and 2 MiB of file/canonical data. Duplicate JSON keys, malformed UTF-8, unknown fields, unsupported
  versions and noninteger/out-of-range numbers fail closed.
- Digests use SHA-256 of all fields except `snapshotDigest`, encoded as
  sorted-key compact ASCII JSON. The parser preserves full signed-64-bit
  nonnegative contract integers using BigInt when necessary. Python Unicode
  and surrogate escaping are preserved without lossy JS number conversion.
- The selected file must be below the explicitly selected local workspace.
  Ancestors are checked with `lstat` and `realpath`; exposed symbolic links
  and Windows junctions, path substitutions, directories, Windows network/
  device/alternate-stream paths, oversized files and detected read races
  are rejected. Reads use a bounded buffer and recheck file and ancestor
  identities after reading.
- A refresh cannot change execution ID, roll back a known plan revision or
  rewrite a plan digest at the same revision. Failures discard both data and
  the active selection; explicitly reopen a valid export to recover.

The live manager view accepts its closed version-1 contract and the
version-2 contract that adds bounded context and a matching project Gantt. It
is produced by the local manager, digest-checks its structured projection and
binds mutations to plan, policy, control and control-state digests. A displayed
digest is not independent authentication and is never sufficient authority
for an action. The manager writer revalidates the live binding. Unknown,
stale or malformed state disables actions. Only task metadata, bounded
context notes and a bounded recent event list are rendered. Gantt estimates
are relative and dependency-based; actual intervals come only from manager
events, not host timing or calendar forecasts.

**An export is never proof of live freshness or authenticity.** This fixed
schema has no source timestamp or manager connection. A recomputed digest
proves consistency, not authorship. Approval, lock and controls are explicitly
labelled *at export*, without UI authority. An older export with an otherwise
valid binding cannot be identified as old on initial open, nor can this
watcher-free interface discover later file changes until refresh. Declared
estimates, manager-recorded intervals and requested models are labelled
separately; unknown values stay unknown, not zero or observed host evidence.

### Filesystem qualification limits

Node's documented Windows `lstat` API exposes symbolic links/junctions but
does not expose every arbitrary Windows reparse tag. This package does not
claim a complete all-reparse-tag rejection proof, hostile concurrent
filesystem isolation, or cloud-placeholder filesystem qualification.
Use an ordinary local filesystem and trusted local exports. Environments
requiring proof against every reparse tag or adversarial directory swapping
must not enable this dashboard until a separately qualified native boundary
exists. No process-based attribute inspection is silently substituted.

## Development and qualification

```powershell
Set-Location packages\sdlc-dashboard
npm test
npm run check
npm run qualify
```

These commands need Node 20 or newer and install nothing. Unit tests cover the
strict contracts, activity snapshot reader and board states, manager bridge
against real manager files, and export filesystem reads. VS Code API tests use
a declared simulated host seam; they are not actual-host evidence.

The existing actual-host procedure below qualifies the export TreeView and
filesystem boundary only. It does not qualify the Plan Board webview,
live-manager actions, polling timing, worker dispatch, accessibility
certification or remote cancellation.
For an actual-host export run, create an isolated disposable workspace containing
`python-snapshot.json`: an actual `build_snapshot` export whose first task
has estimate `9223372036854775807` and a title containing `Ω 😀`. Do not use a
consumer workspace. Derive the installed executable from `code.cmd`:

```powershell
$exe = Join-Path (Split-Path (Split-Path (Get-Command code.cmd).Source)) 'Code.exe'
& $exe --new-window --user-data-dir $isolatedUserData --extensions-dir $isolatedExtensions `
  --extensionDevelopmentPath=$package --extensionTestsPath=(Join-Path $package 'test\host.js') `
  --disable-extensions --disable-workspace-trust --skip-welcome --skip-release-notes $disposableWorkspace
```

All four paths must be explicitly chosen absolute paths outside consumer
configuration. `test\host.js` exercises the installed extension API and
actual file/TreeView transport, verifies the registered Kanban Board
providers and their accessible empty state, writes `host-result.json` only
inside that disposable workspace, and returns. It tests
that startup activation selects no execution data, Unicode/int64 Python parity, native
selection preservation and failed/unconfined reloads. This is not a
replacement for GUI or assistive-input qualification.

See [QUALIFICATION.md](QUALIFICATION.md) for observed host evidence and
remaining limitations. Do not infer supported Marketplace distribution,
automatic packaging, minimum-engine qualification, or full accessibility
certification from a development-host test.

## Rollback

Close the isolated development host or disable/remove this optional package.
Delete exported files only by an explicit user action. The portable manager,
skill installation, policies, execution records and telemetry remain
unchanged.

## Native API references

- [Tree View guide](https://code.visualstudio.com/api/extension-guides/tree-view)
- [Extension API](https://code.visualstudio.com/api/references/vscode-api)
- [Activation events](https://code.visualstudio.com/api/references/activation-events)
- [Extension testing](https://code.visualstudio.com/api/working-with-extensions/testing-extension)
- [Node filesystem API](https://nodejs.org/api/fs.html)
