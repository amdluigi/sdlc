'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const Module = require('node:module');
const test = require('node:test');
const { spawnSync } = require('node:child_process');

test('provider discovery is explicit and returns model and agent kinds separately', async () => {
  const commands = new Map();
  let discoveryCalls = 0;
  const vscode = {
    commands: { registerCommand(name, handler) {
      commands.set(name, handler);
      return { dispose() {} };
    } },
    lm: { async selectChatModels() {
      discoveryCalls++;
      return [{ id: 'model-one', vendor: 'vendor-one', name: 'Model One', family: 'family',
        version: '1', sendRequest() {} }];
    } }
  };
  const original = Module._load;
  const extensionPath = require.resolve('../extension');
  let extension;
  try {
    Module._load = function (name, ...args) {
      return name === 'vscode' ? vscode : original.call(this, name, ...args);
    };
    delete require.cache[extensionPath];
    extension = require('../extension');
  } finally { Module._load = original; }
  try {
    extension.activate({ subscriptions: [] });
    const discover = commands.get('sdlc.runtime.providers.discover.v1');
    assert.equal(typeof discover, 'function');
    assert.equal(discoveryCalls, 0, 'Activation must not discover providers');

    const registry = await discover();
    assert.equal(discoveryCalls, 1, 'Only the explicit command may discover providers');
    assert.equal(registry.schemaVersion, 1);
    assert.deepEqual(registry.providers.map(provider => provider.kind), ['model', 'agent']);
    assert.equal(registry.providers[0].availability, 'available');
    assert.equal(registry.providers[0].models[0].vendor, 'vendor-one');
    assert.equal(registry.providers[0].models[0].costInformation.source, 'unknown');
    assert.equal(registry.providers[1].availability, 'unavailable');
    assert.equal(registry.providers[1].qualification, 'unqualified');
    const routing = commands.get('sdlc.runtime.providers.routingConstraints.v1');
    assert.equal(typeof routing, 'function');
    const constraints = routing(registry, {
      schemaVersion:1, kind:'sdlc-registry-routing-request',
      models:[{id:'model-one', providerId:'vscode-language-model', vendor:'vendor-one'}],
      tasks:[{id:'task-one', requiredCapabilities:['chat']}]
    });
    assert.equal(discoveryCalls, 1, 'Routing conversion must not discover providers');
    assert.equal(constraints.schemaVersion, 2);
    assert.match(constraints.registryDigest, /^sha256:[0-9a-f]{64}$/);
    assert.deepEqual(constraints.models[0], {
      id:'model-one', providerId:'vscode-language-model', vendor:'vendor-one',
      capabilities:['chat','streaming']
    });
  } finally { delete require.cache[extensionPath]; }
});

test('empty native model inventory reports a blocker before model consent or dispatch', async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'sdlc-runtime-ui-'));
  try {
    const file = path.join(root, 'brief.json');
    await fs.writeFile(file, JSON.stringify({ binding: { executionId: 'example' } }));
    let registered;
    let pickers = 0;
    const errors = [];
    const vscode = {
      workspace: { isTrusted: true, workspaceFolders: [{ name: 'synthetic', uri: { scheme: 'file', fsPath: root } }] },
      env: {},
      window: {
        async showQuickPick(items) { pickers++; return items[0]; },
        async showOpenDialog() { return [{ scheme: 'file', fsPath: file }]; },
        async showErrorMessage(message) { errors.push(message); },
        async showWarningMessage() { assert.fail('No model is available to authorize'); },
        async withProgress() { assert.fail('No worker may start without a model'); }
      },
      lm: { async selectChatModels() { return []; } },
      commands: { registerCommand(name, callback) {
        if (name === 'sdlc.runtime.run') registered = callback;
        else assert.ok(['sdlc.runtime.runBatch', 'sdlc.runtime.runParallelBatches',
          'sdlc.runtime.previewBatchCapabilities',
          'sdlc.runtime.providers.discover.v1', 'sdlc.runtime.providers.routingConstraints.v1'].includes(name));
        return { dispose() {} };
      } }
    };
    const original = Module._load;
    let extension;
    try {
      Module._load = function (name, ...args) {
        return name === 'vscode' ? vscode : original.call(this, name, ...args);
      };
      delete require.cache[require.resolve('../extension')];
      extension = require('../extension');
    } finally { Module._load = original; }
    extension.activate({ subscriptions: [] });
    await registered();
    assert.equal(pickers, 2, 'Never present an empty model picker as a usable execution path');
    assert.equal(errors.length, 1);
    assert.match(errors[0], /no.*model.*available/i);
    assert.equal(await fs.stat(path.join(root, '.git')).then(() => true, error => {
      if (error.code === 'ENOENT') return false;
      throw error;
    }), false);
  } finally { await fs.rm(root, { recursive: true, force: true }); }
});

