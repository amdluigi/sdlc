'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const os = require('node:os');
const modulePath = path.join(__dirname,'..','plan_board.js');
const planBoard = fs.existsSync(modulePath) ? require(modulePath) : {};
const localHost = root => ({workspace:{isTrusted:true,workspaceFolders:[
  {uri:{scheme:'file',fsPath:root}}
]},EventEmitter:class {
  constructor() {this.listeners=[];this.event=listener=>{this.listeners.push(listener);return {dispose(){}};};}
  fire(value) {this.listeners.forEach(listener=>listener(value));}
  dispose() {}
}});

test('plan board groups all activity states accurately and renders a restrictive local webview', () => {
  assert.equal(typeof planBoard.groupTasks,'function','Missing plan activity board projection');
  if (typeof planBoard.groupTasks !== 'function') return;

  const tasks = [
    {id:'a',title:'Prerequisite',status:'completed',prerequisites:[]},
    {id:'b',title:'Running',status:'in_progress',prerequisites:['a']},
    {id:'c',title:'Waiting',status:'not_started',prerequisites:['b']},
    {id:'d',title:'Blocked',status:'blocked',prerequisites:['b']},
    {id:'e',title:'Failed',status:'failed',prerequisites:[]},
    {id:'f',title:'Cancelled',status:'cancelled',prerequisites:[]}
  ];
  const columns = planBoard.groupTasks(tasks);
  assert.deepEqual(columns.map(column => column.title),
    ['Not started','In progress','Blocked','Completed']);
  assert.deepEqual(columns.map(column => column.tasks.map(task => task.id)),
    [['c'],['b'],['d','e','f'],['a']]);
  assert.deepEqual(columns[2].tasks.map(task => task.status),['blocked','failed','cancelled']);
  assert.deepEqual(columns[1].tasks[0].prerequisiteDetails.map(task => [task.id,task.status]),
    [['a','completed']]);
  assert.match(planBoard.planAnnouncement({planId:'feature',tasks},null),
    /1 not started, 1 in progress, 1 blocked, 1 failed, 1 cancelled, 1 completed/);
  const updated = planBoard.planAnnouncement({
    planId:'feature',
    tasks:tasks.map(task => task.id === 'c' ? {...task,status:'in_progress'} : task)
  },{planId:'feature',tasks});
  assert.match(updated,/Waiting status changed from Not started to In progress/);

  const html = planBoard.renderPlanBoardHtml('testnonce');
  assert.match(html,/default-src 'none'/);
  assert.match(html,/script-src 'nonce-testnonce'/);
  assert.match(html,/aria-live="polite"/);
  assert.match(html,/section\.tabIndex = 0/);
  assert.match(html,/textContent/);
  assert.doesNotMatch(html,/innerHTML/);
});

test('plan board polls only while visible, reports reader errors, and clears on detach', {timeout:3000}, async () => {
  assert.equal(typeof planBoard.PlanBoardProvider,'function');
  let visibilityListener;
  let messageListener;
  const sent = [];
  const view = {
    visible:false,
    webview:{
      options:null,
      html:'',
      async postMessage(message) {sent.push(message);return true;},
      onDidReceiveMessage(listener) {
        messageListener = listener;
        return {dispose() {}};
      }
    },
    onDidChangeVisibility(listener) {
      visibilityListener = listener;
      return {dispose() {}};
    }
  };
  const snapshot = {
    planId:'plan-one',
    updatedAt:'2026-11-24T12:00:00Z',
    tasks:[{id:'one',title:'Visible task',status:'not_started',prerequisites:[]}]
  };
  let calls = 0;
  const provider = new planBoard.PlanBoardProvider(localHost('C:\\project'), {
    intervalMs:60000,
    reader:async () => {
      calls++;
      if (calls === 1) return snapshot;
      if (calls === 3) return null;
      const error = Error('plan-snapshot-invalid');
      error.code = 'plan-snapshot-invalid';
      throw error;
    }
  });
  try {
    provider.resolveWebviewView(view);
    provider.setSession({root:'C:\\project',sessionId:'session-one'});
    assert.equal(calls,0,'Hidden views must not read activity snapshots');
    assert.equal(provider.state().mode,'loading');
    assert.deepEqual(view.webview.options,{enableScripts:true,localResourceRoots:[]});
    messageListener({type:'ready'});
    const ready = new Promise(resolve => provider.onDidChange(() => {
      if (provider.state().mode === 'ready') resolve();
    }));
    view.visible = true;
    visibilityListener();
    await ready;
    assert.equal(calls,1);
    assert.equal(provider.state().mode,'ready');
    assert.equal(provider.state().columns[0].tasks[0].title,'Visible task');
    assert.match(provider.state().announcement,/Plan plan-one available/);

    await provider.refresh();
    assert.equal(provider.state().mode,'unavailable');
    assert.equal(provider.state().code,'plan-snapshot-invalid');
    assert.equal(provider.state().columns,undefined);

    await provider.refresh();
    assert.equal(provider.state().mode,'no-plan');

    view.visible = false;
    visibilityListener();
    const callsWhenHidden = calls;
    await provider.refresh();
    assert.equal(calls,callsWhenHidden,'Hidden views must stop refreshing');

    provider.setSession(null);
    assert.deepEqual(provider.state(),{mode:'no-session'});
    assert.equal(provider.snapshot,null);
    assert.ok(sent.some(message => message.state?.mode === 'ready'));
    assert.ok(sent.some(message => message.state?.mode === 'no-session'));
  } finally {
    provider.dispose();
  }
});

