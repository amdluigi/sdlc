'use strict';

const fs = require('node:fs/promises');
const path = require('node:path');
const vscode = require('vscode');
const { createBridge, previewCapabilities, digest } = require('./bridge');
const { run } = require('./driver');
const { createVscodeLanguageModelProvider, routingConstraints } = require('./provider_adapter');
const modelProvider = createVscodeLanguageModelProvider(vscode);

const LIMITS = Object.freeze({ maxIterations: 8, maxToolCalls: 16, maxInputBytes: 131072,
  maxOutputBytes: 131072, maxWallMs: 120000 });
const MAX_BATCH_FILE_BYTES = 2 * 1024 * 1024;
let busy = false;

async function command() {
  if (busy) throw new Error('A local bounded worker is already active');
  busy = true;
  try { await runCommand(); }
  finally { busy = false; }
}

async function runCommand() {
  if (!vscode.workspace.isTrusted) throw new Error('A trusted local workspace is required');
  if (vscode.env.remoteName) throw new Error('Only a local extension host is supported');
  const folders = (vscode.workspace.workspaceFolders || []).filter(folder => folder.uri.scheme === 'file');
  const folder = await vscode.window.showQuickPick(folders.map(item => ({
    label: item.name, description: item.uri.fsPath, folder: item
  })), { title: 'Select the explicitly approved execution project', ignoreFocusOut: true });
  if (!folder) return;
  const chosen = await vscode.window.showOpenDialog({ canSelectMany: false, filters: { 'Task brief': ['json'] },
    title: 'Select a current manager-bound task brief' });
  if (!chosen?.length || chosen[0].scheme !== 'file') return;
  const info = await fs.lstat(chosen[0].fsPath);
  if (!info.isFile() || info.isSymbolicLink() || info.size > 2 * 1024 * 1024) {
    throw new Error('Brief must be a bounded regular local JSON file');
  }
  const brief = JSON.parse(await fs.readFile(chosen[0].fsPath, 'utf8'));
  const role = await vscode.window.showQuickPick(['developer', 'architecture', 'testing', 'review'],
    { title: 'Select the role matching the approved task' });
  if (!role) return;
  const discovery = await modelProvider.discover();
  const models = discovery.models;
  if (!models.length) {
    await vscode.window.showErrorMessage(
      discovery.registry.providers[0].availability === 'unknown'
        ? `Language model discovery is unknown (${discovery.registry.providers[0].reasonCode}); no work was started.`
        : 'No language model is available. Configure a provider in this editor before running a bounded worker.'
    );
    return;
  }
  const selected = await vscode.window.showQuickPick(models.map(model => ({
    label: model.name, description: `${model.vendor} / ${model.id}`,
    detail: `${model.family} / ${model.version}`, model
  })), { title: 'Select the provider/model for this one bounded run; prices are unknown', ignoreFocusOut: true });
  if (!selected) return;
  const model = selected.model;
  const bridge = createBridge(folder.folder.uri.fsPath);
  let commands;
  if (brief.allowedActions.includes('execute')) {
    const selection = await vscode.window.showOpenDialog({ canSelectMany: false,
      filters: { 'Exact command definitions': ['json'] },
      title: 'Select separately approved exact executable/argv definitions; no shell or install' });
    if (!selection?.length || selection[0].scheme !== 'file') return;
    const metadata = await fs.lstat(selection[0].fsPath);
    if (!metadata.isFile() || metadata.isSymbolicLink() || metadata.size > 65536) {
      throw new Error('Command definitions must be a bounded regular local JSON file');
    }
    commands = JSON.parse(await fs.readFile(selection[0].fsPath, 'utf8'));
    const consent = await vscode.window.showWarningMessage('Authorize these exact local commands?', {
      modal: true, detail: [
        `Project/cwd: ${folder.folder.uri.fsPath}`,
        JSON.stringify(commands, null, 2),
        'Each executable, argument, cwd, timeout and output bound is separately authorized.',
        'No shell, install, network, OS sandbox, retry or automatic acceptance.',
        'Only command IDs will be offered to the worker. Commands run with your local account permissions.'
      ].join('\n')
    }, 'Authorize exact commands');
    if (consent !== 'Authorize exact commands') return;
  }
  const envelope = await bridge(commands ? 'prepare_execute' : 'prepare', {
    executionId: brief.binding.executionId, brief, role,
    model: { id: model.id, vendor: model.vendor, family: model.family, version: model.version }, limits: LIMITS,
    ...(commands ? { commands } : {})
  });
  const confirmed = await vscode.window.showWarningMessage('Authorize this one bounded model run?', {
    modal: true,
    detail: [
      `Project: ${envelope.request.projectRoot}`,
      `Provider/model: ${model.vendor} / ${model.id} / ${model.family} / ${model.version}`,
      `Native request digest: ${digest(envelope.request)}`,
      `Runtime/model/limits digest: ${digest(envelope)}`,
      `Limits: ${JSON.stringify(LIMITS)}`,
      `Actions: ${brief.allowedActions.join(', ')}`,
      `Owned files: ${brief.ownership.join(', ')}`,
      `Readable guidance: ${brief.guidance.join(', ')}`,
      ...(commands ? [`Exact version-2 commands and executable digests: ${JSON.stringify(envelope.commands)}`] : []),
      'This sends the brief and requested approved file content to the selected model.',
      `No monetary cap, ${commands ? 'unlisted command, ' : 'execute, '}retry, automatic acceptance, telemetry or transcript storage.`,
      'Cancellation stops local progress, not confirmed remote work. Real routing/billing remain unqualified.'
    ].join('\n')
  }, 'Authorize once');
  if (confirmed !== 'Authorize once') return;
  await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification,
      title: 'SDLC bounded worker (local cancellation only)', cancellable: true }, async (_, token) => {
      const controller = new AbortController();
      const subscription = token.onCancellationRequested(() => controller.abort());
      if (token.isCancellationRequested) controller.abort();
      try {
        await run({ envelope, bridge, signal: controller.signal,
          respond: (prompt, signal) => modelProvider.generate(model, prompt, signal)
        });
      } finally { subscription.dispose(); }
  });
  vscode.window.showInformationMessage('Worker receipt recorded. Independent manager acceptance is still required.');
}

