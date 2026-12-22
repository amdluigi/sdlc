'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const test = require('node:test');
const { stageExtension } = require('./package-extension');

const root = path.resolve(__dirname, '..');

for (const name of ['sdlc-runtime', 'sdlc-dashboard']) {
  test(`${name} stage contains standalone manager helpers and contracts`, async t => {
    const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'sdlc-vsix-test-'));
    t.after(() => fs.rmSync(temporary, { recursive: true, force: true }));
    const stage = path.join(temporary, 'extension');
    const recoverySchema = 'execution-parallel-recovery-inspection.schema.json';
    const isolatedBatchSchema = 'execution-batch-v3.schema.json';
    const isolatedEventSchema = 'execution-event-v7.schema.json';
    const isolatedRecordSchema = 'execution-record-v5.schema.json';
    const isolatedRuntimeSchema = 'bounded-runtime-envelope-v4.schema.json';
    const isolatedRequestSchema = 'native-request-v3.schema.json';
    const isolatedResultSchema = 'task-result-v3.schema.json';
    const sourceBindingSchema = 'execution-source-binding.schema.json';

    assert.equal(stageExtension(name, stage), stage);
    for (const relative of [
      'package.json',
      'README.md',
      'LICENSE',
      'sdlc/scripts/execution_manager.py',
      'sdlc/scripts/execution_workspaces.py',
      'sdlc/scripts/artifact_contracts.py',
      'sdlc/contracts/execution-plan.schema.json',
      'sdlc/contracts/execution-record.schema.json',
      `sdlc/contracts/${recoverySchema}`,
      `sdlc/contracts/${isolatedBatchSchema}`,
      `sdlc/contracts/${isolatedEventSchema}`,
      `sdlc/contracts/${isolatedRecordSchema}`,
      `sdlc/contracts/${isolatedRuntimeSchema}`,
      `sdlc/contracts/${isolatedRequestSchema}`,
      `sdlc/contracts/${isolatedResultSchema}`,
      `sdlc/contracts/${sourceBindingSchema}`,
    ]) {
      const stagedPath = path.join(stage, ...relative.split('/'));
      assert.equal(fs.readFileSync(stagedPath).byteLength > 0, true, relative);
    }
    assert.equal(
      fs.readFileSync(path.join(stage, 'sdlc/contracts/execution-plan.schema.json')).toString(),
      fs.readFileSync(path.join(root, 'skills/sdlc/contracts/execution-plan.schema.json')).toString(),
    );
    assert.equal(
      fs.readFileSync(path.join(stage, 'sdlc/contracts', recoverySchema)).toString(),
      fs.readFileSync(path.join(root, 'skills/sdlc/contracts', recoverySchema)).toString(),
    );
    assert.equal(
      fs.readFileSync(path.join(stage, 'sdlc/contracts', isolatedBatchSchema)).toString(),
      fs.readFileSync(path.join(root, 'skills/sdlc/contracts', isolatedBatchSchema)).toString(),
    );
    for (const schema of [
      isolatedEventSchema, isolatedRecordSchema, isolatedRuntimeSchema,
      isolatedRequestSchema, isolatedResultSchema,
      sourceBindingSchema,
    ]) {
      assert.equal(
        fs.readFileSync(path.join(stage, 'sdlc/contracts', schema)).toString(),
        fs.readFileSync(path.join(root, 'skills/sdlc/contracts', schema)).toString(),
      );
    }
    assert.equal(fs.existsSync(path.join(stage, 'test')), false);
    assert.equal(fs.existsSync(path.join(stage, 'QUALIFICATION.md')), false);
    if (name === 'sdlc-runtime') {
      assert.equal(fs.existsSync(path.join(stage, 'sdlc-provider-contracts/registry.js')), true);
      assert.doesNotThrow(() => require(path.join(stage, 'provider_adapter.js')));
      assert.doesNotThrow(() => require(path.join(stage, 'bridge.js')));
    } else {
      const manifest = JSON.parse(fs.readFileSync(path.join(stage, 'package.json'), 'utf8'));
      assert.equal(typeof manifest.icon, 'string', 'Dashboard must declare a Marketplace icon');
      const icon = fs.readFileSync(path.join(stage, manifest.icon));
      assert.deepEqual(icon.subarray(0, 8), Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]));
      assert.ok(icon.readUInt32BE(16) >= 128 && icon.readUInt32BE(20) >= 128);
      assert.equal(fs.existsSync(path.join(stage, 'sdlc-provider-contracts/registry.js')), true);
      assert.doesNotThrow(() => require(path.join(stage, 'command_center.js')));
      const python = spawnSync('python', [
        '-B', '-I', '-S', '-c',
        'import importlib.util, pathlib, sys; p=pathlib.Path(sys.argv[1]); '
          + 's=importlib.util.spec_from_file_location("manager_bridge", p); '
          + 'm=importlib.util.module_from_spec(s); s.loader.exec_module(m); '
          + 'assert m.SCRIPTS == p.parent / "sdlc" / "scripts"',
        path.join(stage, 'manager_bridge.py'),
      ], { encoding: 'utf8' });
      assert.equal(python.status, 0, python.stderr);
    }
  });
}
