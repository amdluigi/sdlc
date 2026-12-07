'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {
  createVscodeLanguageModelRegistry,
  createRoutingConstraints,
  validateProviderAdapter,
  validateProviderRegistry
} = require(fs.existsSync(path.join(__dirname, 'sdlc-provider-contracts', 'registry.js'))
  ? './sdlc-provider-contracts/registry' : '../sdlc-provider-contracts/registry');
const {digest} = require('./bridge');

function abortError(message, code) {
  const error = new Error(message);
  error.name = 'AbortError';
  error.code = code;
  return error;
}

function createVscodeLanguageModelProvider(vscode) {
  const adapter = {
    kind: 'model',
    contractVersion: 1,
    async discover(signal) {
      if (signal?.aborted) {
        throw abortError('Provider discovery was cancelled locally','E_PROVIDER_DISCOVERY_CANCELLED');
      }
      if (typeof vscode.lm?.selectChatModels !== 'function') {
        return {
          models: [],
          registry: createVscodeLanguageModelRegistry([], 'unknown', 'language-model-api-unavailable')
        };
      }
      let models;
      let cancel;
      try {
        const request = vscode.lm.selectChatModels({});
        if (signal) {
          const cancelled = new Promise((_, reject) => {
            cancel = () => reject(abortError('Provider discovery was cancelled locally',
              'E_PROVIDER_DISCOVERY_CANCELLED'));
            signal.addEventListener('abort', cancel, {once: true});
            if (signal.aborted) cancel();
          });
          models = await Promise.race([request, cancelled]);
        } else {
          models = await request;
        }
      } catch {
        if (signal?.aborted) {
          throw abortError('Provider discovery was cancelled locally','E_PROVIDER_DISCOVERY_CANCELLED');
        }
        return {
          models: [],
          registry: createVscodeLanguageModelRegistry([], 'unknown', 'discovery-failed')
        };
      } finally {
        if (cancel) signal.removeEventListener('abort', cancel);
      }
      if (signal?.aborted) {
        throw abortError('Provider discovery was cancelled locally','E_PROVIDER_DISCOVERY_CANCELLED');
      }
      const registry = createVscodeLanguageModelRegistry(models);
      return {models, registry};
    },
    async generate(model, prompt, signal) {
      if (!model || typeof model.sendRequest !== 'function' ||
          typeof prompt !== 'string' || !signal || typeof signal.addEventListener !== 'function') {
        const error = new Error('Invalid VS Code language model request');
        error.code = 'E_PROVIDER_REQUEST';
        throw error;
      }
      if (signal.aborted) {
        throw abortError('Provider request was cancelled locally','E_PROVIDER_CANCELLED');
      }
      const cancellation = new vscode.CancellationTokenSource();
      let disposed = false;
      const dispose = () => {
        if (disposed) return;
        disposed = true;
        signal.removeEventListener('abort', cancel);
        cancellation.dispose();
      };
      const cancel = () => {
        cancellation.cancel();
        dispose();
      };
      signal.addEventListener('abort', cancel, {once: true});
      if (signal.aborted) cancel();
      try {
        if (signal.aborted) {
          throw abortError('Provider request was cancelled locally','E_PROVIDER_CANCELLED');
        }
        const response = await model.sendRequest(
          [vscode.LanguageModelChatMessage.User(prompt)], {}, cancellation.token
        );
        if (signal.aborted) {
          throw abortError('Provider request was cancelled locally','E_PROVIDER_CANCELLED');
        }
        return (async function* () {
          try {
            for await (const text of response.text) yield text;
          } finally {
            dispose();
          }
        })();
      } catch (error) {
        dispose();
        throw error;
      }
    }
  };
  return validateProviderAdapter(adapter, 'model');
}

function routingConstraints(registry, request) {
  validateProviderRegistry(registry);
  return createRoutingConstraints(registry, request, digest(registry));
}

module.exports = {createVscodeLanguageModelProvider, routingConstraints};