async function batchCommand() {
  if (busy) throw new Error('A local bounded worker is already active');
  busy = true;
  try { await runBatchCommand(); }
  finally { busy = false; }
}

async function readBoundedJsonFile(uri, label) {
  const info = await fs.lstat(uri.fsPath);
  if (!info.isFile() || info.isSymbolicLink() || info.size > MAX_BATCH_FILE_BYTES) {
    throw new Error(`${label} must be a bounded regular local JSON file`);
  }
  const handle = await fs.open(uri.fsPath, 'r');
  let bytes;
  try {
    const opened = await handle.stat();
    if (!opened.isFile() || opened.size > MAX_BATCH_FILE_BYTES) {
      throw new Error(`${label} must be a bounded regular local JSON file`);
    }
    const buffer = Buffer.alloc(MAX_BATCH_FILE_BYTES + 1);
    let offset = 0;
    while (offset < buffer.length) {
      const { bytesRead } = await handle.read(buffer, offset, buffer.length - offset, offset);
      if (!bytesRead) break;
      offset += bytesRead;
    }
    if (offset > MAX_BATCH_FILE_BYTES || offset !== opened.size) {
      throw new Error(`${label} changed while being read or exceeds the bounded input capacity`);
    }
    bytes = buffer.subarray(0, offset);
  } finally { await handle.close(); }
  try { return new TextDecoder('utf-8', { fatal: true }).decode(bytes); }
  catch {
    const error = new Error(`${label} must be valid UTF-8 JSON`);
    error.code = 'E_UTF8';
    throw error;
  }
}

