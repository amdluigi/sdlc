'use strict';
const crypto = require('node:crypto');
const path = require('node:path');
const {readPlanSnapshot} = require('./activity_plan');
const {sameRoot} = require('./session_attach');
const {readRepositoryHistory,resolveHistorySource} = require('./repository_history');
const {readTaskDetails,resolveTaskDetail} = require('./task_details');

const PLAN_VIEW_ID = 'sdlc.commandCenter.planBoard';
const REFRESH_MS = 2000;
const COLUMNS = [
  {id:'not-started',title:'Not started',statuses:new Set(['not_started'])},
  {id:'in-progress',title:'In progress',statuses:new Set(['in_progress'])},
  {id:'blocked',title:'Blocked',statuses:new Set(['blocked','failed','cancelled'])},
  {id:'completed',title:'Completed',statuses:new Set(['completed'])}
];
const STATUS_LABELS = {
  not_started:'Not started',
  in_progress:'In progress',
  blocked:'Blocked',
  failed:'Failed',
  cancelled:'Cancelled',
  completed:'Completed'
};

function groupTasks(tasks) {
  if (!Array.isArray(tasks)) throw Error('plan-snapshot-invalid');
  const byId = new Map(tasks.map(task => [task.id,task]));
  const columns = COLUMNS.map(column => ({id:column.id,title:column.title,tasks:[]}));
  for (const task of tasks) {
    const index = COLUMNS.findIndex(column => column.statuses.has(task.status));
    if (index < 0) throw Error('plan-snapshot-invalid');
    columns[index].tasks.push({
      ...task,
      prerequisiteDetails:task.prerequisites.map(id => byId.get(id))
    });
  }
  return columns;
}

function samePlanContent(a, b) {
  return a.planId === b.planId && JSON.stringify(a.tasks) === JSON.stringify(b.tasks);
}

function planAnnouncement(snapshot, previous = null) {
  const counts = Object.fromEntries(Object.keys(STATUS_LABELS).map(status => [status,0]));
  for (const task of snapshot.tasks) counts[task.status]++;
  const summary = Object.entries(STATUS_LABELS)
    .map(([status,label]) => `${counts[status]} ${label.toLowerCase()}`)
    .join(', ');
  if (!previous) return `Plan ${snapshot.planId} available. ${snapshot.tasks.length} activities: ${summary}.`;

  const previousTasks = new Map(previous.tasks.map(task => [task.id,task]));
  const currentIds = new Set(snapshot.tasks.map(task => task.id));
  const changes = [];
  for (const task of snapshot.tasks) {
    const oldTask = previousTasks.get(task.id);
    if (!oldTask) changes.push(`Added ${task.title}, status ${STATUS_LABELS[task.status]}.`);
    else if (oldTask.status !== task.status) {
      changes.push(`${task.title} status changed from ${STATUS_LABELS[oldTask.status]} to ${STATUS_LABELS[task.status]}.`);
    }
  }
  for (const task of previous.tasks) {
    if (!currentIds.has(task.id)) changes.push(`Removed ${task.title}.`);
  }
  const detail = changes.length > 3
    ? `${changes.slice(0,3).join(' ')} ${changes.length - 3} more activity changes.`
    : changes.join(' ');
  return `Plan ${snapshot.planId} updated. ${detail} ${snapshot.tasks.length} activities: ${summary}.`;
}

