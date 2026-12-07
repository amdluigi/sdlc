'use strict';

const CAPABILITIES = new Set([
  'chat', 'streaming', 'workspace-read', 'workspace-edit', 'terminal-execution',
  'structured-output', 'tool-use', 'cancellation', 'parallel-sessions', 'usage-reporting'
]);
const AUTONOMOUS_CAPABILITIES = new Set([
  'workspace-read', 'workspace-edit', 'terminal-execution', 'parallel-sessions'
]);
const AVAILABILITY = new Set(['available', 'unavailable', 'unknown']);
const QUALIFICATION = new Set(['unqualified', 'qualified', 'experimental']);
const PROVIDER_REQUIRED = [
  'id', 'name', 'kind', 'contractVersion', 'sdlcCompatibility',
  'capabilities', 'availability', 'qualification'
];
const MODEL_REQUIRED = [
  'id', 'providerId', 'vendor', 'name', 'family', 'version',
  'capabilities', 'costInformation'
];

function fail(code, message) {
  const error = new Error(message);
  error.code = code;
  throw error;
}

function exactObject(value, required, optional, path) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    fail('E_PROVIDER_CONTRACT', `${path} must be an object`);
  }
  for (const key of required) {
    if (!Object.hasOwn(value, key)) fail('E_PROVIDER_CONTRACT', `${path}.${key} is required`);
  }
  const allowed = new Set([...required, ...optional]);
  for (const key of Object.keys(value)) {
    if (!allowed.has(key)) fail('E_PROVIDER_CONTRACT', `${path}.${key} is unsupported`);
  }
}

function text(value, path, maxLength = 128) {
  if (typeof value !== 'string' || value.length === 0 || value.length > maxLength ||
      value.trim() !== value || /[\u0000-\u001f\u007f]/.test(value)) {
    fail('E_PROVIDER_CONTRACT', `${path} must be bounded printable text`);
  }
}

function stringSet(value, path, allowed) {
  if (!Array.isArray(value) || value.length > 16) {
    fail('E_PROVIDER_CONTRACT', `${path} must be a bounded list`);
  }
  const seen = new Set();
  for (const item of value) {
    if (typeof item !== 'string' || !allowed.has(item) || seen.has(item)) {
      fail('E_PROVIDER_CONTRACT', `${path} contains an invalid or duplicate value`);
    }
    seen.add(item);
  }
}

function validateCostInformation(value, path) {
  exactObject(value, ['source'], ['inputPrice', 'outputPrice', 'currency'], path);
  if (!['authoritative', 'configured', 'unknown'].includes(value.source)) {
    fail('E_PROVIDER_CONTRACT', `${path}.source is unsupported`);
  }
  const hasPrice = Object.hasOwn(value, 'inputPrice') || Object.hasOwn(value, 'outputPrice') ||
    Object.hasOwn(value, 'currency');
  if (value.source === 'unknown' && hasPrice) {
    fail('E_PROVIDER_CONTRACT', `${path} cannot invent prices for unknown cost`);
  }
  for (const key of ['inputPrice', 'outputPrice']) {
    if (Object.hasOwn(value, key) &&
        (typeof value[key] !== 'number' || !Number.isFinite(value[key]) || value[key] < 0)) {
      fail('E_PROVIDER_CONTRACT', `${path}.${key} must be a nonnegative finite number`);
    }
  }
  if (Object.hasOwn(value, 'currency')) text(value.currency, `${path}.currency`, 16);
}

function validateModel(model, providerId, identities) {
  exactObject(model, MODEL_REQUIRED, [], '/providers/models');
  for (const key of MODEL_REQUIRED.slice(0, 6)) text(model[key], `/providers/models/${key}`);
  if (model.providerId !== providerId) {
    fail('E_PROVIDER_CONTRACT', 'model provider identity does not match its registry entry');
  }
  stringSet(model.capabilities, '/providers/models/capabilities', CAPABILITIES);
  if ([...AUTONOMOUS_CAPABILITIES].some(capability => model.capabilities.includes(capability))) {
    fail('E_PROVIDER_CONTRACT', 'models cannot claim autonomous workspace capabilities');
  }
  validateCostInformation(model.costInformation, '/providers/models/costInformation');
  const identity = `${model.providerId}\u0000${model.vendor}\u0000${model.id}`;
  if (identities.has(identity)) fail('E_PROVIDER_CONTRACT', 'duplicate model identity');
  identities.add(identity);
}