async function capabilityPreviewCommand() {
  if (!vscode.workspace.isTrusted || vscode.env.remoteName) {
    throw new Error('A trusted local workspace is required');
  }
  const folders = (vscode.workspace.workspaceFolders || []).filter(folder => folder.uri.scheme === 'file');
  const selected = await vscode.window.showQuickPick(folders.map(folder => ({
    label: folder.name, description: folder.uri.fsPath, folder
  })), {title: 'Select the project for an advisory capability preview', ignoreFocusOut: true});
  if (!selected) return;
  const current = () => vscode.workspace.isTrusted && !vscode.env.remoteName &&
    (vscode.workspace.workspaceFolders || []).some(folder =>
      folder.uri.scheme === 'file' && folder.uri.fsPath === selected.folder.uri.fsPath);
  const chosen = await vscode.window.showOpenDialog({canSelectMany: false,
    filters: {'Capability preview input': ['json']},
    title: 'Select JSON containing the batch and capability declarations'});
  if (!chosen?.length || chosen[0].scheme !== 'file') return;
  if (!current()) throw new Error('Selected project is no longer open and trusted');
  const input = await readBoundedJsonFile(chosen[0], 'Capability preview input');
  if (!current()) throw new Error('Selected project is no longer open and trusted');
  const result = await previewCapabilities(selected.folder.uri.fsPath, input);
  if (!current()) throw new Error('Selected project is no longer open and trusted');
  const proposal = result?.schedulingProposal;
  if (result?.dispatch !== 'not-started' || typeof result.batchId !== 'string' ||
      !/^sha256:[0-9a-f]{64}$/.test(result.batchDigest) ||
      proposal?.schemaVersion !== 2 || proposal.mode !== 'proposal-only' || proposal.dispatch !== false ||
      !['operator-supplied-unverified', 'registry-declared-unverified'].includes(proposal.capabilityEvidence) ||
      !/^sha256:[0-9a-f]{64}$/.test(proposal.capabilityConstraintsDigest) ||
      (proposal.capabilityEvidence === 'registry-declared-unverified' &&
        !/^sha256:[0-9a-f]{64}$/.test(proposal.registryDigest)) ||
      !Array.isArray(proposal.decisions) || !proposal.decisions.every(decision =>
        typeof decision.taskId === 'string' && typeof decision.requestedModel === 'string' &&
        ['blocked', 'serial', 'parallel'].includes(decision.executionMode) &&
        Array.isArray(decision.reasonCodes) && decision.reasonCodes.every(reason => typeof reason === 'string') &&
        Array.isArray(decision.requiredCapabilities) &&
        decision.requiredCapabilities.every(capability => typeof capability === 'string') &&
        Array.isArray(decision.missingCapabilities) &&
        decision.missingCapabilities.every(capability => typeof capability === 'string') &&
        (proposal.capabilityEvidence !== 'registry-declared-unverified' ||
          typeof decision.providerId === 'string' && typeof decision.vendor === 'string'))) {
    const error = new Error('The manager returned an invalid capability preview');
    error.code = 'E_SCHEDULING_PROPOSAL';
    throw error;
  }
  const detail = [
    'Unverified declarations; not enforced at dispatch. This is a point-in-time advisory preview, not approval.',
    `Project: ${selected.folder.uri.fsPath}`,
    `Batch: ${result.batchId}; digest: ${result.batchDigest}`,
    `Constraints digest: ${proposal.capabilityConstraintsDigest}`,
    `Evidence: ${proposal.capabilityEvidence}`,
    ...(proposal.capabilityEvidence === 'registry-declared-unverified'
      ? [`Registry digest: ${proposal.registryDigest}`] : []),
    ...proposal.decisions.map(decision =>
      `${decision.taskId}: ${decision.requestedModel}` +
      (proposal.capabilityEvidence === 'registry-declared-unverified'
        ? ` (${decision.vendor} / ${decision.providerId})` : '') +
      `; ${decision.executionMode}; ${decision.reasonCodes.join(', ') || 'no reason'}` +
      `; required: ${decision.requiredCapabilities.join(', ') || 'none'}` +
      `; missing: ${decision.missingCapabilities.join(', ') || 'none'}`),
    'No provider discovery, approval, dispatch or automatic acceptance occurred. Batch execution remains serial.'
  ].join('\n');
  await vscode.window.showInformationMessage('Advisory capability preview', {modal: true, detail});
}

function schedulingProposalLines(proposal, tasks) {
  const validDecisions = Array.isArray(proposal?.decisions) &&
    proposal.decisions.length === tasks.length &&
    proposal.decisions.every((decision, index) =>
      decision?.taskId === tasks[index].taskId &&
      ['blocked', 'serial', 'parallel'].includes(decision.executionMode) &&
      Array.isArray(decision.reasonCodes) &&
      decision.reasonCodes.every(reason => typeof reason === 'string') &&
      (decision.wave === null || Number.isInteger(decision.wave) && decision.wave >= 0) &&
      ['approved', 'not-approved', 'stale'].includes(decision.approvalState) &&
      typeof decision.requiresApproval === 'boolean' &&
      decision.resourceLimits && typeof decision.resourceLimits === 'object' &&
      !Array.isArray(decision.resourceLimits) &&
      decision.resourceLimits.batch && typeof decision.resourceLimits.batch === 'object' &&
      Array.isArray(decision.resourceLimits.attempts) &&
      decision.resourceLimits.attempts.length === tasks[index].attempts.length &&
      decision.resourceLimits.attempts.every((attempt, attemptIndex) =>
        attempt?.attemptId === tasks[index].attempts[attemptIndex].attemptId &&
        attempt.limits && typeof attempt.limits === 'object' && !Array.isArray(attempt.limits)
      )
    );
  const validCapabilities = proposal?.schemaVersion !== 2 ||
    (proposal.capabilityEvidence === 'registry-declared-unverified' &&
      /^sha256:[0-9a-f]{64}$/.test(proposal.capabilityConstraintsDigest || '') &&
      /^sha256:[0-9a-f]{64}$/.test(proposal.registryDigest || ''));
  if (![1, 2].includes(proposal?.schemaVersion) || proposal.mode !== 'proposal-only' ||
      proposal.dispatch !== false || proposal.maxConcurrentWorkers !== 2 ||
      !validDecisions || !validCapabilities) {
    const error = new Error('The manager returned an invalid adaptive scheduling proposal');
    error.code = 'E_SCHEDULING_PROPOSAL';
    throw error;
  }
  return [
    'Scheduling proposal (advisory, not authorization):',
    ...proposal.decisions.map(decision =>
      `${decision.taskId} (${decision.executionMode}; ${decision.reasonCodes.join(', ')}; ` +
      `wave ${decision.wave ?? 'none'}; approval ${decision.approvalState}` +
      `${decision.requiresApproval ? ', consent required' : ''})`),
    proposal.schemaVersion === 2
      ? 'This remains advisory; dispatch requires explicit batch approval and an atomic manager reservation.'
      : 'Batch execution remains serial; the proposal does not authorize parallel dispatch.'
  ];
}

