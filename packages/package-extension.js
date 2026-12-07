'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const EXTENSIONS = new Set(['sdlc-runtime', 'sdlc-dashboard']);
const EXCLUDED = new Set(['.git', 'node_modules', 'test', 'QUALIFICATION.md']);

function stageExtension(name, destination) {
  if (!EXTENSIONS.has(name)) throw new Error('Unsupported extension package');
  const source = path.join(__dirname, name);
  const stage = path.resolve(destination);
  fs.mkdirSync(stage, { recursive: true });
  if (fs.readdirSync(stage).length) throw new Error('Extension staging directory must be empty');
  for (const entry of fs.readdirSync(source, { withFileTypes: true })) {
    if (EXCLUDED.has(entry.name)) continue;
    fs.cpSync(path.join(source, entry.name), path.join(stage, entry.name), { recursive: true });
  }
  const skill = path.join(ROOT, 'skills', 'sdlc');
  fs.mkdirSync(path.join(stage, 'sdlc'), { recursive: true });
  fs.cpSync(path.join(skill, 'scripts'), path.join(stage, 'sdlc', 'scripts'), { recursive: true });
  fs.cpSync(path.join(skill, 'contracts'), path.join(stage, 'sdlc', 'contracts'), { recursive: true });
  fs.mkdirSync(path.join(stage, 'sdlc-provider-contracts'), { recursive: true });
  fs.cpSync(
    path.join(__dirname, 'sdlc-provider-contracts', 'registry.js'),
    path.join(stage, 'sdlc-provider-contracts', 'registry.js'),
  );
  fs.copyFileSync(path.join(ROOT, 'LICENSE'), path.join(stage, 'LICENSE'));
  return stage;
}

function packageExtension(name, outputRoot = path.join(__dirname, 'dist')) {
  if (!EXTENSIONS.has(name)) throw new Error('Unsupported extension package');
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), `sdlc-${name}-`));
  const stage = path.join(temporary, 'extension');
  try {
    stageExtension(name, stage);
    const manifest = JSON.parse(fs.readFileSync(path.join(stage, 'package.json'), 'utf8'));
    const output = path.resolve(outputRoot);
    fs.mkdirSync(output, { recursive: true });
    const artifact = path.join(output, `${manifest.publisher}.${manifest.name}-${manifest.version}.vsix`);
    const vscePackage = JSON.parse(fs.readFileSync(
      path.join(__dirname, 'node_modules', '@vscode', 'vsce', 'package.json'), 'utf8',
    ));
    const cli = path.join(__dirname, 'node_modules', '@vscode', 'vsce', vscePackage.bin.vsce);
    const result = spawnSync(process.execPath, [
      cli, 'package', '--out', artifact, '--no-dependencies',
    ], { cwd: stage, encoding: 'utf8', windowsHide: true });
    if (result.error) throw result.error;
    if (result.status !== 0) {
      throw new Error(`vsce package failed (${result.status}): ${result.stderr || result.stdout}`);
    }
    return artifact;
  } finally {
    fs.rmSync(temporary, { recursive: true, force: true });
  }
}

if (require.main === module) {
  try {
    console.log(packageExtension(process.argv[2]));
  } catch (error) {
    console.error(`Extension packaging failed: ${error.message}`);
    process.exitCode = 1;
  }
}

module.exports = { packageExtension, stageExtension };
