'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {CommandCenterProvider} = require('../command_center');

class EventEmitter {
  constructor() {
    this.listeners = [];
    this.event = listener => {
      this.listeners.push(listener);
      return {dispose:() => {this.listeners = this.listeners.filter(item => item !== listener);}};
    };
  }
  fire(value) {this.listeners.forEach(listener => listener(value));}
  dispose() {}
}

const vscode = {
  EventEmitter,
  ThemeIcon:class {constructor(id) {this.id=id;}},
  TreeItem:class {
    constructor(label,collapsibleState) {this.label=label;this.collapsibleState=collapsibleState;}
  },
  TreeItemCollapsibleState:{None:0,Collapsed:1,Expanded:2}
};

function providerFor(planState, advanced = false) {
  const planEvents = new EventEmitter();
  const sessionPlan = {
    onDidChange:planEvents.event,
    sidebarState:() => planState
  };
  const liveEvents = new EventEmitter();
  const liveController = {selection:null};
  const provider = new CommandCenterProvider(
    vscode,'overview',liveController,{onDidChangeTreeData:liveEvents.event},sessionPlan
  );
  provider.setAdvanced?.(advanced);
  return {provider,sessionPlan,planEvents,liveController,liveEvents};
}

test('session overview shows all counts and a bounded prioritized list without manager authority', () => {
  const tasks = [
    {id:'running-a',title:'In progress first',status:'in_progress',prerequisites:[]},
    {id:'failed-a',title:'Failed first',status:'failed',prerequisites:[]},
    {id:'blocked-a',title:'Blocked work item with a title that exceeds forty characters',status:'blocked',prerequisites:[]},
    {id:'blocked-b',title:'Blocked second',status:'blocked',prerequisites:[]},
    {id:'running-b',title:'In progress second',status:'in_progress',prerequisites:[]},
    {id:'done',title:'Completed task',status:'completed',prerequisites:[]},
    {id:'todo',title:'Not started task',status:'not_started',prerequisites:[]},
    {id:'cancelled',title:'Cancelled task',status:'cancelled',prerequisites:[]}
  ];
  const {provider,liveController} = providerFor({mode:'ready',planId:'feature-work',
    tasks});
  const first = provider.getChildren();
  const labels = first.map(item => item.label);
  assert.ok(labels.includes('Session-reported: feature-work'));
  assert.equal(first[0].tooltip,'Session-reported plan: feature-work');
  assert.equal(first[0].accessibilityInformation.label,'Session-reported plan: feature-work');
  assert.ok(labels.includes('To do: 1 | Active: 2'));
  assert.ok(labels.includes('Blocked: 2 | Failed: 1'));
  assert.ok(labels.includes('Done: 1 | Cancelled: 1'));
  assert.equal(first[1].tooltip,'Not started: 1 | In progress: 2');
  assert.equal(first[3].tooltip,'Completed: 1 | Cancelled: 1');
  const active = first.filter(item => item.id.startsWith('command-center-session-task:'));
  assert.deepEqual(active.map(item => item.id),[
    'command-center-session-task:blocked-a',
    'command-center-session-task:blocked-b',
    'command-center-session-task:failed-a'
  ]);
  assert.equal(active[0].label.length,40);
  assert.match(active[0].tooltip,/Blocked work item with a title that exceeds forty characters/);
  assert.match(active[0].accessibilityInformation.label,/Blocked: Blocked work item with a title/);
  assert.ok(labels.some(label => /2 more active/i.test(label)));
  assert.ok(labels.includes('Open Repository Board'));
  assert.ok(labels.includes('Show Advanced SDLC Views'));

  liveController.selection = {snapshot:{binding:{executionId:'manager-one'}}};
  assert.deepEqual(provider.getChildren().map(item => item.label),labels,
    'Manager selection must not replace or relabel current session progress');
  provider.dispose();
});

test('session overview distinguishes loading, empty, missing and inaccessible states', () => {
  for (const [state,expected] of [
    [{mode:'no-session'},/No SDLC session attached/],
    [{mode:'loading'},/Loading the current session plan/],
    [{mode:'no-plan'},/No plan published for this session/],
    [{mode:'unavailable',code:'workspace-untrusted'},/Workspace trust is required/],
    [{mode:'unavailable',code:'plan-snapshot-stale'},/stale/i],
    [{mode:'unavailable',code:'plan-snapshot-invalid'},/invalid/i],
    [{mode:'unavailable',code:'plan-snapshot-unreadable'},/unreadable/i]
  ]) {
    const {provider} = providerFor(state);
    const rows = provider.getChildren();
    assert.match(rows.map(row => row.label).join('\n'),expected);
    assert.ok(rows.some(row => row.label === 'Open Repository Board'));
    assert.ok(rows.some(row => row.label === 'Show Advanced SDLC Views'));
    provider.dispose();
  }
});

test('overview exposes an accessible Advanced toggle without starting provider discovery', () => {
  const {provider,planEvents} = providerFor({mode:'no-session'});
  const before = provider.getChildren();
  assert.equal(before.at(-1).command.command,'sdlc.commandCenter.toggleAdvanced');
  provider.setAdvanced(true);
  const advanced = provider.getChildren();
  assert.equal(advanced.at(-1).label,'Hide Advanced SDLC Views');
  assert.match(advanced.at(-1).accessibilityInformation.label,/Hide Advanced/);
  assert.equal(advanced.at(-1).command.command,'sdlc.commandCenter.toggleAdvanced');
  provider.dispose();
  planEvents.dispose();
});

test('Advanced explains when data appears without clipping its navigation labels', () => {
  const {provider} = providerFor({mode:'ready',planId:'feature-work',tasks:[]},true);
  const tools = provider.getChildren().find(row => row.id === 'command-center-advanced-tools');
  assert.ok(tools.children.some(row => row.label === 'Session tracking: active'));
  assert.ok(tools.children.some(row => row.label === 'Manager: not selected'));
  const when = tools.children.find(row => row.label === 'When information appears');
  assert.ok(when);
  assert.match(when.children.find(row => row.label === 'Session progress').tooltip,
    /publish.*plan updates/i);
  assert.match(when.children.find(row => row.label === 'Managed execution').tooltip,
    /chat.*does not.*create/i);
  assert.match(when.children.find(row => row.label === 'Monitoring').tooltip,
    /explicit.*refresh/i);
  assert.equal(tools.children.find(row => row.label === 'Read setup guide')
    .command.command,'sdlc.commandCenter.openGuide');
  for (const row of [...tools.children,...when.children]) {
    assert.ok(row.label.length <= 30,row.label);
  }
  provider.dispose();
});