async function resolveBatchModels(ids, expected, signal) {
  const discovery = await modelProvider.discover(signal);
  if (discovery.registry.providers[0].availability === 'unknown') {
    const error = new Error(`Language model discovery is unknown (${discovery.registry.providers[0].reasonCode})`);
    error.code = 'E_PROVIDER_DISCOVERY_UNKNOWN';
    throw error;
  }
  const resolved = new Map();
  for (const id of ids) {
    const matches = discovery.models.filter(model => model.id === id);
    const identity = expected?.get(id);
    if (matches.length !== 1 || expected && (!identity ||
        ['id', 'vendor', 'family', 'version'].some(key => matches[0][key] !== identity[key]))) {
      const error = new Error('Every preapproved exact model must remain uniquely available with the same declared identity');
      error.code = 'E_MODEL_UNAVAILABLE';
      throw error;
    }
    resolved.set(id, matches[0]);
  }
  return resolved;
}

async function runBatchCommand({ folder: suppliedFolder, prepareOnly = false } = {}) {
  if (!vscode.workspace.isTrusted) throw new Error('A trusted local workspace is required');
  if (vscode.env.remoteName) throw new Error('Only a local extension host is supported');
  const folders = (vscode.workspace.workspaceFolders || []).filter(folder => folder.uri.scheme === 'file');
  const folder = suppliedFolder || await vscode.window.showQuickPick(folders.map(item => ({
    label: item.name, description: item.uri.fsPath, folder: item
  })), { title: 'Select the explicitly approved execution project', ignoreFocusOut: true });
  if (!folder) return;
  const chosen = await vscode.window.showOpenDialog({ canSelectMany: false,
    filters: { 'Execution batch': ['json'] },
    title: suppliedFolder ? `Select the exact finite batch for ${folder.label}` :
      'Select the exact finite local batch definition' });
  if (!chosen?.length || chosen[0].scheme !== 'file') return;
  const batchJson = await readBoundedJsonFile(chosen[0], 'Batch');
  const bridge = createBridge(folder.folder.uri.fsPath);
  const preview = await bridge('preview_batch_json', { batchJson });
  const modelIds = new Set(preview.batch.tasks.flatMap(task => task.attempts.map(attempt => attempt.modelId)));
  const models = await resolveBatchModels(modelIds);
  const identities = new Map([...models].map(([id, model]) =>
    [id, {id: model.id, vendor: model.vendor, family: model.family, version: model.version}]));
  const attemptLines = preview.batch.tasks.flatMap(task => task.attempts.map(attempt =>
    `${task.taskId}/${attempt.attemptId}: ${attempt.modelId} ` +
    `(${identities.get(attempt.modelId).vendor} / ${identities.get(attempt.modelId).family} / ` +
    `${identities.get(attempt.modelId).version}), brief ${digest(attempt.brief)}, ` +
    `limits ${JSON.stringify(attempt.limits)}`));
  const parallelReadOnly = preview.batch.schemaVersion === 2 &&
    preview.batch.executionMode === 'read-only-parallel';
  const confirmed = await vscode.window.showWarningMessage(
    parallelReadOnly ? 'Authorize this exact read-only parallel batch?' : 'Authorize this exact finite local batch?', {
    modal: true,
    detail: [
      `Current IDE: ${vscode.env.appName} ${vscode.version}`,
      `Project: ${folder.folder.uri.fsPath}`,
      `Batch: ${preview.batchId}`,
      `Batch digest: ${preview.batchDigest}`,
      `Current plan/policy/controls digests: ${preview.planDigest} / ${preview.executionPolicyDigest} / ${preview.controlsDigest}`,
      `Exact task/attempt/model/brief digests:`,
      `Initial schedule: ${preview.schedule.map(item => `${item.taskId} (${item.status}, ${item.attempts} attempts)`).join('; ')}`,
      ...schedulingProposalLines(preview.schedulingProposal, preview.batch.tasks),
      ...attemptLines,
      `Cumulative limits: ${JSON.stringify(preview.cumulativeLimits)}`,
      'A monetary spend cap and authoritative usage/billing data are unavailable. If a spend cap is required, do not authorize this batch.',
      'IDE model availability does not prove effective routing. Local stream completion does not confirm billing or remote termination.',
      ...(parallelReadOnly ? [
        'At most two read-only attempts run concurrently. Every complete wave is durably reserved by the manager before start.',
        'Registry capability and provider declarations are unverified and do not establish effective routing or isolation.'
      ] : []),
      'No execute, shell, install, automatic task acceptance, plan approval, policy adoption, telemetry or transcript storage.',
      'Only the exact approved attempts and their ordered retry/model choices can be dispatched.'
    ].join('\n')
  }, 'Authorize exact batch');
  if (confirmed !== 'Authorize exact batch') return;
  const stillAvailable = await vscode.window.withProgress({
    location: vscode.ProgressLocation.Notification,
    title: 'Checking approved batch models', cancellable: true
  }, async (_, token) => {
    const controller = new AbortController();
    const subscription = token.onCancellationRequested(() => controller.abort());
    if (token.isCancellationRequested) controller.abort();
    try {
      await resolveBatchModels(modelIds, identities, controller.signal);
      return !controller.signal.aborted;
    } catch (error) {
      if (controller.signal.aborted) return false;
      throw error;
    } finally { subscription.dispose(); }
  });
  if (!stillAvailable) return;
  await bridge('approve_batch', { batch: preview.batch, batchDigest: preview.batchDigest });
  const prepared = { folder, bridge, preview, identities };
  return prepareOnly ? prepared : executeBatch(prepared);
}