function validateProviderRegistry(registry) {
  exactObject(registry, ['schemaVersion', 'providers'], [], '');
  if (registry.schemaVersion !== 1) fail('E_PROVIDER_CONTRACT', 'provider registry version is unsupported');
  if (!Array.isArray(registry.providers) || registry.providers.length > 32) {
    fail('E_PROVIDER_CONTRACT', 'providers must be a bounded list');
  }
  const providerIds = new Set();
  const modelIdentities = new Set();
  for (const provider of registry.providers) {
    exactObject(provider, PROVIDER_REQUIRED, ['models', 'reasonCode'], '/providers');
    for (const key of ['id', 'name', 'sdlcCompatibility']) text(provider[key], `/providers/${key}`);
    if (!['model', 'agent'].includes(provider.kind) || provider.contractVersion !== 1 ||
        !AVAILABILITY.has(provider.availability) || !QUALIFICATION.has(provider.qualification)) {
      fail('E_PROVIDER_CONTRACT', 'provider kind, version, availability, or qualification is unsupported');
    }
    stringSet(provider.capabilities, '/providers/capabilities', CAPABILITIES);
    if (providerIds.has(provider.id)) fail('E_PROVIDER_CONTRACT', 'duplicate provider identity');
    providerIds.add(provider.id);
    if (Object.hasOwn(provider, 'reasonCode')) {
      text(provider.reasonCode, '/providers/reasonCode', 64);
      if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(provider.reasonCode)) {
        fail('E_PROVIDER_CONTRACT', '/providers/reasonCode is invalid');
      }
    }
    if (provider.kind === 'model') {
      if (!Array.isArray(provider.models) || provider.models.length > 256) {
        fail('E_PROVIDER_CONTRACT', 'model providers require a bounded model list');
      }
      if ([...AUTONOMOUS_CAPABILITIES].some(capability => provider.capabilities.includes(capability))) {
        fail('E_PROVIDER_CONTRACT', 'model providers cannot claim autonomous workspace capabilities');
      }
      for (const model of provider.models) validateModel(model, provider.id, modelIdentities);
      if (provider.availability === 'available' && provider.models.length === 0 ||
          provider.availability !== 'available' && provider.models.length !== 0) {
        fail('E_PROVIDER_CONTRACT', 'model availability must match the discovered inventory');
      }
    } else if (Object.hasOwn(provider, 'models')) {
      fail('E_PROVIDER_CONTRACT', 'agent providers cannot contain model inventory');
    }
    if (provider.availability !== 'available' && !provider.reasonCode) {
      fail('E_PROVIDER_CONTRACT', 'unavailable and unknown providers require a reason code');
    }
  }
  return registry;
}

function createRoutingConstraints(registry, request, registryDigest) {
  validateProviderRegistry(registry);
  exactObject(request, ['schemaVersion', 'kind', 'models', 'tasks'], [], '/request');
  if (request.schemaVersion !== 1 || request.kind !== 'sdlc-registry-routing-request' ||
      typeof registryDigest !== 'string' || !/^sha256:[0-9a-f]{64}$/.test(registryDigest)) {
    fail('E_PROVIDER_CONTRACT', 'routing request version, kind, or registry digest is unsupported');
  }
  if (!Array.isArray(request.models) || request.models.length > 256 ||
      !Array.isArray(request.tasks) || request.tasks.length > 256) {
    fail('E_PROVIDER_CONTRACT', 'routing models and tasks must be bounded lists');
  }
  const modelIds = new Set(), taskIds = new Set();
  const models = request.models.map(selection => {
    exactObject(selection, ['id', 'providerId', 'vendor'], [], '/request/models');
    for (const key of ['id', 'providerId', 'vendor']) text(selection[key], `/request/models/${key}`);
    if (!/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$/.test(selection.id) || modelIds.has(selection.id)) {
      fail('E_PROVIDER_CONTRACT', 'routing model identities must be unique valid model IDs');
    }
    modelIds.add(selection.id);
    const matches = registry.providers.flatMap(provider =>
      provider.kind === 'model' ? provider.models.filter(model => model.id === selection.id)
        .map(model => ({provider, model})) : []);
    if (matches.length !== 1 || matches[0].provider.id !== selection.providerId ||
        matches[0].model.vendor !== selection.vendor || matches[0].provider.availability !== 'available') {
      fail('E_PROVIDER_ROUTING_IDENTITY', 'routing model identity is unavailable or ambiguous');
    }
    const {provider, model} = matches[0];
    return {id:selection.id, providerId:provider.id, vendor:model.vendor,
      capabilities:model.capabilities.filter(capability => provider.capabilities.includes(capability)).sort()};
  });
  const tasks = request.tasks.map(task => {
    exactObject(task, ['id', 'requiredCapabilities'], [], '/request/tasks');
    text(task.id, '/request/tasks/id');
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(task.id) || taskIds.has(task.id)) {
      fail('E_PROVIDER_CONTRACT', 'routing task identities must be unique valid task IDs');
    }
    taskIds.add(task.id);
    stringSet(task.requiredCapabilities, '/request/tasks/requiredCapabilities',
      new Set([...CAPABILITIES].filter(value => !AUTONOMOUS_CAPABILITIES.has(value))));
    return {id:task.id, requiredCapabilities:[...task.requiredCapabilities]};
  });
  return {schemaVersion:2, kind:'sdlc-model-capability-constraints',
    registryDigest, models, tasks};
}

