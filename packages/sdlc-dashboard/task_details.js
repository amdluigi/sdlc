'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');
const crypto = require('node:crypto');
const {parseArgs} = require('node:util');
const {strictJSON} = require('./snapshot');
const {readPlanSnapshot,MAX_AGE_MS} = require('./activity_plan');
const {readAttachRequest,parseAttachRequest} = require('./session_attach');
const {readConfinedText} = require('./repository_history');

const SIDECAR = '.git/sdlc/command-center/task-details.json';
const KIND = 'sdlc-command-center-task-details';
const hash = text => crypto.createHash('sha256').update(text,'utf8').digest('hex');
const exact = (value,fields) => value && typeof value === 'object' && !Array.isArray(value) &&
  Object.keys(value).length === fields.length && fields.every(field => Object.hasOwn(value,field));
const validPath = value => typeof value === 'string' && value.length <= 512 &&
  /\.md$/i.test(value) && value.split('/').every(part =>
    part && part !== '.' && part !== '..' && !/[\\:\x00-\x1f]/.test(part));

class DetailError extends Error {
  constructor(code) {super(code);this.code=code;}
}
function fail(code) {throw new DetailError(code);}
async function read(root,relative) {
  try {return await readConfinedText(root,relative);}
  catch (error) {
    fail(error.code?.startsWith('history-source-')
      ? error.code.replace('history-source-','task-detail-source-') : 'task-detail-source-unreadable');
  }
}
function taskRows(text,id) {
  let fence = null;
  let header = null;
  let columns = null;
  const rows = [];
  for (const [index,line] of text.split(/\r?\n/).entries()) {
    const marker = line.match(/^\s{0,3}(`{3,}|~{3,})/);
    if (marker) {
      if (!fence) fence = marker[1];
      else if (marker[1][0] === fence[0] && marker[1].length >= fence.length) fence = null;
      header = null;
      columns = null;
      continue;
    }
    if (fence) continue;
    if (!line.startsWith('|')) {
      header = null;
      columns = null;
      continue;
    }
    const cells = line.split('|').slice(1).map(cell => cell.trim());
    if (cells.at(-1) === '') cells.pop();
    if (cells.length >= 2 && cells.every(cell => /^:?-{3,}:?$/.test(cell)) &&
        header?.length === cells.length) {
      columns = cells.length;
    } else if (columns !== null) {
      if (cells.length === columns && cells[0] === id) rows.push(index+1);
    }
    header = cells;
  }
  return rows;
}
function validate(value,snapshot) {
  if (!exact(value,['schemaVersion','kind','sessionId','planId','updatedAt','sources']) ||
      value.schemaVersion !== 1 || value.kind !== KIND ||
      typeof value.updatedAt !== 'string' ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(value.updatedAt) ||
      !Number.isFinite(Date.parse(value.updatedAt)) ||
      new Date(value.updatedAt).toISOString().replace('.000Z','Z') !== value.updatedAt ||
      !Array.isArray(value.sources) || value.sources.length > 256) {
    fail('task-detail-associations-invalid');
  }
  if (value.sessionId !== snapshot.sessionId || value.planId !== snapshot.planId) {
    fail('task-detail-session-mismatch');
  }
  const age = Date.now()-Date.parse(value.updatedAt);
  if (age > MAX_AGE_MS || age < -5*60*1000) fail('task-detail-associations-stale');
  const ids = new Set();
  const paths = new Set();
  for (const source of value.sources) {
    if (!exact(source,['taskId','path','line','digest']) ||
        !snapshot.tasks.some(task => task.id === source.taskId) || ids.has(source.taskId) ||
        !validPath(source.path) || !Number.isInteger(source.line) ||
        source.line < 1 || source.line > 262144 ||
        typeof source.digest !== 'string' || !/^[0-9a-f]{64}$/.test(source.digest)) {
      fail('task-detail-associations-invalid');
    }
    ids.add(source.taskId);
    paths.add(source.path);
  }
  if (paths.size > 16) fail('task-detail-associations-invalid');
  return value;
}
async function associations(root,snapshot) {
  const text = await read(root,SIDECAR);
  if (text === null) return null;
  let value;
  try {value = strictJSON(text);} catch {fail('task-detail-associations-invalid');}
  return validate(value,snapshot);
}
function unavailable(code) {return {mode:'unavailable',code};}
async function readTaskDetails(root,snapshot) {
  const result = Object.fromEntries(snapshot.tasks.map(task =>
    [task.id,unavailable('task-detail-unassociated')]));
  let value;
  try {value = await associations(root,snapshot);}
  catch (error) {
    for (const id of Object.keys(result)) result[id] = unavailable(error.code || 'task-detail-source-unreadable');
    return result;
  }
  if (!value) return result;
  const texts = new Map();
  for (const source of value.sources) {
    try {
      if (!texts.has(source.path)) texts.set(source.path,read(root,source.path));
      const text = await texts.get(source.path);
      if (text === null) fail('task-detail-source-missing');
      if (hash(text) !== source.digest) fail('task-detail-source-changed');
      const rows = taskRows(text,source.taskId);
      if (rows.length !== 1 || rows[0] !== source.line) fail('task-detail-source-ambiguous');
      result[source.taskId] = {mode:'ready',path:source.path,line:source.line,digest:source.digest};
    } catch (error) {
      result[source.taskId] = unavailable(error.code || 'task-detail-source-unreadable');
    }
  }
  return result;
}
async function resolveTaskDetail(root,snapshot,id) {
  if (!snapshot.tasks.some(task => task.id === id)) fail('task-detail-selection-invalid');
  const source = (await readTaskDetails(root,snapshot))[id];
  if (source.mode !== 'ready') fail(source.code);
  return {...source,file:path.join(root,...source.path.split('/'))};
}
async function publishTaskDetails(root,relative) {
  if (!validPath(relative)) fail('task-detail-source-invalid');
  const attachment = await readAttachRequest(root);
  if (!attachment) fail('task-detail-session-mismatch');
  const session = parseAttachRequest(attachment);
  const snapshot = await readPlanSnapshot(root,session.sessionId);
  if (!snapshot) fail('task-detail-plan-missing');
  const text = await read(root,relative);
  if (text === null) fail('task-detail-source-missing');
  const sources = [];
  for (const task of snapshot.tasks) {
    const rows = taskRows(text,task.id);
    if (rows.length > 1) fail('task-detail-source-ambiguous');
    if (rows.length) sources.push({taskId:task.id,path:relative,line:rows[0],digest:hash(text)});
  }
  if (!sources.length) fail('task-detail-source-unmatched');
  const value = validate({schemaVersion:1,kind:KIND,sessionId:session.sessionId,
    planId:snapshot.planId,updatedAt:new Date().toISOString().replace(/\.\d{3}Z$/,'Z'),sources},snapshot);
  // Recheck the attachment and source before replacing the session-local association.
  if (await readAttachRequest(root) !== attachment || await read(root,relative) !== text) {
    fail('task-detail-source-changed');
  }
  const file = path.join(root,...SIDECAR.split('/'));
  const temporary = file+'.'+crypto.randomBytes(12).toString('hex')+'.tmp';
  try {
    await fs.writeFile(temporary,JSON.stringify(value)+'\n',{flag:'wx',mode:0o600});
    await fs.rename(temporary,file);
  } finally {
    await fs.rm(temporary,{force:true});
  }
  return {status:'published',sourceCount:sources.length};
}
if (require.main === module) {
  (async () => {
    try {
      const {values} = parseArgs({options:{
        'project-root':{type:'string'},'plan':{type:'string'}
      }});
      if (!values['project-root'] || !values.plan) fail('task-detail-arguments-invalid');
      console.log(JSON.stringify(await publishTaskDetails(values['project-root'],values.plan)));
    } catch (error) {
      console.error(JSON.stringify({status:'blocked',code:error.code || 'task-detail-publish-failed'}));
      process.exitCode=1;
    }
  })();
}
module.exports = {readTaskDetails,resolveTaskDetail,publishTaskDetails};
