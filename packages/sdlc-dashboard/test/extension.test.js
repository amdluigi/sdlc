'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const dashboardManifest = require('../package.json');
const activityPlan = require('../activity_plan');
const {fixture, liveFixture, liveV2Fixture, acceptedLiveFixture, costReportFixture,
  qualityReportFixture, digest, sign} = require('./fixture');
function hostSeam({guideExists = true} = {}) {
  const commands = new Map(), registeredProviders = new Map(), registeredWebviews = new Map(),
    dispatched = [], subscriptions = [],
    bridgeCalls = [], warnings = [], infos = [], timers = new Map(), attachTimers = new Map(), panels = [];
  let attachText = null;
  let attachNow = Date.parse('2026-01-01T00:00:00Z');
  let failInspect = false;
  let mutateView = () => {};
  let actionGate = null;
  let providerRegistry;
  let picker;
  let routingTransform = value => value;
  const clipboard = [];
  let costReport, costGate, blockerReport, blockerGate, qualityReport, qualityGate;
  const providerCommandCalls = [];
  let timerId = 0;
  class Emitter {
    constructor() {this.listeners=[]; this.event=fn => {this.listeners.push(fn);return {dispose(){}};};}
    fire(value) {this.listeners.forEach(fn=>fn(value));}
    dispose() {}
  }
  const folder = {uri:{scheme:'file',fsPath:'selected-root',toString:()=> 'file:selected-root'}};
  const trees = [];
  let overviewTree;
  async function bridge(root,request) {
    bridgeCalls.push({root,request});
    if (request.operation === 'list') return {operation:'list',executions:[{
      executionId:'feature-one',revision:1,counts:{accepted:0,total:1}
    }]};
    if (request.operation === 'cost-report') {
      if (costGate) await costGate;
      return {operation:'cost-report',report:costReport};
    }
    if (request.operation === 'quality-report') {
      if (qualityGate) await qualityGate;
      return {operation:'quality-report',report:qualityReport};
    }
    if (request.operation === 'blocker-report') {
      if (blockerGate) await blockerGate;
      return {operation:'blocker-report',report:blockerReport};
    }
    if (failInspect && request.operation === 'inspect') throw Error('manager unavailable');
    const snapshot = liveFixture();
    mutateView(snapshot);
    sign(snapshot);
    if (request.operation !== 'inspect') {
      if (actionGate) await actionGate;
      if (request.expectedBinding.controlsStateDigest !== snapshot.controlsStateDigest) {
        throw Error('E_EXECUTION_STALE_VIEW');
      }
    }
    return {operation:request.operation,view:snapshot};
  }
  const vscode = {
    Uri:{file:fsPath => ({scheme:'file',fsPath})},
    ViewColumn:{Active:-1},
    EventEmitter:Emitter, ThemeIcon:class {constructor(id){this.id=id;}},
    TreeItem:class {constructor(label,state){this.label=label;this.collapsibleState=state;}},
    TreeItemCollapsibleState:{None:0,Collapsed:1,Expanded:2},
    workspace:{isTrusted:true,workspaceFolders:[folder]},
    env:{clipboard:{async writeText(value) {clipboard.push(value);}}},
    commands:{
      registerCommand(id,fn) {commands.set(id,fn);return {dispose(){}};},
      async executeCommand(...args) {
        dispatched.push(args);
        if (args[0] === 'sdlc.runtime.providers.discover.v1') {
          providerCommandCalls.push(args);
          return providerRegistry;
        }
        if (args[0] === 'sdlc.runtime.providers.routingConstraints.v1') {
          return routingTransform(require('../../sdlc-runtime/provider_adapter').routingConstraints(args[1],args[2]));
        }
      }
    },
    window:{
      createWebviewPanel(type,title,column,options) {
        const listeners = {};
        const panel = {type,title,column,options,visible:true,reveals:[],messages:[],
          webview:{options,html:'',
            async postMessage(message) {panel.messages.push(message);return true;},
            onDidReceiveMessage(listener) {listeners.message=listener;return {dispose(){}};}},
          onDidChangeViewState(listener) {listeners.state=listener;return {dispose(){}};},
          onDidDispose(listener) {listeners.dispose=listener;return {dispose(){}};},
          reveal(column,preserveFocus) {this.reveals.push({column,preserveFocus});this.visible=true;},
          dispose() {this.visible=false;listeners.dispose?.();}};
        panels.push(panel);
        return panel;
      },
      registerTreeDataProvider(id,provider) {
        registeredProviders.set(id,provider);
        return {dispose(){}};
      },
      registerWebviewViewProvider(id,provider) {
        registeredWebviews.set(id,provider);
        return {dispose(){}};
      },
      async showWarningMessage(...args) {warnings.push(args);return 'Confirm';},
      async showInformationMessage(...args) {infos.push(args);},
      async showInputBox() {return 'independent evidence';},
      async showWorkspaceFolderPick() {return folder;},
      async showOpenDialog() {return [{scheme:'file',fsPath:'selected-file'}];},
      async showQuickPick(items,options) {
        if (picker) return picker(items,options);
        return options?.placeHolder?.startsWith('Filter') ? 'reported' : Array.isArray(items) ? items[0] : undefined;
      },
      createTreeView(id,options) {
        const visibilityListeners = [];
        const tree = {id,options,selection:[],visible:id !== 'sdlc.commandCenter.overview',dispose(){},
          onDidChangeVisibility(listener) {
            visibilityListeners.push(listener);
            return {dispose(){}};
          },
          setVisible(visible) {
            this.visible=visible;
            visibilityListeners.forEach(listener=>listener({visible}));
          },
          async reveal(node,options){this.selection=[node];this.lastReveal=options;}};
        if (id === 'sdlc.commandCenter.overview') {
          overviewTree=tree;
          registeredProviders.set(id,options.treeDataProvider);
        } else trees.push(tree);
        return tree;
      }
    }
  };
  const sandbox = {exports:{},process,__dirname:path.join(__dirname,'..'),
    setInterval(callback,delay) {const id=++timerId;(delay===2000?attachTimers:timers).set(id,{callback,delay});return id;},
    clearInterval(id) {timers.delete(id);attachTimers.delete(id);},
    require(name) {
    if(name==='vscode') return vscode;
    if(name==='./provider') return require('../provider');
    if(name==='./manager_provider') return require('../manager_provider');
    if(name==='./command_center') return require('../command_center');
    if(name==='./manager') return {requestManager:bridge};
    if(name==='./session_attach') {
      const real = require('../session_attach');
      return {...real,SessionAttacher:class extends real.SessionAttacher {
        constructor(options) {super({...options,read:async () => attachText,now:() => attachNow});}
      }};
    }
    if(name==='./snapshot') return require('../snapshot');
    if(name==='./activity_plan') return require('../activity_plan');
    if(name==='./plan_board') return require('../plan_board');
    if(name==='node:path') return require('node:path');
    if(name==='node:fs') return {existsSync:() => guideExists};
    if(name==='node:crypto') return require('node:crypto');
    throw Error('Undeclared dependency');
  }};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','extension.js'),'utf8'),sandbox);
  const api = sandbox.exports.activate({subscriptions});
  api.controller.reader = async () => fixture();
  return {commands,registeredProviders,registeredWebviews,dispatched,trees,overviewTree,vscode,api,bridgeCalls,warnings,timers,infos,attachTimers,folder,panels,
    setAttach(value) {attachText=value===null?null:typeof value==='string'?value:JSON.stringify(value);},
    setAttachNow(value) {attachNow=value;},
    providerCommandCalls,clipboard,
    setPicker(value) {picker=value;},
    setRoutingTransform(value) {routingTransform=value;},
    setInspectFailure(value) {failInspect=value;},
    setProviderRegistry(value) {providerRegistry=value;},
    setCostReport(value) {costReport=value;},
    setCostGate(value) {costGate=value;},
    setQualityReport(value) {qualityReport=value;},
    setQualityGate(value) {qualityGate=value;},
    setBlockerReport(value) {blockerReport=value;},
    setBlockerGate(value) {blockerGate=value;},
    setView(value) {mutateView=value;},
    setActionGate(value) {actionGate=value;}};
}
test('provider discovery is explicit and the Agents view displays only a validated registry', async () => {
  const host = hostSeam();
  const agents = host.registeredProviders.get('sdlc.commandCenter.agents');
  assert.equal(host.providerCommandCalls.length,0,'Opening the Agents view must not discover providers');
  assert.equal(host.commands.has('sdlc.commandCenter.refreshProviders'),true);
  assert.match(agents.getChildren()[0].label,/not refreshed/i);

  host.setProviderRegistry({schemaVersion:1,providers:[
    {id:'vscode-language-model',name:'VS Code Language Model API',kind:'model',
      contractVersion:1,sdlcCompatibility:'1.x',capabilities:['chat','streaming'],
      availability:'available',qualification:'qualified',models:[
        {id:'model-one',providerId:'vscode-language-model',vendor:'vendor-one',
          name:'Model One',family:'family',version:'1',capabilities:['chat','streaming'],
          costInformation:{source:'unknown'}}
      ]},
    {id:'vscode-agent-sessions',name:'VS Code agent sessions',kind:'agent',
      contractVersion:1,sdlcCompatibility:'1.x',capabilities:[],
      availability:'unavailable',qualification:'unqualified',
      reasonCode:'session-lifecycle-api-unavailable'}
  ]});
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  assert.equal(host.providerCommandCalls.length,1);
  const providers = agents.getChildren();
  assert.match(providers[0].accessibilityInformation.label,/declared qualification: qualified.*unverified/i);
  assert.match(providers[1].accessibilityInformation.label,/declared qualification: unqualified.*unverified/i);
  assert.match(providers[0].children[0].label,/vendor-one.*model-one/i);
  assert.match(providers[1].label,/agent sessions.*unavailable/i);
  assert.ok(providers[0].children.find(item => item.id.endsWith(':identity')),
    'Provider identity must be inspectable');
  assert.match(providers[0].children.find(item => item.id.endsWith(':identity')).label,/vscode-language-model/);
  assert.match(providers[0].children.find(item => item.id.endsWith(':capabilities')).label,/chat.*streaming/);
  assert.match(providers[0].children[0].children[0].label,/chat.*streaming/);
  assert.match(providers[1].children.find(item => item.id.endsWith(':capabilities')).label,/none declared/);
  assert.ok(providers[0].children[0].children[0].accessibilityInformation.label);
});
test('explicit routing constraints flow copies only selected identities and requirements', async () => {
  const host = hostSeam();
  const {createVscodeLanguageModelRegistry} = require('../../sdlc-provider-contracts/registry');
  const registry = createVscodeLanguageModelRegistry([{
    id:'model-one',vendor:'vendor-one',name:'Model One',family:'family',version:'1'
  }]);
  host.setProviderRegistry(registry);
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  await host.api.liveController.load('selected-root','feature-one');
  host.setPicker((items,options) => {
    assert.equal(options.canPickMany,true);
    return [items[0]];
  });
  const command = host.commands.get('sdlc.commandCenter.copyRoutingConstraints');
  assert.equal(typeof command,'function');
  const action = host.registeredProviders.get('sdlc.commandCenter.agents').getChildren()
    .find(item => item.id === 'command-center-routing-constraints');
  assert.equal(action.command.command,'sdlc.commandCenter.copyRoutingConstraints');
  assert.match(action.accessibilityInformation.label,/unverified/i);
  await command();
  assert.equal(host.clipboard.length,1);
  const copied = JSON.parse(host.clipboard[0]);
  assert.equal(copied.schemaVersion,2);
  assert.deepEqual(copied.models.map(item => item.id),['model-one']);
  assert.deepEqual(copied.tasks,[{id:'task-a',requiredCapabilities:['chat']}]);
  assert.equal(host.clipboard[0].includes('Inspect a bounded task'),false);
  assert.equal(host.providerCommandCalls.length,1);
  assert.match(host.infos.at(-1)[0],/unverified/i);
});

