'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {
  createVscodeLanguageModelRegistry,
  validateProviderAdapter,
  validateProviderRegistry
} = require('../../sdlc-provider-contracts/registry');
const {createVscodeLanguageModelProvider, routingConstraints} = require('../provider_adapter');

function model(id = 'model-one') {
  return {id, vendor: 'vendor-one', name: 'Model One', family: 'family', version: '1'};
}

test('registry routing uses exact unambiguous available identities and intersected declarations', () => {
  const registry = createVscodeLanguageModelRegistry([model()]);
  const request = {
    schemaVersion:1, kind:'sdlc-registry-routing-request',
    models:[{id:'model-one',providerId:'vscode-language-model',vendor:'vendor-one'}],
    tasks:[{id:'task-one',requiredCapabilities:['chat','tool-use']}]
  };
  registry.providers[0].models[0].capabilities.push('tool-use');
  const constraints = routingConstraints(registry,request);
  assert.deepEqual(constraints.models[0].capabilities,['chat','streaming']);
  assert.deepEqual(constraints.tasks,request.tasks);
  assert.deepEqual(constraints,routingConstraints(registry,request));
  assert.throws(() => routingConstraints(registry,{...request,models:[
    {...request.models[0],vendor:'different'}
  ]}), {code:'E_PROVIDER_ROUTING_IDENTITY'});
  const duplicate = createVscodeLanguageModelRegistry([model(),{...model(),vendor:'vendor-two'}]);
  assert.throws(() => routingConstraints(duplicate,request), {code:'E_PROVIDER_ROUTING_IDENTITY'});
  const unavailable = createVscodeLanguageModelRegistry([], 'unknown', 'discovery-failed');
  assert.throws(() => routingConstraints(unavailable,request), {code:'E_PROVIDER_ROUTING_IDENTITY'});
  for (const invalid of [
    {...request,extra:true},
    {...request,models:[request.models[0],request.models[0]]},
    {...request,tasks:[{id:'task-one',requiredCapabilities:['workspace-edit']}]},
    {...request,tasks:[{id:'task-one',requiredCapabilities:['chat','chat']}]},
    {...request,tasks:[{id:'TASK',requiredCapabilities:[]}]}
  ]) {
    assert.throws(() => routingConstraints(registry,invalid), {code:'E_PROVIDER_CONTRACT'});
  }
});

test('registry constraints are consumed by the real offline Python router', () => {
  const ids = ['model-one','model-two','model-three'];
  const registry = createVscodeLanguageModelRegistry(ids.map(id => model(id)));
  const constraints = routingConstraints(registry, {
    schemaVersion:1, kind:'sdlc-registry-routing-request',
    models:ids.map(id => ({id,providerId:'vscode-language-model',vendor:'vendor-one'})),
    tasks:[{id:'implement',requiredCapabilities:['chat']}]
  });
  const script = [
    'import json, sys',
    'from tests.test_execution_routing import plan, batch, inventory, routing_policy',
    'import execution_routing as routing',
    'p = plan()',
    'c = json.load(sys.stdin)',
    'proposal = routing.propose_routing(p, batch(p), inventory(), routing_policy(), c)',
    'report = routing.explain_routing(p, batch(p), inventory(), routing_policy(), proposal, c)',
    'print(json.dumps(report))'
  ].join('\n');
  const result = spawnSync('python',['-B','-c',script],{
    cwd:path.resolve(__dirname,'..','..','..'), input:JSON.stringify(constraints), encoding:'utf8',
    env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}
  });
  assert.ifError(result.error);
  assert.equal(result.status,0,result.stderr);
  const report = JSON.parse(result.stdout);
  assert.equal(report.capabilityEvidence,'registry-declared-unverified');
  assert.equal(report.registryDigest,constraints.registryDigest);
  const selected = report.decisions[0].candidates.find(candidate => candidate.modelId === 'model-one');
  assert.equal(selected.providerId,'vscode-language-model');
  assert.equal(selected.vendor,'vendor-one');
  assert.equal(selected.meetsDeclaredConstraints,true);
});