test('unchanged polls keep the last announcement instead of reporting a false update', async () => {
  const view = {
    visible:true,
    webview:{options:null,html:'',async postMessage() {return true;},onDidReceiveMessage() {return {dispose() {}};}},
    onDidChangeVisibility() {return {dispose() {}};}
  };
  const first = {planId:'p',updatedAt:'2026-11-24T12:00:00Z',
    tasks:[{id:'a',title:'Task A',status:'not_started',prerequisites:[]}]};
  const moved = {planId:'p',updatedAt:'2026-11-24T12:05:00Z',
    tasks:[{id:'a',title:'Task A',status:'in_progress',prerequisites:[]}]};
  const reads = [first, structuredClone(first), moved, structuredClone(moved)];
  const provider = new planBoard.PlanBoardProvider(localHost('C:\\project'), {intervalMs:60000, reader:async () => reads.shift()});
  try {
    provider.resolveWebviewView(view);
    provider.session = {root:'C:\\project',sessionId:'s'};
    await provider.refresh();
    assert.match(provider.state().announcement,/Plan p available/);
    await provider.refresh();
    assert.match(provider.state().announcement,/Plan p available/);
    await provider.refresh();
    assert.match(provider.state().announcement,/Task A status changed from Not started to In progress/);
    await provider.refresh();
    assert.match(provider.state().announcement,/Task A status changed from Not started to In progress/);
  } finally {
    provider.dispose();
  }
});

test('late reads from a detached session cannot restore its board data', async () => {
  let releaseRead;
  const pendingRead = new Promise(resolve => {releaseRead = resolve;});
  const view = {
    visible:true,
    webview:{
      async postMessage() {return true;},
      onDidReceiveMessage() {return {dispose() {}};}
    },
    onDidChangeVisibility() {return {dispose() {}};}
  };
  const provider = new planBoard.PlanBoardProvider(localHost('C:\\project'), {reader:() => pendingRead});
  try {
    provider.resolveWebviewView(view);
    provider.setSession({root:'C:\\project',sessionId:'session-one'});
    provider.setSession(null);
    releaseRead({
      planId:'old-plan',
      updatedAt:'2026-11-24T12:00:00Z',
      tasks:[{id:'one',title:'Old session task',status:'completed',prerequisites:[]}]
    });

    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(provider.state(),{mode:'no-session'});
    assert.equal(provider.snapshot,null);
  } finally {
    provider.dispose();
  }
});

test('slow reads never overlap and a session switch cannot restore old content (AC-4, AC-10)', async t => {
  let release;
  const pending = new Promise(resolve => {release=resolve;});
  let calls=0;
  const view = {
    visible:false,
    webview:{async postMessage() {return true;},onDidReceiveMessage() {return {dispose(){}};}},
    onDidChangeVisibility() {return {dispose(){}};}
  };
  const provider = new planBoard.PlanBoardProvider(localHost('C:\\project'),{reader:async () => {
    calls++;
    if (calls===1) return pending;
    return null;
  }});
  t.after(() => provider.dispose());
  provider.resolveWebviewView(view);
  provider.setSession({root:'C:\\project',sessionId:'old-session'});
  view.visible=true;
  const first=provider.refresh();
  await Promise.all(Array.from({length:20},() => provider.refresh()));
  assert.equal(calls,1,'Slow filesystem work must skip overlapping polls');
  provider.setSession({root:'C:\\project',sessionId:'new-session'});
  release({planId:'old-plan',updatedAt:'2026-12-01T12:00:00Z',
    tasks:[{id:'old',title:'Old session content',status:'completed',prerequisites:[]}]});
  await first;
  assert.equal(provider.state().mode,'loading');
  assert.equal(provider.snapshot,null);
  await provider.refresh();
  assert.equal(provider.state().mode,'no-plan');
  assert.equal(calls,2);
});