test('routing constraints leave the clipboard unchanged on cancellation or stale registry', async () => {
  const host = hostSeam();
  const {createVscodeLanguageModelRegistry} = require('../../sdlc-provider-contracts/registry');
  const registry = createVscodeLanguageModelRegistry([{
    id:'model-one',vendor:'vendor-one',name:'Model One',family:'family',version:'1'
  }]);
  host.setProviderRegistry(registry);
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  await host.api.liveController.load('selected-root','feature-one');
  const command = host.commands.get('sdlc.commandCenter.copyRoutingConstraints');
  host.setPicker(() => undefined);
  await command();
  assert.equal(host.clipboard.length,0);
  for (const cancelledAt of [2,3]) {
    let step=0;
    host.setPicker(items => ++step === cancelledAt ? undefined : [items[0]]);
    await command();
    assert.equal(host.clipboard.length,0);
  }
  let count=0;
  host.setPicker(items => {
    count++;
    if (count === 3) host.registeredProviders.get('sdlc.commandCenter.agents').setRegistry(
      structuredClone(registry));
    return [items[0]];
  });
  await command();
  assert.equal(host.clipboard.length,0);
  assert.match(host.warnings.at(-1)[0],/changed/i);
});

test('only the newest provider refresh may replace the registry', async () => {
  const host = hostSeam();
  const {createVscodeLanguageModelRegistry} = require('../../sdlc-provider-contracts/registry');
  const registry = vendor => createVscodeLanguageModelRegistry([{
    id:'model-one',vendor,name:'Model One',family:'family',version:'1'
  }]);
  const refresh = host.commands.get('sdlc.commandCenter.refreshProviders');
  let release;
  host.setProviderRegistry(new Promise(resolve => {release=resolve;}));
  const old = refresh();
  host.setProviderRegistry(registry('new-vendor'));
  await refresh();
  release(registry('old-vendor'));
  await old;
  const agents = host.registeredProviders.get('sdlc.commandCenter.agents');
  assert.match(agents.getChildren()[0].children[0].label,/new-vendor/);
});

test('routing constraints reject an in-flight registry refresh', async () => {
  const host = hostSeam();
  const {createVscodeLanguageModelRegistry} = require('../../sdlc-provider-contracts/registry');
  const registry = createVscodeLanguageModelRegistry([{
    id:'model-one',vendor:'vendor-one',name:'Model One',family:'family',version:'1'
  }]);
  host.setProviderRegistry(registry);
  const refresh = host.commands.get('sdlc.commandCenter.refreshProviders');
  await refresh();
  await host.api.liveController.load('selected-root','feature-one');
  let releaseRefresh;
  host.setProviderRegistry(new Promise(resolve => {releaseRefresh=resolve;}));
  let pending;
  host.setPicker(items => {
    if (!pending) pending=refresh();
    return [items[0]];
  });
  await host.commands.get('sdlc.commandCenter.copyRoutingConstraints')();
  assert.equal(host.clipboard.length,0);
  assert.match(host.warnings.at(-1)[0],/changed/i);
  releaseRefresh(registry);
  await pending;
});

test('routing constraints reject an execution snapshot that changes and reverts', async () => {
  const host = hostSeam();
  const {createVscodeLanguageModelRegistry} = require('../../sdlc-provider-contracts/registry');
  host.setProviderRegistry(createVscodeLanguageModelRegistry([{
    id:'model-one',vendor:'vendor-one',name:'Model One',family:'family',version:'1'
  }]));
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  await host.api.liveController.load('selected-root','feature-one');
  let first=true;
  host.setPicker(async items => {
    if (first) {
      first=false;
      host.setView(view => {view.tasks[0].title='Changed task';});
      assert.equal(await host.api.liveController.refresh(),true);
      host.setView(() => {});
      assert.equal(await host.api.liveController.refresh(),true);
    }
    return [items[0]];
  });
  await host.commands.get('sdlc.commandCenter.copyRoutingConstraints')();
  assert.equal(host.clipboard.length,0);
  assert.match(host.warnings.at(-1)[0],/changed/i);
});

test('routing constraints fail closed for empty choices, lost trust and ambiguous models', async () => {
  const host = hostSeam();
  const {createVscodeLanguageModelRegistry} = require('../../sdlc-provider-contracts/registry');
  const registry = createVscodeLanguageModelRegistry([
    {id:'model-one',vendor:'vendor-one',name:'Model One',family:'family',version:'1'},
    {id:'model-one',vendor:'vendor-two',name:'Model Two',family:'family',version:'1'}
  ]);
  host.setProviderRegistry(registry);
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  await host.api.liveController.load('selected-root','feature-one');
  const command = host.commands.get('sdlc.commandCenter.copyRoutingConstraints');
  host.setPicker(() => []);
  await command();
  assert.match(host.warnings.at(-1)[0],/at least one/i);
  host.setPicker(items => {
    host.vscode.workspace.isTrusted=false;
    return [items[0]];
  });
  await command();
  assert.match(host.warnings.at(-1)[0],/changed/i);
  host.vscode.workspace.isTrusted=true;
  host.setPicker(items => [items[0]]);
  await command();
  assert.match(host.warnings.at(-1)[0],/E_PROVIDER_ROUTING_IDENTITY/);
  assert.equal(host.clipboard.length,0);
});

test('routing constraints allow no capabilities but require at least one task', async () => {
  const host = hostSeam();
  const {createVscodeLanguageModelRegistry} = require('../../sdlc-provider-contracts/registry');
  host.setProviderRegistry(createVscodeLanguageModelRegistry([{
    id:'model-one',vendor:'vendor-one',name:'Model One',family:'family',version:'1'
  }]));
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  await host.api.liveController.load('selected-root','feature-one');
  const command = host.commands.get('sdlc.commandCenter.copyRoutingConstraints');
  let step=0;
  host.setPicker(items => ++step === 2 ? [] : [items[0]]);
  await command();
  assert.equal(host.clipboard.length,0);
  assert.match(host.warnings.at(-1)[0],/at least one batch task/i);
  step=0;
  host.setPicker((items,options) => {
    if (++step === 3) {
      assert.match(options.placeHolder,/leave.*empty.*none/i);
      return [];
    }
    return [items[0]];
  });
  await command();
  assert.deepEqual(JSON.parse(host.clipboard[0]).tasks,[{id:'task-a',requiredCapabilities:[]}]);
});

test('routing constraints reject an altered converter response without copying extra data', async () => {
  const host = hostSeam();
  const {createVscodeLanguageModelRegistry} = require('../../sdlc-provider-contracts/registry');
  host.setProviderRegistry(createVscodeLanguageModelRegistry([{
    id:'model-one',vendor:'vendor-one',name:'Model One',family:'family',version:'1'
  }]));
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  await host.api.liveController.load('selected-root','feature-one');
  host.setPicker(items => [items[0]]);
  host.setRoutingTransform(value => ({...value,unrequested:'unexpected data'}));
  await host.commands.get('sdlc.commandCenter.copyRoutingConstraints')();
  assert.equal(host.clipboard.length,0);
  assert.match(host.warnings.at(-1)[0],/E_ROUTING_UNAVAILABLE/);
});

