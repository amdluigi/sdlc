'use strict';
const vscode = require('vscode');
const path = require('node:path');
const fs = require('node:fs');
const {SnapshotProvider, SnapshotController} = require('./provider');
const {LiveProvider, LiveController, STATUSES, confirmationMaterial, digestOf} = require('./manager_provider');
const {CommandCenterProvider, VIEW_NAMES, validateRoutingResponse} = require('./command_center');
const {requestManager} = require('./manager');
const {canonical, validateCostReport, validateQualityReport, validateBlockerReport} = require('./snapshot');
const {SessionAttacher, sameRoot} = require('./session_attach');
const {PlanBoardProvider} = require('./plan_board');
const VIEW = 'sdlc.execution.snapshot';
const LIVE_VIEW = 'sdlc.execution.manager';
const ATTACH_POLL_MS = 2000;
function activate(context) {
  const provider = new SnapshotProvider(vscode);
  const controller = new SnapshotController(provider);
  const liveProvider = new LiveProvider(vscode);
  const liveController = new LiveController(liveProvider,requestManager);
  const planBoard = new PlanBoardProvider(vscode);
  async function openBoard() {
    if (!planBoard.session) {
      const folder = await vscode.window.showWorkspaceFolderPick({
        placeHolder:'Choose the local repository whose SDLC board you want to inspect'
      });
      if (!localWorkspace(folder)) return;
      planBoard.setSession({root:folder.uri.fsPath,sessionId:null});
    }
    planBoard.open();
  }
  context.subscriptions.push(planBoard,
    vscode.commands.registerCommand('sdlc.commandCenter.openGuide',() => {
      const source = path.join(__dirname,'README.md');
      return vscode.commands.executeCommand('vscode.open',vscode.Uri.file(
        fs.existsSync(source) ? source : path.join(__dirname,'readme.md')));
    }),
    vscode.commands.registerCommand('sdlc.commandCenter.openBoard',openBoard),
    vscode.commands.registerCommand('sdlc.commandCenter.planBoard.focus',openBoard));
  const commandCenterProviders = new Map();
  for (const name of VIEW_NAMES) {
    const id = `sdlc.commandCenter.${name}`;
    const provider = new CommandCenterProvider(vscode,name,liveController,liveProvider,planBoard);
    commandCenterProviders.set(name,provider);
    if (name === 'overview') {
      const overviewTree = vscode.window.createTreeView(id,{
        treeDataProvider:provider,showCollapseAll:false,canSelectMany:false
      });
      context.subscriptions.push(provider,overviewTree,
        overviewTree.onDidChangeVisibility(({visible}) => planBoard.setSidebarVisible(visible)));
      planBoard.setSidebarVisible(overviewTree.visible);
    } else {
      context.subscriptions.push(provider,vscode.window.registerTreeDataProvider(id,provider));
    }
  }
  const overview = commandCenterProviders.get('overview');
  const updateManagerVisibility = () => {
    void vscode.commands.executeCommand('setContext','sdlc.commandCenter.managerSelected',
      Boolean(liveController.selection)).then(undefined,error => {
        console.error('SDLC could not update manager view visibility.',error);
        vscode.window.showWarningMessage('SDLC manager view visibility could not be updated.');
      });
  };
  context.subscriptions.push(liveProvider.onDidChangeTreeData(updateManagerVisibility));
  updateManagerVisibility();
  let advancedVisible = false;
  async function toggleAdvanced() {
    const visible = !advancedVisible;
    await vscode.commands.executeCommand('setContext','sdlc.commandCenter.advanced',visible);
    advancedVisible = visible;
    overview.setAdvanced(visible);
  }
  context.subscriptions.push(vscode.commands.registerCommand(
    'sdlc.commandCenter.toggleAdvanced',toggleAdvanced
  ));
  let tree;
  let liveTree;
  let creating;
  let liveCreating;
  let liveTimer;
  let livePollPending = false;
  let commandSerial = 0;
  let liveCommandSerial = 0;
  let refreshSelectionId;
  let costSerial = 0;
  let qualitySerial = 0;
  let blockerSerial = 0;
  let routingSerial = 0;
  let providerSerial = 0;
  function describeLive() {
    if (!liveTree) return;
    liveTree.description = liveController.selection
      ? (liveTimer ? 'Current manager state · live updates on' : 'Current manager state · updates off')
      : 'No manager execution selected';
  }
  function stopLivePolling() {
    if (liveTimer) clearInterval(liveTimer);
    liveTimer = undefined;
    liveController.invalidate();
    describeLive();
  }
  // Holds polling for a whole confirmation or mutation; afterwards only a still-enabled, visible poller
  // resumes, and only after one actual current refresh.
  let refreshAfterSuspension = false;
  async function withSuspendedPolling(work) {
    liveController.suspend();
    try {
      return await work();
    } finally {
      liveController.resume();
      if (!liveController.suspended) {
        const rejected = refreshAfterSuspension;
        refreshAfterSuspension = false;
        if (liveController.selection && (rejected || (!livePollPending && liveTimer && liveTree?.visible))) {
          livePollPending = true;
          try {await refreshLiveSelection();} finally {livePollPending = false;}
        }
      }
    }
  }
  async function view() {
    if (!tree) {
      if (!creating) creating = (async () => {
        await vscode.commands.executeCommand('setContext','sdlc.execution.snapshotOpened',true);
        tree = vscode.window.createTreeView(VIEW,{treeDataProvider:provider,showCollapseAll:false,canSelectMany:false});
        const describe = () => {tree.description = provider.snapshot ? 'Export, not live state' : 'No valid snapshot';};
        describe();
        context.subscriptions.push(tree,provider.onDidChangeTreeData(describe));
      })();
      await creating;
    }
    return tree;
  }
  async function liveView() {
    if (!liveTree) {
      if (!liveCreating) liveCreating = (async () => {
        await vscode.commands.executeCommand('setContext','sdlc.execution.managerOpened',true);
        liveTree = vscode.window.createTreeView(LIVE_VIEW,{
          treeDataProvider:liveProvider,showCollapseAll:false,canSelectMany:false
        });
        context.subscriptions.push(liveTree,liveProvider.onDidChangeTreeData(describeLive));
        context.subscriptions.push(liveTree.onDidChangeVisibility(({visible}) => {
          if (!visible) stopLivePolling();
          describeLive();
        }));
      })();
      await liveCreating;
    }
    return liveTree;
  }
  const workspaceChange = vscode.workspace.onDidChangeWorkspaceFolders?.(() => {
    if (planBoard.session && !localRootOpen(planBoard.session.root)) {
      planBoard.setSession(null,vscode.workspace.isTrusted
        ? 'workspace-unavailable' : 'workspace-untrusted');
    }
    if (liveController.selection && !localRootOpen(liveController.selection.root)) {
      stopLivePolling();
      liveController.clear('Selected project was removed from the trusted workspace');
    }
  });
  if (workspaceChange) context.subscriptions.push(workspaceChange);
  function localWorkspace(folder) {
    return Boolean(folder && folder.uri.scheme === 'file' &&
      vscode.workspace.isTrusted &&
      (vscode.workspace.workspaceFolders || []).some(item => item.uri.toString() === folder.uri.toString()));
  }
  function localRootOpen(root) {
    const comparable = value => process.platform === 'win32' ? value.toLowerCase() : value;
    return vscode.workspace.isTrusted && (vscode.workspace.workspaceFolders || []).some(item =>
      item.uri.scheme === 'file' && comparable(path.resolve(item.uri.fsPath)) === comparable(path.resolve(root)));
  }
  async function selectLiveExecution() {
    const serial = ++liveCommandSerial;
    stopLivePolling();
    await liveView();
    liveController.clear('Selecting a project and execution; live updates remain off');
    if (!vscode.workspace.isTrusted) {
      vscode.window.showWarningMessage('A trusted local workspace is required for the manager view');
      return;
    }
    const folder = await vscode.window.showWorkspaceFolderPick({
      placeHolder:'Choose the local project whose managed executions you want to inspect'
    });
    if (serial !== liveCommandSerial) return;
    if (!localWorkspace(folder)) {
      liveController.clear('No current local project selected');
      return;
    }
    let response;
    try {response = await requestManager(folder.uri.fsPath,{operation:'list'});}
    catch (error) {
      liveController.clear('No readable manager executions in the selected project');
      vscode.window.showWarningMessage(error.message);
      return;
    }
    if (serial !== liveCommandSerial) return;
    const executions = response.executions || [];
    if (!executions.length) {
      liveController.clear('Selected project has no managed execution records');
      vscode.window.showInformationMessage('No managed executions were found in this project');
      return;
    }
    const selected = await vscode.window.showQuickPick(executions.map(item => ({
      label:item.executionId, description:`revision ${item.revision}`,
      detail:`${item.counts.accepted}/${item.counts.total} tasks independently accepted`
    })),{placeHolder:'Select one manager-owned execution; no workers or polling will start'});
    if (serial !== liveCommandSerial) return;
    if (!selected) {
      liveController.clear('No manager execution selected');
      return;
    }
    if (!localWorkspace(folder)) {
      liveController.clear('Selected project is no longer open and trusted');
      return;
    }
    await liveController.load(folder.uri.fsPath,selected.label);
    if (serial === liveCommandSerial) await liveView();
  }
  async function refreshLiveSelection() {
    const refreshed = await liveController.refresh();
    if (!liveController.selection) stopLivePolling();
    return refreshed;
  }
  async function refreshProviderRegistry() {
    const agents = commandCenterProviders.get('agents');
    const serial = ++providerSerial;
    agents.setRegistryError('refreshing');
    try {
      const registry = await vscode.commands.executeCommand('sdlc.runtime.providers.discover.v1');
      if (serial !== providerSerial) return;
      agents.setRegistry(registry);
    } catch (error) {
      if (serial !== providerSerial) return;
      const reasonCode = error?.code === 'E_PROVIDER_CONTRACT' ? 'invalid-registry' : 'runtime-unavailable';
      agents.setRegistryError(reasonCode);
      vscode.window.showWarningMessage(
        `Provider registry refresh failed (${reasonCode}); no execution was started.`
      );
    }
  }
  async function copyRoutingConstraints() {
    const serial = ++routingSerial;
    const agents = commandCenterProviders.get('agents');
    const selection = liveController.selection;
    const registry = agents.registry;
    if (!selection || !localRootOpen(selection.root) || !registry) {
      vscode.window.showWarningMessage('Select a trusted execution and refresh the provider registry first');
      return;
    }
    const selectionKey = agents.selectionKey(selection);
    const selectionGeneration = agents.selectionGeneration;
    const registrySnapshot = JSON.stringify(registry);
    const checkCurrent = () => {
      try {
        if (serial === routingSerial && localRootOpen(selection.root) &&
            agents.selectionGeneration === selectionGeneration &&
            agents.selectionKey(liveController.selection) === selectionKey &&
            agents.registry === registry && JSON.stringify(agents.registry) === registrySnapshot) return true;
      } catch {
        vscode.window.showWarningMessage('Provider registry became invalid; routing constraints were not copied');
        return false;
      }
      vscode.window.showWarningMessage('Execution or provider registry changed; routing constraints were not copied');
      return false;
    };
    const models = registry.providers.flatMap(provider =>
      provider.kind === 'model' && provider.availability === 'available'
        ? provider.models.map(model => ({
          label:`${model.vendor} / ${model.id}`, description:provider.name,
          model:{id:model.id,providerId:provider.id,vendor:model.vendor}
        })) : []);
    if (!models.length || !selection.snapshot.tasks.length) {
      vscode.window.showWarningMessage('Available model declarations and execution tasks are required');
      return;
    }
    const selectedModels = await vscode.window.showQuickPick(models, {
      canPickMany:true, placeHolder:'Select every model in the routing policy (declarations are unverified)'
    });
    if (!selectedModels) return;
    if (!checkCurrent()) return;
    if (!selectedModels.length) {
      vscode.window.showWarningMessage('Select at least one routing policy model');
      return;
    }
    const selectedTasks = await vscode.window.showQuickPick(selection.snapshot.tasks.map(task => ({
      label:task.id, description:task.title
    })), {canPickMany:true, placeHolder:'Select every task in the finite batch'});
    if (!selectedTasks) return;
    if (!checkCurrent()) return;
    if (!selectedTasks.length) {
      vscode.window.showWarningMessage('Select at least one batch task');
      return;
    }
    const capabilities = ['chat','streaming','structured-output','tool-use','cancellation','usage-reporting'];
    const tasks = [];
    for (const task of selectedTasks) {
      const requiredCapabilities = await vscode.window.showQuickPick(capabilities, {
        canPickMany:true, placeHolder:`Select required model capabilities for ${task.label}; leave empty for none`
      });
      if (!requiredCapabilities) return;
      if (!checkCurrent()) return;
      tasks.push({id:task.label,requiredCapabilities});
    }
    let constraints;
    try {
      const request = {schemaVersion:1,kind:'sdlc-registry-routing-request',
        models:selectedModels.map(item => item.model),tasks};
      const response = await vscode.commands.executeCommand(
        'sdlc.runtime.providers.routingConstraints.v1',registry,request);
      constraints = validateRoutingResponse(registry,request,response);
    } catch (error) {
      const code = /^E_[A-Z_]+$/.test(error?.code || '') ? error.code : 'E_ROUTING_UNAVAILABLE';
      vscode.window.showWarningMessage(`Routing constraints could not be created (${code}); nothing was copied`);
      return;
    }
    if (!checkCurrent()) return;
    try {await vscode.env.clipboard.writeText(JSON.stringify(constraints,null,2));}
    catch {
      vscode.window.showWarningMessage('Clipboard write failed; verify the clipboard before use');
      return;
    }
    vscode.window.showInformationMessage(
      'Unverified routing constraints copied. Save as JSON and inspect before proposing a batch.'
    );
  }
  async function refreshCostReport() {
    const serial = ++costSerial;
    const selection = liveController.selection;
    const monitoring = commandCenterProviders.get('monitoring');
    if (!selection || !localRootOpen(selection.root)) {
      vscode.window.showWarningMessage('Open a trusted local manager execution before refreshing cost data');
      return;
    }
    monitoring.setCostState(selection,null);
    const pin = monitoring.selectionKey(selection);
    const generation = monitoring.costGeneration;
    try {
      const response = await requestManager(selection.root,{
        operation:'cost-report',executionId:selection.executionId,
        expectedSnapshotDigest:selection.snapshot.snapshotDigest
      });
      if (serial !== costSerial || monitoring.costGeneration !== generation ||
          monitoring.selectionKey(liveController.selection) !== pin ||
          !localRootOpen(selection.root)) return;
      if (response.operation !== 'cost-report') throw new Error('Invalid cost report response');
      const report = validateCostReport(response.report);
      if (canonical(report.binding) !== canonical(selection.snapshot.binding)) throw new Error('Cost report binding differs');
      const accepted = selection.snapshot.tasks.filter(task => task.status === 'accepted');
      if (report.tasks.length !== accepted.length || report.tasks.some(task => !accepted.some(current =>
        current.id === task.taskId && current.resultId === task.resultId &&
        current.title === task.title && current.acceptanceBasis === task.acceptanceBasis))) {
        throw new Error('Cost report does not match the selected accepted tasks');
      }
      monitoring.setCostState(selection,report);
    } catch (error) {
      if (serial !== costSerial || monitoring.costGeneration !== generation ||
          monitoring.selectionKey(liveController.selection) !== pin) return;
      monitoring.setCostState(selection,null,'refresh-failed');
      vscode.window.showWarningMessage('Cost report refresh failed; refresh the manager view and retry');
    }
  }
  async function refreshQualityReport() {
    const serial = ++qualitySerial;
    const selection = liveController.selection;
    const monitoring = commandCenterProviders.get('monitoring');
    if (!selection || !localRootOpen(selection.root)) {
      vscode.window.showWarningMessage('Open a trusted local manager execution before refreshing quality evidence');
      return;
    }
    if (!selection.recordDigest) {
      vscode.window.showWarningMessage('Manager record digest unavailable; refresh the manager view or update the dashboard bridge');
      return;
    }
    monitoring.setQualityState(selection,null);
    const pin = monitoring.selectionKey(selection);
    const generation = monitoring.qualityGeneration;
    try {
      const response = await requestManager(selection.root,{
        operation:'quality-report',executionId:selection.executionId,
        expectedSnapshotDigest:selection.snapshot.snapshotDigest,expectedRecordDigest:selection.recordDigest
      });
      if (serial !== qualitySerial || monitoring.qualityGeneration !== generation ||
          monitoring.selectionKey(liveController.selection) !== pin ||
          !localRootOpen(selection.root)) return;
      if (response.operation !== 'quality-report') throw new Error('Invalid quality report response');
      const report = validateQualityReport(response.report);
      if (canonical(report.binding) !== canonical(selection.snapshot.binding) ||
          report.recordDigest !== selection.recordDigest) throw new Error('Quality report binding differs');
      const accepted = selection.snapshot.tasks.filter(task => task.status === 'accepted');
      if (report.tasks.length !== accepted.length || report.tasks.some(task => !accepted.some(current =>
        current.id === task.taskId && current.resultId === task.resultId &&
        current.resultDigest === task.resultDigest && current.attemptId === task.acceptedAttemptId &&
        current.acceptanceBasis === task.acceptanceBasis))) {
        throw new Error('Quality report does not match the selected accepted tasks');
      }
      monitoring.setQualityState(selection,report);
    } catch (error) {
      if (serial !== qualitySerial || monitoring.qualityGeneration !== generation ||
          monitoring.selectionKey(liveController.selection) !== pin || !localRootOpen(selection.root)) return;
      monitoring.setQualityState(selection,null,'refresh-failed');
      vscode.window.showWarningMessage('Quality evidence refresh failed; refresh the manager view and retry');
    }
  }
  async function refreshBlockers() {
    const serial = ++blockerSerial;
    const selection = liveController.selection;
    const workflow = commandCenterProviders.get('workflow');
    if (!selection || !localRootOpen(selection.root)) {
      vscode.window.showWarningMessage('Open a trusted local manager execution before refreshing blockers');
      return;
    }
    workflow.setBlockerState(selection,null);
    const pin = workflow.selectionKey(selection);
    const generation = workflow.blockerGeneration;
    try {
      const response = await requestManager(selection.root,{
        operation:'blocker-report',executionId:selection.executionId,
        expectedSnapshotDigest:selection.snapshot.snapshotDigest
      });
      if (serial !== blockerSerial || workflow.blockerGeneration !== generation ||
          workflow.selectionKey(liveController.selection) !== pin || !localRootOpen(selection.root)) return;
      if (response.operation !== 'blocker-report') throw new Error('Invalid blocker report response');
      const report = validateBlockerReport(response.report);
      if (report.snapshotDigest !== selection.snapshot.snapshotDigest ||
          canonical(report.binding) !== canonical(selection.snapshot.binding)) throw new Error('Blocker report binding differs');
      const blocked = selection.snapshot.tasks.filter(task => task.status === 'blocked');
      if (report.blockers.length !== blocked.length ||
          report.blockers.some(entry => !blocked.some(task => task.id === entry.taskId))) {
        throw new Error('Blocker report does not match blocked tasks');
      }
      workflow.setBlockerState(selection,report);
    } catch (error) {
      if (serial !== blockerSerial || workflow.blockerGeneration !== generation ||
          workflow.selectionKey(liveController.selection) !== pin) return;
      workflow.setBlockerState(selection,null,'refresh-failed');
      vscode.window.showWarningMessage('Blocker refresh failed; refresh the manager view and retry');
    }
  }
  async function confirmAction(operation, extra = {}, selection = liveController.selection) {
    const snapshot = selection?.snapshot;
    if (!selection || !snapshot) {
      vscode.window.showWarningMessage('Open a current manager execution first');
      return false;
    }
    const shown = value => value || 'not configured';
    const detail = [
      `Operation: ${operation}`,`Project: ${selection.root}`,`Execution: ${snapshot.binding.executionId}`,
      `Plan revision: ${snapshot.binding.planRevision}`,`Plan digest: ${snapshot.planDigest}`,
      `Execution policy digest: ${snapshot.policyDigest}`,
      `Controls policy digest: ${shown(snapshot.controlsDigest)}`,
      `Controls state digest: ${shown(snapshot.controlsStateDigest)}`
    ];
    if (operation === 'accept') {
      detail.push(
        `Task ${extra.acceptance.taskId}, attempt ${extra.acceptance.attemptId}, result ${extra.acceptance.resultId}`,
        ...(extra.acceptance.schemaVersion === 2 ? [
          `Result digest: ${extra.acceptance.resultDigest}`,
          'Acceptance basis: independent operator validation; worker verification is not treated as passed'
        ] : ['Acceptance basis: worker-reported evidence checked against your independent judgment']),
        `Independently checked revision: ${extra.acceptance.revision}`,
        `Verification command: ${extra.acceptance.command}`,
        `Verification result: ${extra.acceptance.summary}`
      );
    } else if (operation === 'cancel') {
      detail.push(`Task ${extra.taskId}, attempt ${extra.attemptId}; records intent only`);
    }
    const pin = liveController.pin(operation,extra,selection);
    const digest = digestOf(confirmationMaterial(operation,selection,extra));
    const answer = await vscode.window.showWarningMessage(
      `Confirm ${operation} for ${snapshot.binding.executionId}?`,
      {modal:true,detail:`${detail.join('\n')}\nConfirmation digest: ${digest}`},'Confirm'
    );
    return answer === 'Confirm' ? pin : false;
  }
  function action(operation, extra = {}) {
    return withSuspendedPolling(async () => {
      if (liveController.selection && !localRootOpen(liveController.selection.root)) {
        stopLivePolling();
        liveController.clear('Selected project is no longer open and trusted');
        vscode.window.showWarningMessage('Select a current trusted local project before acting');
        return false;
      }
      const confirmedPin = await confirmAction(operation,extra,liveController.selection);
      if (!confirmedPin) return false;
      let outcome;
      try {
        outcome = await liveController.action(operation,extra,confirmedPin);
      } catch (error) {
        vscode.window.showWarningMessage(error.message);
        refreshAfterSuspension = true;
        return false;
      }
      vscode.window.showInformationMessage(outcome.view
        ? `Manager action recorded: ${operation}`
        : `Manager action recorded: ${operation}; the selection changed, so refresh to view it`);
      return true;
    });
  }
  function selectedTask() {
    const id = liveTree?.selection?.[0]?.id || '';
    const match = /^live-task:([a-z0-9]+(?:-[a-z0-9]+)*)$/.exec(id);
    if (!match || !liveController.selection) return null;
    return liveController.selection.snapshot.tasks.find(task => task.id === match[1]) || null;
  }
  function collectAcceptance() {
    return withSuspendedPolling(collectSuspendedAcceptance);
  }
  async function collectSuspendedAcceptance() {
    const task = selectedTask();
    if (!task || task.status !== 'reported' || !task.resultId || !task.attemptId || !task.acceptanceSchemaVersion) {
      vscode.window.showWarningMessage('Select a reported task with a manager-recorded result');
      return;
    }
    const revision = await vscode.window.showInputBox({
      prompt:'Enter the revision you independently checked',ignoreFocusOut:true
    });
    if (!revision) return;
    const command = await vscode.window.showInputBox({
      prompt:'Enter the verification command you independently ran',ignoreFocusOut:true
    });
    if (!command) return;
    const summary = await vscode.window.showInputBox({
      prompt:'Summarize your independent verification result',ignoreFocusOut:true
    });
    if (!summary) return;
    const binding = task.acceptanceSchemaVersion === 2
      ? {schemaVersion:2,taskId:task.id,attemptId:task.attemptId,resultId:task.resultId,resultDigest:task.resultDigest}
      : {schemaVersion:1,taskId:task.id,attemptId:task.attemptId,resultId:task.resultId};
    await action('accept',{acceptance:{
      ...binding,acceptanceCriteria:task.acceptanceCriteria,revision,command,summary
    }});
  }
  async function cancelSelectedTask() {
    const task = selectedTask();
    if (!task || !task.attemptId || !['running','blocked','reported'].includes(task.status)) {
      vscode.window.showWarningMessage('Select unresolved work with a manager-recorded attempt');
      return;
    }
    if (await action('cancel',{taskId:task.id,attemptId:task.attemptId})) {
      vscode.window.showWarningMessage('Cancellation intent was recorded; this host cannot be stopped remotely');
    }
  }
  async function togglePause() {
    const snapshot = liveController.selection?.snapshot;
    if (!snapshot) return vscode.window.showWarningMessage('Open a current manager execution first');
    if (!snapshot.controls.enabled) return vscode.window.showWarningMessage('Execution controls are disabled');
    await action(snapshot.controls.paused ? 'resume' : 'pause');
  }
  async function reveal(id, focus) {
    const current = await view();
    const node = provider.find(id) || provider.getChildren()[0];
    try {await current.reveal(node,{select:true,focus,expand:false});}
    catch { /* A hidden or disposed view must not change validation state. */ }
  }
  context.subscriptions.push(provider,
    vscode.commands.registerCommand('sdlc.execution.openSnapshot',async () => {
      const serial = ++commandSerial;
      refreshSelectionId = undefined;
      controller.clear('Selecting snapshot; no current data');
      await view();
      if (!vscode.workspace.isTrusted) {controller.clear('Trusted local workspace required'); return;}
      const folder = await vscode.window.showWorkspaceFolderPick({placeHolder:'Choose the local workspace that confines the snapshot'});
      if (serial !== commandSerial) return;
      if (!folder || folder.uri.scheme !== 'file') {controller.clear('No local workspace selected'); return;}
      const selected = await vscode.window.showOpenDialog({
        title:'Select an exported execution snapshot inside this workspace',
        defaultUri:folder.uri, canSelectFiles:true, canSelectFolders:false, canSelectMany:false,
        filters:{'Execution snapshot JSON':['json']}, openLabel:'Read snapshot'
      });
      if (serial !== commandSerial) return;
      if (!selected || selected.length !== 1 || selected[0].scheme !== 'file') {
        controller.clear('No local snapshot selected'); return;
      }
      if (!(vscode.workspace.workspaceFolders || []).some(f => f.uri.toString() === folder.uri.toString())) {
        controller.clear('Selected workspace is no longer open'); return;
      }
      await controller.load(folder.uri.fsPath,selected[0].fsPath);
      if (serial === commandSerial) await reveal('binding',true);
    }),
    vscode.commands.registerCommand('sdlc.execution.refreshSnapshot',async () => {
      const serial = ++commandSerial;
      const selectedId = tree?.selection[0]?.id || refreshSelectionId;
      refreshSelectionId = selectedId;
      const selected = controller.pendingSelection || controller.selection;
      if (!vscode.workspace.isTrusted || (selected && !(vscode.workspace.workspaceFolders || []).some(
        f => f.uri.scheme === 'file' && f.uri.fsPath === selected.root
      ))) {
        controller.clear('Selected trusted workspace is no longer available');
      } else await controller.refresh();
      if (serial === commandSerial) {
        await reveal(selectedId,false);
        if (serial === commandSerial) refreshSelectionId = undefined;
      }
    }),
    vscode.commands.registerCommand('sdlc.execution.openLive',selectLiveExecution),
    vscode.commands.registerCommand('sdlc.commandCenter.refreshProviders',refreshProviderRegistry),
    vscode.commands.registerCommand('sdlc.commandCenter.copyRoutingConstraints',copyRoutingConstraints),
    vscode.commands.registerCommand('sdlc.commandCenter.refreshCostReport',refreshCostReport),
    vscode.commands.registerCommand('sdlc.commandCenter.refreshQualityReport',refreshQualityReport),
    vscode.commands.registerCommand('sdlc.commandCenter.refreshBlockers',refreshBlockers),
    vscode.commands.registerCommand('sdlc.execution.refreshLive',async () => {
      if (!liveController.selection) return selectLiveExecution();
      if (!localRootOpen(liveController.selection.root)) {
        stopLivePolling();
        liveController.clear('Selected trusted project is no longer open');
        return;
      }
      await refreshLiveSelection();
    }),
    vscode.commands.registerCommand('sdlc.execution.startLiveUpdates',async () => {
      if (!liveController.selection) return selectLiveExecution();
      if (!localRootOpen(liveController.selection.root)) {
        stopLivePolling();
        liveController.clear('Selected trusted project is no longer open');
        return;
      }
      if (!liveTree?.visible) {
        vscode.window.showWarningMessage('Show the selected manager view before enabling live updates');
        return;
      }
      if (liveTimer) clearInterval(liveTimer);
      liveTimer = setInterval(() => {
        if (livePollPending || liveController.suspended) return;
        if (!localRootOpen(liveController.selection?.root)) {
          stopLivePolling();
          liveController.clear('Workspace trust was revoked or the project was closed');
          return;
        }
        livePollPending = true;
        void refreshLiveSelection().finally(() => {livePollPending=false;});
      },3000);
      describeLive();
      vscode.window.showInformationMessage('Live manager updates enabled for the selected execution');
    }),
    vscode.commands.registerCommand('sdlc.execution.stopLiveUpdates',() => {
      stopLivePolling();
      vscode.window.showInformationMessage('Live manager updates stopped');
    }),
    vscode.commands.registerCommand('sdlc.execution.filterLiveTasks',async () => {
      const selected = await vscode.window.showQuickPick(['all',...STATUSES],{
        placeHolder:'Filter the selected manager task tree by current status'
      });
      if (selected) liveProvider.setFilter(selected);
    }),
    vscode.commands.registerCommand('sdlc.execution.approvePlan',() => action('approve-plan')),
    vscode.commands.registerCommand('sdlc.execution.approveControls',() => action('approve-controls')),
    vscode.commands.registerCommand('sdlc.execution.acceptTask',collectAcceptance),
    vscode.commands.registerCommand('sdlc.execution.togglePause',togglePause),
    vscode.commands.registerCommand('sdlc.execution.cancelTask',cancelSelectedTask)
  );
  context.subscriptions.push(liveProvider);
  let attachSerial = 0;
  let attachedSessionId;
  const attacher = new SessionAttacher({
    vscode,
    async onAttach(session, {focused}) {
      const serial = ++attachSerial;
      planBoard.setSession(session);
      if (focused) planBoard.open();
      const selection = liveController.selection;
      const sameProject = selection && localRootOpen(session.root) && sameRoot(selection.root,session.root);
      const sameSession = attachedSessionId === session.sessionId;
      attachedSessionId = session.sessionId;
      if (session.executionId) {
        if (sameProject && selection.executionId === session.executionId) return;
        stopLivePolling();
        const loaded = await liveController.load(session.root,session.executionId);
        if (serial === attachSerial && !loaded) {
          vscode.window.showWarningMessage(
            `Manager execution ${session.executionId} is unavailable in the attached project`
          );
        }
      } else if (selection && (!sameProject || !sameSession)) {
        stopLivePolling();
        liveController.clear('Attached to a new SDLC session; no manager execution selected');
      }
    },
    async onDetach(previous, message) {
      ++attachSerial;
      planBoard.setSession(null,vscode.workspace.isTrusted
        ? 'workspace-unavailable' : 'workspace-untrusted');
      attachedSessionId = undefined;
      if (liveController.selection && sameRoot(liveController.selection.root,previous.root)) {
        stopLivePolling();
        liveController.clear(message);
      }
    }
  });
  const attachTimer = setInterval(() => {void attacher.poll();},ATTACH_POLL_MS);
  const trustGrant = vscode.workspace.onDidGrantWorkspaceTrust?.(() => {void attacher.poll();});
  if (trustGrant) context.subscriptions.push(trustGrant);
  void attacher.poll();
  context.subscriptions.push({dispose() {
    clearInterval(attachTimer);
    if (liveTimer) clearInterval(liveTimer);
    liveTimer = undefined;
    liveController.invalidate();
    liveController.clear('Extension deactivated');
  }});
  return {
    provider,controller,liveProvider,liveController,commandCenterProviders,attacher,planBoard,
    get tree() {return tree;},get liveTree() {return liveTree;}
  };
}
exports.activate = activate;