async function executeBatch({ folder, bridge, preview, identities }, group) {
  if (preview.batch.schemaVersion === 2 && preview.batch.executionMode === 'read-only-parallel') {
    return executeReadOnlyParallelBatch({ folder, bridge, preview, identities }, group);
  }
  let finalStatus = 'unknown-barrier';
  let startupReady = false;
  await vscode.window.withProgress({
    location: vscode.ProgressLocation.Notification,
    title: 'SDLC bounded batch (local cancellation only)', cancellable: true
  }, async (_, token) => {
    const controller = new AbortController();
    const cancel = () => controller.abort();
    const subscription = token.onCancellationRequested(() => {
      controller.abort();
      group?.abort();
    });
    group?.signal.addEventListener('abort', cancel, { once: true });
    if (group?.signal.aborted) controller.abort();
    if (token.isCancellationRequested) {
      controller.abort();
      group?.abort();
    }
    try {
      const maximumAttempts = preview.batch.tasks.reduce((total, task) => total + task.attempts.length, 0);
      for (let count = 0; count <= maximumAttempts; count++) {
        if (controller.signal.aborted) return;
        const next = await bridge('next_attempt', {
          batch: preview.batch, batchDigest: preview.batchDigest
        });
        if (controller.signal.aborted) return;
        finalStatus = next.status;
        if (!next.dispatch) {
          if (group && !startupReady) await group.ready();
          return;
        }
        let models;
        try {
          models = await resolveBatchModels([next.modelId], identities, controller.signal);
        } catch (error) {
          if (controller.signal.aborted) return;
          throw error;
        }
        if (controller.signal.aborted) return;
        let model = models.get(next.modelId);
        const envelope = await bridge('prepare_batch', {
          batch: preview.batch, batchDigest: preview.batchDigest,
          taskId: next.taskId, attemptId: next.attemptId, brief: next.brief,
          role: preview.batch.tasks.find(task => task.taskId === next.taskId).role,
          model: { id: model.id, vendor: model.vendor, family: model.family, version: model.version },
          limits: next.limits
        });
        if (controller.signal.aborted) return;
        if (group && !startupReady) {
          startupReady = true;
          const currentModels = await group.ready(next.modelId, identities.get(next.modelId));
          if (controller.signal.aborted) return;
          model = currentModels.get(next.modelId);
        }
        await run({ envelope, bridge, signal: controller.signal,
          respond: (prompt, signal) => modelProvider.generate(model, prompt, signal)
        });
      }
      finalStatus = 'attempts-exhausted';
    } finally {
      subscription.dispose();
      group?.signal.removeEventListener('abort', cancel);
    }
  });
  const prefix = group ? `[${folder.label}] ` : '';
  if (finalStatus === 'complete') {
    vscode.window.showInformationMessage(prefix +
      'Batch attempts are complete. Independent manager acceptance is still required.');
  } else {
    vscode.window.showInformationMessage(
      `${prefix}Batch paused (${finalStatus}); no implicit acceptance or unconfirmed-work redispatch occurred.`
    );
  }
}

