'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const Module = require('node:module');
const { spawnSync } = require('node:child_process');
const test = require('node:test');

function python(root, code) {
  const result = spawnSync('python', ['-B', '-c', code, root], {
    cwd: path.resolve(__dirname, '..', '..', '..'),
    encoding: 'utf8',
    timeout: 30000
  });
  assert.equal(result.status, 0, result.stderr);
  return result.stdout.trim();
}

test('approved read-only batch dispatches two reserved workers concurrently then drains the final task', async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'sdlc-readonly-batch-'));
  try {
    const setup = String.raw`
import hashlib,json,subprocess,sys
from pathlib import Path
from tests.test_execution_contracts import plan,task,brief,result
from tests.test_execution_management import policy
from tests.test_execution_controls import batch_controls_policy
from execution_profiles import install_profiles
from execution_manager import configure_policy,import_plan,inspect_execution,approve_plan
from execution_controls import configure_controls,inspect_controls,approve_controls
root=Path(sys.argv[1]); subprocess.run(["git","init","-q",str(root)],check=True)
p=plan()
source=root/p["sourcePlan"]["path"]; source.parent.mkdir(parents=True,exist_ok=True)
source.write_bytes(b"Approved orchestration fixture\n")
p["sourcePlan"]["digest"]="sha256:"+hashlib.sha256(source.read_bytes()).hexdigest()
(root/"skills"/"sdlc-testing").mkdir(parents=True)
(root/"skills"/"sdlc-testing"/"SKILL.md").write_text("# Synthetic guidance\n",encoding="utf-8")
planned=[p["tasks"][0],task("other"),task("third")]
for item in planned:
    item.update(ownership=[],produces=[],execution={"mode":"parallel","group":"read-group"})
p["tasks"]=planned
configure_policy(root,policy()); import_plan(root,p)
current=inspect_execution(root,"feature-one")
approve_plan(root,"feature-one",current["planDigest"],current["policyDigest"])
configure_controls(root,batch_controls_policy())
current=inspect_execution(root,"feature-one"); controls=inspect_controls(root)
approve_controls(root,"feature-one",current["planDigest"],current["policyDigest"],controls["controlsDigest"])
install_profiles(root,dry_run=False)
limits={"maxIterations":2,"maxToolCalls":4,"maxInputBytes":16000,"maxOutputBytes":16000,"maxWallMs":18000}
task_specs=[("implement","attempt-one"),("other","other-attempt"),("third","third-attempt")]
batch_tasks=[]
for task_id,attempt_id in task_specs:
    task_brief=brief(p); task_brief.update(taskId=task_id,attemptId=attempt_id,allowedActions=["read","search"],ownership=[])
    batch_tasks.append({"taskId":task_id,"role":"developer","attempts":[
        {"attemptId":attempt_id,"modelId":"model-one","limits":limits,"brief":task_brief}]})
request={"schemaVersion":2,"batchId":"review-batch","executionId":"feature-one","planRevision":p["revision"],
 "tasks":batch_tasks,"limits":{"maxCalls":8,"maxToolCalls":16,"maxWallMs":60000,"maxInputBytes":65536,"maxOutputBytes":65536},
 "maxSpendMinor":None,"executionMode":"read-only-parallel",
 "capabilityConstraints":{"schemaVersion":2,"kind":"sdlc-model-capability-constraints",
  "registryDigest":"sha256:"+"a"*64,
  "models":[{"id":"model-one","providerId":"provider-one","vendor":"synthetic","capabilities":["chat"]}],
  "tasks":[{"id":task_id,"requiredCapabilities":["chat"]} for task_id,_ in task_specs]}}
base=result(p); results={}
for task_id,attempt_id in task_specs:
    item=json.loads(json.dumps(base)); item.update(taskId=task_id,attemptId=attempt_id)
    item["artifacts"]=[]
    for verification in item["verification"]:
        verification.update(command=None,revision=None,result="not-run",summary="not-run")
    results[attempt_id]=item
(root/"batch.json").write_text(json.dumps(request),encoding="utf-8")
(root/"results.json").write_text(json.dumps(results),encoding="utf-8")
`;
    python(root, setup);
    const results = JSON.parse(await fs.readFile(path.join(root, 'results.json'), 'utf8'));
    const active = { count: 0, maximum: 0, started: 0, release: null };
    const bothStarted = new Promise(resolve => { active.release = resolve; });
    const errors = [];
    const information = [];
    const warnings = [];
    const bridgeErrors = [];
    const bridgeCalls = [];
    const driverErrors = [];
    let modelSelections = 0;
    let progressCalls = 0;
    let interruptBeforeStart = 2;
    let resumeConfirmation = 'Resume exact reserved wave';
    class CancellationTokenSource {
      constructor() { this.token = { isCancellationRequested: false }; }
      cancel() { this.token.isCancellationRequested = true; }
      dispose() {}
    }
    const commands = new Map();
    const model = {
      id: 'model-one', name: 'Synthetic model', vendor: 'synthetic', family: 'test', version: '1',
      async sendRequest(messages) {
        active.count++;
        active.started++;
        active.maximum = Math.max(active.maximum, active.count);
        const prompt = messages.flatMap(message => message.content || [])
          .map(part => part.value || '').join('\n');
        const attemptId = ['attempt-one', 'other-attempt', 'third-attempt']
          .find(id => prompt.includes(`"attemptId":"${id}"`));
        assert.ok(attemptId, 'The bounded prompt must contain the exact reserved attempt');
        const text = JSON.stringify({ type: 'result', result: results[attemptId] });
        return { text: (async function* () {
          try {
            if (active.started >= 2) active.release();
            await Promise.race([bothStarted, new Promise((_, reject) =>
              setTimeout(() => reject(new Error('Parallel provider calls did not overlap')), 10000))]);
            yield text;
          } finally {
            active.count--;
          }
        })() };
      }
    };
    const vscode = {
      workspace: {
        isTrusted: true,
        workspaceFolders: [{ name: 'synthetic', uri: { scheme: 'file', fsPath: root } }]
      },
      env: { appName: 'Synthetic VS Code' },
      version: 'synthetic',
      CancellationTokenSource,
      LanguageModelChatMessage: { User(value) { return { content: [{ value }] }; } },
      ProgressLocation: { Notification: 1 },
      window: {
        async showQuickPick(items) { return items[0]; },
        async showOpenDialog() { return [{ scheme: 'file', fsPath: path.join(root, 'batch.json') }]; },
        async showWarningMessage(message, _options, ...actions) {
          warnings.push({ message, actions });
          if (message === 'Resume this exact manager-reserved read-only wave?') return resumeConfirmation;
          return actions[0];
        },
        async withProgress(_options, callback) {
          progressCalls++;
          return callback({}, { isCancellationRequested: false, onCancellationRequested() {
            return { dispose() {} };
          } });
        },
        async showErrorMessage(message) { errors.push(message); },
        async showInformationMessage(message) { information.push(message); }
      },
      lm: { async selectChatModels() { modelSelections++; return [model]; } },
      commands: { registerCommand(name, handler) {
        commands.set(name, handler);
        return { dispose() {} };
      } }
    };
    const original = Module._load;
    const extensionPath = require.resolve('../extension');
    let extension;
    try {
      Module._load = function (name, ...args) {
        if (name === './bridge') {
          const bridgeModule = original.call(this, name, ...args);
          return {
            ...bridgeModule,
            createBridge(projectRoot) {
              const call = bridgeModule.createBridge(projectRoot);
              return async (operation, payload) => {
                const entry = { operation, startedAt: Date.now() };
                bridgeCalls.push(entry);
                try {
                  const result = await call(operation, payload);
                  entry.endedAt = Date.now();
                  return result;
                }
                catch (error) {
                  entry.endedAt = Date.now();
                  bridgeErrors.push({ operation, code: error.code || null, message: error.message });
                  throw error;
                }
              };
            }
          };
        }
        if (name === './driver') {
          const driverModule = original.call(this, name, ...args);
          return {
            ...driverModule,
            async run(options) {
              if (interruptBeforeStart > 0) {
                interruptBeforeStart--;
                const error = new Error('Synthetic interruption after reservation, before start');
                error.code = 'E_TEST_INTERRUPTION';
                driverErrors.push({ code: error.code, message: error.message });
                throw error;
              }
              try { return await driverModule.run(options); }
              catch (error) {
                driverErrors.push({ code: error.code || null, message: error.message, stack: error.stack });
                throw error;
              }
            }
          };
        }
        return name === 'vscode' ? vscode : original.call(this, name, ...args);
      };
      delete require.cache[extensionPath];
      extension = require('../extension');
    } finally { Module._load = original; }
    try {
      extension.activate({ subscriptions: [] });
      let timeout;
      try {
        await commands.get('sdlc.runtime.runBatch')();
        const interrupted = JSON.parse(python(root, String.raw`
import json,sys
from tests.test_execution_contracts import SCRIPTS
sys.path.insert(0,str(SCRIPTS))
from execution_manager import inspect_execution,_load
from execution_state import parallel_reservations
root=sys.argv[1]; execution=inspect_execution(root,"feature-one"); record=_load(root,"feature-one")
print(json.dumps({"tasks":{key:value["status"] for key,value in execution["state"]["tasks"].items()},
 "events":[event["type"] for event in record["revisions"][-1]["events"]],
 "reservations":len(parallel_reservations(record["revisions"][-1]["events"]))}))
`));
        assert.equal(interrupted.reservations, 2);
        assert.deepEqual(Object.values(interrupted.tasks), ['waiting', 'waiting', 'waiting']);
        assert.equal(interrupted.events.includes('TASK_STARTED'), false);
        errors.length = 0;
        driverErrors.length = 0;
        resumeConfirmation = undefined;
        await commands.get('sdlc.runtime.runBatch')();
        const declined = JSON.parse(python(root, String.raw`
import json,sys
from tests.test_execution_contracts import SCRIPTS
sys.path.insert(0,str(SCRIPTS))
from execution_manager import inspect_execution,_load
from execution_state import parallel_reservations
root=sys.argv[1]; execution=inspect_execution(root,"feature-one"); record=_load(root,"feature-one")
print(json.dumps({"tasks":{key:value["status"] for key,value in execution["state"]["tasks"].items()},
 "events":[event["type"] for event in record["revisions"][-1]["events"]],
 "reservations":len(parallel_reservations(record["revisions"][-1]["events"]))}))
`));
        assert.equal(declined.reservations, 2);
        assert.deepEqual(Object.values(declined.tasks), ['waiting', 'waiting', 'waiting']);
        assert.equal(declined.events.includes('TASK_STARTED'), false);
        assert.equal(active.started, 0);
        resumeConfirmation = 'Resume exact reserved wave';
        await Promise.race([
          commands.get('sdlc.runtime.runBatch')(),
          new Promise((_, reject) => {
            timeout = setTimeout(() => reject(new Error('Read-only batch timed out')), 30000);
          })
        ]);
      } finally { clearTimeout(timeout); }
      const state = JSON.parse(python(root, String.raw`
import json,sys
from tests.test_execution_contracts import SCRIPTS
from execution_manager import inspect_execution,_load
from execution_state import parallel_reservations
root=sys.argv[1]; execution=inspect_execution(root,"feature-one"); record=_load(root,"feature-one")
print(json.dumps({"tasks":{key:value["status"] for key,value in execution["state"]["tasks"].items()},
 "events":[event["type"] for event in record["revisions"][-1]["events"]],
 "reservations":len(parallel_reservations(record["revisions"][-1]["events"]))}))
`));
      let lockState = null;
      try {
        lockState = await fs.readFile(path.join(root, '.git', 'sdlc', 'executions.lock'), 'utf8');
        const owner = Number(lockState.trim());
        try { process.kill(owner, 0); lockState = { owner, alive: true }; }
        catch { lockState = { owner, alive: false }; }
      } catch (error) { if (error.code !== 'ENOENT') throw error; }
      assert.equal(errors.length, 0,
        `${errors.join('\n')}; warnings=${JSON.stringify(warnings)}; selections=${modelSelections}; ` +
        `progress=${progressCalls}; bridge=${JSON.stringify(bridgeErrors)}; ` +
        `driver=${JSON.stringify(driverErrors)}; calls=${JSON.stringify(bridgeCalls)}; ` +
        `lock=${JSON.stringify(lockState)}; ${JSON.stringify(state)}`);
      assert.deepEqual(warnings.map(item => item.message), [
        'Authorize this exact read-only parallel batch?',
        'Authorize this exact read-only parallel batch?',
        'Resume this exact manager-reserved read-only wave?',
        'Authorize this exact read-only parallel batch?',
        'Resume this exact manager-reserved read-only wave?'
      ]);
      assert.deepEqual(warnings.filter(item =>
        item.message === 'Resume this exact manager-reserved read-only wave?'
      ).map(item => item.actions), [['Resume exact reserved wave'], ['Resume exact reserved wave']]);
      assert.equal(active.started, 3);
      assert.equal(active.maximum, 2, 'The manager-selected wave must never exceed two concurrent workers');
      assert.ok(information.some(message => /Parallel batch stopped \(no-parallel-wave\)/.test(message)));
      assert.deepEqual(Object.values(state.tasks).sort(), ['reported', 'reported', 'reported']);
      assert.equal(state.reservations, 0);
    } finally { delete require.cache[extensionPath]; }
  } finally {
    await fs.rm(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
});
