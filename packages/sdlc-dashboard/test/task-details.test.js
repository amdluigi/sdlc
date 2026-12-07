'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const file = path.join(__dirname,'..','task_details.js');
const details = fs.existsSync(file) ? require(file) : {};

test('explicit task sources resolve only current unique confined Markdown entries', async t => {
  assert.equal(typeof details.publishTaskDetails,'function','Missing explicit detail publisher');
  const root = fs.mkdtempSync(path.join(os.tmpdir(),'sdlc-task-detail-'));
  t.after(() => fs.rmSync(root,{recursive:true,force:true}));
  fs.mkdirSync(path.join(root,'.git','sdlc','command-center'),{recursive:true});
  fs.mkdirSync(path.join(root,'docs'));
  const now = new Date().toISOString().replace(/\.\d{3}Z$/,'Z');
  const snapshot = {schemaVersion:1,kind:'sdlc-command-center-plan',sessionId:'session-one',
    planId:'current-plan',updatedAt:now,tasks:[
      {id:'task-one',title:'Implement flow',status:'in_progress',prerequisites:[]},
      {id:'task-two',title:'Verify flow',status:'not_started',prerequisites:['task-one']}
    ]};
  fs.writeFileSync(path.join(root,'.git','sdlc','command-center','plan.json'),JSON.stringify(snapshot));
  fs.writeFileSync(path.join(root,'.git','sdlc','command-center','attach.json'),JSON.stringify({
    schemaVersion:1,kind:'sdlc-command-center-attach',sessionId:'session-one',
    requestId:'a'.repeat(32),createdAt:now
  }));
  const source = path.join(root,'docs','plan.md');
  fs.writeFileSync(source,'# Plan\n\n| task-one | This is a pipe-prefixed note, not a table |\n');
  await assert.rejects(details.publishTaskDetails(root,'docs/plan.md'),/task-detail-source-unmatched/);
  fs.writeFileSync(source,'| Task | Details |\n|---|---|\n| task-two | Actual table |\n\n| task-one | Note after the table |\n');
  await details.publishTaskDetails(root,'docs/plan.md');
  assert.equal((await details.readTaskDetails(root,snapshot))['task-one'].code,'task-detail-unassociated');
  fs.writeFileSync(source,'```md\n| Task | Details |\n|---|---|\n| task-one | Example only |\n```\n');
  await assert.rejects(details.publishTaskDetails(root,'docs/plan.md'),/task-detail-source-unmatched/);
  fs.writeFileSync(source,'# Plan\n\n| Task | Details |\n|---|---|\n| task-one | Implement the approved flow |\n');
  await details.publishTaskDetails(root,'docs/plan.md');
  const ready = await details.readTaskDetails(root,snapshot);
  assert.equal(ready['task-one'].mode,'ready');
  assert.equal(ready['task-one'].path,'docs/plan.md');
  assert.equal(ready['task-one'].line,5);
  assert.equal(ready['task-two'].code,'task-detail-unassociated');
  assert.equal((await details.resolveTaskDetail(root,snapshot,'task-one')).file,source);
  const {PlanBoardProvider} = require('../plan_board');
  const opened = [], warnings = [];
  let beforeDocument = async () => {};
  let editorText = null;
  const vscode = {
    EventEmitter:class {
      constructor() {this.listeners=[];this.event=fn => {this.listeners.push(fn);return {dispose(){}};};}
      fire() {this.listeners.forEach(fn => fn());}
      dispose() {}
    },
    workspace:{isTrusted:true,workspaceFolders:[{uri:{scheme:'file',fsPath:root}}],
      async openTextDocument(uri) {
        await beforeDocument();
        return {uri,getText:() => editorText ?? fs.readFileSync(uri.fsPath,'utf8')};
      }},
    Uri:{file:fsPath => ({fsPath,scheme:'file'})},
    Range:class {constructor(...positions) {this.positions=positions;}},
    window:{
      async showTextDocument(document,options) {opened.push({document,options});},
      showWarningMessage(message) {warnings.push(message);}
    }
  };
  const provider = new PlanBoardProvider(vscode,{reader:async () => snapshot});
  t.after(() => provider.dispose());
  provider.view = {visible:true,webview:{async postMessage() {return true;}}};
  const planReady = new Promise(resolve => provider.onDidChange(() => {
    if (provider.state().mode === 'ready') resolve();
  }));
  provider.setSession({root,sessionId:'session-one'});
  await planReady;
  await provider.openTaskSource('task-one');
  assert.equal(opened[0].document.uri.fsPath,source);
  assert.deepEqual(opened[0].options.selection.positions,[4,0,4,0]);
  await provider.openTaskSource('task-one',{
    sessionId:'obsolete-session',planId:snapshot.planId,digest:ready['task-one'].digest
  });
  assert.equal(opened.length,1,'An obsolete card message cannot navigate from a new session');
  assert.match(warnings.at(-1),/task-detail-selection-invalid/);
  editorText = 'Unsaved editor text that does not match the source\n';
  await provider.openTaskSource('task-one');
  assert.equal(opened.length,1,'Unsaved editor changes cannot be presented as matching source details');
  assert.match(warnings.at(-1),/task-detail-editor-changed/);
  editorText = null;
  beforeDocument = async () => {vscode.workspace.isTrusted=false;};
  await provider.openTaskSource('task-one');
  assert.equal(opened.length,1,'Trust loss during document loading must prevent navigation');
  vscode.workspace.isTrusted=true;
  beforeDocument = async () => {provider.setSession(null);};
  await provider.openTaskSource('task-one');
  assert.equal(opened.length,1,'Detach during document loading must prevent navigation');
  const otherSession = {...snapshot,sessionId:'another-session'};
  assert.equal((await details.readTaskDetails(root,otherSession))['task-one'].code,
    'task-detail-session-mismatch');
  fs.appendFileSync(source,'\nChanged source\n');
  assert.equal((await details.readTaskDetails(root,snapshot))['task-one'].code,
    'task-detail-source-changed');
  await assert.rejects(details.resolveTaskDetail(root,snapshot,'task-one'),
    /task-detail-source-changed/);
  await details.publishTaskDetails(root,'docs/plan.md');
  fs.writeFileSync(source,'| Task | Details |\n|---|---|\n| task-one | First row |\n| task-one | Ambiguous row |\n');
  await assert.rejects(details.publishTaskDetails(root,'docs/plan.md'),/task-detail-source-ambiguous/);
  fs.unlinkSync(source);
  assert.equal((await details.readTaskDetails(root,snapshot))['task-one'].code,
    'task-detail-source-missing');
  await assert.rejects(details.publishTaskDetails(root,'../escape.md'),/task-detail-source-invalid/);
});