async function executeReadOnlyParallelBatch({ folder, bridge, preview, identities }, group) {
  let finalStatus = 'no-parallel-wave';
  let startupReady = false;
  await vscode.window.withProgress({
    location: vscode.ProgressLocation.Notification,
    title: 'SDLC read-only parallel batch (local cancellation only)', cancellable: true
  }, async (_, token) => {
    const controller = new AbortController();
    const cancel = () => controller.abort();
    const subscription = token.onCancellationRequested(() => {
      controller.abort();
      group?.abort();
    });
    group?.signal.addEventListener('abort', cancel, { once: true });
    if (group?.signal.aborted || token.isCancellationRequested) controller.abort();
    try {
      for (let count = 0; count <= preview.batch.tasks.length; count++) {
        if (controller.signal.aborted) return;
        let wave = await bridge('next_parallel_wave', {
          batch: preview.batch, batchDigest: preview.batchDigest
        });
        if (controller.signal.aborted) return;
        finalStatus = wave.status;
        const resuming = wave.status === 'resume-required';
        if (resuming) {
          if (!Array.isArray(wave.attempts)) {
            const error = new Error('The manager returned an invalid reserved wave');
            error.code = 'E_PARALLEL_WAVE';
            throw error;
          }
          const attempts = wave.attempts.map(({ taskId, attemptId, modelId }) =>
            ({ taskId, attemptId, modelId }));
          const expectedIds = new Set(attempts.map(attempt =>
            `${attempt.taskId}/${attempt.attemptId}`));
          if (expectedIds.size !== wave.attempts.length) {
            const error = new Error('The manager returned an invalid reserved wave');
            error.code = 'E_PARALLEL_WAVE';
            throw error;
          }
          const attemptLines = attempts.map(attempt =>
            `${attempt.taskId}/${attempt.attemptId}: ${attempt.modelId}`);
          const confirmed = await vscode.window.showWarningMessage(
            'Resume this exact manager-reserved read-only wave?', {
              modal: true,
              detail: [
                `Project: ${folder.folder.uri.fsPath}`,
                `Batch: ${preview.batchId}`,
                `Batch digest: ${preview.batchDigest}`,
                ...attemptLines,
                'The manager records no start or provider invocation for these reserved attempts.',
                'Declining leaves the reservations unchanged. This action does not accept any result.'
              ].join('\n')
            }, 'Resume exact reserved wave'
          );
          if (confirmed !== 'Resume exact reserved wave') {
            finalStatus = 'resume-declined';
            return;
          }
          wave = await bridge('resume_parallel_wave', {
            batch: preview.batch, batchDigest: preview.batchDigest,
            attempts: attempts.map(({ taskId, attemptId }) => ({ taskId, attemptId }))
          });
          const resumedIds = new Set((wave.attempts || []).map(attempt =>
            `${attempt.taskId}/${attempt.attemptId}`));
          if (wave.status !== 'ready' || wave.dispatch !== true ||
              wave.batchDigest !== preview.batchDigest || resumedIds.size !== expectedIds.size ||
              [...expectedIds].some(value => !resumedIds.has(value))) {
            const error = new Error('The manager did not confirm the exact reserved wave for resumption');
            error.code = 'E_PARALLEL_RESERVATION';
            throw error;
          }
        }
        if (!wave.dispatch) {
          if (group && !startupReady) await group.ready();
          return;
        }
        if (wave.attempts.length !== (wave.waveMode === 'parallel' ? 2 : 1) ||
            wave.attempts.some(attempt => !identities.has(attempt.modelId))) {
          const error = new Error('The manager returned an invalid parallel wave');
          error.code = 'E_PARALLEL_WAVE';
          throw error;
        }
        const models = await resolveBatchModels(
          wave.attempts.map(attempt => attempt.modelId), identities, controller.signal
        );
        if (controller.signal.aborted) return;
        const envelopes = await Promise.all(wave.attempts.map(async attempt => {
          const model = models.get(attempt.modelId);
          const task = preview.batch.tasks.find(item => item.taskId === attempt.taskId);
          if (!task || !model) throw new Error('The approved task or exact model is unavailable');
          return bridge('prepare_batch', {
            batch: preview.batch, batchDigest: preview.batchDigest,
            taskId: attempt.taskId, attemptId: attempt.attemptId, brief: attempt.brief,
            role: task.role,
            model: { id: model.id, vendor: model.vendor, family: model.family, version: model.version },
            limits: attempt.limits
          });
        }));
        if (controller.signal.aborted) return;
        if (group && !startupReady) {
          startupReady = true;
          const selected = wave.attempts[0];
          const currentModels = await group.ready(
            selected.modelId, identities.get(selected.modelId)
          );
          if (controller.signal.aborted) return;
          for (const id of new Set(wave.attempts.map(attempt => attempt.modelId))) {
            if (currentModels.has(id)) models.set(id, currentModels.get(id));
          }
        }
        const admission = resuming ? {
          status: 'reserved', batchDigest: preview.batchDigest,
          reservations: wave.attempts.map(({ taskId, attemptId }) => ({ taskId, attemptId }))
        } : await bridge('reserve_parallel_wave', {
          batch: preview.batch, batchDigest: preview.batchDigest,
          attempts: wave.attempts.map(({ taskId, attemptId }) => ({ taskId, attemptId }))
        });
        const reserved = Array.isArray(admission?.reservations) &&
          admission.reservations.length === wave.attempts.length &&
          wave.attempts.every(attempt => admission.reservations.some(item =>
            item?.taskId === attempt.taskId && item?.attemptId === attempt.attemptId));
        if (admission?.status !== 'reserved' || !reserved || admission.batchDigest !== preview.batchDigest) {
          const error = new Error('The manager did not confirm the complete approved wave reservation');
          error.code = 'E_PARALLEL_RESERVATION';
          throw error;
        }
        const outcomes = await Promise.allSettled(envelopes.map(async (envelope, index) => {
          try {
            const attempt = wave.attempts[index];
            const model = models.get(attempt.modelId);
            await run({
              envelope, bridge, signal: controller.signal,
              respond: (prompt, signal) => modelProvider.generate(model, prompt, signal)
            });
          } catch (error) {
            controller.abort();
            group?.abort();
            throw error;
          }
        }));
        const failures = outcomes.filter(item => item.status === 'rejected');
        if (failures.length) throw new AggregateError(
          failures.map(item => item.reason), 'Read-only parallel wave failed'
        );
      }
      finalStatus = 'wave-limit-reached';
    } finally {
      subscription.dispose();
      group?.signal.removeEventListener('abort', cancel);
    }
  });
  const prefix = group ? `[${folder.label}] ` : '';
  vscode.window.showInformationMessage(
    `${prefix}Parallel batch stopped (${finalStatus}); manager acceptance remains separate and unresolved work was not retried.`
  );
}