test('invalid provider registry data is rejected and shown as unavailable', async () => {
  const host = hostSeam();
  host.setProviderRegistry({schemaVersion:2,providers:[]});
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  const agents = host.registeredProviders.get('sdlc.commandCenter.agents').getChildren();
  assert.match(agents[0].label,/registry unavailable \(invalid-registry\)/i);
  assert.equal(host.warnings.length,1);
  assert.equal(host.bridgeCalls.length,0);
});
test('Agents view rejects autonomous capabilities on a model descriptor', async () => {
  const host = hostSeam();
  host.setProviderRegistry({schemaVersion:1,providers:[
    {id:'model-provider',name:'Model provider',kind:'model',
      contractVersion:1,sdlcCompatibility:'1.x',capabilities:['chat'],
      availability:'available',qualification:'qualified',models:[
        {id:'model-one',providerId:'model-provider',vendor:'vendor-one',
          name:'Model One',family:'family',version:'1',
          capabilities:['chat','workspace-edit'],costInformation:{source:'unknown'}}
      ]}
  ]});
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  assert.match(host.registeredProviders.get('sdlc.commandCenter.agents').getChildren()[0].label,
    /registry unavailable \(invalid-registry\)/i);
  assert.equal(host.warnings.length,1);
});
test('Agents view labels model pricing source as an unverified declaration', async () => {
  const host = hostSeam();
  host.setProviderRegistry({schemaVersion:1,providers:[
    {id:'model-provider',name:'Model provider',kind:'model',
      contractVersion:1,sdlcCompatibility:'1.x',capabilities:['chat'],
      availability:'available',qualification:'experimental',models:[
        {id:'model-one',providerId:'model-provider',vendor:'vendor-one',
          name:'Model One',family:'family',version:'1',
          capabilities:['chat'],costInformation:{source:'authoritative'}}
      ]}
  ]});
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  const model = host.registeredProviders.get('sdlc.commandCenter.agents').getChildren()[0].children[0];
  assert.match(model.accessibilityInformation.label,/declared cost source: authoritative.*unverified/i);
});
test('empty provider inventory has an accessible explicit refresh state', async () => {
  const host = hostSeam();
  host.setProviderRegistry({schemaVersion:1,providers:[]});
  await host.commands.get('sdlc.commandCenter.refreshProviders')();
  const agents = host.registeredProviders.get('sdlc.commandCenter.agents').getChildren();
  assert.equal(agents.length,1);
  assert.match(agents[0].accessibilityInformation.label,/no providers/i);
  assert.equal(agents[0].command.command,'sdlc.commandCenter.refreshProviders');
  assert.equal(host.providerCommandCalls.length,1);
  assert.equal(host.bridgeCalls.length,0);
});
test('Kanban Board contributes one default Overview and gated manager views without work', () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(__dirname,'..','package.json'),'utf8'));
  assert.equal(manifest.displayName,'SDLC Kanban Board');
  const container = manifest.contributes.viewsContainers.activitybar.find(
    item => item.id === 'sdlcCommandCenter'
  );
  assert.ok(container);
  assert.match(container.id,/^[A-Za-z0-9_-]+$/);
  assert.equal(container.title,'SDLC Kanban Board');
  assert.equal(container.icon,'media/command-center.svg');
  assert.ok(fs.existsSync(path.join(__dirname,'..',container.icon)));
  const viewIds = [
    'overview','requirements','agents','workflow','execution','timeline','history','monitoring'
  ].map(name => `sdlc.commandCenter.${name}`);
  const planBoardId = 'sdlc.commandCenter.planBoard';
  assert.deepEqual(manifest.contributes.views.sdlcCommandCenter.map(view => view.id),
    viewIds);
  for (const id of viewIds) {
    assert.ok(manifest.activationEvents.includes(`onView:${id}`));
  }
  assert.equal(manifest.contributes.views.sdlcCommandCenter
    .filter(view => !view.when).length,1);
  for (const view of manifest.contributes.views.sdlcCommandCenter) {
    assert.equal(view.when,view.id === 'sdlc.commandCenter.overview'
      ? undefined : view.id === 'sdlc.commandCenter.agents' ? 'sdlc.commandCenter.advanced'
        : 'sdlc.commandCenter.advanced && sdlc.commandCenter.managerSelected');
  }

  const host = hostSeam();
  assert.equal(host.registeredProviders.size,viewIds.length);
  assert.equal(host.bridgeCalls.length,0);
  assert.equal(host.dispatched.some(([command]) => String(command).includes('dispatch')),false);
  const agents = host.registeredProviders.get('sdlc.commandCenter.agents').getChildren();
  assert.match(agents[0].label,/not refreshed/i);
  assert.equal(agents[0].command.command,'sdlc.commandCenter.refreshProviders');
  assert.ok(agents[0].accessibilityInformation?.label);
  const overview = host.registeredProviders.get('sdlc.commandCenter.overview').getChildren();
  assert.equal(overview.at(-2).command.command,'sdlc.commandCenter.openBoard');
  assert.equal(overview.at(-1).command.command,'sdlc.commandCenter.toggleAdvanced');
  assert.match(overview[0].label,/No SDLC session attached/);
});
test('Command Center exposes a board editor command instead of a sidebar webview', async () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(__dirname,'..','package.json'),'utf8'));
  const boardId = 'sdlc.commandCenter.planBoard';
  const board = manifest.contributes.views.sdlcCommandCenter.find(view => view.id === boardId);
  assert.equal(board,undefined,'The board must not occupy an extension sidebar');
  for (const view of manifest.contributes.views.sdlcCommandCenter.filter(view => view.id !== boardId)) {
    assert.equal(view.type,undefined);
    assert.equal(view.when,view.id === 'sdlc.commandCenter.overview'
      ? undefined : view.id === 'sdlc.commandCenter.agents' ? 'sdlc.commandCenter.advanced'
        : 'sdlc.commandCenter.advanced && sdlc.commandCenter.managerSelected');
  }
  assert.ok(manifest.contributes.commands.some(item => item.command === 'sdlc.commandCenter.openBoard'));
  const host = hostSeam();
  assert.equal(host.registeredWebviews.size,0);
  assert.equal(host.bridgeCalls.length,0);
  assert.deepEqual(host.dispatched,[
    ['setContext','sdlc.commandCenter.managerSelected',false]
  ]);
  await host.commands.get('sdlc.commandCenter.openBoard')();
  assert.equal(host.panels.length,1);
  assert.equal(host.panels[0].column,host.vscode.ViewColumn.Active);
  assert.match(host.panels[0].title,/selected-root/);
  assert.equal(focusCount(host),0);
  host.api.planBoard.dispose();
});
test('Overview opens the editor board from the sidebar before and after manager selection', async () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(__dirname,'..','package.json'),'utf8'));
  const titleAction = manifest.contributes.menus?.['view/title']?.find(
    item => item.command === 'sdlc.commandCenter.openBoard' &&
      item.when === 'view == sdlc.commandCenter.overview'
  );
  assert.ok(titleAction,'Overview must expose the board in its native title toolbar');
  assert.match(titleAction.group,/^navigation/);
  const host = hostSeam();
  const overview = host.registeredProviders.get('sdlc.commandCenter.overview');
  const action = () => overview.getChildren().find(item => item.command?.command === 'sdlc.commandCenter.openBoard');
  assert.ok(action(),'The native Overview tree must expose a named board launcher');
  assert.match(action().accessibilityInformation.label,/Open Repository Board/);
  for (const provider of host.registeredProviders.values()) {
    assert.ok(provider.getChildren().length,'Native sections must have an explicit state without a manager');
  }
  assert.equal(host.api.liveController.selection,null);
  await host.commands.get(action().command.command)();
  assert.equal(host.panels.length,1);
  assert.equal(host.panels[0].column,host.vscode.ViewColumn.Active);
  assert.equal(host.bridgeCalls.length,0,'Opening the board must not select or dispatch manager work');
  assert.equal(focusCount(host),0,'Opening the editor board must not switch sidebar containers');
  await host.commands.get('sdlc.execution.openLive')();
  assert.ok(action(),'Selecting a manager execution must preserve the board launcher');
  await host.commands.get(action().command.command)();
  assert.equal(host.panels.length,1,'Sidebar navigation must reuse the editor board');
  host.api.planBoard.dispose();
});
test('Advanced manager views preserve selected execution data separately from the Overview', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  const labels = name => host.registeredProviders
    .get(`sdlc.commandCenter.${name}`).getChildren().map(item => item.label).join('\n');

  assert.match(labels('overview'),/No SDLC session attached/);
  const requirements = host.registeredProviders.get('sdlc.commandCenter.requirements').getChildren();
  assert.match(requirements[0].children.map(item => item.label).join('\n'),/AC-1/);
  assert.match(labels('workflow'),/task-a.*reported/);
  assert.match(labels('execution'),/Manager execution feature-one/);
  assert.match(labels('execution'),/Manager acceptance 0\/1 tasks independently accepted/);
  assert.match(labels('execution'),/Plan approval: approved/);
  assert.match(labels('timeline'),/unavailable/i);
  assert.match(labels('history'),/TASK_RESULT_RECEIVED/);
  assert.match(labels('monitoring'),/0\/1/);
  assert.deepEqual(host.bridgeCalls.map(call => call.request.operation),['list','inspect']);
});
test('Command Center timeline shows manager event start and duration without inventing unknown values', () => {
  const host = hostSeam();
  const snapshot = liveV2Fixture();
  host.api.liveController.selection = {snapshot};
  const timeline = host.registeredProviders.get('sdlc.commandCenter.timeline');
  let actual = timeline.getChildren()[0].children[1];
  assert.match(actual.label,/start \+0 ms.*duration 20 ms/i);
  assert.ok(actual.accessibilityInformation.label);

  snapshot.gantt.tasks[0].actualDurationMs = null;
  actual = timeline.getChildren()[0].children[1];
  assert.match(actual.label,/start \+0 ms.*duration unknown/i);
  snapshot.gantt.tasks[0].actualStartOffsetMs = null;
  actual = timeline.getChildren()[0].children[1];
  assert.match(actual.label,/start unknown.*duration unknown/i);
});
test('Command Center shows manager-recorded specialist assignments without implying a provider', () => {
  const host = hostSeam();
  host.api.liveController.selection = {snapshot:liveV2Fixture()};
  const agents = host.registeredProviders.get('sdlc.commandCenter.agents').getChildren();
  assert.match(agents[0].label,/not refreshed/i);
  const assignment = agents.find(item => item.id === 'command-center-assignment:task-a');
  assert.ok(assignment,'Manager specialist assignment must remain visible without discovery');
  assert.match(assignment.accessibilityInformation.label,/developer.*task-a.*reported/i);
  assert.match(assignment.children[0].label,/requested model.*not observed/i);
  assert.equal(host.providerCommandCalls.length,0);
});
test('workflow shows approval, acceptance and prerequisite state without inventing block reasons', () => {
  const host = hostSeam();
  const snapshot = liveFixture();
  snapshot.planApproved = false;
  snapshot.tasks = [
    {...snapshot.tasks[0],id:'done',status:'accepted',acceptanceSchemaVersion:null,
      acceptanceBasis:'independent-operator-validation'},
    {...snapshot.tasks[0],id:'pending',status:'blocked',prerequisites:[]},
    {...snapshot.tasks[0],id:'dependent',status:'waiting',prerequisites:['done','pending']}
  ];
  host.api.liveController.selection = {snapshot};
  const rows = host.registeredProviders.get('sdlc.commandCenter.workflow').getChildren();
  const text = row => row.children.map(child => child.accessibilityInformation.label).join('\n');
  assert.match(text(rows[0]),/plan approval: required/i);
  assert.match(text(rows[0]),/accepted.*independent-operator-validation/i);
  assert.match(text(rows[1]),/blocked.*reason.*unavailable/i);
  assert.match(text(rows[2]),/prerequisites: done, pending/i);
  assert.match(text(rows[2]),/unaccepted prerequisites: pending \(blocked\)/i);
  assert.doesNotMatch(text(rows[2]),/unaccepted prerequisites:.*done/i);
  const dependencies = rows[2].children.find(child => child.id.endsWith(':prerequisites'));
  assert.deepEqual(dependencies.children.map(child => child.label),['done: accepted','pending: blocked']);
  assert.match(text(rows[2]),/acceptance: not yet accepted/i);
  assert.equal(host.bridgeCalls.length,0);
});
test('workflow explicitly refreshes bound manager blocker reasons and discards stale responses', async () => {
  const host = hostSeam();
  const snapshot = liveFixture();
  Object.assign(snapshot.tasks[0],{status:'blocked',resultId:null,resultDigest:null,
    acceptanceSchemaVersion:null,reportedStatus:null});
  sign(snapshot);
  host.api.liveController.selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  const report = {schemaVersion:1,kind:'sdlc-workflow-blockers',binding:snapshot.binding,
    snapshotDigest:snapshot.snapshotDigest,recordDigest:'sha256:' + 'f'.repeat(64),
    blockers:[{taskId:'task-a',reason:'Waiting for <review>'}]};
  report.reportDigest = digest(report);
  host.setBlockerReport(report);
  const workflow = host.registeredProviders.get('sdlc.commandCenter.workflow');
  assert.match(workflow.getChildren()[0].children.map(item => item.label).join('\n'),/reason unavailable/i);
  await host.commands.get('sdlc.commandCenter.refreshBlockers')();
  assert.deepEqual(host.bridgeCalls.map(call => call.request.operation),['blocker-report']);
  assert.match(workflow.getChildren()[0].children.map(item => item.accessibilityInformation.label).join('\n'),
    /Waiting for <review>/);
  let release;
  host.setBlockerGate(new Promise(resolve => {release=resolve;}));
  const pending = host.commands.get('sdlc.commandCenter.refreshBlockers')();
  host.api.liveController.clear();
  release();
  await pending;
  assert.doesNotMatch(workflow.getChildren().map(item => item.label).join('\n'),/Waiting for/);
});
test('blocker refresh rejects mismatched reports and discards data after snapshot changes and reverts', async () => {
  const host = hostSeam();
  const snapshot = liveFixture();
  Object.assign(snapshot.tasks[0],{status:'blocked',resultId:null,resultDigest:null,
    acceptanceSchemaVersion:null,reportedStatus:null});
  sign(snapshot);
  const selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  host.api.liveController.selection = selection;
  const report = {schemaVersion:1,kind:'sdlc-workflow-blockers',binding:snapshot.binding,
    snapshotDigest:snapshot.snapshotDigest,recordDigest:'sha256:' + 'f'.repeat(64),
    blockers:[{taskId:'task-a',reason:'Waiting for review'}]};
  report.reportDigest = digest(report);
  host.setBlockerReport(report);
  const workflow = host.registeredProviders.get('sdlc.commandCenter.workflow');
  await host.commands.get('sdlc.commandCenter.refreshBlockers')();
  assert.match(workflow.getChildren()[0].children.map(item => item.label).join('\n'),/Waiting for review/);
  const invalid = structuredClone(report);
  invalid.blockers[0].taskId = 'different-task';
  delete invalid.reportDigest;
  invalid.reportDigest = digest(invalid);
  host.setBlockerReport(invalid);
  await host.commands.get('sdlc.commandCenter.refreshBlockers')();
  assert.match(workflow.getChildren()[0].children.map(item => item.label).join('\n'),/refresh failed/i);
  assert.equal(host.warnings.length,1);
  host.setBlockerReport(report);
  let release;
  host.setBlockerGate(new Promise(resolve => {release=resolve;}));
  const pending = host.commands.get('sdlc.commandCenter.refreshBlockers')();
  const changed = structuredClone(snapshot);
  changed.planApproved = false;
  sign(changed);
  selection.snapshot = changed;
  host.api.liveProvider.show(changed);
  selection.snapshot = snapshot;
  host.api.liveProvider.show(snapshot);
  release();
  await pending;
  assert.match(workflow.getChildren()[0].children.map(item => item.label).join('\n'),/reason unavailable/i);
  assert.doesNotMatch(workflow.getChildren()[0].children.map(item => item.label).join('\n'),/Waiting for review/);
});
test('long manager blocker reasons remain fully accessible in ordered parts', async () => {
  const host = hostSeam();
  const snapshot = liveFixture();
  Object.assign(snapshot.tasks[0],{status:'blocked',resultId:null,resultDigest:null,
    acceptanceSchemaVersion:null,reportedStatus:null});
  sign(snapshot);
  host.api.liveController.selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  const reason = 'A'.repeat(2047) + 'Ω';
  const report = {schemaVersion:1,kind:'sdlc-workflow-blockers',binding:snapshot.binding,
    snapshotDigest:snapshot.snapshotDigest,recordDigest:'sha256:' + 'f'.repeat(64),
    blockers:[{taskId:'task-a',reason}]};
  report.reportDigest = digest(report);
  host.setBlockerReport(report);
  await host.commands.get('sdlc.commandCenter.refreshBlockers')();
  const blocker = host.registeredProviders.get('sdlc.commandCenter.workflow').getChildren()[0].children
    .find(item => item.id.endsWith(':blocker'));
  assert.equal(blocker.children.map(item => item.accessibilityInformation.label.replace(/^Block reason part \d+: /,''))
    .join(''),reason);
});
test('empty execution views explain the missing content', () => {
  const host = hostSeam();
  const snapshot = liveV2Fixture();
  snapshot.tasks = [];
  snapshot.gantt.tasks = [];
  snapshot.events = [];
  host.api.liveController.selection = {snapshot};
  for (const [view, message] of [
    ['requirements',/no execution tasks/i],
    ['workflow',/no workflow tasks/i],
    ['timeline',/no timeline tasks/i],
    ['history',/no history events/i]
  ]) {
    const rows = host.registeredProviders.get(`sdlc.commandCenter.${view}`).getChildren();
    assert.equal(rows.length,1);
    assert.match(rows[0].accessibilityInformation.label,message);
  }
});
test('cost report requires explicit refresh and displays missing usage as unknown', async () => {
  const host = hostSeam();
  const snapshot = acceptedLiveFixture();
  host.api.liveController.selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  host.setCostReport(costReportFixture());
  const monitoring = host.registeredProviders.get('sdlc.commandCenter.monitoring');
  assert.equal(host.bridgeCalls.length,0);
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/cost.*not refreshed/i);
  await host.commands.get('sdlc.commandCenter.refreshCostReport')();
  assert.deepEqual(host.bridgeCalls.map(call => call.request.operation),['cost-report']);
  const rows = monitoring.getChildren();
  const cost = rows.find(row => row.id === 'command-center-cost:task-a');
  assert.match(cost.accessibilityInformation.label,/task-a.*cost.*unknown/i);
  assert.match(cost.children.map(row => row.label).join('\n'),/usage-not-observed/);
  assert.match(cost.children.map(row => row.label).join('\n'),/observed calls: 0/i);
  assert.equal(host.providerCommandCalls.length,0);
});
test('quality evidence requires explicit refresh and displays accepted manager provenance', async () => {
  const host = hostSeam();
  const snapshot = acceptedLiveFixture();
  host.api.liveController.selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot,
    recordDigest:qualityReportFixture().recordDigest};
  host.setQualityReport(qualityReportFixture());
  const monitoring = host.registeredProviders.get('sdlc.commandCenter.monitoring');
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/quality.*not refreshed/i);
  assert.match(monitoring.getChildren().find(row => row.id === 'command-center-quality-state')
    .accessibilityInformation.label,/refresh quality evidence/i);
  assert.equal(host.bridgeCalls.length,0);
  await host.commands.get('sdlc.commandCenter.refreshQualityReport')();
  assert.deepEqual(host.bridgeCalls.map(call => call.request.operation),['quality-report']);
  assert.equal(host.bridgeCalls[0].request.expectedRecordDigest,qualityReportFixture().recordDigest);
  const rows = monitoring.getChildren();
  assert.match(rows.find(row => row.id === 'command-center-quality-state')
    .accessibilityInformation.label,/refresh quality evidence/i);
  const task = rows.find(row => row.id === 'command-center-quality:task-a');
  assert.match(task.accessibilityInformation.label,/task-a.*accepted/i);
  assert.match(task.children.map(row => row.label).join('\n'),/independent-operator-validation/i);
  assert.match(task.children.map(row => row.label).join('\n'),/attempt-a/i);
  assert.match(rows.map(row => row.label).join('\n'),/not a quality score/i);
  assert.equal(host.providerCommandCalls.length,0);
});
test('quality refresh rejects a mismatched report record and a missing inspected digest', async () => {
  const host = hostSeam();
  const snapshot = acceptedLiveFixture();
  const selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot,
    recordDigest:'sha256:' + 'a'.repeat(64)};
  host.api.liveController.selection = selection;
  host.setQualityReport(qualityReportFixture());
  const refresh = host.commands.get('sdlc.commandCenter.refreshQualityReport');
  const monitoring = host.registeredProviders.get('sdlc.commandCenter.monitoring');
  await refresh();
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/quality report unavailable/i);
  delete selection.recordDigest;
  await refresh();
  assert.match(host.warnings.at(-1)[0],/refresh the manager view/i);
  assert.equal(host.bridgeCalls.length,1);
});
test('quality evidence rejects stale or invalid reports and clears changed selections', async () => {
  const host = hostSeam();
  const snapshot = acceptedLiveFixture();
  const selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot,
    recordDigest:qualityReportFixture().recordDigest};
  host.api.liveController.selection = selection;
  const monitoring = host.registeredProviders.get('sdlc.commandCenter.monitoring');
  const report = qualityReportFixture();
  host.setQualityReport(report);
  await host.commands.get('sdlc.commandCenter.refreshQualityReport')();
  const invalid = structuredClone(report);
  invalid.tasks[0].resultId = 'other-result';
  delete invalid.reportDigest;
  invalid.reportDigest = digest(invalid);
  host.setQualityReport(invalid);
  await host.commands.get('sdlc.commandCenter.refreshQualityReport')();
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/quality report unavailable/i);
  assert.ok(!monitoring.getChildren().some(row => row.id === 'command-center-quality:task-a'));
  host.setQualityReport(report);
  let release;
  host.setQualityGate(new Promise(resolve => {release=resolve;}));
  const pending = host.commands.get('sdlc.commandCenter.refreshQualityReport')();
  const changed = structuredClone(snapshot);
  changed.planApproved = false;
  sign(changed);
  selection.snapshot = changed;
  host.api.liveProvider.show(changed);
  selection.snapshot = snapshot;
  host.api.liveProvider.show(snapshot);
  release();
  await pending;
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/quality.*not refreshed/i);
  assert.ok(!monitoring.getChildren().some(row => row.id === 'command-center-quality:task-a'));
});
test('empty quality evidence and refresh failures remain explicit', async () => {
  const host = hostSeam();
  const snapshot = liveFixture();
  host.api.liveController.selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot,
    recordDigest:qualityReportFixture().recordDigest};
  const report = qualityReportFixture();
  report.tasks = [];
  delete report.reportDigest;
  report.reportDigest = digest(report);
  host.setQualityReport(report);
  await host.commands.get('sdlc.commandCenter.refreshQualityReport')();
  const monitoring = host.registeredProviders.get('sdlc.commandCenter.monitoring');
  assert.ok(monitoring.getChildren().some(row => row.id === 'command-center-quality-empty'));
  report.reportDigest = 'sha256:' + '0'.repeat(64);
  await host.commands.get('sdlc.commandCenter.refreshQualityReport')();
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/quality report unavailable/i);
  assert.ok(!monitoring.getChildren().some(row => row.id === 'command-center-quality-empty'));
  assert.equal(host.warnings.length,1);
});
test('only the newest quality refresh may commit and lost trust prevents promotion', async () => {
  const host = hostSeam();
  host.api.liveController.selection = {
    root:'selected-root',executionId:'feature-one',epoch:0,snapshot:acceptedLiveFixture(),
    recordDigest:qualityReportFixture().recordDigest
  };
  host.setQualityReport(qualityReportFixture());
  const refresh = host.commands.get('sdlc.commandCenter.refreshQualityReport');
  const monitoring = host.registeredProviders.get('sdlc.commandCenter.monitoring');
  let release;
  host.setQualityGate(new Promise(resolve => {release=resolve;}));
  const older = refresh();
  host.setQualityGate(null);
  const invalid = structuredClone(qualityReportFixture());
  invalid.reportDigest = 'sha256:' + '0'.repeat(64);
  host.setQualityReport(invalid);
  await refresh();
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/quality report unavailable/i);
  host.setQualityReport(qualityReportFixture());
  release();
  await older;
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/quality report unavailable/i);

  host.setQualityGate(new Promise(resolve => {release=resolve;}));
  const pending = refresh();
  host.vscode.workspace.isTrusted = false;
  release();
  await pending;
  assert.ok(!monitoring.getChildren().some(row => row.id === 'command-center-quality:task-a'));
});
test('a late cost report cannot appear after the manager selection changes', async () => {
  const host = hostSeam();
  const snapshot = acceptedLiveFixture();
  host.api.liveController.selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  host.setCostReport(costReportFixture());
  let release;
  host.setCostGate(new Promise(resolve => {release=resolve;}));
  const pending = host.commands.get('sdlc.commandCenter.refreshCostReport')();
  host.api.liveController.clear();
  release();
  await pending;
  assert.doesNotMatch(host.registeredProviders.get('sdlc.commandCenter.monitoring')
    .getChildren().map(row => row.label).join('\n'),/task-a/);
});
test('cost reports are discarded if the snapshot changes and later reverts', async () => {
  const host = hostSeam();
  const snapshot = acceptedLiveFixture();
  const selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  host.api.liveController.selection = selection;
  host.setCostReport(costReportFixture());
  await host.commands.get('sdlc.commandCenter.refreshCostReport')();
  const monitoring = host.registeredProviders.get('sdlc.commandCenter.monitoring');
  assert.ok(monitoring.getChildren().some(row => row.id === 'command-center-cost:task-a'));
  const changed = structuredClone(snapshot);
  changed.planApproved = false;
  sign(changed);
  selection.snapshot = changed;
  host.api.liveProvider.show(changed);
  selection.snapshot = snapshot;
  host.api.liveProvider.show(snapshot);
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/cost.*not refreshed/i);
});
test('an in-flight cost report is discarded if the snapshot changes and reverts', async () => {
  const host = hostSeam();
  const snapshot = acceptedLiveFixture();
  const selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  host.api.liveController.selection = selection;
  host.setCostReport(costReportFixture());
  let release;
  host.setCostGate(new Promise(resolve => {release=resolve;}));
  const pending = host.commands.get('sdlc.commandCenter.refreshCostReport')();
  const changed = structuredClone(snapshot);
  changed.planApproved = false;
  sign(changed);
  selection.snapshot = changed;
  host.api.liveProvider.show(changed);
  selection.snapshot = snapshot;
  host.api.liveProvider.show(snapshot);
  release();
  await pending;
  const labels = host.registeredProviders.get('sdlc.commandCenter.monitoring')
    .getChildren().map(row => row.label).join('\n');
  assert.match(labels,/cost.*not refreshed/i);
  assert.doesNotMatch(labels,/task-a.*cost/i);
});
test('known zero cost is labelled as a calculation rather than provider billing', async () => {
  const host = hostSeam();
  const snapshot = acceptedLiveFixture();
  host.api.liveController.selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  const report = costReportFixture();
  Object.assign(report.tasks[0],{expectedCallCount:1,observedCallCount:1,observationIds:['observation-a'],
    observedModels:['vendor/model'],pricingUnits:['request'],costMinor:0,currency:'USD',
    rateVersion:'rate-1',reasonCodes:[]});
  delete report.reportDigest;
  report.reportDigest = digest(report);
  host.setCostReport(report);
  await host.commands.get('sdlc.commandCenter.refreshCostReport')();
  const cost = host.registeredProviders.get('sdlc.commandCenter.monitoring')
    .getChildren().find(row => row.id === 'command-center-cost:task-a');
  assert.match(cost.accessibilityInformation.label,/estimate 0 USD minor units.*not provider billing/i);
  assert.match(cost.children.map(row => row.label).join('\n'),/rate-1/);
});
test('empty cost reports are explicit and a failed refresh clears prior data', async () => {
  const host = hostSeam();
  const snapshot = liveFixture();
  host.api.liveController.selection = {root:'selected-root',executionId:'feature-one',epoch:0,snapshot};
  const report = costReportFixture();
  report.tasks = [];
  delete report.reportDigest;
  report.reportDigest = digest(report);
  host.setCostReport(report);
  await host.commands.get('sdlc.commandCenter.refreshCostReport')();
  const monitoring = host.registeredProviders.get('sdlc.commandCenter.monitoring');
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/no accepted tasks/i);
  report.reportDigest = 'sha256:' + '0'.repeat(64);
  await host.commands.get('sdlc.commandCenter.refreshCostReport')();
  assert.match(monitoring.getChildren().map(row => row.label).join('\n'),/cost report unavailable/i);
  assert.doesNotMatch(monitoring.getChildren().map(row => row.label).join('\n'),/no accepted tasks/i);
  assert.equal(host.warnings.length,1);
});
test('Command Center clears projections when manager inspection fails', async () => {
  const host = hostSeam();
  host.setInspectFailure(true);
  await host.commands.get('sdlc.execution.openLive')();
  assert.match(host.registeredProviders.get('sdlc.commandCenter.overview').getChildren()[0].label,/No SDLC session attached/);
  assert.match(host.registeredProviders.get('sdlc.commandCenter.workflow').getChildren()[0].label,/select a manager execution/i);
  assert.equal(host.api.liveController.selection,null);
});
test('commands are closed, view is lazy and cancellation clears a previous success', async () => {
  const host = hostSeam();
  assert.ok(host.commands.has('sdlc.execution.openSnapshot'));
  assert.ok(host.commands.has('sdlc.execution.refreshSnapshot'));
  assert.ok(host.commands.has('sdlc.execution.openLive'));
  assert.equal(host.trees.length,0);
  await host.commands.get('sdlc.execution.openSnapshot')();
  assert.ok(host.api.provider.snapshot);
  assert.equal(host.trees.length,1);
  assert.equal(host.dispatched.length,2);
  assert.deepEqual(Array.from(host.dispatched[1]),['setContext','sdlc.execution.snapshotOpened',true]);
  host.vscode.window.showOpenDialog = async () => undefined;
  await host.commands.get('sdlc.execution.openSnapshot')();
  assert.equal(host.api.provider.snapshot,null);
  assert.equal(host.api.controller.selection,null);
});
test('opening manager view performs one read-only inspection and never enables polling or dispatch', async () => {
  const host = hostSeam();
  assert.equal(host.trees.length,0);
  await host.commands.get('sdlc.execution.openLive')();
  assert.equal(host.api.liveController.selection.executionId,'feature-one');
  assert.equal(host.trees.length,1);
  assert.deepEqual(host.bridgeCalls.map(call=>call.request.operation),['list','inspect']);
  assert.equal(host.bridgeCalls.some(call=>call.request.operation.includes('dispatch')),false);
  await host.commands.get('sdlc.execution.filterLiveTasks')();
  assert.equal(host.api.liveProvider.filter,'reported');
  assert.ok(host.api.liveProvider.find('live-task:task-a'));
  await host.commands.get('sdlc.execution.refreshLive')();
  assert.deepEqual(host.bridgeCalls.map(call=>call.request.operation),['list','inspect','inspect']);
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  assert.equal(host.timers.size,1);
  assert.equal(host.timers.values().next().value.delay,3000);
  assert.deepEqual(host.bridgeCalls.map(call=>call.request.operation),['list','inspect','inspect']);
  host.timers.values().next().value.callback();
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(host.bridgeCalls.map(call=>call.request.operation),['list','inspect','inspect','inspect']);
  await host.commands.get('sdlc.execution.stopLiveUpdates')();
  assert.equal(host.timers.size,0);
});
test('hiding the manager view stops polling until the user explicitly starts it again', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  assert.equal(host.timers.size,1);
  host.api.liveTree.setVisible(false);
  assert.equal(host.timers.size,0);
  host.api.liveTree.setVisible(true);
  assert.equal(host.timers.size,0);
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  assert.equal(host.timers.size,1);
});
test('changing manager selection or losing a refresh stops its existing polling consent', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  assert.equal(host.timers.size,1);
  await host.commands.get('sdlc.execution.openLive')();
  assert.equal(host.timers.size,0);
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  host.setInspectFailure(true);
  await host.commands.get('sdlc.execution.refreshLive')();
  assert.equal(host.timers.size,0);
  assert.equal(host.api.liveController.selection,null);
});
test('accept command requires independent user evidence and confirms the exact task action', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  const task = host.api.liveProvider.find('live-task:task-a');
  host.api.liveTree.selection = [task];
  await host.commands.get('sdlc.execution.acceptTask')();
  const request = host.bridgeCalls.at(-1).request;
  assert.equal(request.operation,'accept');
  assert.equal(request.acceptance.taskId,'task-a');
  assert.equal(request.acceptance.revision,'independent evidence');
  assert.match(request.confirmationDigest,/^sha256:[0-9a-f]{64}$/);
  assert.ok(host.warnings.some(args=>String(args[0]).includes('Confirm accept')));
  const confirmation = host.warnings.find(args=>args[1]?.modal);
  assert.match(confirmation[1].detail,/Task task-a, attempt attempt-a, result result-a/);
  assert.match(confirmation[1].detail,/Verification command: independent evidence/);
});
function pendingModal(host) {
  const modal = {};
  host.vscode.window.showWarningMessage = (...args) => {
    host.warnings.push(args);
    if (!args[1]?.modal) return Promise.resolve();
    return new Promise(resolve => {modal.confirm=resolve;});
  };
  return modal;
}
const settle = () => new Promise(resolve=>setImmediate(resolve));
const inspections = host => host.bridgeCalls.filter(call=>call.request.operation === 'inspect').length;
test('unchanged live polls and refreshes while a confirmation is open do not invalidate it', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  host.api.liveTree.selection = [host.api.liveProvider.find('live-task:task-a')];
  const modal = pendingModal(host);
  const accepting = host.commands.get('sdlc.execution.acceptTask')();
  await settle();
  assert.equal(typeof modal.confirm,'function');
  const before = inspections(host);
  host.timers.values().next().value.callback();
  await host.commands.get('sdlc.execution.refreshLive')();
  await settle();
  assert.equal(inspections(host),before,'polling and refresh are suspended while the modal is open');
  modal.confirm('Confirm');
  await accepting;
  const accepted = host.bridgeCalls.filter(call=>call.request.operation === 'accept');
  assert.equal(accepted.length,1);
  assert.deepEqual(host.infos.map(args=>args[0]).filter(text=>/Manager action/.test(text)),
    ['Manager action recorded: accept']);
  assert.equal(host.warnings.filter(args=>!args[1]?.modal).length,0);
  assert.equal(host.timers.size,1,'previously enabled polling resumes for the visible view');
  assert.equal(inspections(host),before + 1,'resumption performs one actual current refresh');
});
test('real manager state change during confirmation is rejected by the manager and refreshed', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  const modal = pendingModal(host);
  const pausing = host.commands.get('sdlc.execution.togglePause')();
  await settle();
  host.setView(view => {view.controls.paused = true; view.controlsStateDigest = 'sha256:' + 'f'.repeat(64);});
  modal.confirm('Confirm');
  assert.equal(await pausing,undefined);
  assert.ok(host.warnings.some(args=>/E_EXECUTION_STALE_VIEW/.test(String(args[0]))));
  assert.equal(host.infos.some(args=>/Manager action recorded/.test(String(args[0]))),false);
  assert.equal(host.api.liveController.selection.snapshot.controlsStateDigest,'sha256:' + 'f'.repeat(64));
});
test('real state change during nested acceptance confirmation is still refreshed after rejection', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  host.api.liveTree.selection = [host.api.liveProvider.find('live-task:task-a')];
  const modal = pendingModal(host);
  const accepting = host.commands.get('sdlc.execution.acceptTask')();
  await settle();
  host.setView(view => {view.controlsStateDigest = 'sha256:' + 'f'.repeat(64);});
  modal.confirm('Confirm');
  await accepting;
  assert.ok(host.warnings.some(args=>/E_EXECUTION_STALE_VIEW/.test(String(args[0]))));
  assert.equal(host.infos.some(args=>/Manager action recorded/.test(String(args[0]))),false);
  assert.equal(host.api.liveController.suspended,0);
  assert.equal(host.api.liveController.selection.snapshot.controlsStateDigest,'sha256:' + 'f'.repeat(64));
});
test('changing the manager selection during confirmation invalidates the action', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  const modal = pendingModal(host);
  const approving = host.commands.get('sdlc.execution.approvePlan')();
  await settle();
  host.vscode.window.showWarningMessage = async (...args) => {host.warnings.push(args);};
  await host.commands.get('sdlc.execution.openLive')();
  modal.confirm('Confirm');
  await approving;
  assert.equal(host.bridgeCalls.some(call=>call.request.operation === 'approve-plan'),false);
  assert.ok(host.warnings.some(args=>/selection changed/i.test(String(args[0]))));
});
test('a poll racing a successful manager write never reports a false failure', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  let release;
  host.setActionGate(new Promise(resolve => {release=resolve;}));
  const pausing = host.commands.get('sdlc.execution.togglePause')();
  await settle();
  const before = inspections(host);
  host.timers.values().next().value.callback();
  await host.commands.get('sdlc.execution.refreshLive')();
  await settle();
  assert.equal(inspections(host),before,'no poll runs while the confirmed mutation is in flight');
  release();
  await pausing;
  assert.ok(host.infos.some(args=>String(args[0]) === 'Manager action recorded: pause'));
  assert.equal(host.warnings.filter(args=>!args[1]?.modal).length,0);
});
test('hiding the view during confirmation keeps polling off after the action', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  const modal = pendingModal(host);
  const approving = host.commands.get('sdlc.execution.approvePlan')();
  await settle();
  host.api.liveTree.setVisible(false);
  modal.confirm('Confirm');
  await approving;
  assert.equal(host.bridgeCalls.filter(call=>call.request.operation === 'approve-plan').length,1);
  assert.equal(host.timers.size,0);
});
test('live update state is described as soon as polling starts or stops', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  assert.match(host.api.liveTree.description,/updates off/);
  await host.commands.get('sdlc.execution.startLiveUpdates')();
  assert.match(host.api.liveTree.description,/live updates on/);
  await host.commands.get('sdlc.execution.stopLiveUpdates')();
  assert.match(host.api.liveTree.description,/updates off/);
});
test('batch results are accepted only through bound independent validation', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  host.api.liveTree.selection = [host.api.liveProvider.find('live-task:task-a')];
  assert.ok(host.api.liveProvider.find('task-a:result-digest'));
  await host.commands.get('sdlc.execution.acceptTask')();
  const request = host.bridgeCalls.at(-1).request;
  assert.equal(request.acceptance.schemaVersion,2);
  assert.equal(request.acceptance.resultDigest,'sha256:' + 'e'.repeat(64));
  const detail = host.warnings.find(args=>args[1]?.modal)[1].detail;
  assert.match(detail,new RegExp('Result digest: sha256:' + 'e'.repeat(64)));
  assert.match(detail,/independent operator validation; worker verification is not treated as passed/);
});
test('confirmation shows full current digests and exact selected action context', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openLive')();
  const snapshot = host.api.liveController.selection.snapshot;
  const digests = [snapshot.planDigest,snapshot.policyDigest,snapshot.controlsDigest,snapshot.controlsStateDigest];
  const context = [
    'Project: selected-root',`Execution: ${snapshot.binding.executionId}`,
    `Plan revision: ${snapshot.binding.planRevision}`
  ];
  const detailFor = operation => host.warnings.filter(args=>args[1]?.modal && String(args[0]).includes(operation)).at(-1)[1].detail;
  await host.commands.get('sdlc.execution.approveControls')();
  host.api.liveTree.selection = [host.api.liveProvider.find('live-task:task-a')];
  await host.commands.get('sdlc.execution.cancelTask')();
  host.api.liveTree.selection = [host.api.liveProvider.find('live-task:task-a')];
  await host.commands.get('sdlc.execution.acceptTask')();
  for (const operation of ['approve-controls','cancel','accept']) {
    const detail = detailFor(operation);
    for (const value of [...digests,...context]) assert.ok(typeof value === 'string' && detail.includes(value),
      `${operation} confirmation must show ${value}`);
    assert.match(detail,new RegExp(`Plan digest: ${snapshot.planDigest}`));
    assert.match(detail,new RegExp(`Execution policy digest: ${snapshot.policyDigest}`));
    assert.match(detail,new RegExp(`Controls policy digest: ${snapshot.controlsDigest}`));
    assert.match(detail,new RegExp(`Controls state digest: ${snapshot.controlsStateDigest}`));
    assert.doesNotMatch(detail,/…/);
  }
  assert.match(detailFor('cancel'),/Task task-a, attempt attempt-a; records intent only/);
  assert.match(detailFor('accept'),/Task task-a, attempt attempt-a, result result-a/);
});
test('view description follows data recovery rather than retaining an error heading', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.refreshSnapshot')();
  assert.equal(host.api.provider.snapshot,null);
  await host.commands.get('sdlc.execution.openSnapshot')();
  assert.equal(host.api.tree.description,'Export, not live state');
  host.api.controller.reader = async () => {throw Error('failure');};
  await host.commands.get('sdlc.execution.refreshSnapshot')();
  assert.equal(host.api.tree.description,'No valid snapshot');
});
test('concurrent explicit commands create one tree and removed workspace clears state', async () => {
  const host = hostSeam();
  await Promise.all([host.commands.get('sdlc.execution.refreshSnapshot')(),host.commands.get('sdlc.execution.openSnapshot')()]);
  assert.equal(host.trees.length,1);
  host.vscode.workspace.workspaceFolders = [];
  await host.commands.get('sdlc.execution.refreshSnapshot')();
  assert.equal(host.api.provider.snapshot,null);
});
test('overlapping refresh commands preserve the selected task through loading invalidation', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openSnapshot')();
  const task = host.api.provider.find('task:task-a');
  await host.api.tree.reveal(task,{select:true});
  const reads = [];
  host.api.controller.reader = () => new Promise(resolve => reads.push(resolve));
  const first = host.commands.get('sdlc.execution.refreshSnapshot')();
  host.api.tree.selection = [];
  const second = host.commands.get('sdlc.execution.refreshSnapshot')();
  reads[1](fixture());
  await second;
  assert.equal(host.api.tree.selection[0].id,task.id);
  reads[0](fixture());
  await first;
  assert.equal(host.api.tree.selection[0].id,task.id);
});
test('refresh rechecks a pending source against the currently open workspace', async () => {
  const host = hostSeam();
  await host.commands.get('sdlc.execution.openSnapshot')();
  const reads = [];
  host.api.controller.reader = () => new Promise(resolve => reads.push(resolve));
  const first = host.commands.get('sdlc.execution.refreshSnapshot')();
  host.vscode.workspace.workspaceFolders = [];
  const second = host.commands.get('sdlc.execution.refreshSnapshot')();
  assert.equal(reads.length,1);
  await second;
  assert.equal(host.api.provider.snapshot,null);
  assert.equal(host.api.controller.pendingSelection,null);
  reads[0](fixture());
  await first;
  assert.equal(host.api.provider.snapshot,null);
});