test('capability preview uses strict local input without approval, discovery or dispatch', async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'sdlc-runtime-preview-ui-'));
  try {
    const setup = spawnSync('python', ['-B', '-c', [
      'import json,sys',
      'from tests.test_bounded_runtime import fixture',
      'from tests.test_execution_orchestration import batch',
      'from tests.test_execution_controls import batch_controls_policy',
      'from execution_controls import configure_controls,approve_controls,inspect_controls',
      'from execution_manager import inspect_execution',
      'p,_=fixture(sys.argv[1])',
      'configure_controls(sys.argv[1],batch_controls_policy())',
      'e=inspect_execution(sys.argv[1],"feature-one")',
      'c=inspect_controls(sys.argv[1])',
      'approve_controls(sys.argv[1],"feature-one",e["planDigest"],e["policyDigest"],c["controlsDigest"])',
      'print(json.dumps(batch(p)))'
    ].join(';'), root], {cwd: path.resolve(__dirname, '..', '..', '..'), encoding: 'utf8'});
    assert.equal(setup.status, 0, setup.stderr);
    const batch = JSON.parse(setup.stdout);
    const capabilities = {
      schemaVersion: 1, kind: 'sdlc-model-capability-constraints',
      models: [{id: 'model-one', capabilities: ['chat']}, {id: 'model-two', capabilities: ['chat']}],
      tasks: [{id: 'implement', requiredCapabilities: ['tool-use']}]
    };
    const inputFile = path.join(root, 'preview.json');
    await fs.writeFile(inputFile, JSON.stringify({batch, capabilities}));
    const controlsFile = path.join(root, '.git', 'sdlc', 'execution-controls.json');
    const before = await fs.readFile(controlsFile);
    const commands = new Map(), reports = [], errors = [];
    const vscode = {
      workspace: {isTrusted: true, workspaceFolders: [{name: 'synthetic', uri: {scheme: 'file', fsPath: root}}]},
      env: {},
      window: {
        async showQuickPick(items) {return items[0];},
        async showOpenDialog() {return [{scheme: 'file', fsPath: inputFile}];},
        async showInformationMessage(message, options) {reports.push({message, detail: options.detail});},
        async showErrorMessage(message) {errors.push(message);},
        async showWarningMessage() {assert.fail('Preview must not ask for authorization');},
        async withProgress() {assert.fail('Preview must not start work');}
      },
      lm: {async selectChatModels() {assert.fail('Preview must not discover providers');}},
      commands: {registerCommand(name, handler) {commands.set(name, handler); return {dispose() {}};}}
    };
    const original = Module._load;
    let extension;
    try {
      Module._load = function (name, ...args) {
        return name === 'vscode' ? vscode : original.call(this, name, ...args);
      };
      delete require.cache[require.resolve('../extension')];
      extension = require('../extension');
    } finally {Module._load = original;}
    extension.activate({subscriptions: []});
    const preview = commands.get('sdlc.runtime.previewBatchCapabilities');
    assert.equal(typeof preview, 'function');
    await preview();
    assert.equal(reports.length, 1);
    assert.match(reports[0].detail, /implement.*model-one.*tool-use/i);
    assert.match(reports[0].detail, /unverified.*not.*dispatch/i);
    assert.match(reports[0].detail, /Batch: review-batch; digest: sha256:/);
    assert.equal(errors.length, 0);
    assert.deepEqual(await fs.readFile(controlsFile), before);
    assert.equal(await fs.stat(path.join(root, '.git', 'sdlc', 'bounded-runtime.json')).then(
      () => true, error => {if (error.code === 'ENOENT') return false; throw error;}
    ), false);

    await fs.writeFile(inputFile,
      `{"batch":${JSON.stringify(batch)},"capabilities":${JSON.stringify(capabilities)},"capabilities":{}}`);
    await preview();
    assert.equal(reports.length, 1);
    assert.match(errors.at(-1), /E_JSON_DUPLICATE/);
    assert.deepEqual(await fs.readFile(controlsFile), before);

    capabilities.schemaVersion = 2;
    capabilities.registryDigest = 'sha256:' + 'a'.repeat(64);
    capabilities.models = capabilities.models.map(model =>
      ({...model, providerId: 'provider-one', vendor: 'vendor-one'}));
    await fs.writeFile(inputFile, JSON.stringify({batch, capabilities}));
    await preview();
    assert.equal(reports.length, 2);
    assert.match(reports[1].detail, /registry-declared-unverified/);
    assert.match(reports[1].detail, /Registry digest: sha256:a{64}/);
    assert.match(reports[1].detail, /model-one \(vendor-one \/ provider-one\)/);

    await fs.writeFile(inputFile, Buffer.from([0xff]));
    await preview();
    assert.equal(reports.length, 2);
    assert.match(errors.at(-1), /E_UTF8/);

    vscode.window.showOpenDialog = async () => {
      vscode.workspace.isTrusted = false;
      return [{scheme: 'file', fsPath: inputFile}];
    };
    await preview();
    assert.equal(reports.length, 2);
    assert.match(errors.at(-1), /E_PREVIEW_UNAVAILABLE/);
    vscode.workspace.isTrusted = true;
    vscode.window.showOpenDialog = async () => undefined;
    const errorCount = errors.length;
    await preview();
    assert.equal(errors.length, errorCount);
    assert.equal(reports.length, 2);
    assert.deepEqual(await fs.readFile(controlsFile), before);
  } finally {await fs.rm(root, {recursive: true, force: true, maxRetries: 10, retryDelay: 100});}
});