function createVscodeLanguageModelRegistry(models, availability, reasonCode) {
  if (!Array.isArray(models)) fail('E_PROVIDER_CONTRACT', 'language model inventory must be a list');
  const modelDescriptors = models.map(model => {
    if (!model || typeof model !== 'object' || Array.isArray(model)) {
      fail('E_PROVIDER_CONTRACT', 'language model inventory entries must be objects');
    }
    return {
      id: model.id,
      providerId: 'vscode-language-model',
      vendor: model.vendor,
      name: model.name,
      family: model.family,
      version: model.version,
      capabilities: ['chat', 'streaming'],
      costInformation: {source: 'unknown'}
    };
  });
  const observedAvailability = availability || (modelDescriptors.length ? 'available' : 'unavailable');
  if (observedAvailability !== 'available' && modelDescriptors.length !== 0) {
    fail('E_PROVIDER_CONTRACT', 'non-available model providers cannot expose a model inventory');
  }
  const modelProvider = {
    id: 'vscode-language-model',
    name: 'VS Code Language Model API',
    kind: 'model',
    contractVersion: 1,
    sdlcCompatibility: '1.x',
    capabilities: ['chat', 'streaming'],
    availability: observedAvailability,
    qualification: 'qualified',
    models: observedAvailability === 'available' ? modelDescriptors : [],
    ...(reasonCode || (!modelDescriptors.length && observedAvailability === 'unavailable')
      ? {reasonCode: reasonCode || 'no-models-available'} : {})
  };
  const agentProvider = {
    id: 'vscode-agent-sessions',
    name: 'VS Code agent sessions',
    kind: 'agent',
    contractVersion: 1,
    sdlcCompatibility: '1.x',
    capabilities: [],
    availability: 'unavailable',
    qualification: 'unqualified',
    reasonCode: 'session-lifecycle-api-unavailable'
  };
  const registry = validateProviderRegistry({
    schemaVersion: 1,
    providers: [modelProvider, agentProvider]
  });
  registry.providers[0].models.sort((left, right) =>
    left.vendor.localeCompare(right.vendor) || left.id.localeCompare(right.id));
  return registry;
}

function validateProviderAdapter(adapter, kind) {
  if (!adapter || typeof adapter !== 'object' || Array.isArray(adapter) || adapter.kind !== kind) {
    fail('E_PROVIDER_KIND_MISMATCH', 'adapter kind does not match its registration');
  }
  const required = kind === 'model'
    ? ['discover', 'generate']
    : kind === 'agent'
      ? ['discover', 'startSession', 'sendMessage', 'subscribe', 'cancel']
      : null;
  if (!required) fail('E_PROVIDER_KIND_MISMATCH', 'provider kind is unsupported');
  const forbidden = kind === 'model'
    ? ['startSession', 'sendMessage', 'subscribe', 'cancel']
    : ['generate'];
  if (required.some(method => typeof adapter[method] !== 'function') ||
      forbidden.some(method => method in adapter)) {
    fail('E_PROVIDER_KIND_MISMATCH', 'adapter operations do not match its provider kind');
  }
  if (adapter.contractVersion !== 1) {
    fail('E_PROVIDER_CONTRACT', 'adapter contract version is unsupported');
  }
  return adapter;
}

module.exports = {
  createVscodeLanguageModelRegistry,
  createRoutingConstraints,
  validateProviderAdapter,
  validateProviderRegistry
};
