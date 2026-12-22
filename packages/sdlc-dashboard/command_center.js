'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {label, contextParts} = require('./manager_provider');
const {canonical} = require('./snapshot');
const {STATUSES} = require('./activity_plan');
const {createRoutingConstraints, validateProviderRegistry} = require(fs.existsSync(path.join(__dirname, 'sdlc-provider-contracts', 'registry.js'))
  ? './sdlc-provider-contracts/registry' : '../sdlc-provider-contracts/registry');

function validateRoutingResponse(registry, request, response) {
  const expected = createRoutingConstraints(registry,request,response?.registryDigest);
  if (response?.schemaVersion !== 2 || canonical(response) !== canonical(expected)) {
    throw new Error('Invalid routing response');
  }
  return expected;
}

const VIEW_NAMES = [
  'overview','requirements','agents','workflow','execution','timeline','history','monitoring'
];

class CommandCenterProvider {
  constructor(vscode, name, liveController, liveProvider, sessionPlan = null) {
    this.vscode = vscode;
    this.name = name;
    this.liveController = liveController;
    this.liveProvider = liveProvider;
    this.sessionPlan = sessionPlan;
    this.advancedVisible = false;
    this.registry = null;
    this.registryError = null;
    this.selectionGeneration = 0;
    this.observedSelectionKey = this.selectionKey(this.liveController.selection);
    this.costReport = null;
    this.costKey = null;
    this.costError = null;
    this.costGeneration = 0;
    this.qualityReport = null;
    this.qualityKey = null;
    this.qualityError = null;
    this.qualityGeneration = 0;
    this.blockerReport = null;
    this.blockerKey = null;
    this.blockerError = null;
    this.blockerGeneration = 0;
    this.emitter = new vscode.EventEmitter();
    this.onDidChangeTreeData = this.emitter.event;
    this.planChange = this.name === 'overview'
      ? sessionPlan?.onDidChange(() => this.emitter.fire(undefined)) : null;
    this.liveChange = liveProvider.onDidChangeTreeData(() => {
      if (this.name === 'agents') {
        const key = this.selectionKey(this.liveController.selection);
        if (key !== this.observedSelectionKey) {
          this.observedSelectionKey = key;
          this.selectionGeneration++;
        }
      }
      if (this.name === 'monitoring' && this.costKey !== this.selectionKey(this.liveController.selection)) {
        this.costKey = null;
        this.costReport = null;
        this.costError = null;
        this.costGeneration++;
      }
      if (this.name === 'monitoring' && this.qualityKey !== this.selectionKey(this.liveController.selection)) {
        this.qualityKey = null;
        this.qualityReport = null;
        this.qualityError = null;
        this.qualityGeneration++;
      }
      if (this.name === 'workflow' && this.blockerKey !== this.selectionKey(this.liveController.selection)) {
        this.blockerKey = null;
        this.blockerReport = null;
        this.blockerError = null;
        this.blockerGeneration++;
      }
      this.emitter.fire(undefined);
    });
  }
  setAdvanced(visible) {
    this.advancedVisible = Boolean(visible);
    this.emitter.fire(undefined);
  }
  setRegistry(registry) {
    this.registry = validateProviderRegistry(registry);
    this.registryError = null;
    this.emitter.fire(undefined);
  }
  setRegistryError(reasonCode) {
    this.registry = null;
    this.registryError = reasonCode;
    this.emitter.fire(undefined);
  }
  selectionKey(selection) {
    return selection && JSON.stringify([selection.root,selection.executionId,selection.epoch,
      selection.snapshot.snapshotDigest,selection.recordDigest]);
  }
  setCostState(selection, report, error = null) {
    this.costKey = this.selectionKey(selection);
    this.costReport = report;
    this.costError = error;
    this.emitter.fire(undefined);
  }
  setQualityState(selection, report, error = null) {
    this.qualityKey = this.selectionKey(selection);
    this.qualityReport = report;
    this.qualityError = error;
    this.emitter.fire(undefined);
  }
  setBlockerState(selection, report, error = null) {
    this.blockerKey = this.selectionKey(selection);
    this.blockerReport = report;
    this.blockerError = error;
    this.emitter.fire(undefined);
  }
  item(id, text, icon = 'info', children = [], command) {
    const item = new this.vscode.TreeItem(label(text),
      children.length
        ? this.vscode.TreeItemCollapsibleState.Collapsed
        : this.vscode.TreeItemCollapsibleState.None);
    item.id = id;
    item.tooltip = label(text,2048);
    item.iconPath = new this.vscode.ThemeIcon(icon);
    item.accessibilityInformation = {label:label(text,512),role:'treeitem'};
    item.children = children;
    for (const child of children) child.parent = item;
    if (command) item.command = command;
    return item;
  }
  childrenFor(snapshot) {
    const item = (id,text,icon,children,command) => this.item(id,text,icon,children,command);
    if (this.name === 'overview') return this.overviewChildren();
    if (this.name === 'agents') {
      const tasks = snapshot ? new Map(snapshot.tasks.map(task => [task.id,task])) : null;
      const assignments = !snapshot ? [] : snapshot.schemaVersion !== 2
        ? [item('command-center-assignments-unavailable',
          'Specialist assignments unavailable in the selected manager view','warning')]
        : snapshot.gantt.tasks.map(task => item(`command-center-assignment:${task.id}`,
          `Assigned specialist ${task.agent}, task ${task.id}: ${task.status}`,'person',[
            item(`command-center-assignment:${task.id}:model`,
              `Requested model: ${tasks.get(task.id).requestedModel || 'host default'}; not observed`,'info')
          ]));
      if (!this.registry) {
        const message = this.registryError
          ? `Provider registry unavailable (${this.registryError})`
          : 'Provider registry not refreshed; refresh to inspect model and agent availability';
        return [item('command-center-agents-registry-state',message,'warning',[],this.registryError
          ? undefined
          : {command:'sdlc.commandCenter.refreshProviders',title:'Refresh provider registry'}),...assignments];
      }
      if (!this.registry.providers.length) {
        return [item('command-center-agents-empty',
          'No providers reported; refresh to inspect provider availability','info',[],
          {command:'sdlc.commandCenter.refreshProviders',title:'Refresh provider registry'}),...assignments];
      }
      return [...this.registry.providers.map(provider => item(
        `command-center-provider:${encodeURIComponent(provider.id)}`,
        `${provider.name} (${provider.kind}): ${provider.availability}; ` +
          `declared qualification: ${provider.qualification} (unverified)`,
        provider.availability === 'available' ? 'check' : 'warning',
        [
          ...(provider.models || []).map(model => item(
            `command-center-model:${encodeURIComponent(provider.id)}:${encodeURIComponent(model.vendor)}:${encodeURIComponent(model.id)}`,
            `Declared cost source: ${model.costInformation.source} (unverified); ` +
              `model ${model.vendor} / ${model.id}; ${model.family} ${model.version}`,
            'symbol-class',[
              item(`command-center-model:${encodeURIComponent(provider.id)}:${encodeURIComponent(model.vendor)}:${encodeURIComponent(model.id)}:capabilities`,
                `Declared capabilities: ${model.capabilities.join(', ') || 'none declared'}`,'info')
            ]
          )),
          item(`command-center-provider:${encodeURIComponent(provider.id)}:identity`,
            `Provider identity: ${provider.id}`,'info'),
          item(`command-center-provider:${encodeURIComponent(provider.id)}:capabilities`,
            `Declared capabilities: ${provider.capabilities.join(', ') || 'none declared'}`,'info'),
          ...(provider.reasonCode ? [item(
            `command-center-provider-reason:${encodeURIComponent(provider.id)}`,
            `Availability reason: ${provider.reasonCode}`,'info'
          )] : [])
        ]
      )),...(snapshot ? [item('command-center-routing-constraints',
        'Copy model routing constraints from unverified declarations','copy',[],{
          command:'sdlc.commandCenter.copyRoutingConstraints',title:'Copy model routing constraints'
        })] : []),...assignments];
    }
    if (!snapshot) {
      const message = 'Select a manager execution to inspect current SDLC data.';
      return [item(`command-center-${this.name}-empty`,message,'info')];
    }
    switch (this.name) {
      case 'requirements':
        if (!snapshot.tasks.length) {
          return [item('command-center-requirements-empty','No execution tasks to show requirements','info')];
        }
        return snapshot.tasks.map(task => item(`command-center-requirement:${task.id}`,
          `${task.id}: ${task.title}`,'book',task.acceptanceCriteria.length
            ? task.acceptanceCriteria.map((criterion,index) =>
              item(`command-center-requirement:${task.id}:${index}`,
                `Acceptance criterion: ${criterion}`,'checklist'))
            : [item(`command-center-requirement:${task.id}:empty`,
              'No acceptance criteria recorded','info')]));
      case 'workflow': {
        if (!snapshot.tasks.length) {
          return [item('command-center-workflow-empty','No workflow tasks in this execution','info')];
        }
        const tasks = new Map(snapshot.tasks.map(task => [task.id,task]));
        const report = this.selectionKey(this.liveController.selection) === this.blockerKey
          ? this.blockerReport : null;
        const refresh = {command:'sdlc.commandCenter.refreshBlockers',title:'Refresh workflow blockers'};
        return snapshot.tasks.map(task => item(`command-center-workflow:${task.id}`,
          `${task.id}: ${task.title} (${task.status})`,'list-tree',[
            item(`command-center-workflow:${task.id}:prerequisites`,
              `Prerequisites: ${task.prerequisites.join(', ') || 'none'}`,'references',
              task.prerequisites.map(id => item(
                `command-center-workflow:${task.id}:prerequisite:${id}`,
                `${id}: ${tasks.get(id).status}`,'info'))),
            item(`command-center-workflow:${task.id}:pending`,
              `Unaccepted prerequisites: ${task.prerequisites
                .filter(id => tasks.get(id).status !== 'accepted')
                .map(id => `${id} (${tasks.get(id).status})`).join(', ') || 'none'}`,'info'),
            item(`command-center-workflow:${task.id}:approval`,
              `Plan approval: ${snapshot.planApproved ? 'approved' : 'required'}`,'lock'),
            item(`command-center-workflow:${task.id}:acceptance`,
              task.status === 'accepted' ? `Acceptance: accepted (${task.acceptanceBasis})`
                : 'Acceptance: not yet accepted','info'),
            ...(task.status === 'blocked' ? [item(`command-center-workflow:${task.id}:blocker`,
              report ? `Block reason: ${report.blockers.find(entry => entry.taskId === task.id).reason}`
                : this.blockerError ? 'Block reason unavailable; refresh failed'
                  : 'Task blocked; reason unavailable in manager view; refresh blockers',
              'warning',report ? contextParts(report.blockers.find(entry => entry.taskId === task.id).reason)
                .map((part,index) => item(`command-center-workflow:${task.id}:blocker:${index}`,
                  `Block reason part ${index+1}: ${part}`,'info')) : [],refresh)] : [])
          ]));
      }
      case 'execution':
        return [
          item('command-center-execution-selection',
            `Manager execution ${snapshot.binding.executionId}, revision ${snapshot.binding.planRevision}`,'git-commit'),
          item('command-center-execution-progress',
            `Manager acceptance ${snapshot.progress.accepted}/${snapshot.progress.total} tasks independently accepted`,'graph'),
          item('command-center-execution-approval',
            `Plan approval: ${snapshot.planApproved ? 'approved' : 'required'}`,'lock'),
          item('command-center-execution-controls',
            `Execution controls: ${snapshot.controls.enabled ? 'enabled' : 'disabled'}`,'shield'),
          item('command-center-execution-pause',
            `Execution ${snapshot.controls.paused ? 'paused' : 'not paused'}`,'debug-pause'),
          item('command-center-execution-cancellation',
            `Host cancellation ${snapshot.controls.hostCancellation}`,'warning')
        ];
      case 'timeline':
        if (snapshot.schemaVersion !== 2 || !snapshot.gantt) {
          return [item('command-center-timeline-unavailable',
            'Timeline unavailable: selected manager data has no compatible Gantt','warning')];
        }
        if (!snapshot.gantt.tasks.length) {
          return [item('command-center-timeline-empty','No timeline tasks in this execution','info')];
        }
        return snapshot.gantt.tasks.map(task => item(`command-center-timeline:${task.id}`,
          `${task.id}: ${task.title}`,'timeline',[
            item(`command-center-timeline:${task.id}:planned`,
              `Planned interval: ${task.plannedStartMs ?? 'unknown'}-${task.plannedEndMs ?? 'unknown'} ms`,'watch'),
            item(`command-center-timeline:${task.id}:actual`,
              `Manager events: start ${task.actualStartOffsetMs === null ? 'unknown' : '+' + task.actualStartOffsetMs + ' ms'}; ` +
              `duration ${task.actualDurationMs === null ? 'unknown' : task.actualDurationMs + ' ms'}`,'history')
          ]));
      case 'history':
        if (!snapshot.events.length) {
          return [item('command-center-history-empty','No history events in this execution','info')];
        }
        return snapshot.events.slice(-40).map(event => item(
          `command-center-history:${event.sequence}`,
          `${event.sequence}: ${event.type}${event.taskId ? ` · ${event.taskId}` : ''}`,'history'));
      case 'monitoring':
        return [
          item('command-center-monitoring-progress',
            `Progress ${snapshot.progress.accepted}/${snapshot.progress.total} accepted; ` +
            `${snapshot.progress.running} running; ${snapshot.progress.blocked} blocked`,'graph'),
          item('command-center-monitoring-manager',
            snapshot.writerLockPresent ? 'Manager writer is active' : 'Manager writer is idle','info'),
          item('command-center-monitoring-unknown',
            `Unknown native attempts: ${snapshot.controls.unknownNativeAttemptCount}`,'warning'),
          item('command-center-monitoring-provider',
            'Provider health is available in the Agents view','info'),
          ...this.costRows(this.liveController.selection),
          ...this.qualityRows(this.liveController.selection)
        ];
      default:
        return [item(`command-center-${this.name}-unavailable`,
          'This SDLC Kanban Board view is unavailable','warning')];
    }
  }
  overviewChildren() {
    const item = (id,text,icon = 'info',command) => this.item(id,text,icon,[],command);
    const state = this.sessionPlan?.sidebarState?.() || {mode:'no-session'};
    const rows = [];
    if (state.mode === 'ready') {
      const plan = item('command-center-session-plan',
        `Session-reported: ${truncate(state.planId,24)}`,'list-tree');
      plan.tooltip = label(`Session-reported plan: ${state.planId}`,2048);
      plan.accessibilityInformation = {
        label:label(`Session-reported plan: ${state.planId}`,512),role:'treeitem'
      };
      rows.push(plan);
      const counts = Object.fromEntries([...STATUSES].map(status =>
        [status,state.tasks.filter(task => task.status === status).length]));
      for (const [id,text,description] of [
        ['primary',`To do: ${counts.not_started} | Active: ${counts.in_progress}`,
          `Not started: ${counts.not_started} | In progress: ${counts.in_progress}`],
        ['secondary',`Blocked: ${counts.blocked} | Failed: ${counts.failed}`,
          `Blocked: ${counts.blocked} | Failed: ${counts.failed}`],
        ['finished',`Done: ${counts.completed} | Cancelled: ${counts.cancelled}`,
          `Completed: ${counts.completed} | Cancelled: ${counts.cancelled}`]
      ]) {
        const row = item(`command-center-session-counts-${id}`,text);
        row.tooltip = description;
        row.accessibilityInformation = {label:description,role:'treeitem'};
        rows.push(row);
      }
      const active = state.tasks.map((task,index) => ({task,index})).filter(({task}) =>
        ['blocked','failed','in_progress'].includes(task.status))
        .sort((left,right) => statusPriority(left.task.status) - statusPriority(right.task.status) ||
          left.index - right.index);
      if (!active.length) {
        rows.push(item('command-center-session-no-active','No active session tasks','info'));
      } else {
        for (const {task} of active.slice(0,3)) {
          const status = task.status === 'in_progress' ? 'In progress'
            : task.status === 'blocked' ? 'Blocked' : 'Failed';
          const row = item(`command-center-session-task:${task.id}`,
            truncate(task.title,40),task.status === 'in_progress' ? 'sync'
              : task.status === 'blocked' ? 'warning' : 'error');
          row.tooltip = label(`${status}: ${task.title}`,2048);
          row.accessibilityInformation = {
            label:label(`${status}: ${task.title}`,512),role:'treeitem'
          };
          rows.push(row);
        }
        if (active.length > 3) {
          rows.push(item('command-center-session-more',
            `${active.length - 3} more active activities; open the board for the full plan`,'ellipsis'));
        }
      }
    } else {
      const message = state.mode === 'loading' ? 'Loading the current session plan'
        : state.mode === 'no-plan' ? 'No plan published for this session'
          : state.mode === 'unavailable' ? this.planDiagnostic(state.code)
            : 'No SDLC session attached';
      rows.push(item(`command-center-session-state:${state.mode}:${state.code || ''}`,
        message,state.mode === 'unavailable' ? 'warning' : 'info'));
    }
    rows.push(item('command-center-open-board','Open Repository Board','project',{
      command:'sdlc.commandCenter.openBoard',title:'Open Repository Board'
    }));
    if (this.advancedVisible) {
      const selection = this.liveController.selection;
      const explanation = (id,title,text) => {
        const row = item(id,title);
        row.tooltip = text;
        row.accessibilityInformation = {label:`${title}: ${text}`,role:'treeitem'};
        return row;
      };
      const tools = [
        explanation('command-center-tracking-state',state.mode === 'ready'
          ? 'Session tracking: active' : 'Session tracking: see Overview',
        'Session progress comes from published SDLC plans, not a managed execution.'),
        explanation('command-center-manager-purpose',selection
          ? 'Manager: selected' : 'Manager: not selected',
        selection ? `Selected execution: ${selection.executionId}` :
          'Managed execution is optional. Select an existing execution; this chat does not create one automatically.'),
        item('command-center-select-execution',selection
          ? 'Change manager execution' : 'Select manager execution','git-commit',{
          command:'sdlc.execution.openLive',title:'Select manager execution'
        }),
        this.item('command-center-data-guide','When information appears','info',[
          explanation('command-center-session-guide','Session progress',
            'Appears as the SDLC skill publishes plan updates during work.'),
          explanation('command-center-history-guide','Board history',
            'Appears when supported local documentation records completed outcomes.'),
          explanation('command-center-manager-guide','Managed execution',
            'Requirements, Workflow and Execution appear after a managed execution is created and selected. Continuing this chat does not automatically create one.'),
          explanation('command-center-events-guide','Timeline and History',
            'Fill as the selected manager records execution activity, not chat activity.'),
          explanation('command-center-monitoring-guide','Monitoring',
            'Shows quality and cost evidence after explicit refresh. Missing evidence remains unknown.'),
          explanation('command-center-agents-guide','Agents',
            'Shows discovered provider capabilities after explicit refresh, not agents currently working. Discovery never starts an agent.')
        ]),
        item('command-center-open-guide','Read setup guide','book',{
          command:'sdlc.commandCenter.openGuide',title:'Read setup guide'
        })
      ];
      if (!selection) {
        const diagnostic = this.liveProvider.getChildren?.()[0];
        if (diagnostic?.label) tools.push(explanation('command-center-manager-diagnostic',
          'Manager selection status',diagnostic.label));
      }
      rows.push(this.item('command-center-advanced-tools','Advanced tools','tools',tools));
    }
    rows.push(item('command-center-toggle-advanced',
      this.advancedVisible ? 'Hide Advanced SDLC Views' : 'Show Advanced SDLC Views','tools',{
        command:'sdlc.commandCenter.toggleAdvanced',
        title:this.advancedVisible ? 'Hide Advanced SDLC Views' : 'Show Advanced SDLC Views'
      }));
    return rows;
  }
  planDiagnostic(code) {
    switch (code) {
      case 'workspace-untrusted': return 'Workspace trust is required to show session activity';
      case 'workspace-unavailable': return 'Attached workspace is no longer available';
      case 'plan-snapshot-stale': return 'Session plan is stale (plan-snapshot-stale)';
      case 'plan-snapshot-invalid': return 'Session plan is invalid (plan-snapshot-invalid)';
      case 'plan-snapshot-unreadable': return 'Session plan is inaccessible (plan-snapshot-unreadable)';
      default: return `Session plan unavailable (${code || 'unknown'})`;
    }
  }
  costRows(selection) {
    const item = (id,text,icon,children,command) => this.item(id,text,icon,children,command);
    const refresh = {command:'sdlc.commandCenter.refreshCostReport',title:'Refresh accepted-task cost report'};
    if (this.selectionKey(selection) !== this.costKey || (!this.costReport && !this.costError)) {
      return [item('command-center-cost-state','Cost report not refreshed for this manager view','info',[],refresh)];
    }
    if (this.costError) {
      return [item('command-center-cost-state',`Cost report unavailable (${this.costError}); refresh to retry`,
        'warning',[],refresh)];
    }
    const report = this.costReport;
    return [
      item('command-center-cost-state','Cost report last refreshed; calculated estimates are not provider billing',
        'info',[
          item('command-center-cost-report-digest',`Report digest: ${report.reportDigest}`,'info'),
          item('command-center-cost-record-digest',`Manager record digest: ${report.recordDigest}`,'info'),
          item('command-center-cost-telemetry',
            `Telemetry ${report.telemetry.enabled ? 'enabled' : 'disabled'}; store digest: ${report.telemetry.storeDigest || 'none'}`,'info')
        ],refresh),
      ...(report.tasks.length ? report.tasks.map(task => item(`command-center-cost:${task.taskId}`,
        task.costMinor === null ? `${task.taskId}: cost unknown`
          : `${task.taskId}: calculated cost estimate ${task.costMinor} ${task.currency} minor units, not provider billing`,
        task.costMinor === null ? 'warning' : 'info',[
          item(`command-center-cost:${task.taskId}:calls`,
            `Observed calls: ${task.observedCallCount}; expected calls: ${task.expectedCallCount ?? 'unknown'}`,'info'),
          item(`command-center-cost:${task.taskId}:reason`,
            `Unknown cost reasons: ${task.reasonCodes.join(', ') || 'none'}`,'info'),
          item(`command-center-cost:${task.taskId}:models`,
            `Observed models: ${task.observedModels.join(', ') || 'none'}`,'info'),
          item(`command-center-cost:${task.taskId}:pricing`,
            `Pricing units: ${task.pricingUnits.join(', ') || 'none'}; rate version: ${task.rateVersion || 'unknown'}`,'info'),
          item(`command-center-cost:${task.taskId}:evidence`,
            `Acceptance: ${task.acceptanceBasis}; observations: ${task.observationIds.length}`,'info')
        ])) : [item('command-center-cost-empty','No accepted tasks in the selected execution','info')])
    ];
  }
  qualityRows(selection) {
    const item = (id,text,icon,children,command) => this.item(id,text,icon,children,command);
    const refresh = {command:'sdlc.commandCenter.refreshQualityReport',title:'Refresh accepted-task quality evidence'};
    if (this.selectionKey(selection) !== this.qualityKey || (!this.qualityReport && !this.qualityError)) {
      return [item('command-center-quality-state','Quality report not refreshed for this manager view; refresh quality evidence','info',[],refresh)];
    }
    if (this.qualityError) {
      return [item('command-center-quality-state',`Quality report unavailable (${this.qualityError}); refresh quality evidence to retry`,
        'warning',[],refresh)];
    }
    const report = this.qualityReport;
    return [
      item('command-center-quality-state','Accepted-task evidence; not a quality score or provider comparison; refresh quality evidence',
        'info',[
          item('command-center-quality-report-digest',`Report digest: ${report.reportDigest}`,'info'),
          item('command-center-quality-record-digest',`Manager record digest: ${report.recordDigest}`,'info')
        ],refresh),
      ...(report.tasks.length ? report.tasks.map(task => item(`command-center-quality:${task.taskId}`,
        `${task.taskId}: accepted by manager; ${task.criterionCount} criteria, ${task.rejectionCount} rejections`,
        'check',[
          item(`command-center-quality:${task.taskId}:acceptance`,
            `Acceptance basis: ${task.acceptanceBasis}; accepted attempt: ${task.acceptedAttemptId}`,'info'),
          item(`command-center-quality:${task.taskId}:result`,
            `Result: ${task.resultId}; result digest: ${task.resultDigest}`,'info'),
          item(`command-center-quality:${task.taskId}:task`,
            `Task definition digest: ${task.taskDefinitionDigest}`,'info'),
          item(`command-center-quality:${task.taskId}:judgment`,
            `Acceptance judgment digest: ${task.acceptanceDigest}`,'info'),
          item(`command-center-quality:${task.taskId}:attempts`,`${task.attemptIds.length} current-revision attempts`,
            'info',task.attemptIds.map(attempt => item(`command-center-quality:${task.taskId}:attempt:${attempt}`,
              `Attempt: ${attempt}`,'info')))
        ])) : [item('command-center-quality-empty','No accepted tasks in the selected execution','info')])
    ];
  }
  getChildren(element) {
    if (element) return element.children;
    const selection = this.liveController.selection;
    return this.childrenFor(selection?.snapshot || null);
  }
  getTreeItem(element) {return element;}
  getParent(element) {return element.parent;}
  dispose() {
    this.liveChange.dispose();
    this.planChange?.dispose();
    this.emitter.dispose();
  }
}

function statusPriority(status) {
  return status === 'blocked' ? 0 : status === 'failed' ? 1 : 2;
}

function truncate(value, limit) {
  const characters = Array.from(value);
  return characters.length <= limit ? value : characters.slice(0,limit - 1).join('') + '…';
}

module.exports = {CommandCenterProvider, VIEW_NAMES, validateRoutingResponse};
