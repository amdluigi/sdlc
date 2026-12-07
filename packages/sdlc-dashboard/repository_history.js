'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');
const crypto = require('node:crypto');
const {TextDecoder} = require('node:util');
const {sameRoot} = require('./session_attach');

const MAX_BYTES = 256 * 1024;
const MAX_SOURCES = 64;
const MAX_ENTRIES = 50;
const FILES = ['README.md','CHANGELOG.md','CHANGES.md','HISTORY.md','RELEASES.md',
  'RELEASE-NOTES.md','docs/RELEASE-NOTES.md'];
const DIRECTORIES = ['.sdlc/memory','project-memory','docs/releases','releases'];
const OUTCOME = /\b(completed|done|shipped|released|recent changes)\b/i;
const FUTURE = /\b(unreleased|upcoming|planned|planning|roadmap|future|next|todo|not|never|pending|incomplete)\b/i;

class HistoryError extends Error {
  constructor(code) {super(code);this.code=code;}
}
function fail(code) {throw new HistoryError(code);}
function allowedSource(source) {
  return typeof source === 'string' && (FILES.includes(source) ||
    DIRECTORIES.some(directory => source.startsWith(directory+'/') &&
      /^[^/\\:\x00-\x1f]+\.md$/i.test(source.slice(directory.length+1))));
}

async function confinedPath(root, relative, directory = false) {
  const parts = relative.split('/');
  let current = path.resolve(root);
  for (let index = -1; index < parts.length; index++) {
    if (index >= 0) current = path.join(current,parts[index]);
    let stat;
    try {stat = await fs.lstat(current);}
    catch (error) {
      if (error.code === 'ENOENT') return null;
      fail('history-source-unreadable');
    }
    if (stat.isSymbolicLink()) fail('history-source-linked');
    if (index < parts.length-1 || directory) {
      if (!stat.isDirectory()) fail('history-source-invalid');
    } else if (!stat.isFile()) fail('history-source-invalid');
  }
  const real = await fs.realpath(current);
  if (!sameRoot(real,current)) fail('history-source-linked');
  return current;
}

async function readSource(root, source) {
  if (!allowedSource(source)) fail('history-source-invalid');
  return readConfinedText(root,source);
}

async function readConfinedText(root, source) {
  if (typeof source !== 'string' || !source || source.length > 512 ||
      source.split('/').some(part => !part || part === '.' || part === '..' ||
        /[\\:\x00-\x1f]/.test(part))) fail('history-source-invalid');
  const file = await confinedPath(root,source);
  if (!file) return null;
  let handle;
  try {
    handle = await fs.open(file,'r');
    const stat = await handle.stat();
    if (!stat.isFile()) fail('history-source-invalid');
    if (stat.size > MAX_BYTES) fail('history-source-too-large');
    const bytes = Buffer.alloc(MAX_BYTES+1);
    let size = 0;
    while (size < bytes.length) {
      const read = await handle.read(bytes,size,bytes.length-size,null);
      if (!read.bytesRead) break;
      size += read.bytesRead;
    }
    if (size > MAX_BYTES) fail('history-source-too-large');
    const current = await confinedPath(root,source);
    if (!current) fail('history-source-changed');
    const after = await fs.lstat(current);
    if (stat.dev !== after.dev || stat.ino !== after.ino ||
        stat.size !== after.size || stat.mtimeMs !== after.mtimeMs) fail('history-source-changed');
    try {return new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(0,size));}
    catch {fail('history-source-invalid');}
  } catch (error) {
    if (error instanceof HistoryError) throw error;
    fail('history-source-unreadable');
  } finally {
    await handle?.close();
  }
}