async function parallelBatchCommand() {
  if (busy) throw new Error('A local bounded worker is already active');
  busy = true;
  try {
    if (!vscode.workspace.isTrusted) throw new Error('A trusted local workspace is required');
    if (vscode.env.remoteName) throw new Error('Only a local extension host is supported');
    const folders = (vscode.workspace.workspaceFolders || []).filter(folder => folder.uri.scheme === 'file');
    const selected = await vscode.window.showQuickPick(folders.map(folder => ({
      label: folder.name, description: folder.uri.fsPath, folder
    })), { title: 'Select exactly two independent isolated projects', canPickMany: true, ignoreFocusOut: true });
    if (!selected) return;
    if (selected.length !== 2) throw new Error('Exactly two independent project roots are required');
    const roots = await Promise.all(selected.map(item => fs.realpath(item.folder.uri.fsPath)));
    const info = await Promise.all(roots.map(root => fs.stat(root, { bigint: true })));
    const nested = (parent, child) => {
      const relative = path.relative(parent, child);
      return relative === '' || (relative !== '..' && !relative.startsWith('..' + path.sep) &&
        !path.isAbsolute(relative));
    };
    if (info.some(item => !item.isDirectory()) ||
        info[0].dev === info[1].dev && info[0].ino === info[1].ino ||
        nested(roots[0], roots[1]) || nested(roots[1], roots[0])) {
      throw new Error('Parallel project roots must be distinct and nonoverlapping');
    }
    const confirmed = await vscode.window.showWarningMessage('Run two independent project batches in parallel?', {
      modal: true,
      detail: [
        ...roots.map((root, index) => `Project ${index + 1}: ${root}`),
        'Use independent checkouts/worktrees only; no shared editable project or cross-project dependencies.',
        'Each project requires its own current exact batch/model/budget confirmation before either starts.',
        'At most two existing finite serial controllers run. No automatic acceptance or policy adoption.',
        'Cancellation or failure stops local progress in both; remote termination and billing remain unknown.'
      ].join('\n')
    }, 'Review both exact batches');
    if (confirmed !== 'Review both exact batches') return;
    const prepared = [];
    for (let index = 0; index < selected.length; index++) {
      const folder = { ...selected[index], folder: {
        ...selected[index].folder, uri: { scheme: 'file', fsPath: roots[index] }
      } };
      const batch = await runBatchCommand({ folder, prepareOnly: true });
      if (!batch) return;
      prepared.push(batch);
    }
    const group = new AbortController();
    let arrivals = 0;
    let release;
    let reject;
    const expected = new Map();
    const ready = new Promise((resolve, fail) => { release = resolve; reject = fail; });
    const startup = {
      signal: group.signal,
      abort: () => group.abort(),
      async ready(id, identity) {
        if (id) {
          const previous = expected.get(id);
          if (!identity || previous &&
              ['id', 'vendor', 'family', 'version'].some(key => previous[key] !== identity[key])) {
            const error = new Error('Parallel batches do not agree on the declared model identity');
            error.code = 'E_MODEL_UNAVAILABLE';
            throw error;
          }
          expected.set(id, identity);
        }
        if (++arrivals === prepared.length) {
          if (expected.size) {
            resolveBatchModels(expected.keys(), expected, group.signal).then(release, reject);
          } else {
            release(new Map());
          }
        }
        let cancel;
        try {
          return await Promise.race([ready, new Promise(resolve => {
            cancel = resolve;
            group.signal.addEventListener('abort', cancel, { once: true });
            if (group.signal.aborted) cancel();
          })]);
        } finally {
          group.signal.removeEventListener('abort', cancel);
        }
      }
    };
    const outcomes = await Promise.allSettled(prepared.map(async batch => {
      try { await executeBatch(batch, startup); }
      catch (error) { group.abort(); throw error; }
    }));
    const failures = outcomes.filter(item => item.status === 'rejected');
    if (failures.length) throw new AggregateError(failures.map(item => item.reason), 'Parallel batch failure');
  } finally { busy = false; }
}

