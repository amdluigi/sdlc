'use strict';
const fs = require('node:fs/promises');
const constants = require('node:fs').constants;
const path = require('node:path');
const crypto = require('node:crypto');
const {TextDecoder} = require('node:util');
const MAX_BYTES = 2 * 1024 * 1024;
const MAX_INT = 9223372036854775807n;
const DIGEST = /^sha256:[0-9a-f]{64}$/;
const ID = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const STATUSES = ['waiting','ready','running','blocked','reported','accepted','failed','cancelled'];
function reject() { throw new Error('Invalid or unavailable execution snapshot'); }
function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value !== null && typeof value === 'object') {
    const keys = Object.keys(value).sort((a,b) => {
      const aa = Array.from(a, c => c.codePointAt(0)), bb = Array.from(b, c => c.codePointAt(0));
      for (let i=0; i<Math.min(aa.length,bb.length); i++) if (aa[i] !== bb[i]) return aa[i]-bb[i];
      return aa.length-bb.length;
    });
    return '{' + keys.map(k => canonical(k) + ':' + canonical(value[k])).join(',') + '}';
  }
  if (typeof value === 'bigint') return value.toString();
  if (typeof value === 'number' && !Number.isSafeInteger(value)) reject();
  const encoded = JSON.stringify(value);
  if (encoded === undefined) reject();
  return encoded.replace(/[\u007f-\uffff]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
}
// JSON.parse loses int64 precision and silently accepts duplicate object keys.
function strictJSON(text) {
  let offset = 0;
  function space() {while (/[ \r\n\t]/.test(text[offset] || '\0')) offset++;}
  function string() {
    const start = offset++;
    for (; offset < text.length; offset++) {
      if (text[offset] === '\\') {offset++; continue;}
      if (text[offset] === '"') return JSON.parse(text.slice(start, ++offset));
      if (text.charCodeAt(offset) < 32) reject();
    }
    reject();
  }
  function value(depth = 0) {
    if (depth > 12) reject();
    space();
    const char = text[offset];
    if (char === '"') return string();
    if (char === '{' || char === '[') {
      const object = char === '{';
      const result = object ? Object.create(null) : [];
      offset++; space();
      const end = object ? '}' : ']';
      if (text[offset] === end) {offset++; return result;}
      let count = 0;
      while (offset < text.length) {
        if (++count > 1024) reject();
        space();
        if (object) {
          if (text[offset] !== '"') reject();
          const key = string(); space();
          if (Object.hasOwn(result,key) || text[offset++] !== ':') reject();
          result[key] = value(depth+1);
        } else result.push(value(depth+1));
        space();
        if (text[offset] === end) {offset++; return result;}
        if (text[offset++] !== ',') reject();
      }
      reject();
    }
    for (const [literal, result] of [['true',true],['false',false],['null',null]]) {
      if (text.startsWith(literal,offset)) {offset += literal.length; return result;}
    }
    const match = /^(?:-?(?:0|[1-9][0-9]*))/.exec(text.slice(offset));
    if (!match || match[0].length > 20) reject();
    offset += match[0].length;
    const integer = BigInt(match[0]);
    if (integer < -MAX_INT || integer > MAX_INT) reject();
    return integer <= BigInt(Number.MAX_SAFE_INTEGER) && integer >= BigInt(Number.MIN_SAFE_INTEGER)
      ? Number(integer) : integer;
  }
  const result = value(); space();
  if (offset !== text.length) reject();
  return result;
}
function shape(value, fields) {
  if (!value || Array.isArray(value) || typeof value !== 'object') reject();
  const keys = Object.keys(value);
  if (keys.length !== fields.length || fields.some(k => !Object.hasOwn(value,k))) reject();
}
function text(value, maximum = 2048) {
  if (typeof value !== 'string' || !value.trim() || Array.from(value).length > maximum ||
      /[\u0000-\u001f\u007f]/.test(value)) reject();
}
function id(value) {text(value,128); if (!ID.test(value)) reject();}
function number(value, minimum = 0) {
  if (!(typeof value === 'bigint' || (typeof value === 'number' && Number.isSafeInteger(value))) ||
      BigInt(value) < BigInt(minimum) || BigInt(value) > MAX_INT) reject();
}
function boolean(value) {if (typeof value !== 'boolean') reject();}
function digest(value) {if (typeof value !== 'string' || !DIGEST.test(value)) reject();}
function digestValue(value) {
  return 'sha256:' + crypto.createHash('sha256').update(canonical(value),'ascii').digest('hex');
}
function binding(value) {
  shape(value,['executionId','planRevision','planDigest']);
  id(value.executionId); number(value.planRevision,1); digest(value.planDigest);
}
const ACCEPTANCE_BASES = ['worker-verification-with-operator-judgment','independent-operator-validation'];
function acceptanceBasis(task) {
  if (task.status === 'accepted' ? !ACCEPTANCE_BASES.includes(task.acceptanceBasis) : task.acceptanceBasis !== null) reject();
}
function validateSnapshot(value) {
  shape(value,['schemaVersion','kind','binding','approved','writerLockPresent','tasks','controls','snapshotDigest']);
  if (![1,2].includes(value.schemaVersion) || value.kind !== 'sdlc-execution-snapshot') reject();
  binding(value.binding); boolean(value.approved); boolean(value.writerLockPresent);
  shape(value.controls,['enabled','paused','pendingCancellationCount','unknownNativeAttemptCount']);
  boolean(value.controls.enabled); boolean(value.controls.paused);
  number(value.controls.pendingCancellationCount); number(value.controls.unknownNativeAttemptCount);
  if (!Array.isArray(value.tasks) || value.tasks.length > 256) reject();
  const ids = new Set();
  for (const task of value.tasks) {
    shape(task,['id','title','status','attemptId','reportedStatus','estimateMs','recordedIntervalMs','requestedModel']
      .concat(value.schemaVersion === 2 ? ['acceptanceBasis'] : []));
    id(task.id); text(task.title);
    if (ids.has(task.id) || !STATUSES.includes(task.status)) reject();
    if (value.schemaVersion === 2) acceptanceBasis(task);
    ids.add(task.id);
    if (task.attemptId !== null) id(task.attemptId);
    if (task.reportedStatus !== null && !['completed','failed','blocked','cancelled'].includes(task.reportedStatus)) reject();
    if (task.estimateMs !== null) number(task.estimateMs);
    if (task.recordedIntervalMs !== null) number(task.recordedIntervalMs);
    if (task.requestedModel !== null) text(task.requestedModel,128);
  }
  digest(value.snapshotDigest);
  const unsigned = {...value}; delete unsigned.snapshotDigest;
  const encoded = canonical(unsigned);
  if (Buffer.byteLength(encoded) > MAX_BYTES ||
      'sha256:' + crypto.createHash('sha256').update(encoded,'ascii').digest('hex') !== value.snapshotDigest) reject();
  return value;
}
function parseSnapshot(bytes) {
  if (!(bytes instanceof Uint8Array) || bytes.byteLength > MAX_BYTES) reject();
  const decoded = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
  return validateSnapshot(strictJSON(decoded));
}
function validateBlockerReport(value) {
  shape(value,['schemaVersion','kind','binding','snapshotDigest','recordDigest','blockers','reportDigest']);
  if (value.schemaVersion !== 1 || value.kind !== 'sdlc-workflow-blockers') reject();
  binding(value.binding);
  digest(value.snapshotDigest); digest(value.recordDigest); digest(value.reportDigest);
  if (!Array.isArray(value.blockers) || value.blockers.length > 256) reject();
  const taskIds = new Set();
  for (const blocker of value.blockers) {
    shape(blocker,['taskId','reason']);
    id(blocker.taskId); text(blocker.reason);
    if (taskIds.has(blocker.taskId)) reject();
    taskIds.add(blocker.taskId);
  }
  const unsigned = {...value}; delete unsigned.reportDigest;
  if (digestValue(unsigned) !== value.reportDigest) reject();
  return value;
}
function validateCostReport(value) {
  shape(value,['schemaVersion','kind','binding','recordDigest','telemetry','tasks','reportDigest']);
  if (value.schemaVersion !== 1 || value.kind !== 'sdlc-accepted-task-cost-report') reject();
  binding(value.binding); digest(value.recordDigest); digest(value.reportDigest);
  shape(value.telemetry,['enabled','storeDigest']);
  boolean(value.telemetry.enabled);
  if (value.telemetry.storeDigest !== null) digest(value.telemetry.storeDigest);
  if (!Array.isArray(value.tasks) || value.tasks.length > 256) reject();
  const taskIds = new Set(), observationIds = new Set();
  const reasons = ['attempt-usage-missing','call-count-conflict','call-count-mismatch','call-count-unknown',
    'cost-unknown','duplicate-call-observation','pricing-incomparable','usage-not-observed'];
  const sortedUnique = values => values.every((entry,index) => index === 0 || values[index-1] < entry);
  for (const task of value.tasks) {
    shape(task,['taskId','title','taskDefinitionDigest','resultId','acceptanceBasis','attemptIds',
      'observationIds','expectedCallCount','observedCallCount','observedModels','pricingUnits',
      'costMinor','currency','rateVersion','reasonCodes']);
    id(task.taskId); id(task.resultId); text(task.title); digest(task.taskDefinitionDigest);
    if (taskIds.has(task.taskId) || !ACCEPTANCE_BASES.includes(task.acceptanceBasis)) reject();
    taskIds.add(task.taskId);
    for (const field of ['attemptIds','observationIds','observedModels','pricingUnits','reasonCodes']) {
      if (!Array.isArray(task[field]) || task[field].length > 256 ||
          new Set(task[field]).size !== task[field].length) reject();
    }
    if (!task.attemptIds.length) reject();
    task.attemptIds.forEach(id);
    for (const observation of task.observationIds) {
      id(observation);
      if (observationIds.has(observation)) reject();
      observationIds.add(observation);
    }
    if (task.expectedCallCount !== null) number(task.expectedCallCount);
    number(task.observedCallCount);
    if (![task.observedModels,task.pricingUnits,task.reasonCodes].every(sortedUnique)) reject();
    for (const model of task.observedModels) {
      text(model,128);
      if (!/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$/.test(model)) reject();
    }
    if (task.pricingUnits.some(unit => !['request','input-token','output-token'].includes(unit)) ||
        task.reasonCodes.some(reason => !reasons.includes(reason))) reject();
    if (task.costMinor === null) {
      if (!task.reasonCodes.length || task.currency !== null || task.rateVersion !== null) reject();
    } else {
      number(task.costMinor);
      if (task.reasonCodes.length || task.expectedCallCount === null ||
          BigInt(task.expectedCallCount) === 0n ||
          BigInt(task.expectedCallCount) !== BigInt(task.observedCallCount) ||
          typeof task.currency !== 'string' || !/^[A-Z]{3}$/.test(task.currency)) reject();
      text(task.rateVersion,128);
    }
  }
  const unsigned = {...value}; delete unsigned.reportDigest;
  if (digestValue(unsigned) !== value.reportDigest) reject();
  return value;
}
function validateQualityReport(value) {
  shape(value,['schemaVersion','kind','binding','recordDigest','tasks','reportDigest']);
  if (value.schemaVersion !== 1 || value.kind !== 'sdlc-accepted-task-quality-report') reject();
  binding(value.binding); digest(value.recordDigest); digest(value.reportDigest);
  if (!Array.isArray(value.tasks) || value.tasks.length > 256) reject();
  const taskIds = new Set();
  for (const task of value.tasks) {
    shape(task,['taskId','taskDefinitionDigest','resultId','resultDigest','acceptanceDigest',
      'acceptanceBasis','acceptedAttemptId','attemptIds','rejectionCount','criterionCount']);
    id(task.taskId); id(task.resultId); id(task.acceptedAttemptId);
    digest(task.taskDefinitionDigest); digest(task.resultDigest); digest(task.acceptanceDigest);
    if (taskIds.has(task.taskId) || !ACCEPTANCE_BASES.includes(task.acceptanceBasis)) reject();
    taskIds.add(task.taskId);
    if (!Array.isArray(task.attemptIds) || !task.attemptIds.length || task.attemptIds.length > 256 ||
        new Set(task.attemptIds).size !== task.attemptIds.length ||
        !task.attemptIds.includes(task.acceptedAttemptId)) reject();
    task.attemptIds.forEach(id);
    number(task.rejectionCount); number(task.criterionCount);
  }
  const unsigned = {...value}; delete unsigned.reportDigest;
  if (digestValue(unsigned) !== value.reportDigest) reject();
  return value;
}
function validateLiveView(value) {
  const baseFields = ['schemaVersion','kind','binding','planDigest','policyDigest','controlsDigest',
    'controlsStateDigest','planApproved','writerLockPresent','controls','progress','tasks','events','snapshotDigest'];
  shape(value,value.schemaVersion === 2 ? baseFields.concat(['context','gantt']) : baseFields);
  if (![1,2].includes(value.schemaVersion) || value.kind !== 'sdlc-live-execution-view') reject();
  binding(value.binding); digest(value.planDigest);
  if (value.planDigest !== value.binding.planDigest) reject();
  for (const field of ['policyDigest','controlsDigest','controlsStateDigest']) {
    if (value[field] !== null) digest(value[field]);
  }
  boolean(value.planApproved); boolean(value.writerLockPresent);
  shape(value.controls,['enabled','paused','autonomous','controlsApproved','pendingCancellationCount',
    'unknownNativeAttemptCount','hostCancellation','spendEnforcement']);
  for (const field of ['enabled','paused','autonomous','controlsApproved']) boolean(value.controls[field]);
  number(value.controls.pendingCancellationCount); number(value.controls.unknownNativeAttemptCount);
  if (value.controls.hostCancellation !== 'unavailable' || value.controls.spendEnforcement !== false) reject();
  const statuses = ['waiting','ready','running','blocked','reported','accepted','failed','cancelled'];
  shape(value.progress,statuses.concat('total'));
  for (const field of statuses.concat('total')) number(value.progress[field]);
  if (!Array.isArray(value.tasks) || value.tasks.length > 256 || value.progress.total !== value.tasks.length) reject();
  const tasks = new Map();
  for (const task of value.tasks) {
    shape(task,['id','title','status','attemptId','resultId','resultDigest','acceptanceSchemaVersion','acceptanceBasis',
      'reportedStatus','estimateMs','recordedIntervalMs','requestedModel','prerequisites','acceptanceCriteria']);
    id(task.id); text(task.title);
    if (!statuses.includes(task.status) || tasks.has(task.id)) reject();
    acceptanceBasis(task);
    for (const field of ['attemptId','resultId']) if (task[field] !== null) id(task[field]);
    if ((task.resultId === null) !== (task.resultDigest === null)) reject();
    if (task.resultDigest !== null) digest(task.resultDigest);
    if (![1,2,null].includes(task.acceptanceSchemaVersion) ||
        (task.acceptanceSchemaVersion !== null && (task.status !== 'reported' || task.resultId === null))) reject();
    if (task.reportedStatus !== null && !['completed','failed','blocked','cancelled'].includes(task.reportedStatus)) reject();
    for (const field of ['estimateMs','recordedIntervalMs']) if (task[field] !== null) number(task[field]);
    if (task.requestedModel !== null) {
      text(task.requestedModel,128);
      if (!/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$/.test(task.requestedModel)) reject();
    }
    if (!Array.isArray(task.prerequisites) || task.prerequisites.length > 256 ||
        new Set(task.prerequisites).size !== task.prerequisites.length) reject();
    task.prerequisites.forEach(id);
    if (!Array.isArray(task.acceptanceCriteria) || task.acceptanceCriteria.length > 256 ||
        new Set(task.acceptanceCriteria).size !== task.acceptanceCriteria.length) reject();
    task.acceptanceCriteria.forEach(value => text(value));
    tasks.set(task.id,task);
  }
  const counts = Object.fromEntries(statuses.map(status => [status,0]));
  for (const task of value.tasks) {
    counts[task.status]++;
    if (task.prerequisites.some(parent => !tasks.has(parent))) reject();
  }
  if (statuses.some(status => value.progress[status] !== counts[status])) reject();
  if (!Array.isArray(value.events) || value.events.length > 256) reject();
  let sequence = 0;
  for (const event of value.events) {
    shape(event,['sequence','type','taskId','attemptId','recordedAt']);
    number(event.sequence,1);
    if (event.sequence !== sequence + 1) reject();
    sequence = event.sequence;
    text(event.type,64);
    if (!/^[A-Z][A-Z_]*$/.test(event.type)) reject();
    if (event.taskId !== null) id(event.taskId);
    if (event.attemptId !== null) id(event.attemptId);
    text(event.recordedAt,32);
    if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(event.recordedAt) ||
        !Number.isFinite(Date.parse(event.recordedAt))) reject();
  }
  if (value.schemaVersion === 2) {
    validateContext(value.context,value.binding.planRevision);
    validateGantt(value.gantt,value);
  }
  if (value.snapshotDigest !== undefined) digest(value.snapshotDigest);
  const unsigned = {...value}; delete unsigned.snapshotDigest;
  const encoded = canonical(unsigned);
  if (Buffer.byteLength(encoded) > MAX_BYTES ||
      'sha256:' + crypto.createHash('sha256').update(encoded,'ascii').digest('hex') !== value.snapshotDigest) reject();
  return value;
}
function validateContextEntry(value, role, planRevision) {
  shape(value,['content','source','author','agent','updatedAt','planRevision','digest']);
  text(value.content);
  if (!['operator','worker'].includes(value.source)) reject();
  text(value.author,128);
  if (role === null) {
    if (value.agent !== null || value.source !== 'operator' || value.author !== 'operator') reject();
  } else {
    id(role);
    if (value.agent !== role ||
        (value.source === 'worker' && value.author !== role) ||
        (value.source === 'operator' && value.author !== 'operator')) reject();
  }
  text(value.updatedAt,32);
  if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value.updatedAt) ||
      !Number.isFinite(Date.parse(value.updatedAt))) reject();
  number(value.planRevision,1);
  if (BigInt(value.planRevision) > BigInt(planRevision)) reject();
  digest(value.digest);
  if (digestValue(value.content) !== value.digest) reject();
}
function validateContext(value, planRevision) {
  shape(value,['schemaVersion','revision','shared','agents','digest']);
  if (value.schemaVersion !== 1) reject();
  number(value.revision);
  if (value.shared !== null) validateContextEntry(value.shared,null,planRevision);
  if (!value.agents || Array.isArray(value.agents) || typeof value.agents !== 'object' ||
      Object.keys(value.agents).length > 256) reject();
  for (const [role,entry] of Object.entries(value.agents)) validateContextEntry(entry,role,planRevision);
  if (value.revision === 0 && (value.shared !== null || Object.keys(value.agents).length)) reject();
  digest(value.digest);
  const unsigned = {
    schemaVersion:value.schemaVersion, revision:value.revision, shared:value.shared, agents:value.agents
  };
  if (digestValue(unsigned) !== value.digest) reject();
}
function validateGantt(value, liveView) {
  shape(value,['schemaVersion','kind','executionId','planRevision','plannedDurationMs','plannedComplete',
    'plannedBasis','actualOrigin','actualDurationMs','actualBasis','tasks']);
  if (value.schemaVersion !== 1 || value.kind !== 'sdlc-project-gantt' ||
      value.executionId !== liveView.binding.executionId ||
      value.planRevision !== liveView.binding.planRevision) reject();
  for (const field of ['plannedDurationMs','actualDurationMs']) {
    if (value[field] !== null) number(value[field]);
  }
  boolean(value.plannedComplete);
  text(value.plannedBasis); text(value.actualBasis);
  if (value.actualOrigin !== null) {
    text(value.actualOrigin,32);
    if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value.actualOrigin) ||
        !Number.isFinite(Date.parse(value.actualOrigin))) reject();
  }
  if (!Array.isArray(value.tasks) || value.tasks.length !== liveView.tasks.length) reject();
  const liveTasks = new Map(liveView.tasks.map(task => [task.id,task]));
  const ganttIds = new Set();
  const plannedEnds = [], actualEnds = [];
  let hasActualStart = false;
  const proposed = !liveView.planApproved && liveView.tasks.every(task => task.status === 'waiting');
  for (const task of value.tasks) {
    shape(task,['id','title','agent','status','executionMode','executionGroup','prerequisites',
      'estimateMs','plannedStartMs','plannedEndMs','actualStartOffsetMs','actualDurationMs']);
    id(task.id); text(task.title); text(task.agent,128);
    if (!Array.isArray(task.prerequisites) || task.prerequisites.length > 256 ||
        new Set(task.prerequisites).size !== task.prerequisites.length) reject();
    task.prerequisites.forEach(id);
    const liveTask = liveTasks.get(task.id);
    if (!liveTask || ganttIds.has(task.id) || liveTask.title !== task.title ||
        (proposed ? task.status !== 'proposed' : liveTask.status !== task.status) ||
        liveTask.estimateMs !== task.estimateMs ||
        task.prerequisites.length !== liveTask.prerequisites.length ||
        task.prerequisites.some((dependency,index) => dependency !== liveTask.prerequisites[index])) reject();
    ganttIds.add(task.id);
    if (!['proposed',...STATUSES].includes(task.status) ||
        !['sequential','parallel'].includes(task.executionMode)) reject();
    if (task.executionGroup !== null) id(task.executionGroup);
    if ((task.executionMode === 'parallel') !== (task.executionGroup !== null)) reject();
    for (const field of ['estimateMs','plannedStartMs','plannedEndMs','actualStartOffsetMs','actualDurationMs']) {
      if (task[field] !== null) number(task[field]);
    }
    if (task.plannedEndMs !== null && (task.plannedStartMs === null || task.estimateMs === null ||
        BigInt(task.plannedEndMs) !== BigInt(task.plannedStartMs) + BigInt(task.estimateMs))) reject();
    if (task.actualDurationMs !== null && task.actualStartOffsetMs === null) reject();
    if (task.plannedEndMs !== null) plannedEnds.push(BigInt(task.plannedEndMs));
    if (task.actualStartOffsetMs !== null) hasActualStart = true;
    if (task.actualStartOffsetMs !== null && task.actualDurationMs !== null) {
      actualEnds.push(BigInt(task.actualStartOffsetMs) + BigInt(task.actualDurationMs));
    }
  }
  const plannedComplete = value.tasks.every(task => task.plannedEndMs !== null);
  if (plannedComplete !== value.plannedComplete ||
      (plannedEnds.length === 0 ? value.plannedDurationMs !== null :
        value.plannedDurationMs === null ||
        BigInt(value.plannedDurationMs) !== plannedEnds.reduce((maximum,end) => end > maximum ? end : maximum)) ||
      (value.actualOrigin === null) !== !hasActualStart ||
      (actualEnds.length === 0 ? value.actualDurationMs !== null :
        value.actualDurationMs === null ||
        BigInt(value.actualDurationMs) !== actualEnds.reduce((maximum,end) => end > maximum ? end : maximum))) reject();
}
function parseLiveView(bytes) {
  if (!(bytes instanceof Uint8Array) || bytes.byteLength > MAX_BYTES) reject();
  const decoded = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
  return validateLiveView(strictJSON(decoded));
}
function validateReloadBinding(next, previous) {
  binding(next); binding(previous);
  if (next.executionId !== previous.executionId || BigInt(next.planRevision) < BigInt(previous.planRevision) ||
      (BigInt(next.planRevision) === BigInt(previous.planRevision) && next.planDigest !== previous.planDigest)) reject();
}
function comparable(value) {return process.platform === 'win32' ? value.toLowerCase() : value;}
function fingerprint(stat) {
  return ['dev','ino','mode','size','mtimeNs','ctimeNs','birthtimeNs'].map(k => String(stat[k])).join(':');
}
async function inspectPath(absolute) {
  const parsed = path.parse(absolute);
  const paths = [parsed.root];
  let current = parsed.root;
  for (const component of absolute.slice(parsed.root.length).split(path.sep).filter(Boolean)) {
    current = path.join(current,component); paths.push(current);
  }
  const result = [];
  for (const item of paths) {
    const stat = await fs.lstat(item,{bigint:true});
    if (stat.isSymbolicLink()) reject();
    if (comparable(await fs.realpath(item)) !== comparable(item)) reject();
    result.push([item,fingerprint(stat)]);
  }
  return result;
}
async function readSnapshot(root, selected) {
  if (typeof root !== 'string' || typeof selected !== 'string' ||
      !path.isAbsolute(root) || !path.isAbsolute(selected)) reject();
  if (process.platform === 'win32' && (
    !/^[a-z]:\\/i.test(root) || !/^[a-z]:\\/i.test(selected) ||
    root.slice(2).includes(':') || selected.slice(2).includes(':')
  )) reject();
  root = path.resolve(root); selected = path.resolve(selected);
  const relative = path.relative(root,selected);
  if (!relative || relative === '..' || relative.startsWith('..' + path.sep) || path.isAbsolute(relative)) reject();
  const before = await inspectPath(selected);
  const rootStat = await fs.lstat(root,{bigint:true});
  if (!rootStat.isDirectory() || rootStat.isSymbolicLink()) reject();
  const initial = await fs.lstat(selected,{bigint:true});
  if (!initial.isFile() || initial.size > BigInt(MAX_BYTES)) reject();
  let handle;
  try {
    handle = await fs.open(selected,constants.O_RDONLY | (constants.O_NOFOLLOW || 0));
    const opened = await handle.stat({bigint:true});
    if (!opened.isFile() || fingerprint(opened) !== fingerprint(initial)) reject();
    const bytes = Buffer.alloc(MAX_BYTES+1);
    let length = 0;
    while (length < bytes.length) {
      const read = await handle.read(bytes,length,bytes.length-length,null);
      if (!read.bytesRead) break;
      length += read.bytesRead;
    }
    if (length > MAX_BYTES || BigInt(length) !== opened.size ||
        fingerprint(await handle.stat({bigint:true})) !== fingerprint(opened)) reject();
    const after = await inspectPath(selected);
    if (JSON.stringify(before) !== JSON.stringify(after) ||
        fingerprint(await fs.lstat(root,{bigint:true})) !== fingerprint(rootStat)) reject();
    return parseSnapshot(bytes.subarray(0,length));
  } finally {
    if (handle) await handle.close();
  }
}
module.exports = {
  MAX_BYTES, canonical, strictJSON, parseSnapshot, validateSnapshot, validateReloadBinding, readSnapshot,
  parseLiveView, validateLiveView, validateCostReport, validateQualityReport, validateBlockerReport
};