test('batch consent binds the previewed exact digest and declining it writes no batch approval', async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'sdlc-runtime-batch-ui-'));
  try {
    const setup = spawnSync('python', ['-B', '-c', [
      'import json,sys',
      'from tests.test_bounded_runtime import fixture',
      'from tests.test_execution_orchestration import batch',
      'from tests.test_execution_controls import batch_controls_policy',
      'from execution_controls import configure_controls,approve_controls,inspect_controls',
      'from execution_manager import inspect_execution',
      'p,_=fixture(sys.argv[1])',
      'configure_controls(sys.argv[1],batch_controls_policy())',
      'e=inspect_execution(sys.argv[1],"feature-one")',
      'c=inspect_controls(sys.argv[1])',
      'approve_controls(sys.argv[1],"feature-one",e["planDigest"],e["policyDigest"],c["controlsDigest"])',
      'print(json.dumps(batch(p)))'
    ].join(';'), root], { cwd: path.resolve(__dirname, '..', '..', '..'), encoding: 'utf8' });
    assert.equal(setup.status, 0, setup.stderr);
    const batch = JSON.parse(setup.stdout);
    const file = path.join(root, 'batch.json');
    await fs.writeFile(file, JSON.stringify(batch));
    let callback;
    let progressCalls = 0;
    const confirmations = [];
    const errors = [];
    const infos = [];
    const confirmationDetails = [];
    const vscode = {
      workspace: { isTrusted: true, workspaceFolders: [{ name: 'synthetic', uri: { scheme: 'file', fsPath: root } }] },
      env: { appName: 'Visual Studio Code Insiders' },
      version: '1.145.0-insider',
      window: {
        async showQuickPick(items) { return items[0]; },
        async showOpenDialog() { return [{ scheme: 'file', fsPath: file }]; },
        async showErrorMessage(message) { errors.push(message); },
        async showInformationMessage(message) { infos.push(message); },
        async showWarningMessage(message, options) {
          confirmations.push(message);
          confirmationDetails.push(options.detail);
          return undefined;
        },
        async withProgress() { progressCalls++; assert.fail('Declined consent cannot dispatch'); }
      },
      lm: { async selectChatModels() { return ['model-one', 'model-two'].map(id => ({
        name: id, id, vendor: 'synthetic', family: 'test', version: '1'
      })); } },
      commands: { registerCommand(name, handler) {
        if (name === 'sdlc.runtime.runBatch') callback = handler;
        return { dispose() {} };
      } }
    };
    const original = Module._load;
    let extension;
    try {
      Module._load = function (name, ...args) {
        return name === 'vscode' ? vscode : original.call(this, name, ...args);
      };
      delete require.cache[require.resolve('../extension')];
      extension = require('../extension');
    } finally { Module._load = original; }
    extension.activate({ subscriptions: [] });
    assert.equal(typeof callback, 'function');
    await callback();
    assert.equal(confirmations.length, 1);
    assert.equal(confirmations[0], 'Authorize this exact finite local batch?');
    assert.match(confirmationDetails[0], /1\.145\.0-insider/);
    assert.match(confirmationDetails[0], /review-batch/);
    assert.match(confirmationDetails[0], /attempt-one.*model-one.*brief sha256:/);
    assert.match(confirmationDetails[0], /monetary spend cap.*unavailable/i);
    assert.match(confirmationDetails[0], /scheduling proposal.*not authorization/i);
    assert.match(confirmationDetails[0], /implement \(serial; sequential-default/i);
    assert.match(confirmationDetails[0], /approval not-approved/i);
    assert.match(confirmationDetails[0], /batch execution remains serial/i);
    assert.doesNotMatch(confirmationDetails[0], /Run the acceptance test/);
    assert.equal(progressCalls, 0);
    assert.deepEqual(errors, []);
    assert.deepEqual(infos, []);
    const controls = JSON.parse(await fs.readFile(
      path.join(root, '.git', 'sdlc', 'execution-controls.json'), 'utf8'
    ));
    assert.deepEqual(controls.batchApprovals, {});
    assert.equal(await fs.stat(path.join(root, '.git', 'sdlc', 'bounded-runtime.json')).then(
      () => true, error => { if (error.code === 'ENOENT') return false; throw error; }
    ), false);

    const peer = spawnSync('python', ['-B', '-c', [
      'import copy,sys',
      'from tests.test_execution_contracts import SCRIPTS',
      'from execution_manager import inspect_execution,import_plan,approve_plan,record_task',
      'from execution_controls import inspect_controls,approve_controls',
      'root=sys.argv[1]',
      'p=copy.deepcopy(inspect_execution(root,"feature-one")["plan"])',
      'p["executionId"]="peer"',
      'import_plan(root,p)',
      'e=inspect_execution(root,"peer")',
      'approve_plan(root,"peer",e["planDigest"],e["policyDigest"])',
      'c=inspect_controls(root)',
      'approve_controls(root,"peer",e["planDigest"],e["policyDigest"],c["controlsDigest"])',
      'record_task(root,"peer","implement","ready")',
      'record_task(root,"peer","implement","start","peer-attempt")'
    ].join(';'), root], { cwd: path.resolve(__dirname, '..', '..', '..'), encoding: 'utf8' });
    assert.equal(peer.status, 0, peer.stderr);
    await callback();
    assert.equal(confirmations.length, 2);
    assert.match(confirmationDetails[1], /implement \(blocked; other-execution-unresolved/i);
    assert.equal(progressCalls, 0);
    assert.deepEqual(errors, []);
  } finally { await fs.rm(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }); }
});