test('webview renders accessible status groups, safe task text, and announced updates', () => {
  const html = planBoard.renderPlanBoardHtml('domtestnonce');
  const script = html.match(/<script nonce="[^"]+">([\s\S]*?)<\/script>/)?.[1];
  assert.ok(script);
  class Element {
    constructor(tagName) {
      this.tagName = tagName;
      this.children = [];
      this.attributes = {};
      this.className = '';
      this.id = '';
      this.tabIndex = -1;
      this.value = '';
    }
    appendChild(child) {this.children.push(child);return child;}
    replaceChildren(...children) {this.children = children;this.value = '';}
    setAttribute(name,value) {this.attributes[name] = String(value);}
    getAttribute(name) {return this.attributes[name] ?? null;}
    focus() {activeElement = this;}
    set textContent(value) {this.value = String(value);this.children = [];}
    get textContent() {return this.value + this.children.map(child => child.textContent).join('');}
  }
  let activeElement = null;
  const roots = {
    announcement:new Element('p'),
    columns:new Element('div'),
    repository:new Element('h1'),
    historyStatus:new Element('p'),
    historyList:new Element('ul'),
    historyDiagnostics:new Element('ul')
  };
  const listeners = {};
  let readyMessage;
  const document = {
    get activeElement() {return activeElement;},
    getElementById(id) {return roots[id];},
    createElement(tagName) {return new Element(tagName);}
  };
  const window = {
    addEventListener(name,listener) {listeners[name] = listener;}
  };
  vm.runInNewContext(script,{document,window,acquireVsCodeApi:() => ({
    postMessage(message) {readyMessage = message;}
  })});
  assert.equal(readyMessage.type,'ready');
  assert.deepEqual(Object.keys(readyMessage),['type']);
  const snapshot = {
    planId:'secure-plan',
    tasks:[
      {id:'a',title:'<img src=x onerror=alert(1)>',status:'completed',prerequisites:[]},
      {id:'b',title:'Current activity',status:'in_progress',prerequisites:['a']}
    ]
  };
  const state = {
    mode:'ready',
    sessionId:'session-a',
    planId:snapshot.planId,
    announcement:planBoard.planAnnouncement(snapshot),
    columns:planBoard.groupTasks(snapshot.tasks.map(task => ({
      ...task,detail:task.id === 'b'
        ? {mode:'ready',path:'docs/plan.md',line:5,digest:'a'.repeat(64)}
        : {mode:'unavailable',code:'task-detail-unassociated'}
    })))
  };
  listeners.message({data:{type:'state',state}});
  const sections = roots.columns.children;
  assert.equal(sections.length,4);
  assert.ok(sections.every(section => section.tagName === 'section' && section.tabIndex === 0));
  const cards = sections.flatMap(section => section.children[1].children
    .flatMap(item => item.children));
  assert.equal(cards.length,2);
  assert.ok(cards.every(card => card.tagName === 'article' && card.tabIndex === 0));
  const injectedTitle = cards.find(card => card.children[0].textContent.startsWith('<img'));
  const dependentCard = cards.find(card => card.children[0].textContent === 'Current activity');
  assert.match(injectedTitle.attributes['aria-label'],/Status: Completed/);
  assert.match(dependentCard.textContent,/Prerequisites:.*<img src=x onerror=alert\(1\)>: Completed/);
  assert.equal(injectedTitle.children[0].textContent,'<img src=x onerror=alert(1)>');
  assert.equal(injectedTitle.children.some(element => element.tagName === 'img'),false,
    'Untrusted title text must be represented by text nodes, not parsed markup');
  const disclosure = dependentCard.children.find(child => child.tagName === 'details');
  assert.ok(disclosure,'Every task exposes native keyboard-operable details');
  assert.match(disclosure.textContent,/Task ID: b/);
  assert.match(disclosure.textContent,/Session-reported/);
  const source = disclosure.children.find(child => child.tagName === 'button');
  assert.ok(source);
  source.onclick();
  assert.equal(readyMessage.type,'openTaskSource');
  assert.equal(readyMessage.id,'b');
  assert.equal(readyMessage.sessionId,'session-a');
  assert.equal(readyMessage.planId,'secure-plan');
  assert.equal(readyMessage.digest,'a'.repeat(64));
  assert.match(injectedTitle.textContent,/task-detail-unassociated/);
  assert.match(roots.announcement.textContent,/Plan secure-plan available/);

  const changed = {...snapshot,tasks:snapshot.tasks.map(task => task.id === 'b'
    ? {...task,status:'blocked'} : task)};
  dependentCard.focus();
  listeners.message({data:{type:'state',state:{
    ...state,
    announcement:planBoard.planAnnouncement(changed,snapshot),
    columns:planBoard.groupTasks(changed.tasks)
  }}});
  assert.notEqual(document.activeElement,dependentCard);
  assert.equal(document.activeElement.getAttribute('data-task-id'),'b');
  assert.equal(document.activeElement.getAttribute('data-column-id'),'blocked');
  assert.match(roots.announcement.textContent,/Current activity status changed from In progress to Blocked/);
  const refreshedCard = document.activeElement;
  const refreshedDetails = refreshedCard.children.find(child => child.tagName === 'details');
  refreshedDetails.open = true;
  refreshedDetails.ontoggle();
  refreshedDetails.children[0].focus();
  listeners.message({data:{type:'state',state:{
    ...state,announcement:'Refreshed current plan',
    columns:planBoard.groupTasks(changed.tasks)
  }}});
  assert.equal(document.activeElement.tagName,'summary',
    'Refresh restores focus to the task details action, not merely its card');
  assert.equal(document.activeElement.getAttribute('data-task-id'),'b');
  listeners.message({data:{type:'state',state:{mode:'loading'}}});
  assert.equal(roots.columns.children.length,0);
  assert.match(roots.announcement.textContent,/Loading the activity plan/);
  listeners.message({data:{type:'state',state:{mode:'unavailable',code:'plan-snapshot-invalid'}}});
  assert.equal(roots.columns.children.length,0);
  assert.equal(document.activeElement,roots.announcement);
  assert.match(roots.announcement.textContent,/unavailable \(plan-snapshot-invalid\)/);
  listeners.message({data:{type:'state',state:{mode:'no-session'}}});
  assert.match(roots.announcement.textContent,/No active SDLC session/);
  assert.match(html,/@media \(max-width: 720px\)/);
  assert.match(html,/\.column:focus-visible/);
  assert.match(html,/\.card:focus-visible/);
  listeners.message({data:{type:'state',state:{
    mode:'no-plan',repository:'my-repo',
    history:{mode:'ready',truncated:false,diagnostics:[],entries:[
      {id:'safe-id',title:'<script>not executable</script>',date:'2026-12-01',
        sources:[{path:'CHANGELOG.md',line:3}]}
    ]}
  }}});
  assert.equal(roots.repository.textContent,'my-repo');
  assert.match(roots.historyList.textContent,/<script>not executable<\/script>/);
  assert.match(roots.historyList.textContent,/CHANGELOG.md:3/);
  const sourceButton = roots.historyList.children[0].children.find(child => child.tagName === 'button');
  assert.ok(sourceButton,'A source action must be a keyboard-operable native button');
  sourceButton.onclick();
  assert.equal(readyMessage.type,'openSource');
  assert.equal(readyMessage.id,'safe-id');
  assert.equal(readyMessage.sourceIndex,0);
  listeners.message({data:{type:'state',state:{mode:'no-session'}}});
  assert.equal(roots.historyList.children.length,0,'Detach clears history as well as current tasks');
});

