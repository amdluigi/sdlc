'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const modulePath = path.join(__dirname,'..','repository_history.js');
const history = require('node:fs').existsSync(modulePath) ? require(modulePath) : {};

async function workspace(t) {
  const root = await fs.mkdtemp(path.join(os.tmpdir(),'sdlc-history-'));
  await fs.mkdir(path.join(root,'.git'));
  t.after(() => fs.rm(root,{recursive:true,force:true}));
  async function write(file,text) {
    const target = path.join(root,file);
    await fs.mkdir(path.dirname(target),{recursive:true});
    await fs.writeFile(target,text);
  }
  return {root,write};
}

test('history reads completed local outcomes, sorts explicit dates and combines provenance (AC-9)', async t => {
  assert.equal(typeof history.readRepositoryHistory,'function','Missing documented repository history reader');
  const {root,write} = await workspace(t);
  await write('CHANGELOG.md','# Changelog\n## [Unreleased]\n- Not shipped\n## [1.2] - 2026-12-01\n### Fixed\n- Fixed board placement\n');
  await write('RELEASES.md','# Releases\n## 1.2 (2026-12-01)\n- Fixed board placement\n');
  await write('README.md','# App\n- A feature description\n## Completed\n- [x] Delivered keyboard support\n- Documented source links\n## Roadmap\n- [ ] Future work\n- [x] Not released\n');
  await write('.sdlc/memory/active-context.md','# Context\n## Completed 2026-11-30\n- Finished source reader\n## Next\n- Do this later\n');
  await write('docs/releases/v1.md','# Release 2026-11-29\n- Shipped editor integration\n');
  await write('project-memory/old.md','- [x] Legacy completed outcome\n');
  await write('releases/v0.md','# Release 2026-11-28\n- Released old version\n');
  const result = await history.readRepositoryHistory(root);
  assert.equal(result.mode,'ready');
  assert.deepEqual(result.entries.map(entry => entry.title),[
    'Fixed board placement','Finished source reader','Shipped editor integration',
    'Released old version','Delivered keyboard support','Documented source links','Legacy completed outcome'
  ]);
  assert.equal(result.entries[0].date,'2026-12-01');
  assert.deepEqual(result.entries[0].sources,[
    {path:'CHANGELOG.md',line:6},{path:'RELEASES.md',line:3}
  ]);
  assert.equal(result.entries[4].date,null,'Never infer dates from filesystem modification times');
  assert.deepEqual(result.diagnostics,[]);
  assert.equal(result.truncated,false);
});

test('history excludes planned prose, fenced code, unchecked work and impossible dates (AC-9)', async t => {
  assert.equal(typeof history.readRepositoryHistory,'function');
  const {root,write} = await workspace(t);
  await write('README.md',[
    '# Features','- Nice feature','## Completed','```md','- [x] Fake code outcome','```',
    '- [ ] Pending','- [x] Real outcome','## Planned 2026-12-01','- [x] Still not delivered'
  ].join('\n'));
  await write('CHANGELOG.md','# Changelog\n## 2026-02-30\n- Impossible release\n## Unreleased\n- Upcoming\n');
  const result = await history.readRepositoryHistory(root);
  assert.deepEqual(result.entries.map(entry => entry.title),['Real outcome']);
});

test('history reports bounded source errors without hiding valid files (AC-11)', async t => {
  assert.equal(typeof history.readRepositoryHistory,'function');
  const {root,write} = await workspace(t);
  await write('README.md','## Completed\n- Shipped a valid outcome\n');
  await write('CHANGELOG.md',Buffer.from([0xc3,0x28]));
  await write('RELEASES.md','x'.repeat(256*1024+1));
  const result = await history.readRepositoryHistory(root);
  assert.equal(result.mode,'ready');
  assert.deepEqual(result.entries.map(entry => entry.title),['Shipped a valid outcome']);
  assert.deepEqual(result.diagnostics.map(item => item.code).sort(),
    ['history-source-invalid','history-source-too-large']);
  assert.equal(JSON.stringify(result).includes(root),false,'Never expose absolute filesystem paths');
});