function renderPlanBoardHtml(nonce) {
  if (typeof nonce !== 'string' || !/^[A-Za-z0-9]+$/.test(nonce)) {
    throw Error('plan-board-nonce-invalid');
  }
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SDLC repository board</title>
<style>
:root { color-scheme: light dark; font-family: var(--vscode-font-family); color: var(--vscode-foreground); }
body { margin: 0; padding: 20px; line-height: 1.5; background: var(--vscode-editor-background); }
h1 { margin: 0; font-size: 1.5rem; overflow-wrap: anywhere; }
.description { color: var(--vscode-descriptionForeground); }
h2 { font-size: 1.1rem; margin-top: 24px; }
#announcement { min-height: 1.5em; }
.columns { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.column { min-width: 0; padding: 8px; border: 1px solid var(--vscode-panel-border); border-radius: 4px; }
.column:focus-visible { outline: 2px solid var(--vscode-focusBorder); outline-offset: 2px; }
.column h3 { margin: 0 0 8px; font-size: 1rem; }
.column-count { font-weight: normal; }
.card-list { list-style: none; margin: 0; padding: 0; }
.card { margin: 0 0 8px; padding: 8px; border: 1px solid var(--vscode-descriptionForeground); border-radius: 4px; }
.card:focus-visible { outline: 2px solid var(--vscode-focusBorder); outline-offset: 2px; }
.card h4 { margin: 0 0 6px; font-size: .95rem; overflow-wrap: anywhere; }
.card p { margin: 4px 0; }
details { margin-top: 8px; overflow-wrap: anywhere; }
summary { color: var(--vscode-textLink-foreground); cursor: pointer; }
summary:focus-visible { outline: 2px solid var(--vscode-focusBorder); outline-offset: 2px; }
.prerequisites { margin: 4px 0 0; padding-left: 1.25rem; }
#historyList { list-style: none; padding: 0; }
#historyList li { border-top: 1px solid var(--vscode-panel-border); padding: 12px 0; overflow-wrap: anywhere; }
#historyList h3 { font-size: 1rem; margin: 0 0 4px; }
#historyList p { margin: 4px 0; }
button { font: inherit; color: var(--vscode-textLink-foreground); background: transparent;
  border: 1px solid var(--vscode-panel-border); border-radius: 3px; padding: 5px 8px;
  margin: 4px 8px 0 0; cursor: pointer; overflow-wrap: anywhere; max-width: 100%; text-align: left; }
button:hover { color: var(--vscode-textLink-activeForeground); }
button:focus-visible { outline: 2px solid var(--vscode-focusBorder); outline-offset: 2px; }
#historyDiagnostics { color: var(--vscode-descriptionForeground); overflow-wrap: anywhere; }
@media (min-width: 721px) and (max-width: 1100px) { .columns { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 720px) { .columns { grid-template-columns: minmax(0, 1fr); } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { scroll-behavior: auto !important; } }
</style>
</head>
<body>
<main aria-label="SDLC repository board">
  <h1 id="repository">SDLC repository board</h1>
  <p class="description">Current session progress and source-backed repository history. Read-only, not manager acceptance.</p>
  <h2>Current plan</h2>
  <p id="announcement" tabindex="-1" role="status" aria-live="polite">Waiting for an SDLC session.</p>
  <div id="columns" class="columns" role="group" aria-label="Plan activity status groups"></div>
  <section aria-labelledby="historyHeading">
    <h2 id="historyHeading">Recent completed work</h2>
    <p class="description">Documented outcomes, newest explicit dates first. Undated entries appear last.</p>
    <p id="historyStatus" tabindex="-1" role="status" aria-live="polite">No repository selected.</p>
    <ul id="historyDiagnostics" aria-label="Repository source diagnostics"></ul>
    <ul id="historyList" aria-label="Documented completed work"></ul>
  </section>
</main>
<script nonce="${nonce}">
(() => {
  const statusLabels = ${JSON.stringify(STATUS_LABELS)};
  const announcement = document.getElementById('announcement');
  const columnsRoot = document.getElementById('columns');
  const historyList = document.getElementById('historyList');
  const historyStatus = document.getElementById('historyStatus');
  const historyDiagnostics = document.getElementById('historyDiagnostics');
  let lastState = '';
  let lastHistory = '';
  let detailSession = '';
  const expandedDetails = new Set();

  function addText(parent, tag, text, className) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = text;
    parent.appendChild(element);
    return element;
  }

  function renderHistory(state) {
    const history = state.history || {mode:'no-repository',entries:[],diagnostics:[]};
    const signature = JSON.stringify([state.repository,history]);
    if (signature === lastHistory) return;
    lastHistory = signature;
    const activeId = document.activeElement?.getAttribute('data-history-id');
    const activeSource = document.activeElement?.getAttribute('data-source-index');
    document.getElementById('repository').textContent = state.repository || 'SDLC repository board';
    historyList.replaceChildren();
    historyDiagnostics.replaceChildren();
    historyStatus.textContent = history.mode === 'loading' ? 'Loading documented repository outcomes.'
      : history.mode === 'empty' ? 'No explicit completed outcomes found in supported local documents.'
      : history.mode === 'unavailable' ? 'Repository history unavailable. Check source diagnostics below.'
      : history.mode === 'ready' ? history.entries.length + ' documented outcomes.' +
        (history.truncated ? ' Showing the latest 50; additional outcomes are not displayed.' : '')
      : 'No repository selected.';
    for (const diagnostic of history.diagnostics || []) {
      addText(historyDiagnostics,'li',diagnostic.path + ': ' + diagnostic.code);
    }
    let restored = false;
    for (const entry of history.entries || []) {
      const item = document.createElement('li');
      addText(item,'h3',entry.title);
      addText(item,'p',entry.date || 'Date not documented','description');
      entry.sources.forEach((source,index) => {
        const button = addText(item,'button',source.path + ':' + source.line);
        button.type = 'button';
        button.setAttribute('aria-label','Open source ' + source.path + ', line ' + source.line + ' for ' + entry.title);
        button.setAttribute('data-history-id',entry.id);
        button.setAttribute('data-source-index',String(index));
        button.onclick = () => vscode.postMessage({type:'openSource',id:entry.id,sourceIndex:index});
        if (activeId === entry.id && activeSource === String(index)) {
          // Focus after insertion so keyboard users stay on the same source through refresh.
          item.restoreFocus = button;
        }
      });
      historyList.appendChild(item);
      if (item.restoreFocus) {item.restoreFocus.focus();restored=true;}
    }
    if (activeId && !restored) historyStatus.focus();
  }

  function render(state) {
    const signature = JSON.stringify(state);
    if (signature === lastState) return;
    lastState = signature;
    renderHistory(state);
    const activeElement = document.activeElement;
    const activeTaskId = activeElement?.getAttribute('data-task-id');
    const activeDetailAction = activeElement?.getAttribute('data-detail-action');
    const activeColumnId = activeElement?.getAttribute('data-column-id') ||
      (activeElement?.className === 'column' ? activeElement.id.replace(/^column-/,'') : null);
    columnsRoot.replaceChildren();
    const nextSession = JSON.stringify([state.sessionId,state.planId]);
    const sameSession = nextSession === detailSession;
    if (!sameSession) expandedDetails.clear();
    detailSession = nextSession;
    if (state.mode !== 'ready') {
      announcement.textContent = state.mode === 'unavailable'
        ? 'Activity plan unavailable (' + state.code + '). No plan details are displayed.'
        : state.mode === 'loading'
          ? 'Loading the activity plan for this SDLC session.'
        : state.mode === 'no-session'
          ? 'No active SDLC session is attached.'
          : 'No activity plan has been published for this SDLC session.';
      if (activeTaskId || activeColumnId) announcement.focus();
      return;
    }

    announcement.textContent = state.announcement;
    let focusTarget = null;
    for (const column of state.columns) {
      const section = document.createElement('section');
      section.className = 'column';
      section.id = 'column-' + column.id;
      section.tabIndex = 0;
      section.setAttribute('aria-labelledby','heading-' + column.id);
      const heading = document.createElement('h3');
      heading.id = 'heading-' + column.id;
      addText(heading,'span',column.title);
      addText(heading,'span',' (' + column.tasks.length + ')','column-count');
      section.appendChild(heading);
      const list = document.createElement('ul');
      list.className = 'card-list';
      list.setAttribute('aria-label',column.title + ' activities');
      if (!column.tasks.length) addText(list,'li','No activities in this status.');
      for (const task of column.tasks) {
        const item = document.createElement('li');
        const card = document.createElement('article');
        card.className = 'card';
        card.tabIndex = 0;
        card.setAttribute('data-task-id',task.id);
        card.setAttribute('data-column-id',column.id);
        card.setAttribute('aria-label','Activity ' + task.title + '. Status: ' +
          statusLabels[task.status] + '.');
        addText(card,'h4',task.title);
        addText(card,'p','Status: ' + statusLabels[task.status]);
        const prerequisites = document.createElement('div');
        addText(prerequisites,'p','Prerequisites:');
        if (!task.prerequisiteDetails.length) {
          addText(prerequisites,'p','None');
        } else {
          const dependencyList = document.createElement('ul');
          dependencyList.className = 'prerequisites';
          dependencyList.setAttribute('aria-label','Prerequisite states');
          for (const dependency of task.prerequisiteDetails) {
            addText(dependencyList,'li',dependency.title + ': ' + statusLabels[dependency.status]);
          }
          prerequisites.appendChild(dependencyList);
        }
        card.appendChild(prerequisites);
        const disclosure = document.createElement('details');
        disclosure.open = expandedDetails.has(task.id);
        disclosure.ontoggle = () => {
          if (detailSession !== nextSession) return;
          if (disclosure.open) expandedDetails.add(task.id);
          else expandedDetails.delete(task.id);
        };
        const summary = addText(disclosure,'summary','View task details');
        summary.setAttribute('aria-label','View task details for ' + task.title);
        summary.setAttribute('data-task-id',task.id);
        summary.setAttribute('data-column-id',column.id);
        summary.setAttribute('data-detail-action','summary');
        addText(disclosure,'p','Task ID: ' + task.id);
        addText(disclosure,'p','Session-reported status: ' + statusLabels[task.status] +
          '. Not independent manager acceptance.');
        const detail = task.detail || {mode:'unavailable',code:'task-detail-unassociated'};
        let sourceButton;
        if (detail.mode === 'ready') {
          sourceButton = addText(disclosure,'button','Open task source: ' + detail.path + ':' + detail.line);
          sourceButton.type = 'button';
          sourceButton.setAttribute('aria-label','Open task source for ' + task.title +
            ', ' + detail.path + ', line ' + detail.line);
          sourceButton.setAttribute('data-task-id',task.id);
          sourceButton.setAttribute('data-column-id',column.id);
          sourceButton.setAttribute('data-detail-action','source');
          sourceButton.onclick = () => vscode.postMessage({
            type:'openTaskSource',id:task.id,sessionId:state.sessionId,
            planId:state.planId,digest:detail.digest
          });
        } else {
          addText(disclosure,'p','Additional source details unavailable (' + detail.code + ').');
        }
        card.appendChild(disclosure);
        if (sameSession && activeTaskId === task.id) {
          focusTarget = activeDetailAction === 'source' ? sourceButton || summary
            : activeDetailAction === 'summary' ? summary : card;
        }
        item.appendChild(card);
        list.appendChild(item);
      }
      section.appendChild(list);
      columnsRoot.appendChild(section);
    }
    if (focusTarget) {focusTarget.focus();return;}
    if (activeTaskId) {
      announcement.focus();
      return;
    }
    if (activeColumnId) {
      for (const section of columnsRoot.children) {
        if (section.id === 'column-' + activeColumnId) {
          section.focus();
          break;
        }
      }
    }
  }

  window.addEventListener('message', event => {
    const message = event.data;
    if (message && message.type === 'state' && Object.keys(message).length === 2 &&
        message.state && typeof message.state.mode === 'string') render(message.state);
  });
  const vscode = acquireVsCodeApi();
  vscode.postMessage({type:'ready'});
})();
</script>
</body>
</html>`;
}

class PlanBoardProvider {
  constructor(vscode, {reader = readPlanSnapshot, intervalMs = REFRESH_MS} = {}) {
    this.vscode = vscode;
    this.reader = reader;
    this.intervalMs = intervalMs;
    this.session = null;
    this.snapshot = null;
    this.announcement = null;
    this.loading = false;
    this.errorCode = null;
    this.history = {mode:'loading',entries:[],diagnostics:[],truncated:false};
    this.details = {};
    this.view = null;
    this.timer = null;
    this.inFlight = false;
    this.sidebarVisible = false;
    this.detachedCode = null;
    this.generation = 0;
    this.disposables = [];
    this.emitter = new vscode.EventEmitter();
    this.onDidChange = this.emitter.event;
  }

  allowed() {
    return Boolean(this.session && this.vscode.workspace?.isTrusted &&
      (this.vscode.workspace.workspaceFolders || []).some(folder =>
        folder.uri.scheme === 'file' && sameRoot(folder.uri.fsPath,this.session.root)));
  }

  open() {
    if (!this.allowed()) {
      this.vscode.window.showWarningMessage('Select a trusted local workspace for the SDLC board.');
      return;
    }
    if (this.view) {
      this.view.title = `SDLC: ${path.basename(this.session.root)}`;
      this.view.reveal(this.vscode.ViewColumn.Active,false);
      return;
    }
    const panel = this.vscode.window.createWebviewPanel(
      PLAN_VIEW_ID,`SDLC: ${path.basename(this.session.root)}`,
      this.vscode.ViewColumn.Active,{enableScripts:true,localResourceRoots:[]}
    );
    this.resolveWebviewView(panel);
    this.disposables.push(panel.onDidDispose(() => {
      this.generation++;
      this.view = null;
      this.syncPolling();
      for (const disposable of this.disposables.splice(0)) disposable.dispose();
    }));
  }

  resolveWebviewView(view) {
    this.view = view;
    view.webview.options = {enableScripts:true,localResourceRoots:[]};
    view.webview.html = renderPlanBoardHtml(crypto.randomBytes(16).toString('hex'));
    const onVisibility = view.onDidChangeViewState
      ? listener => view.onDidChangeViewState(listener)
      : listener => view.onDidChangeVisibility(listener);
    this.disposables.push(onVisibility(() => {
      this.syncPolling();
    }));
    this.disposables.push(view.webview.onDidReceiveMessage(message => {
      if (message && message.type === 'ready' && Object.keys(message).length === 1) {
        void this.postState();
      } else if (message && message.type === 'openSource' && Object.keys(message).length === 3 &&
          typeof message.id === 'string' && Number.isInteger(message.sourceIndex)) {
        void this.openSource(message.id,message.sourceIndex);
      } else if (message && message.type === 'openTaskSource' &&
          Object.keys(message).length === 5 && typeof message.id === 'string' &&
          typeof message.sessionId === 'string' && typeof message.planId === 'string' &&
          typeof message.digest === 'string') {
        void this.openTaskSource(message.id,message);
      }
    }));
    if (view.visible) this.startPolling();
  }

  setSession(session, detachedCode = null) {
    const next = session ? {root:session.root,sessionId:session.sessionId} : null;
    if (this.session && next && sameRoot(this.session.root,next.root) &&
        this.session.sessionId === next.sessionId) return;
    if (!this.session && !next && this.detachedCode === detachedCode) return;
    this.generation++;
    this.session = next;
    this.detachedCode = next ? null : detachedCode;
    if (this.view && next) this.view.title = `SDLC: ${path.basename(next.root)}`;
    this.snapshot = null;
    this.announcement = null;
    this.loading = Boolean(next);
    this.errorCode = null;
    this.history = {mode:'loading',entries:[],diagnostics:[],truncated:false};
    this.details = {};
    this.syncPolling();
    this.emitter.fire(undefined);
    void this.postState();
  }

  state() {
    if (!this.session) return this.detachedCode
      ? {mode:'unavailable',code:this.detachedCode}
      : {mode:'no-session'};
    return {...this.planState(),repository:path.basename(this.session.root),history:this.history};
  }

  sidebarState() {
    const state = this.planState();
    if (state.mode !== 'ready') return state;
    return {
      mode:'ready',
      planId:state.planId,
      updatedAt:state.updatedAt,
      tasks:this.snapshot.tasks
    };
  }

  planState() {
    if (!this.session) return this.detachedCode
      ? {mode:'unavailable',code:this.detachedCode}
      : {mode:'no-session'};
    if (this.errorCode) return {mode:'unavailable',code:this.errorCode};
    if (this.loading) return {mode:'loading'};
    if (!this.session.sessionId) return {mode:'no-session'};
    if (!this.snapshot) return {mode:'no-plan'};
    return {
      mode:'ready',
      sessionId:this.session.sessionId,
      planId:this.snapshot.planId,
      updatedAt:this.snapshot.updatedAt,
      announcement:this.announcement || planAnnouncement(this.snapshot),
      columns:groupTasks(this.snapshot.tasks.map(task => ({
        ...task,detail:this.details[task.id] || {mode:'unavailable',code:'task-detail-unassociated'}
      })))
    };
  }

  async openTaskSource(id, binding = null) {
    if (!this.allowed() || !this.snapshot || this.details[id]?.mode !== 'ready' ||
        (binding && (binding.sessionId !== this.session.sessionId ||
          binding.planId !== this.snapshot.planId || binding.digest !== this.details[id].digest))) {
      this.vscode.window.showWarningMessage('SDLC task source unavailable (task-detail-selection-invalid).');
      return;
    }
    const generation = this.generation;
    const snapshot = this.snapshot;
    const expected = JSON.stringify(this.details[id]);
    try {
      const source = await resolveTaskDetail(this.session.root,snapshot,id);
      if (generation !== this.generation || !this.allowed()) return;
      if (JSON.stringify(this.details[id]) !== expected ||
          this.details[id].digest !== source.digest || this.details[id].path !== source.path ||
          this.details[id].line !== source.line ||
          this.snapshot.planId !== snapshot.planId ||
          !this.snapshot.tasks.some(task => task.id === id)) {
        throw Error('task-detail-selection-changed');
      }
      const document = await this.vscode.workspace.openTextDocument(this.vscode.Uri.file(source.file));
      if (generation !== this.generation || !this.allowed()) return;
      const current = await resolveTaskDetail(this.session.root,this.snapshot,id);
      if (generation !== this.generation || !this.allowed()) return;
      if (current.path !== source.path || current.line !== source.line || current.digest !== source.digest) {
        throw Error('task-detail-selection-changed');
      }
      const text = document.getText().replace(/^\uFEFF/,'');
      if (document.uri.scheme !== 'file' || !sameRoot(document.uri.fsPath,source.file) ||
          crypto.createHash('sha256').update(text,'utf8').digest('hex') !== source.digest) {
        throw Error('task-detail-editor-changed');
      }
      await this.vscode.window.showTextDocument(document,{
        preview:true,selection:new this.vscode.Range(source.line-1,0,source.line-1,0)
      });
    } catch (error) {
      const code = error.code?.startsWith('task-detail-') ? error.code
        : error.message?.startsWith('task-detail-') ? error.message : 'task-detail-source-unreadable';
      this.vscode.window.showWarningMessage('SDLC task source unavailable (' + code + ').');
    }
  }

  async openSource(id, sourceIndex) {
    const entry = this.history.entries.find(item => item.id === id);
    if (!entry || !this.allowed()) {
      this.vscode.window.showWarningMessage('SDLC history source unavailable (history-source-invalid).');
      return;
    }
    const generation = this.generation;
    const root = this.session.root;
    try {
      const target = await resolveHistorySource(root,entry,sourceIndex);
      if (generation !== this.generation || !this.allowed()) return;
      const document = await this.vscode.workspace.openTextDocument(this.vscode.Uri.file(target.file));
      if (generation !== this.generation || !this.allowed()) return;
      await this.vscode.window.showTextDocument(document,{
        preview:true,selection:new this.vscode.Range(target.line-1,0,target.line-1,0)
      });
    } catch (error) {
      const code = error?.code?.startsWith('history-') ? error.code : 'history-source-unreadable';
      this.vscode.window.showWarningMessage(`SDLC history source unavailable (${code}).`);
    }
  }

  async postState() {
    const view = this.view;
    if (!view) return;
    try {
      await view.webview.postMessage({type:'state',state:this.state()});
    } catch {
      this.errorCode = 'plan-board-delivery-failed';
      console.error('SDLC Plan Board could not deliver state to its webview.');
    }
  }

  startPolling() {
    if (!this.session || !this.isVisible() || this.timer) return;
    void this.refresh();
    this.timer = setInterval(() => {void this.refresh();},this.intervalMs);
  }

  setSidebarVisible(visible) {
    this.sidebarVisible = Boolean(visible);
    this.syncPolling();
  }

  isVisible() {
    return Boolean(this.sidebarVisible || this.view?.visible);
  }

  syncPolling() {
    if (this.session && this.isVisible()) this.startPolling();
    else this.stopPolling();
  }

  stopPolling() {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }

  async refresh() {
    if (!this.session || this.inFlight || !this.isVisible()) return;
    if (!this.allowed()) {
      this.setSession(null,this.vscode.workspace?.isTrusted
        ? 'workspace-unavailable' : 'workspace-untrusted');
      return;
    }
    const generation = this.generation;
    const {root,sessionId} = this.session;
    this.inFlight = true;
    try {
      const [plan,history] = await Promise.allSettled([
        sessionId ? this.reader(root,sessionId) : Promise.resolve(null),
        readRepositoryHistory(root)
      ]);
      if (generation !== this.generation) return;
      if (!this.allowed()) {this.setSession(null);return;}
      this.history = history.status === 'fulfilled' ? history.value : {
        mode:'unavailable',entries:[],truncated:false,
        diagnostics:[{path:'Repository',code:history.reason?.code || 'history-source-unreadable'}]
      };
      if (plan.status === 'rejected') throw plan.reason;
      const nextDetails = plan.value && this.view?.visible
        ? await readTaskDetails(root,plan.value) : {};
      if (generation !== this.generation) return;
      if (!this.allowed()) {
        this.setSession(null,this.vscode.workspace?.isTrusted
          ? 'workspace-unavailable' : 'workspace-untrusted');
        return;
      }
      if (!plan.value) this.announcement = null;
      else if (!this.snapshot || !samePlanContent(plan.value,this.snapshot)) {
        this.announcement = planAnnouncement(plan.value,this.snapshot);
      }
      this.snapshot = plan.value;
      this.details = nextDetails;
      this.loading = false;
      this.errorCode = null;
    } catch (error) {
      if (generation !== this.generation) return;
      this.snapshot = null;
      this.details = {};
      this.announcement = null;
      this.loading = false;
      this.errorCode = typeof error?.code === 'string'
        ? error.code : 'plan-snapshot-read-failed';
    } finally {
      this.inFlight = false;
    }
    this.emitter.fire(undefined);
    await this.postState();
  }

  dispose() {
    this.stopPolling();
    this.generation++;
    this.session = null;
    this.snapshot = null;
    this.details = {};
    this.announcement = null;
    this.loading = false;
    this.errorCode = null;
    this.sidebarVisible = false;
    const view = this.view;
    for (const disposable of this.disposables.splice(0)) disposable.dispose();
    this.view = null;
    view?.dispose?.();
    this.emitter.dispose();
  }
}

module.exports = {
  PLAN_VIEW_ID, REFRESH_MS, groupTasks, planAnnouncement, renderPlanBoardHtml, PlanBoardProvider
};