function explicitDate(text) {
  const match = text.match(/\b(\d{4}-\d{2}-\d{2})\b/);
  if (!match) return {date:null,invalid:false};
  const time = Date.parse(match[1]+'T00:00:00Z');
  const valid = Number.isFinite(time) && new Date(time).toISOString().slice(0,10) === match[1];
  return {date:valid ? match[1] : null,invalid:!valid};
}
function compareEntries(a,b) {
  return (b.date || '').localeCompare(a.date || '') ||
    (a.sources[0].path < b.sources[0].path ? -1 : a.sources[0].path > b.sources[0].path ? 1 : 0) ||
    a.sources[0].line-b.sources[0].line;
}
function entryId(title,date) {
  return crypto.createHash('sha256').update(JSON.stringify([title,date])).digest('hex');
}
function parseOutcomes(text, source) {
  const release = /(?:^|\/)(?:CHANGELOG|CHANGES|HISTORY|RELEASES|RELEASE-NOTES)\.md$/i.test(source) ||
    /^(?:docs\/releases|releases)\//.test(source);
  const headings = [];
  const uncheckedParents = [];
  const entries = new Map();
  let fence = null, truncated = false;
  for (const [index,line] of text.split(/\r?\n/).entries()) {
    const marker = line.match(/^\s{0,3}(`{3,}|~{3,})/);
    if (fence) {
      if (marker && marker[1][0] === fence[0] && marker[1].length >= fence.length &&
          /^\s*$/.test(line.slice(marker[0].length))) fence = null;
      continue;
    }
    if (marker) {fence = marker[1];continue;}
    const heading = line.match(/^ {0,3}(#{1,6})[ \t]+(.+)$/);
    if (heading) {
      const indent = line.length-line.trimStart().length;
      while (uncheckedParents.length && uncheckedParents.at(-1) >= indent) uncheckedParents.pop();
      while (headings.length && (headings.at(-1).indent > indent ||
          (headings.at(-1).indent === indent && headings.at(-1).level >= heading[1].length))) headings.pop();
      const parent = headings.at(-1) || {date:null,outcome:false,blocked:false};
      const date = explicitDate(heading[2]);
      headings.push({level:heading[1].length,indent,date:date.date || parent.date,
        outcome:parent.outcome || OUTCOME.test(heading[2]),
        blocked:parent.blocked || FUTURE.test(heading[2]) || date.invalid});
      continue;
    }
    const bullet = line.match(/^( {0,3})(?:[-*+]|\d+[.)])\s+(?:\[([ xX])\]\s+)?(.+)$/);
    if (!bullet) continue;
    const indent = bullet[1].length;
    while (headings.length && headings.at(-1).indent > indent) headings.pop();
    while (uncheckedParents.length && uncheckedParents.at(-1) >= indent) uncheckedParents.pop();
    const checked = bullet[2]?.toLowerCase() === 'x';
    if (bullet[2] === ' ') {uncheckedParents.push(indent);continue;}
    const context = headings.at(-1) || {date:null,outcome:false,blocked:false};
    if (context.blocked || (uncheckedParents.length && !checked) ||
        !(checked || context.outcome || (release && context.date))) continue;
    const date = explicitDate(bullet[3]);
    if (date.invalid) continue;
    const title = bullet[3].trim().replace(/\s+/g,' ');
    if (!title || title.length > 512 || /[\x00-\x1f\x7f]/.test(title)) fail('history-source-invalid');
    const when = date.date || context.date;
    const id = entryId(title,when);
    if (entries.has(id)) continue;
    entries.set(id,{id,title,date:when,sources:[{path:source,line:index+1}]});
    if (entries.size > MAX_ENTRIES) {
      const last = [...entries.values()].sort(compareEntries).at(-1);
      entries.delete(last.id);
      truncated = true;
    }
  }
  return {entries:[...entries.values()].sort(compareEntries),truncated};
}

async function readRepositoryHistory(root) {
  const git = await confinedPath(root,'.git',true);
  if (!git) fail('history-location-unsupported');
  const sources = [...FILES], diagnostics = [];
  for (const directory of DIRECTORIES) {
    try {
      const dir = await confinedPath(root,directory,true);
      if (!dir) continue;
      // Stop enumerating at the source budget instead of materializing a large directory.
      const handle = await fs.opendir(dir);
      let limited = false, visited = 0;
      for await (const item of handle) {
        if (++visited > 256) {limited=true;break;}
        if (!/^[^/\\:\x00-\x1f]+\.md$/i.test(item.name)) continue;
        if (sources.length === MAX_SOURCES) {limited=true;break;}
        sources.push(directory+'/'+item.name);
      }
      if (limited) diagnostics.push({path:directory,code:'history-source-limit'});
    } catch (error) {
      diagnostics.push({path:directory,code:error instanceof HistoryError ? error.code : 'history-source-unreadable'});
    }
  }
  const combined = new Map();
  let truncated = false;
  for (const source of sources.sort()) {
    try {
      const text = await readSource(root,source);
      if (text === null) continue;
      const parsed = parseOutcomes(text,source);
      truncated ||= parsed.truncated;
      for (const entry of parsed.entries) {
        const existing = combined.get(entry.id);
        if (existing) existing.sources.push(...entry.sources);
        else combined.set(entry.id,entry);
      }
    } catch (error) {
      diagnostics.push({path:source,code:error instanceof HistoryError ? error.code : 'history-source-unreadable'});
    }
  }
  const entries = [...combined.values()].sort(compareEntries);
  truncated ||= entries.length > MAX_ENTRIES;
  return {mode:entries.length ? 'ready' : diagnostics.length ? 'unavailable' : 'empty',
    entries:entries.slice(0,MAX_ENTRIES),diagnostics,truncated};
}

async function resolveHistorySource(root, entry, sourceIndex) {
  if (!entry || !Number.isInteger(sourceIndex) || sourceIndex < 0 ||
      !Array.isArray(entry.sources) || sourceIndex >= entry.sources.length) fail('history-source-invalid');
  const source = entry.sources[sourceIndex];
  if (!source || !allowedSource(source.path) || !Number.isInteger(source.line) || source.line < 1) {
    fail('history-source-invalid');
  }
  const text = await readSource(root,source.path);
  if (text === null || !parseOutcomes(text,source.path).entries.some(item =>
    item.id === entry.id && item.sources[0].line === source.line)) fail('history-source-changed');
  return {file:path.join(root,...source.path.split('/')),line:source.line};
}

module.exports = {readRepositoryHistory,resolveHistorySource,readConfinedText};
