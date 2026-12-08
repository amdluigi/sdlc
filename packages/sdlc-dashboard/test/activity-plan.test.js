'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const fsPromises = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const modulePath = path.join(__dirname,'..','activity_plan.js');
const activityPlan = fs.existsSync(modulePath) ? require(modulePath) : {};
const ATTACH_HELPER = path.join(__dirname,'..','..','..','skills','sdlc','scripts','command_center_attach.py');
const PLAN_HELPER = path.join(__dirname,'..','..','..','skills','sdlc','scripts','command_center_plan.py');
const python = process.platform === 'win32' ? 'python' : 'python3';

function snapshot(overrides = {}) {
  return {
    schemaVersion:1,
    kind:'sdlc-command-center-plan',
    sessionId:'session-a',
    planId:'feature-work',
    updatedAt:'2026-11-24T17:35:00Z',
    tasks:[
      {id:'prepare-contract',title:'Prepare contract',status:'completed',prerequisites:[]},
      {id:'implement-board',title:'Implement board',status:'in_progress',prerequisites:['prepare-contract']},
      ...['not_started','blocked','failed','cancelled'].map((status,index) => ({
        id:`task-${index}`,title:`Task ${index}`,status,prerequisites:[]
      }))
    ],
    ...overrides
  };
}

function plain(value) {
  return JSON.parse(JSON.stringify(value));
}

test('activity plan reader validates session-bound, bounded snapshots and safe file reads', async () => {
  assert.equal(typeof activityPlan.parsePlanSnapshot,'function',
    'Missing strict activity plan snapshot reader');
  if (typeof activityPlan.parsePlanSnapshot !== 'function') return;

  const now = Date.parse('2026-11-24T17:36:00Z');
  const expected = snapshot();
  assert.deepEqual(plain(activityPlan.parsePlanSnapshot(JSON.stringify(expected),'session-a',now)),expected);
  assert.throws(() => activityPlan.parsePlanSnapshot(
    JSON.stringify(expected).replace('"schemaVersion":1','"schemaVersion":1,"schemaVersion":1'),
    'session-a',now
  ),/plan-snapshot-invalid/);
  assert.throws(() => activityPlan.parsePlanSnapshot(
    JSON.stringify(snapshot({sessionId:'session-b'})),'session-a',now
  ),/plan-session-mismatch/);
  assert.throws(() => activityPlan.parsePlanSnapshot(
    JSON.stringify({...snapshot(),prompt:'private content'}),'session-a',now
  ),/plan-snapshot-invalid/);
  assert.throws(() => activityPlan.parsePlanSnapshot(
    JSON.stringify(snapshot({updatedAt:'2026-11-23T00:00:00Z'})),'session-a',now
  ),/plan-snapshot-stale/);
  assert.throws(() => activityPlan.parsePlanSnapshot(
    JSON.stringify(snapshot({tasks:[{id:'a',title:'A',status:'not_started',prerequisites:['b']},
      {id:'b',title:'B',status:'not_started',prerequisites:['a']}]})),'session-a',now
  ),/plan-snapshot-invalid/);
  assert.throws(() => activityPlan.parsePlanSnapshot(
    ' '.repeat(512 * 1024 + 1),'session-a',now
  ),/plan-snapshot-invalid/);

  const root = fs.mkdtempSync(path.join(os.tmpdir(),'sdlc-plan-read-'));
  try {
    fs.mkdirSync(path.join(root,'.git'));
    assert.equal(await activityPlan.readPlanSnapshot(root,'session-a',now),null);
    const file = path.join(root,'.git','sdlc','command-center','plan.json');
    fs.mkdirSync(path.dirname(file),{recursive:true});
    fs.writeFileSync(file,JSON.stringify(expected));
    assert.deepEqual(plain(await activityPlan.readPlanSnapshot(root,'session-a',now)),expected);
    await assert.rejects(activityPlan.readPlanSnapshot(root,'session-b',now),/plan-session-mismatch/);
    const readFile = fsPromises.readFile;
    fsPromises.readFile = async () => {
      const error = Error('access denied');
      error.code = 'EACCES';
      throw error;
    };
    try {
      await assert.rejects(activityPlan.readPlanSnapshot(root,'session-a',now),/plan-snapshot-unreadable/);
    } finally {
      fsPromises.readFile = readFile;
    }
    fs.writeFileSync(file,'not json');
    await assert.rejects(activityPlan.readPlanSnapshot(root,'session-a',now),/plan-snapshot-invalid/);
    fs.writeFileSync(file,Buffer.from([0x7b,0xff,0x7d]));
    await assert.rejects(activityPlan.readPlanSnapshot(root,'session-a',now),/plan-snapshot-invalid/);
    const linkedDirectory = path.join(root,'linked-command-center');
    fs.mkdirSync(linkedDirectory);
    fs.writeFileSync(path.join(linkedDirectory,'plan.json'),JSON.stringify(expected));
    fs.rmSync(path.dirname(file),{recursive:true,force:true});
    fs.symlinkSync(linkedDirectory,path.dirname(file),'junction');
    await assert.rejects(activityPlan.readPlanSnapshot(root,'session-a',now),/plan-snapshot-invalid/);
  } finally {
    fs.rmSync(root,{recursive:true,force:true});
  }
});

test('skill publisher writes snapshots accepted by the dashboard reader', async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(),'sdlc-plan-integration-'));
  try {
    fs.mkdirSync(path.join(root,'.git'));
    execFileSync(python,[ATTACH_HELPER,'--project-root',root,'--session-id','session-a'],{
      encoding:'utf8'
    });
    const snapshot = {
      schemaVersion:1,
      kind:'sdlc-command-center-plan',
      sessionId:'session-a',
      planId:'integration-plan',
      updatedAt:new Date(Math.floor(Date.now() / 1000) * 1000).toISOString().replace('.000Z','Z'),
      tasks:[{id:'first-task',title:'First task',status:'in_progress',prerequisites:[]}]
    };
    const output = execFileSync(python,[PLAN_HELPER,'--project-root',root],{
      input:JSON.stringify(snapshot),
      encoding:'utf8'
    });
    assert.deepEqual(JSON.parse(output),{status:'published',taskCount:1});
    assert.deepEqual(plain(await activityPlan.readPlanSnapshot(root,'session-a')),snapshot);

    // Attaching a new session clears the prior session's plan so the board
    // renders an empty state instead of plan-session-mismatch.
    execFileSync(python,[ATTACH_HELPER,'--project-root',root,'--session-id','session-b'],{
      encoding:'utf8'
    });
    assert.equal(await activityPlan.readPlanSnapshot(root,'session-b'),null);
  } finally {
    fs.rmSync(root,{recursive:true,force:true});
  }
});