test('repository history survives missing or invalid plans and source actions recheck trust (AC-10, AC-11)', async t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(),'sdlc-board-history-'));
  t.after(() => fs.rmSync(root,{recursive:true,force:true}));
  fs.mkdirSync(path.join(root,'.git'));
  fs.writeFileSync(path.join(root,'README.md'),'## Completed\n- Delivered source navigation\n');
  const vscode = localHost(root);
  const opened = [], warnings = [];
  vscode.Uri = {file:file => ({fsPath:file,scheme:'file'})};
  vscode.Range = class {constructor(...positions) {this.positions=positions;}};
  vscode.workspace.openTextDocument = async uri => ({uri});
  vscode.window = {
    async showTextDocument(document,options) {opened.push({document,options});},
    showWarningMessage(message) {warnings.push(message);}
  };
  const view = {
    visible:false,
    webview:{options:null,html:'',async postMessage() {return true;},onDidReceiveMessage() {return {dispose(){}};}},
    onDidChangeVisibility() {return {dispose(){}};}
  };
  let invalidPlan = false;
  const provider = new planBoard.PlanBoardProvider(vscode,{reader:async () => {
    if (invalidPlan) throw Error('bad plan');
    return null;
  }});
  t.after(() => provider.dispose());
  provider.resolveWebviewView(view);
  provider.setSession({root,sessionId:'s'});
  view.visible = true;
  await provider.refresh();
  assert.equal(provider.state().mode,'no-plan');
  assert.equal(provider.state().history?.mode,'ready','History must be independent of current plan state');
  const entry = provider.state().history.entries[0];
  invalidPlan = true;
  await provider.refresh();
  assert.equal(provider.state().mode,'unavailable');
  assert.equal(provider.state().history.entries[0].id,entry.id);
  await provider.openSource(entry.id,0);
  assert.equal(opened[0].document.uri.fsPath,path.join(root,'README.md'));
  assert.deepEqual(opened[0].options.selection.positions,[1,0,1,0]);
  await provider.openSource('unknown-id',0);
  assert.equal(opened.length,1);
  fs.writeFileSync(path.join(root,'README.md'),'## Future\n- Not completed\n');
  await provider.openSource(entry.id,0);
  assert.equal(opened.length,1,'A changed source cannot be opened from stale history');
  vscode.workspace.isTrusted = false;
  await provider.openSource(entry.id,0);
  await provider.refresh();
  assert.equal(opened.length,1);
  assert.deepEqual(provider.state(),{mode:'unavailable',code:'workspace-untrusted'});
  assert.ok(warnings.length >= 2);
});

