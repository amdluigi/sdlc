'use strict';

const { execFile } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const bundledScript = path.join(__dirname, 'sdlc', 'scripts', 'manage_runtime.py');
const SCRIPT = fs.existsSync(bundledScript) ? bundledScript :
  path.resolve(__dirname, '..', '..', 'skills', 'sdlc', 'scripts', 'manage_runtime.py');
const OPERATIONS = new Set(['prepare', 'prepare_execute', 'preview_batch', 'preview_batch_json',
  'preview_batch_capabilities', 'approve_batch',
  'next_attempt', 'next_parallel_wave', 'resume_parallel_wave', 'reserve_parallel_wave', 'prepare_batch',
  'start', 'check', 'step', 'dispatch', 'abandon', 'settle',
  'observe', 'tool', 'receive', 'stop']);
const CAPACITY = 2 * 1024 * 1024;

function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value !== null && typeof value === 'object') {
    return '{' + Object.keys(value).sort().map(key => canonical(key) + ':' + canonical(value[key])).join(',') + '}';
  }
  const encoded = JSON.stringify(value);
  if (encoded === undefined) throw new Error('Unsupported runtime JSON');
  return encoded.replace(/[\u007f-\uffff]/g, char => '\\u' + char.charCodeAt(0).toString(16).padStart(4, '0'));
}

function digest(value) {
  return 'sha256:' + crypto.createHash('sha256').update(canonical(value), 'utf8').digest('hex');
}

function invoke(projectRoot, operation, input) {
  if (!OPERATIONS.has(operation)) return Promise.reject(new Error('Unsupported manager operation'));
  if (Buffer.byteLength(input) > CAPACITY) return Promise.reject(new Error('Manager input exceeds capacity'));
  return new Promise((resolve, reject) => {
    const child = execFile('python', ['-B', '-I', '-S', SCRIPT, operation, '--project-root', projectRoot], {
      cwd: path.dirname(SCRIPT), encoding: 'utf8', windowsHide: true,
      timeout: 15000, maxBuffer: CAPACITY, shell: false
    }, (error, stdout, stderr) => {
      if (error) {
        const code = /\berror\[(E_[A-Z_]+)\]/.exec(stderr || '');
        const failure = new Error(code ? code[1] : 'Manager bridge failed; work may remain unresolved');
        if (code) failure.code = code[1];
        reject(failure);
        return;
      }
      try { resolve(JSON.parse(stdout)); }
      catch { reject(new Error('Invalid manager response; work remains unresolved')); }
    });
    child.stdin.on('error', () => {});
    child.stdin.end(input, 'utf8');
  });
}

function createBridge(projectRoot) {
  return (operation, payload) => invoke(projectRoot, operation, JSON.stringify(payload));
}

function previewCapabilities(projectRoot, input) {
  return invoke(projectRoot, 'preview_batch_capabilities', input);
}

module.exports = { createBridge, previewCapabilities, digest, canonical };