test('batch consent rejects model inventory drift before approval or dispatch', async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'sdlc-runtime-model-drift-'));
  try {
    const setup = spawnSync('python', ['-B', '-c', [
      'import json,sys',
      'from tests.test_bounded_runtime import fixture',
      'from tests.test_execution_orchestration import batch',
      'from tests.test_execution_controls import batch_controls_policy',
      'from execution_controls import configure_controls,approve_controls,inspect_controls',
      'from execution_manager import inspect_execution',
      'p,_=fixture(sys.argv[1])',
      'configure_controls(sys.argv[1],batch_controls_policy())',
      'e=inspect_execution(sys.argv[1],"feature-one")',
      'c=inspect_controls(sys.argv[1])',
      'approve_controls(sys.argv[1],"feature-one",e["planDigest"],e["policyDigest"],c["controlsDigest"])',
      'print(json.dumps(batch(p)))'
    ].join(';'), root], {cwd: path.resolve(__dirname, '..', '..', '..'), encoding: 'utf8'});
    assert.equal(setup.status, 0, setup.stderr);
    const file = path.join(root, 'batch.json');
    await fs.writeFile(file, setup.stdout);
    const originalModels = () => ['model-one', 'model-two'].map(id =>
      ({name: id, id, vendor: 'synthetic', family: 'test', version: '1'}));
    const errors = [];
    let models = originalModels();
    let change;
    let consentDetail;
    let cancelDiscovery;
    let failHungDiscovery;
    let hangTimer;
    const vscode = {
      workspace: {isTrusted: true, workspaceFolders: [{name: 'synthetic', uri: {scheme: 'file', fsPath: root}}]},
      env: {appName: 'Synthetic VS Code'},
      version: 'synthetic',
      window: {
        async showQuickPick(items) {return items[0];},
        async showOpenDialog() {return [{scheme: 'file', fsPath: file}];},
        async showWarningMessage(message, options) {
          consentDetail = options.detail;
          models = change(originalModels());
          return 'Authorize exact batch';
        },
        async showErrorMessage(message) {errors.push(message);},
        async showInformationMessage() {assert.fail('Inventory drift must not finish the batch');},
        async withProgress(options, callback) {
          const token = {
            isCancellationRequested: false,
            onCancellationRequested(listener) {
              cancelDiscovery = () => {token.isCancellationRequested = true; listener();};
              return {dispose() {cancelDiscovery = undefined;}};
            }
          };
          return callback({}, token);
        }
      },
      lm: {async selectChatModels() {
        if (models === null) throw new Error('Synthetic discovery failure');
        if (models === 'hang') {
          hangTimer = setTimeout(() => failHungDiscovery(new Error('batch remained busy')), 1000);
          cancelDiscovery?.();
          return new Promise(() => {});
        }
        return models;
      }},
      ProgressLocation: {Notification: 1},
      commands: {registerCommand(name, handler) {
        if (name === 'sdlc.runtime.runBatch') vscode.runBatch = handler;
        return {dispose() {}};
      }}
    };
    const original = Module._load;
    try {
      Module._load = function (name, ...args) {
        return name === 'vscode' ? vscode : original.call(this, name, ...args);
      };
      delete require.cache[require.resolve('../extension')];
      require('../extension').activate({subscriptions: []});
    } finally {Module._load = original;}
    for (const [drift, expectedCode] of [
      [items => items.slice(1), 'E_MODEL_UNAVAILABLE'],
      [items => items.map(item => item.id === 'model-one' ? {...item, vendor: 'other-vendor'} : item), 'E_MODEL_UNAVAILABLE'],
      [items => items.map(item => item.id === 'model-one' ? {...item, family: 'other'} : item), 'E_MODEL_UNAVAILABLE'],
      [items => items.map(item => item.id === 'model-one' ? {...item, version: '2'} : item), 'E_MODEL_UNAVAILABLE'],
      [() => {models[0].vendor = 'mutated-vendor'; return models;}, 'E_MODEL_UNAVAILABLE'],
      [items => [...items, {...items[0], vendor: 'other-vendor'}], 'E_MODEL_UNAVAILABLE'],
      [() => null, 'E_PROVIDER_DISCOVERY_UNKNOWN']
    ]) {
      models = originalModels();
      change = drift;
      await vscode.runBatch();
      assert.ok(errors.at(-1).includes(expectedCode), errors.at(-1));
      assert.match(consentDetail, /model-one.*synthetic.*test.*1/i);
      const controls = JSON.parse(await fs.readFile(
        path.join(root, '.git', 'sdlc', 'execution-controls.json'), 'utf8'
      ));
      assert.deepEqual(controls.batchApprovals, {});
      assert.equal(await fs.stat(path.join(root, '.git', 'sdlc', 'bounded-runtime.json')).then(
        () => true, error => {if (error.code === 'ENOENT') return false; throw error;}
      ), false);
    }
    models = originalModels();
    change = () => 'hang';
    const errorsBeforeCancellation = errors.length;
    const hung = new Promise((_, reject) => {failHungDiscovery = reject;});
    try {
      await Promise.race([vscode.runBatch(), hung]);
    } finally {clearTimeout(hangTimer);}
    assert.equal(errors.length, errorsBeforeCancellation);
    const controls = JSON.parse(await fs.readFile(
      path.join(root, '.git', 'sdlc', 'execution-controls.json'), 'utf8'
    ));
    assert.deepEqual(controls.batchApprovals, {});
    models = originalModels();
    vscode.window.showWarningMessage = async () => undefined;
    await vscode.runBatch();
    assert.equal(errors.length, errorsBeforeCancellation, 'Cancellation must release the busy barrier');
  } finally {await fs.rm(root, {recursive: true, force: true, maxRetries: 10, retryDelay: 100});}
});