test('history bounds display, sorts latest first and does not recurse into arbitrary folders (AC-9, AC-11)', async t => {
  assert.equal(typeof history.readRepositoryHistory,'function');
  const {root,write} = await workspace(t);
  await write('CHANGELOG.md','# Changelog\n## 2026-12-01\n'+Array.from({length:70},(_,i) => `- Released item ${i}`).join('\n'));
  await write('docs/releases/nested/hidden.md','## 2026-12-02\n- Never crawl nested files\n');
  const result = await history.readRepositoryHistory(root);
  assert.equal(result.entries.length,50);
  assert.equal(result.truncated,true);
  assert.equal(result.entries.some(entry => entry.title.includes('crawl')),false);
  assert.equal(result.entries[0].sources[0].line,3);
});

test('absent sources are empty, invalid sources are unavailable, and source actions revalidate content (AC-10, AC-11)', async t => {
  assert.equal(typeof history.readRepositoryHistory,'function');
  const {root,write} = await workspace(t);
  assert.equal((await history.readRepositoryHistory(root)).mode,'empty');
  await write('README.md','## Completed\n- Delivered navigation\n');
  const result = await history.readRepositoryHistory(root);
  const target = await history.resolveHistorySource(root,result.entries[0],0);
  assert.equal(target.file,path.join(root,'README.md'));
  assert.equal(target.line,2);
  await write('README.md','## Future\n- Not completed\n');
  await assert.rejects(history.resolveHistorySource(root,result.entries[0],0),/history-source-changed/);
  await assert.rejects(history.resolveHistorySource(root,result.entries[0],1),/history-source-invalid/);
  await write('README.md',Buffer.from([0xff]));
  assert.equal((await history.readRepositoryHistory(root)).mode,'unavailable');
});

test('linked sources and linked parent directories cannot expose other repositories (AC-11)', async t => {
  assert.equal(typeof history.readRepositoryHistory,'function');
  const {root,write} = await workspace(t);
  await write('outside/memory.md','## Completed\n- Outside outcome\n');
  await fs.mkdir(path.join(root,'.sdlc'));
  // Junctions work without symlink privileges on Windows.
  await fs.symlink(path.join(root,'outside'),path.join(root,'.sdlc','memory'),
    process.platform === 'win32' ? 'junction' : 'dir');
  const result = await history.readRepositoryHistory(root);
  assert.equal(result.entries.length,0);
  assert.ok(result.diagnostics.some(item => item.code === 'history-source-linked'));
  await assert.rejects(history.resolveHistorySource(root,{
    id:'untrusted',title:'Outside outcome',date:null,sources:[{path:'../outside.md',line:1}]
  },0),/history-source-invalid/);
});

test('shallow discovery bounds non-Markdown directory entries as well as readable sources (AC-11)', async t => {
  const {root,write} = await workspace(t);
  for (let index = 0; index < 260; index++) await write(`docs/releases/file-${index}.txt`,'Not a source');
  const result = await history.readRepositoryHistory(root);
  assert.ok(result.diagnostics.some(item => item.code === 'history-source-limit'),
    'Discovery must report its enumeration bound rather than scanning an unlimited directory');
});

test('negated outcomes and unchecked-task descendants cannot imply completion (AC-9)', async t => {
  const {root,write} = await workspace(t);
  await write('README.md',[
    '## Not shipped','- OAuth login','## Not done','- Session expiry',
    '## Not yet completed','- Deferred task',
    '## Completed','- [ ] Authentication remains pending',
    '  - Implement OAuth login','  - [x] Explicitly finished subtask',
    '  ### OAuth implementation','  - Implement provider callback',
    '  - [ ] Unfinished nested task','   ### Pending details','   - Nested pending callback',
    '- Delivered top-level outcome'
  ].join('\n'));
  const result = await history.readRepositoryHistory(root);
  assert.deepEqual(result.entries.map(entry => entry.title),
    ['Explicitly finished subtask','Delivered top-level outcome']);
});