test('malformed discovered models fail with an explicit provider contract error', () => {
  for (const invalid of [null, {}, {...model(), id: 42}]) {
    assert.throws(
      () => createVscodeLanguageModelRegistry([invalid]),
      error => error.code === 'E_PROVIDER_CONTRACT'
    );
  }
});

test('duplicate models and non-available inventories fail closed', () => {
  assert.throws(
    () => createVscodeLanguageModelRegistry([model(), model()]),
    {code: 'E_PROVIDER_CONTRACT'}
  );
  assert.throws(
    () => createVscodeLanguageModelRegistry([model()], 'unknown', 'discovery-failed'),
    {code: 'E_PROVIDER_CONTRACT'}
  );
});

test('provider adapters cannot mix model and agent operations', () => {
  assert.throws(
    () => validateProviderAdapter({
      kind: 'model', discover() {}, generate() {}, startSession() {}
    }, 'model'),
    {code: 'E_PROVIDER_KIND_MISMATCH'}
  );
  assert.throws(
    () => validateProviderAdapter({
      kind: 'agent', discover() {}, startSession() {}, sendMessage() {}, subscribe() {}, cancel() {},
      generate() {}
    }, 'agent'),
    {code: 'E_PROVIDER_KIND_MISMATCH'}
  );
});

test('model descriptors cannot claim autonomous agent capabilities', () => {
  for (const capability of ['workspace-read','workspace-edit','terminal-execution','parallel-sessions']) {
    const registry = createVscodeLanguageModelRegistry([model()]);
    registry.providers[0].models[0].capabilities.push(capability);
    assert.throws(() => validateProviderRegistry(registry), {code:'E_PROVIDER_CONTRACT'});
  }
  const registry = createVscodeLanguageModelRegistry([model()]);
  registry.providers[0].models[0].capabilities.push('tool-use');
  assert.equal(validateProviderRegistry(registry),registry);
});

test('model and agent adapters reject inherited operations of the other kind', () => {
  class ModelWithAgentOperation {
    constructor() {this.kind = 'model';}
    discover() {}
    generate() {}
    startSession() {}
  }
  class AgentWithModelOperation {
    constructor() {this.kind = 'agent';}
    discover() {}
    startSession() {}
    sendMessage() {}
    subscribe() {}
    cancel() {}
    generate() {}
  }
  assert.throws(() => validateProviderAdapter(new ModelWithAgentOperation(),'model'),
    {code:'E_PROVIDER_KIND_MISMATCH'});
  assert.throws(() => validateProviderAdapter(new AgentWithModelOperation(),'agent'),
    {code:'E_PROVIDER_KIND_MISMATCH'});
  class Model {
    constructor() {this.kind = 'model'; this.contractVersion = 1;}
    discover() {}
    generate() {}
  }
  const valid = new Model();
  assert.equal(validateProviderAdapter(valid,'model'),valid);
});

test('provider adapters must declare the supported contract version', () => {
  for (const version of [undefined,0,2,'1',true]) {
    const adapter = {kind:'model',discover() {},generate() {}};
    if (version !== undefined) adapter.contractVersion = version;
    assert.throws(() => validateProviderAdapter(adapter,'model'), {code:'E_PROVIDER_CONTRACT'});
  }
  const adapter = {kind:'model',contractVersion:1,discover() {},generate() {}};
  assert.equal(validateProviderAdapter(adapter,'model'),adapter);
});

test('failed native model discovery reports unknown availability, not empty availability', async () => {
  const provider = createVscodeLanguageModelProvider({
    lm: {async selectChatModels() { throw new Error('offline test failure'); }}
  });
  const discovered = await provider.discover();
  assert.deepEqual(discovered.models, []);
  assert.equal(discovered.registry.providers[0].availability, 'unknown');
  assert.equal(discovered.registry.providers[0].reasonCode, 'discovery-failed');
});