function activate(context) {
  context.subscriptions.push(vscode.commands.registerCommand(
    'sdlc.runtime.providers.discover.v1',
    async () => (await modelProvider.discover()).registry
  ));
  context.subscriptions.push(vscode.commands.registerCommand(
    'sdlc.runtime.providers.routingConstraints.v1', routingConstraints
  ));
  context.subscriptions.push(vscode.commands.registerCommand('sdlc.runtime.previewBatchCapabilities', () =>
    capabilityPreviewCommand().catch(error => {
      const code = /^E_[A-Z0-9_]+$/.test(error?.code || '') ? error.code : 'E_PREVIEW_UNAVAILABLE';
      vscode.window.showErrorMessage(`Capability preview failed (${code}); no work was started.`);
    })
  ));
  context.subscriptions.push(vscode.commands.registerCommand('sdlc.runtime.run', () =>
    command().catch(() => vscode.window.showErrorMessage(
      'Bounded run did not complete. Inspect the local manager; unknown work must not be redispatched.'
    ))
  ));
  context.subscriptions.push(vscode.commands.registerCommand('sdlc.runtime.runBatch', () =>
    batchCommand().catch(error => {
      const code = /^E_[A-Z_]+$/.test(error?.code || '') ? error.code : 'E_RUNTIME_UNKNOWN';
      vscode.window.showErrorMessage(
        `Bounded batch stopped (${code}). Inspect local manager history before taking further action.`
      );
    })
  ));
  context.subscriptions.push(vscode.commands.registerCommand('sdlc.runtime.runParallelBatches', () =>
    parallelBatchCommand().catch(error => {
      const failures = error instanceof AggregateError ? error.errors : [error];
      const codes = [...new Set(failures.map(item =>
        /^E_[A-Z_]+$/.test(item?.code || '') ? item.code : 'E_RUNTIME_UNKNOWN'))];
      vscode.window.showErrorMessage(
        `Parallel batches stopped (${codes.join(', ')}). Inspect both local managers; unknown work must not be redispatched.`
      );
    })
  ));
}

module.exports = { activate };