test('board and sidebar share one visible-session plan poller and clear detached state', async t => {
  let releaseRead;
  let calls = 0;
  let changes = 0;
  const pending = new Promise(resolve => {releaseRead=resolve;});
  const provider = new planBoard.PlanBoardProvider(localHost('C:\\project'),{
    intervalMs:60000,
    reader:async () => {
      calls++;
      return calls === 1 ? pending : {
        planId:'plan-two',updatedAt:'2026-12-06T17:00:00Z',
        tasks:[{id:'two',title:'Current session activity',status:'in_progress',prerequisites:[]}]
      };
    }
  });
  t.after(() => provider.dispose());

  assert.equal(typeof provider.setSidebarVisible,'function',
    'Sidebar visibility must participate in the board plan refresh lifecycle');
  assert.equal(typeof provider.onDidChange,'function',
    'The validated plan source must notify sidebar consumers');
  provider.onDidChange(() => {changes++;});
  provider.setSession({root:'C:\\project',sessionId:'session-one'});
  provider.setSidebarVisible(true);
  assert.ok(provider.timer,'A visible sidebar overview must refresh without an open board');
  await provider.refresh();
  assert.equal(calls,1,'A second consumer must not overlap the current plan read');

  const view = {
    visible:false,
    webview:{async postMessage() {return true;},onDidReceiveMessage() {return {dispose(){}};}},
    onDidChangeVisibility(listener) {this.visibilityListener=listener;return {dispose(){}};}
  };
  provider.resolveWebviewView(view);
  const sharedTimer = provider.timer;
  view.visible=true;
  view.visibilityListener();
  assert.equal(provider.timer,sharedTimer,'Opening the board must reuse the sidebar poller');
  provider.setSidebarVisible(false);
  assert.equal(provider.timer,sharedTimer,'Closing one consumer must not stop the other');
  view.visible=false;
  view.visibilityListener();
  assert.equal(provider.timer,null,'Polling stops when both consumers are hidden');

  provider.setSession(null,'workspace-untrusted');
  releaseRead({planId:'plan-one',updatedAt:'2026-12-06T17:00:00Z',
    tasks:[{id:'one',title:'Current session activity',status:'in_progress',prerequisites:[]}]});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(provider.snapshot,null,'A hidden stale request cannot restore detached content');
  assert.deepEqual(provider.state(),{mode:'unavailable',code:'workspace-untrusted'});
  assert.ok(changes >= 2,'Session changes must notify the overview');
});

test('a visible sidebar receives the latest validated session plan', async t => {
  const provider = new planBoard.PlanBoardProvider(localHost('C:\\project'),{
    intervalMs:60000,
    reader:async () => ({planId:'current-plan',updatedAt:'2026-12-06T17:00:00Z',
      tasks:[{id:'one',title:'Current activity',status:'blocked',prerequisites:[]}]})
  });
  t.after(() => provider.dispose());
  let resolveReady;
  const ready = new Promise(resolve => {resolveReady=resolve;});
  provider.onDidChange(() => {
    if (provider.sidebarState().mode === 'ready') resolveReady();
  });
  provider.setSession({root:'C:\\project',sessionId:'session-one'});
  provider.setSidebarVisible(true);
  await ready;
  assert.deepEqual(provider.sidebarState().tasks.map(task => [task.title,task.status]),
    [['Current activity','blocked']]);
});