test('cancellation settles pending native model discovery without waiting for the host', async () => {
  let release;
  const provider = createVscodeLanguageModelProvider({
    lm: {selectChatModels() {return new Promise(resolve => {release = resolve;});}}
  });
  const controller = new AbortController();
  const pending = provider.discover(controller.signal);
  controller.abort();
  let timer;
  try {
    await assert.rejects(Promise.race([
      pending,
      new Promise((_, reject) => {timer = setTimeout(() => reject(new Error('discovery remained pending')), 200);})
    ]), {name: 'AbortError', code: 'E_PROVIDER_DISCOVERY_CANCELLED'});
  } finally {
    clearTimeout(timer);
    release([]);
  }
});

test('native model response streams dispose cancellation resources on success and failure', async () => {
  let disposed = 0;
  const vscode = {
    LanguageModelChatMessage: {User: value => ({value})},
    CancellationTokenSource: class {
      token = {};
      cancel() {}
      dispose() {disposed++;}
    }
  };
  const provider = createVscodeLanguageModelProvider(vscode);
  const response = async function* () {
    yield 'first';
    yield 'second';
  };
  const stream = await provider.generate(
    {async sendRequest() {return {text: response()};}}, 'prompt', new AbortController().signal
  );
  const chunks = [];
  for await (const chunk of stream) chunks.push(chunk);
  assert.deepEqual(chunks, ['first', 'second']);
  assert.equal(disposed, 1);

  const failed = await provider.generate({
    async sendRequest() {
      return {text: (async function* () {
        yield 'partial';
        throw new Error('synthetic stream failure');
      })()};
    }
  }, 'prompt', new AbortController().signal);
  await assert.rejects(async () => {
    for await (const chunk of failed) void chunk;
  }, /synthetic stream failure/);
  assert.equal(disposed, 2);
});

test('native model cancellation cancels and disposes the local token source', async () => {
  let cancelled = 0;
  let disposed = 0;
  const provider = createVscodeLanguageModelProvider({
    LanguageModelChatMessage: {User: value => ({value})},
    CancellationTokenSource: class {
      token = {};
      cancel() {cancelled++;}
      dispose() {disposed++;}
    }
  });
  const controller = new AbortController();
  const stream = await provider.generate({
    async sendRequest() {
      return {text: (async function* () { yield 'unused'; })()};
    }
  }, 'prompt', controller.signal);
  controller.abort();
  assert.equal(cancelled, 1);
  assert.equal(disposed, 1);
  void stream;
});

test('native model generation does not dispatch an already-cancelled request', async () => {
  const provider = createVscodeLanguageModelProvider({
    LanguageModelChatMessage: {User: value => ({value})},
    CancellationTokenSource: class {
      token = {};
      cancel() {}
      dispose() {}
    }
  });
  const controller = new AbortController();
  controller.abort();
  let requests = 0;
  await assert.rejects(provider.generate({
    async sendRequest() {
      requests++;
      return {text: (async function* () { yield 'unexpected'; })()};
    }
  }, 'prompt', controller.signal), error => error.name === 'AbortError');
  assert.equal(requests, 0);
});

test('native model generation rejects a response that arrives after local cancellation', async () => {
  let resolveResponse;
  let cancelled = 0;
  let disposed = 0;
  const provider = createVscodeLanguageModelProvider({
    LanguageModelChatMessage: {User: value => ({value})},
    CancellationTokenSource: class {
      token = {};
      cancel() {cancelled++;}
      dispose() {disposed++;}
    }
  });
  const controller = new AbortController();
  const pending = provider.generate({
    sendRequest() {
      return new Promise(resolve => {resolveResponse = resolve;});
    }
  }, 'prompt', controller.signal);
  controller.abort();
  resolveResponse({text: (async function* () { yield 'late'; })()});
  await assert.rejects(pending, error => error.name === 'AbortError');
  assert.equal(cancelled, 1);
  assert.equal(disposed, 1);
});