function attachRequest(overrides = {}) {
  return {schemaVersion:1,kind:'sdlc-command-center-attach',sessionId:'session-a',
    requestId:'0123456789abcdef0123456789abcdef',createdAt:'2026-01-01T00:00:00Z',...overrides};
}
const focusCount = host => host.dispatched.filter(([command]) => command === 'workbench.view.extension.sdlcCommandCenter').length;
test('a skill attach request opens and attaches the Command Center without any manual command', async () => {
  const host = hostSeam();
  const overview = host.registeredProviders.get('sdlc.commandCenter.overview');
  await host.api.attacher.poll();
  assert.equal(focusCount(host),0,'No request means no focus change');
  assert.equal(host.attachTimers.size,1,'Attachment polling starts on activation');
  host.setAttach(attachRequest());
  host.attachTimers.values().next().value.callback();
  await host.api.attacher.poll();
  await new Promise(done => setImmediate(done));
  assert.equal(focusCount(host),0,'Attachment must not focus the Activity Bar');
  assert.equal(host.panels.length,1);
  assert.equal(host.panels[0].column,host.vscode.ViewColumn.Active);
  const rows = overview.getChildren();
  assert.match(rows[0].label,/Session plan unavailable \(plan-location-unsupported\)/);
  assert.ok(rows.some(row => row.label === 'Open Repository Board'));
  assert.ok(rows.some(row => row.label === 'Show Advanced SDLC Views'));
  assert.equal(host.api.planBoard.session.sessionId,'session-a');
  assert.ok(['loading','unavailable','no-plan'].includes(host.api.planBoard.state().mode));
  assert.equal(host.bridgeCalls.length,0,'Attachment without an execution must not read or create manager records');
  assert.equal(host.dispatched.some(([command]) => /approve|dispatch|accept|cancel/i.test(String(command))),false);
  assert.equal(host.warnings.length,0);
  host.api.planBoard.dispose();
});
test('repeated and follow-up requests in one session never steal focus again and load the exact execution', async () => {
  const host = hostSeam();
  host.setAttach(attachRequest());
  await host.api.attacher.poll();
  await host.api.attacher.poll();
  assert.equal(host.panels.length,1,'Re-reading the same request is idempotent');
  host.setAttach(attachRequest({requestId:'f'.repeat(32),executionId:'feature-one'}));
  await host.api.attacher.poll();
  assert.equal(host.panels[0].reveals.length,0,'A later request from the same session does not move focus');
  assert.equal(host.api.liveController.selection.executionId,'feature-one');
  assert.match(host.registeredProviders.get('sdlc.commandCenter.execution').getChildren()[0].label,/Manager execution feature-one/);
  host.setAttach(attachRequest({sessionId:'session-b',requestId:'e'.repeat(32)}));
  await host.api.attacher.poll();
  assert.equal(host.panels.length,1,'A new session reuses the board editor');
  assert.equal(host.panels[0].reveals.length,1,'A new session focuses once');
  assert.equal(host.api.liveController.selection,null,'A new session must not show the previous session execution');
  assert.doesNotMatch(host.registeredProviders.get('sdlc.commandCenter.overview')
    .getChildren().map(row => row.label).join('\n'),/feature-one/);
  assert.match(host.registeredProviders.get('sdlc.commandCenter.execution').getChildren()[0].label,
    /select a manager execution/i);
  host.api.planBoard.dispose();
});
test('closing a board stops its poller and same-session requests do not reopen it', async () => {
  const host = hostSeam();
  host.setAttach(attachRequest());
  await host.api.attacher.poll();
  assert.equal(host.panels.length,1);
  host.panels[0].dispose();
  assert.equal(host.api.planBoard.timer,null);
  host.setAttach(attachRequest({requestId:'d'.repeat(32)}));
  await host.api.attacher.poll();
  assert.equal(host.panels.length,1);
  await host.commands.get('sdlc.commandCenter.openBoard')();
  assert.equal(host.panels.length,2,'Explicit reopen creates a fresh editor');
  host.api.planBoard.dispose();
});
test('malformed, stale, future, or untrusted attach requests fail closed without attaching', async () => {
  for (const value of ['{', attachRequest({prompt:'secret text'}), attachRequest({schemaVersion:2}),
    attachRequest({sessionId:'../x'}), attachRequest({requestId:'short'}),
    attachRequest({executionId:'Not Valid'}), attachRequest({createdAt:'2025-12-31T00:00:00Z'}),
    attachRequest({createdAt:'2026-01-01T01:00:00Z'})]) {
    const host = hostSeam();
    host.setAttach(value);
    await host.api.attacher.poll();
    assert.equal(focusCount(host),0,JSON.stringify(value));
    assert.equal(host.api.attacher.attached,null);
  }
  const host = hostSeam();
  host.vscode.workspace.isTrusted = false;
  host.setAttach(attachRequest());
  await host.api.attacher.poll();
  assert.equal(focusCount(host),0,'Untrusted workspaces never attach');
});
test('closing the attached project detaches and clears its manager data', async () => {
  const host = hostSeam();
  host.setAttach(attachRequest({executionId:'feature-one'}));
  await host.api.attacher.poll();
  assert.ok(host.api.liveController.selection);
  host.vscode.workspace.workspaceFolders = [];
  await host.api.attacher.poll();
  assert.equal(host.api.attacher.attached,null);
  assert.equal(host.api.liveController.selection,null);
  assert.deepEqual(host.api.planBoard.state(),{mode:'unavailable',code:'workspace-unavailable'});
  assert.match(host.registeredProviders.get('sdlc.commandCenter.overview').getChildren()[0].label,
    /workspace is no longer available/i);
});