test('malformed associations and symlinked sources fail closed', async t => {
  assert.equal(typeof details.readTaskDetails,'function');
  const root = fs.mkdtempSync(path.join(os.tmpdir(),'sdlc-task-detail-invalid-'));
  t.after(() => fs.rmSync(root,{recursive:true,force:true}));
  fs.mkdirSync(path.join(root,'.git','sdlc','command-center'),{recursive:true});
  const snapshot = {sessionId:'s',planId:'p',tasks:[{id:'a'}]};
  const sidecar = path.join(root,'.git','sdlc','command-center','task-details.json');
  assert.equal((await details.readTaskDetails(root,snapshot)).a.code,'task-detail-unassociated');
  fs.writeFileSync(sidecar,'{');
  assert.equal((await details.readTaskDetails(root,snapshot)).a.code,'task-detail-associations-invalid');
  const content = '| a | Task details |\n';
  const outsideDirectory = path.join(root,'outside');
  fs.mkdirSync(outsideDirectory);
  const outside = path.join(outsideDirectory,'plan.md');
  fs.writeFileSync(outside,content);
  fs.symlinkSync(outsideDirectory,path.join(root,'docs'),
    process.platform === 'win32' ? 'junction' : 'dir');
  const association = {schemaVersion:1,kind:'sdlc-command-center-task-details',
    sessionId:'s',planId:'p',updatedAt:new Date().toISOString().replace(/\.\d{3}Z$/,'Z'),
    sources:[{taskId:'a',path:'docs/plan.md',line:1,
      digest:crypto.createHash('sha256').update(content).digest('hex')}]};
  fs.writeFileSync(sidecar,JSON.stringify(association));
  assert.equal((await details.readTaskDetails(root,snapshot)).a.code,'task-detail-source-linked');
  association.sources[0].path='../outside.md';
  fs.writeFileSync(sidecar,JSON.stringify(association));
  assert.equal((await details.readTaskDetails(root,snapshot)).a.code,'task-detail-associations-invalid');
});