for (const declined of ['commands', 'runtime']) {
  test(`execute selection requires separate exact-command consent; declining ${declined} starts nothing`,
    { skip: declined === 'runtime' && process.platform !== 'win32' }, async () => {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'sdlc-runtime-execute-ui-'));
    try {
      const setup = spawnSync('python', ['-B', '-c', [
        'import json,pathlib,sys',
        'from tests.test_bounded_runtime import fixture',
        'p,b=fixture(sys.argv[1])',
        'b["allowedActions"].append("execute")',
        'print(json.dumps({"brief":b,"executable":str(pathlib.Path(sys.executable).resolve())}))'
      ].join(';'), root], { cwd: path.resolve(__dirname, '..', '..', '..'), encoding: 'utf8' });
      assert.equal(setup.status, 0, setup.stderr);
      const data = JSON.parse(setup.stdout);
      const briefFile = path.join(root, 'brief.json');
      const commandsFile = path.join(root, 'commands.json');
      await fs.writeFile(briefFile, JSON.stringify(data.brief));
      const commands = [{ id: 'check', executable: data.executable,
        argv: ['-I', '-S', '-c', 'pass'], cwd: root, timeoutMs: 1000, maxOutputBytes: 1024 }];
      await fs.writeFile(commandsFile, JSON.stringify(commands));
      let callback;
      let files = 0;
      const confirmations = [];
      const errors = [];
      const vscode = {
        workspace: { isTrusted: true, workspaceFolders: [{ name: 'synthetic', uri: { scheme: 'file', fsPath: root } }] },
        env: {},
        window: {
          async showQuickPick(items) { return items[0]; },
          async showOpenDialog() { return [{ scheme: 'file', fsPath: files++ ? commandsFile : briefFile }]; },
          async showErrorMessage(message) { errors.push(message); },
          async showWarningMessage(message, options) {
            confirmations.push({ message, detail: options.detail });
            if (confirmations.length === 1) {
              assert.match(options.detail, /Each executable, argument, cwd, timeout and output bound/);
              assert.match(options.detail, /"timeoutMs": 1000/);
              return declined === 'commands' ? undefined : 'Authorize exact commands';
            }
            assert.match(options.detail, /Exact version-2 commands and executable digests/);
            assert.match(options.detail, /sha256:/);
            return undefined;
          },
          async withProgress() { assert.fail('Declined consent must not dispatch'); }
        },
        lm: { async selectChatModels() { return [{ name: 'synthetic', id: 'synthetic-model',
          vendor: 'synthetic', family: 'test', version: '1' }]; } },
        commands: { registerCommand(name, handler) {
          if (name === 'sdlc.runtime.run') callback = handler;
          return { dispose() {} };
        } }
      };
      const original = Module._load;
      let extension;
      try {
        Module._load = function (name, ...args) {
          return name === 'vscode' ? vscode : original.call(this, name, ...args);
        };
        delete require.cache[require.resolve('../extension')];
        extension = require('../extension');
      } finally { Module._load = original; }
      extension.activate({ subscriptions: [] });
      await callback();
      assert.deepEqual(errors, []);
      assert.equal(files, 2);
      assert.equal(confirmations.length, declined === 'commands' ? 1 : 2);
      const record = JSON.parse(await fs.readFile(path.join(root, '.git', 'sdlc', 'executions', 'feature-one.json'), 'utf8'));
      assert.equal(record.revisions.at(-1).events.some(item => item.type === 'TASK_STARTED'), false);
      await assert.rejects(fs.stat(path.join(root, '.git', 'sdlc', 'bounded-runtime.json')), { code: 'ENOENT' });
    } finally { await fs.rm(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }); }
  });
}
