'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');
const {TextDecoder} = require('node:util');
const {strictJSON} = require('./snapshot');

const KIND = 'sdlc-command-center-plan';
const MAX_BYTES = 512 * 1024;
const MAX_TASKS = 256;
const MAX_AGE_MS = 12 * 60 * 60 * 1000;
const MAX_SKEW_MS = 5 * 60 * 1000;
const SESSION = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const PLAN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const TASK = /^[a-z0-9][a-z0-9._:-]{0,127}$/;
const TIMESTAMP = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
const STATUSES = new Set(['not_started','in_progress','blocked','completed','failed','cancelled']);
const SNAPSHOT_FIELDS = ['schemaVersion','kind','sessionId','planId','updatedAt','tasks'];
const TASK_FIELDS = ['id','title','status','prerequisites'];

class PlanSnapshotError extends Error {
  constructor(code) {
    super(code);
    this.code = code;
  }
}

function planPath(root) {
  return path.join(root,'.git','sdlc','command-center','plan.json');
}

function invalid() {
  throw new PlanSnapshotError('plan-snapshot-invalid');
}

function exactFields(value, fields) {
  return value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === fields.length &&
    fields.every(field => Object.hasOwn(value,field));
}

function validTimestamp(value) {
  if (typeof value !== 'string' || !TIMESTAMP.test(value)) return false;
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) && new Date(parsed).toISOString().replace('.000Z','Z') === value;
}

function parsePlanSnapshot(text, expectedSessionId, now = Date.now()) {
  if (typeof text !== 'string' || Buffer.byteLength(text,'utf8') > MAX_BYTES) invalid();
  let value;
  try {value = strictJSON(text);} catch {invalid();}
  if (!exactFields(value,SNAPSHOT_FIELDS) || value.schemaVersion !== 1 || value.kind !== KIND ||
      typeof value.sessionId !== 'string' || !SESSION.test(value.sessionId) ||
      typeof value.planId !== 'string' || value.planId.length > 128 || !PLAN.test(value.planId) ||
      !validTimestamp(value.updatedAt) || !Array.isArray(value.tasks) ||
      value.tasks.length < 1 || value.tasks.length > MAX_TASKS) invalid();
  if (typeof expectedSessionId !== 'string' || !SESSION.test(expectedSessionId)) {
    throw new PlanSnapshotError('plan-session-invalid');
  }
  if (value.sessionId !== expectedSessionId) {
    throw new PlanSnapshotError('plan-session-mismatch');
  }
  const updated = Date.parse(value.updatedAt);
  if (updated > now + MAX_SKEW_MS) invalid();
  if (now - updated > MAX_AGE_MS) throw new PlanSnapshotError('plan-snapshot-stale');

  const ids = new Set();
  for (const task of value.tasks) {
    if (!exactFields(task,TASK_FIELDS) || typeof task.id !== 'string' || !TASK.test(task.id) ||
        ids.has(task.id) || typeof task.title !== 'string' ||
        !task.title.trim() || Array.from(task.title).length > 512 || /\p{Cc}/u.test(task.title) ||
        typeof task.status !== 'string' || !STATUSES.has(task.status) ||
        !Array.isArray(task.prerequisites) || task.prerequisites.length > MAX_TASKS ||
        task.prerequisites.some(id => typeof id !== 'string' || !TASK.test(id)) ||
        new Set(task.prerequisites).size !== task.prerequisites.length) invalid();
    ids.add(task.id);
  }

  const graph = new Map(value.tasks.map(task => [task.id,task.prerequisites]));
  for (const [id,prerequisites] of graph) {
    if (prerequisites.some(prerequisite => prerequisite === id || !ids.has(prerequisite))) invalid();
  }
  const visiting = new Set(), visited = new Set();
  function visit(id) {
    if (visiting.has(id)) invalid();
    if (visited.has(id)) return;
    visiting.add(id);
    for (const prerequisite of graph.get(id)) visit(prerequisite);
    visiting.delete(id);
    visited.add(id);
  }
  for (const id of graph.keys()) visit(id);
  return value;
}

async function readPlanSnapshot(root, expectedSessionId, now = Date.now()) {
  const file = planPath(root);
  const directories = [
    path.join(root,'.git'),
    path.join(root,'.git','sdlc'),
    path.join(root,'.git','sdlc','command-center')
  ];
  for (let index = 0; index < directories.length; index++) {
    let metadata;
    try {metadata = await fs.lstat(directories[index]);}
    catch (error) {
      if (error.code === 'ENOENT' && index > 0) return null;
      if (error.code === 'ENOENT') throw new PlanSnapshotError('plan-location-unsupported');
      throw new PlanSnapshotError('plan-snapshot-unreadable');
    }
    if (metadata.isSymbolicLink() || !metadata.isDirectory()) {
      throw new PlanSnapshotError(index === 0 ? 'plan-location-unsupported' : 'plan-snapshot-invalid');
    }
  }

  let metadata;
  try {metadata = await fs.lstat(file);}
  catch (error) {
    if (error.code === 'ENOENT') return null;
    throw new PlanSnapshotError('plan-snapshot-unreadable');
  }
  if (metadata.isSymbolicLink() || !metadata.isFile() || metadata.size > MAX_BYTES) invalid();
  let bytes;
  try {bytes = await fs.readFile(file);}
  catch {throw new PlanSnapshotError('plan-snapshot-unreadable');}
  if (bytes.length > MAX_BYTES) invalid();
  let text;
  try {text = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);}
  catch {invalid();}
  return parsePlanSnapshot(text,expectedSessionId,now);
}

module.exports = {
  KIND, MAX_BYTES, MAX_AGE_MS, STATUSES, PlanSnapshotError,
  planPath, parsePlanSnapshot, readPlanSnapshot
};
