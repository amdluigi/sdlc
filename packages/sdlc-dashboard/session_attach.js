'use strict';
const path = require('node:path');
const fs = require('node:fs/promises');
const KIND = 'sdlc-command-center-attach';
const MAX_BYTES = 4096;
const MAX_AGE_MS = 12*60*60*1000;
const MAX_SKEW_MS = 5*60*1000;
const SESSION = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const REQUEST = /^[0-9a-f]{32}$/;
const EXECUTION = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const CREATED = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
function requestPath(root) {
  return path.join(root,'.git','sdlc','command-center','attach.json');
}
function parseAttachRequest(text, now = Date.now()) {
  if (typeof text !== 'string' || Buffer.byteLength(text,'utf8') > MAX_BYTES) throw Error('attach-request-invalid');
  let value;
  try {value = JSON.parse(text);} catch {throw Error('attach-request-invalid');}
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw Error('attach-request-invalid');
  const allowed = new Set(['schemaVersion','kind','sessionId','requestId','createdAt','executionId']);
  if (Object.keys(value).some(key => !allowed.has(key)) || value.schemaVersion !== 1 || value.kind !== KIND ||
    typeof value.sessionId !== 'string' || !SESSION.test(value.sessionId) ||
    typeof value.requestId !== 'string' || !REQUEST.test(value.requestId) ||
    typeof value.createdAt !== 'string' || !CREATED.test(value.createdAt) ||
    ('executionId' in value && (typeof value.executionId !== 'string' ||
      value.executionId.length > 128 || !EXECUTION.test(value.executionId)))) {
    throw Error('attach-request-invalid');
  }
  const created = Date.parse(value.createdAt);
  if (!Number.isFinite(created) || created > now+MAX_SKEW_MS) throw Error('attach-request-invalid');
  if (now-created > MAX_AGE_MS) throw Error('attach-request-stale');
  return {sessionId:value.sessionId,requestId:value.requestId,createdAt:value.createdAt,
    executionId:value.executionId || null};
}
async function readAttachRequest(root) {
  const file = requestPath(root);
  let stat;
  try {stat = await fs.lstat(file);}
  catch (error) {if (error.code === 'ENOENT') return null; throw Error('attach-request-unreadable');}
  if (!stat.isFile() || stat.size > MAX_BYTES) throw Error('attach-request-invalid');
  for (const dir of [path.join(root,'.git'),path.dirname(path.dirname(file)),path.dirname(file)]) {
    const info = await fs.lstat(dir);
    if (info.isSymbolicLink() || !info.isDirectory()) throw Error('attach-request-invalid');
  }
  return fs.readFile(file,'utf8');
}
// Consumes skill-written requests only; it never writes, approves, dispatches, or records manager state.
class SessionAttacher {
  constructor({vscode, read = readAttachRequest, now = () => Date.now(), onAttach, onDetach}) {
    this.vscode = vscode;
    this.read = read;
    this.now = now;
    this.onAttach = onAttach;
    this.onDetach = onDetach;
    this.seen = new Map();
    this.focusedSessions = new Set();
    this.attached = null;
    this.current = null;
    this.again = false;
  }
  roots() {
    if (!this.vscode.workspace.isTrusted) return [];
    return (this.vscode.workspace.workspaceFolders || [])
      .filter(folder => folder.uri.scheme === 'file').map(folder => folder.uri.fsPath);
  }
  poll() {
    if (this.current) {
      this.again = true;
      return this.current;
    }
    this.current = (async () => {
      try {
        do {
          this.again = false;
          await this.pollOnce();
        } while (this.again);
      } finally {
        this.current = null;
      }
    })();
    return this.current;
  }
  async pollOnce() {
    const roots = this.roots();
    if (this.attached && !roots.some(root => sameRoot(root,this.attached.root))) {
      const previous = this.attached;
      this.attached = null;
      await this.onDetach?.(previous,'Attached project is no longer open in a trusted local workspace');
    }
    for (const root of roots) {
      let request;
      try {
        const text = await this.read(root);
        if (text === null) continue;
        request = parseAttachRequest(text,this.now());
      } catch {
        continue;
      }
      const key = path.resolve(root);
      if (this.seen.get(key) === request.requestId) continue;
      this.seen.set(key,request.requestId);
      const focus = !this.focusedSessions.has(request.sessionId);
      this.focusedSessions.add(request.sessionId);
      this.attached = {root,...request};
      await this.onAttach?.(this.attached,{focused:focus});
    }
  }
}
function sameRoot(a, b) {
  const comparable = value => process.platform === 'win32' ? path.resolve(value).toLowerCase() : path.resolve(value);
  return comparable(a) === comparable(b);
}
module.exports = {SessionAttacher, sameRoot, parseAttachRequest, readAttachRequest, requestPath, KIND};
