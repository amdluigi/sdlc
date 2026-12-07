'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {readAttachRequest, parseAttachRequest, requestPath} = require('../session_attach');
const HELPER = path.join(__dirname,'..','..','..','skills','sdlc','scripts','command_center_attach.py');
const python = process.platform === 'win32' ? 'python' : 'python3';
test('the skill helper writes a request the extension reader accepts', async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(),'sdlc-attach-'));
  try {
    assert.equal(await readAttachRequest(root),null,'A project without a request is not an error');
    fs.mkdirSync(path.join(root,'.git'));
    const output = JSON.parse(execFileSync(python,[HELPER,'--project-root',root,
      '--session-id','session-a','--execution-id','feature-one'],{encoding:'utf8'}));
    assert.equal(output.status,'requested');
    const text = await readAttachRequest(root);
    const request = parseAttachRequest(text);
    assert.equal(request.sessionId,'session-a');
    assert.equal(request.executionId,'feature-one');
    assert.equal(request.requestId,output.requestId);
    assert.deepEqual(Object.keys(JSON.parse(text)).sort(),
      ['createdAt','executionId','kind','requestId','schemaVersion','sessionId']);
    assert.equal(fs.existsSync(requestPath(root)),true);
  } finally {
    fs.rmSync(root,{recursive:true,force:true});
  }
});
test('the extension reader rejects oversized or non-file requests', async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(),'sdlc-attach-'));
  try {
    fs.mkdirSync(path.dirname(requestPath(root)),{recursive:true});
    fs.mkdirSync(requestPath(root));
    await assert.rejects(readAttachRequest(root),/attach-request-invalid/);
    fs.rmdirSync(requestPath(root));
    fs.writeFileSync(requestPath(root),'x'.repeat(5000));
    await assert.rejects(readAttachRequest(root),/attach-request-invalid/);
  } finally {
    fs.rmSync(root,{recursive:true,force:true});
  }
});