test('Advanced hides empty manager sections and explains how to select an execution', async () => {
  const views = dashboardManifest.contributes.views.sdlcCommandCenter;
  assert.equal(views.filter(view => !view.when).length,1,
    'Manager sections must not occupy the default sidebar');
  const overview = views.find(view => view.id === 'sdlc.commandCenter.overview');
  assert.equal(overview.name,'Overview');
  for (const view of views.filter(item => item !== overview)) {
    assert.equal(view.when,view.id === 'sdlc.commandCenter.agents'
      ? 'sdlc.commandCenter.advanced'
      : 'sdlc.commandCenter.advanced && sdlc.commandCenter.managerSelected',
      `${view.name} must remain reachable through the Advanced action`);
  }

  const host = hostSeam();
  const overviewProvider = host.registeredProviders.get('sdlc.commandCenter.overview');
  const toggle = host.commands.get('sdlc.commandCenter.toggleAdvanced');
  assert.equal(typeof toggle,'function');
  assert.equal(host.providerCommandCalls.length,0);
  assert.equal(host.bridgeCalls.length,0);
  await toggle();
  assert.deepEqual(host.dispatched.at(-1),
    ['setContext','sdlc.commandCenter.advanced',true]);
  assert.equal(overviewProvider.getChildren().at(-1).label,'Hide Advanced SDLC Views');
  const setup = overviewProvider.getChildren().find(row => row.id === 'command-center-advanced-tools');
  assert.ok(setup);
  assert.equal(setup.children.find(row => row.id === 'command-center-select-execution')
    .command.command,'sdlc.execution.openLive');
  assert.match(setup.children.find(row => row.id === 'command-center-manager-purpose').tooltip,/optional/i);
  await host.commands.get('sdlc.execution.openLive')();
  assert.ok(host.dispatched.some(call => JSON.stringify(call) ===
    JSON.stringify(['setContext','sdlc.commandCenter.managerSelected',true])));
  assert.match(overviewProvider.getChildren().find(row =>
    row.id === 'command-center-advanced-tools').children.find(row =>
    row.id === 'command-center-manager-purpose').tooltip,
  /feature-one/);
  host.api.liveController.clear('Live manager view unavailable; select a local execution again');
  assert.deepEqual(host.dispatched.at(-1),
    ['setContext','sdlc.commandCenter.managerSelected',false]);
  assert.match(overviewProvider.getChildren().find(row =>
    row.id === 'command-center-advanced-tools').children.find(row =>
    row.id === 'command-center-manager-diagnostic').tooltip,
  /unavailable/);
  await toggle();
  assert.deepEqual(host.dispatched.at(-1),
    ['setContext','sdlc.commandCenter.advanced',false]);
  assert.equal(overviewProvider.getChildren().at(-1).label,'Show Advanced SDLC Views');
  assert.ok(host.commands.has('sdlc.commandCenter.refreshProviders'));
  assert.ok(host.commands.has('sdlc.execution.acceptTask'));
  assert.equal(host.providerCommandCalls.length,0,'Advanced navigation must not discover providers');
  assert.equal(host.bridgeCalls.length,2,'Only explicit execution selection inspects manager work');
});

