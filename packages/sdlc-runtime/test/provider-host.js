'use strict';

const vscode = require('vscode');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const {createVscodeLanguageModelProvider} = require('../provider_adapter');

async function chunks(stream) {
  const result = [];
  for await (const chunk of stream) result.push(chunk);
  return result;
}

exports.run = async function () {
  const root = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
  assert.ok(root, 'Select only the isolated provider-host workspace');
  const descriptor = Object.getOwnPropertyDescriptor(vscode.lm, 'selectChatModels');
  assert.ok(descriptor && (descriptor.configurable || descriptor.writable),
    'The model discovery seam must be replaceable for an offline host trial');
  let discoveries = 0;
  let requests = 0;
  let model = {
    id: 'synthetic-host-model',
    name: 'OFFLINE SYNTHETIC HOST TEST ONLY',
    vendor: 'synthetic-offline',
    family: 'native-test',
    version: '1',
    async sendRequest(messages, options) {
      requests++;
      assert.equal(messages.length, 1);
      assert.deepEqual(options, {});
      return {text: (async function* () {
        yield 'first';
        await new Promise(resolve => setImmediate(resolve));
        yield 'second';
      })()};
    }
  };
  Object.defineProperty(vscode.lm, 'selectChatModels', {
    ...descriptor,
    value: async selector => {
      assert.deepEqual(selector, {});
      discoveries++;
      return [model];
    }
  });
  try {
    const extension = vscode.extensions.getExtension('sdlc.sdlc-runtime');
    assert.ok(extension);
    assert.equal(extension.isActive, false);
    const registry = await vscode.commands.executeCommand('sdlc.runtime.providers.discover.v1');
    assert.equal(extension.isActive, true);
    assert.equal(discoveries, 1);
    assert.equal(requests, 0, 'Discovery cannot make a model request');
    assert.equal(registry.providers[0].models[0].id, model.id);
    assert.equal(registry.providers[0].models[0].costInformation.source, 'unknown');
    assert.equal(registry.providers[1].availability, 'unavailable');

    const provider = createVscodeLanguageModelProvider(vscode);
    const response = await provider.generate(model, 'synthetic prompt', new AbortController().signal);
    assert.deepEqual(await chunks(response), ['first', 'second']);
    assert.equal(requests, 1);

    model = {
      ...model,
      async sendRequest() {
        requests++;
        return {text: (async function* () {
          yield 'partial';
          throw new Error('synthetic host stream failure');
        })()};
      }
    };
    const failed = await provider.generate(model, 'synthetic prompt', new AbortController().signal);
    await assert.rejects(chunks(failed), /synthetic host stream failure/);
    assert.equal(requests, 2);

    const cancelledBeforeDispatch = new AbortController();
    cancelledBeforeDispatch.abort();
    await assert.rejects(
      provider.generate(model, 'synthetic prompt', cancelledBeforeDispatch.signal),
      error => error.name === 'AbortError'
    );
    assert.equal(requests, 2);

    let resolveResponse;
    let cancellationToken;
    model = {
      ...model,
      sendRequest(_messages, _options, token) {
        requests++;
        cancellationToken = token;
        return new Promise(resolve => {resolveResponse = resolve;});
      }
    };
    const controller = new AbortController();
    const pending = provider.generate(model, 'synthetic prompt', controller.signal);
    controller.abort();
    assert.equal(cancellationToken.isCancellationRequested, true);
    resolveResponse({text: (async function* () { yield 'late'; })()});
    await assert.rejects(pending, error => error.name === 'AbortError');
    assert.equal(requests, 3);
    await fs.writeFile(path.join(root, 'host-result.json'), JSON.stringify({
      host: 'Visual Studio Code',
      version: vscode.version,
      providerDiscovery: 'explicit-read-only',
      syntheticSelections: discoveries,
      syntheticRequests: requests,
      streamSuccess: true,
      streamFailurePropagated: true,
      preDispatchCancellation: true,
      inFlightCancellation: true,
      actualProviderCalls: 0
    }, null, 2) + '\n');
  } catch (error) {
    await fs.writeFile(path.join(root, 'host-failure.json'), JSON.stringify({
      name: error.name,
      message: error.message,
      actualProviderCalls: 0
    }, null, 2) + '\n');
    throw error;
  } finally {
    Object.defineProperty(vscode.lm, 'selectChatModels', descriptor);
  }
};