test('setup guide opens the bundled README in source and packaged installations', async () => {
  for (const guideExists of [true,false]) {
    const host = hostSeam({guideExists});
    await host.commands.get('sdlc.commandCenter.openGuide')();
    const [command,uri] = host.dispatched.at(-1);
    assert.equal(command,'vscode.open');
    assert.equal(uri.fsPath,path.join(__dirname,'..',guideExists ? 'README.md' : 'readme.md'));
    assert.equal(uri.scheme,'file');
    assert.equal(host.bridgeCalls.length,0);
  }
});

test('closing the editor board preserves the shared plan poller for visible Overview', async t => {
  const host = hostSeam();
  const board = host.api.planBoard;
  board.reader = async () => null;
  board.setSession({root:'selected-root',sessionId:'session-a'});
  host.overviewTree.setVisible(true);
  const sharedTimer = board.timer;
  assert.ok(sharedTimer,'A visible Overview starts the session plan poller');
  await host.commands.get('sdlc.commandCenter.openBoard')();
  assert.equal(board.timer,sharedTimer,'Opening the board reuses the existing poller');
  host.panels[0].dispose();
  assert.equal(board.timer,sharedTimer,'Closing the board must keep polling for the visible Overview');
  t.after(() => board.dispose());
});

test('Overview follows the validated attached session plan independently of manager state', async t => {
  const host = hostSeam();
  const board = host.api.planBoard;
  const overview = host.registeredProviders.get('sdlc.commandCenter.overview');
  let planId = 'session-plan-a';
  let updatedAt = new Date().toISOString().replace(/\.\d{3}Z$/,'Z');
  const tasks = [
    {id:'blocked-one',title:'Blocked dependency',status:'blocked',prerequisites:[]},
    {id:'failed-one',title:'Failed validation',status:'failed',prerequisites:[]},
    {id:'progress-one',title:'Implement core flow',status:'in_progress',prerequisites:[]},
    {id:'progress-two',title:'Update supporting docs',status:'in_progress',prerequisites:[]},
    {id:'completed-one',title:'Review approved scope',status:'completed',prerequisites:[]},
    {id:'not-started-one',title:'Add end-to-end coverage',status:'not_started',prerequisites:[]},
    {id:'cancelled-one',title:'Cancelled experiment',status:'cancelled',prerequisites:[]}
  ];
  board.reader = async (root,sessionId) => activityPlan.parsePlanSnapshot(JSON.stringify({
    schemaVersion:1,kind:activityPlan.KIND,sessionId,planId,updatedAt,tasks
  }),sessionId);
  host.overviewTree.setVisible(true);
  const ready = new Promise((resolve,reject) => {
    let subscription;
    const timeout = setTimeout(() => {
      subscription.dispose();
      reject(new Error('The attached session plan did not become ready'));
    },1500);
    subscription = board.onDidChange(() => {
      if (board.sidebarState().mode === 'ready') {
        clearTimeout(timeout);
        subscription.dispose();
        resolve();
      }
    });
  });
  t.after(() => board.dispose());
  host.setAttach(attachRequest({executionId:'feature-one'}));
  await host.api.attacher.poll();
  await ready;
  const readyRows = () => overview.getChildren().map(row => row.label).join('\n');
  assert.match(readyRows(),/Session-reported: session-plan-a/);
  assert.match(readyRows(),/To do: 1 \| Active: 2/);
  assert.match(readyRows(),/Blocked: 1 \| Failed: 1/);
  assert.match(readyRows(),/Done: 1 \| Cancelled: 1/);
  assert.match(readyRows(),/Blocked dependency[\s\S]*Failed validation[\s\S]*Implement core flow/);
  assert.doesNotMatch(readyRows(),/Update supporting docs/,
    'The compact list caps active tasks at three while the plan retains all counts');
  await host.commands.get('sdlc.execution.openLive')();
  assert.match(readyRows(),/Session-reported: session-plan-a/,
    'Selecting manager execution data must not replace session progress');

  host.panels[0].dispose();
  assert.ok(board.timer,'The Overview keeps the shared poller active after the editor closes');
  planId = 'session-plan-updated';
  updatedAt = new Date().toISOString().replace(/\.\d{3}Z$/,'Z');
  tasks[2] = {...tasks[2],title:'Implement updated core flow'};
  await board.refresh();
  assert.match(readyRows(),/Session-reported: session-plan-updated/);
  assert.match(readyRows(),/Implement updated core flow/);

  host.vscode.workspace.isTrusted = false;
  await host.api.attacher.poll();
  assert.equal(board.session,null);
  assert.match(readyRows(),/Workspace trust is required/);
  assert.doesNotMatch(readyRows(),/session-plan-updated|Implement updated core flow/);

  host.vscode.workspace.isTrusted = true;
  planId = 'session-plan-b';
  updatedAt = new Date().toISOString().replace(/\.\d{3}Z$/,'Z');
  const nextReady = new Promise((resolve,reject) => {
    let subscription;
    const timeout = setTimeout(() => {
      subscription.dispose();
      reject(new Error('The new session plan did not become ready'));
    },1500);
    subscription = board.onDidChange(() => {
      if (board.sidebarState().mode === 'ready' &&
          board.sidebarState().planId === 'session-plan-b') {
        clearTimeout(timeout);
        subscription.dispose();
        resolve();
      }
    });
  });
  host.setAttach(attachRequest({sessionId:'session-b',requestId:'e'.repeat(32)}));
  await host.api.attacher.poll();
  await nextReady;
  assert.match(readyRows(),/Session-reported: session-plan-b/);
  assert.doesNotMatch(readyRows(),/session-plan-updated|feature-one/);
});
