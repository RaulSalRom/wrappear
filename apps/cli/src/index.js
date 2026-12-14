#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
// works from apps/cli/src or apps/cli/dist
const repo = path.resolve(here, '../../..');
const coreDir = path.join(repo, 'packages/core');

function usage() {
  console.log(`wrappear — turn an activity export into a shareable Wrapped (local, privacy-first)

Usage:
  wrappear build --in <zip|folder|file> [--year 2026] [--out dist] [--name "Tu año"] [--lang es|en] [--units metric|imperial] [--private] [--no-geo] [--source auto|strava|files|garmin] [--strict]
  wrappear build --in <zip|folder|file> --list
  wrappear doctor
  wrappear --help

Notes:
  - Accepts Strava export ZIP/folder, or any folder/ZIP/file with FIT, GPX or TCX.
  - --list inspects what was found without generating output.
  - Runs fully local. No data is uploaded.
  - --video is planned (not in MVP default).`);
}

function parseArgs(argv) {
  const out = { _: [] };
  for (let i=0;i<argv.length;i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const k = a.slice(2);
      const next = argv[i+1];
      if (!next || next.startsWith('--')) out[k] = true;
      else { out[k] = next; i++; }
    } else out._.push(a);
  }
  return out;
}

function findPython() {
  const cands = [process.env.WRAPPEAR_PYTHON, 'python3', 'python'].filter(Boolean);
  for (const c of cands) {
    const r = spawnSync(c, ['--version'], {encoding:'utf8'});
    if (r.status === 0) return c;
  }
  return null;
}

function runPython(args, opts={}) {
  const py = findPython();
  if (!py) {
    console.error('Error: no se encontró Python 3. Instala Python 3.10+ o define WRAPPEAR_PYTHON.');
    process.exit(2);
  }
  const r = spawnSync(py, args, { stdio: 'inherit', cwd: opts.cwd || repo, env: { ...process.env, PYTHONPATH: coreDir + (process.env.PYTHONPATH ? path.delimiter + process.env.PYTHONPATH : '') } });
  return r.status ?? 1;
}

function cmdDoctor() {
  const py = findPython();
  console.log('python:', py || 'NOT FOUND');
  if (py) {
    const r = spawnSync(py, ['-c', 'import sys; print(sys.version.split()[0])'], {encoding:'utf8'});
    console.log('python_version:', (r.stdout||'').trim());
    const mods = ['fitdecode','shapely'];
    for (const m of mods) {
      const c = spawnSync(py, ['-c', `import ${m}; print(${m}.__version__)`], {encoding:'utf8', env:{...process.env, PYTHONPATH: coreDir}});
      console.log(`${m}:`, c.status===0 ? (c.stdout||'ok').trim() : 'MISSING');
    }
  }
  const ff = spawnSync('ffmpeg', ['-version'], {encoding:'utf8'});
  console.log('ffmpeg:', ff.status===0 ? 'ok' : 'missing (only needed for --video)');
}

async function cmdBuild(args) {
  const input = args.in || args.input;
  if (!input) { console.error('Error: falta --in <export.zip|folder>'); usage(); process.exit(2); }
  const out = args.out || 'dist';
  const pyArgs = ['-m','wrappear_core','build','--in', input, '--out', out];
  if (args.year) pyArgs.push('--year', String(args.year));
  if (args.name) pyArgs.push('--name', String(args.name));
  if (args.lang) pyArgs.push('--lang', String(args.lang));
  if (args.units) pyArgs.push('--units', String(args.units));
  if (args.private) pyArgs.push('--private');
  if (args['no-geo']) pyArgs.push('--no-geo');
  if (args['countries-geo']) pyArgs.push('--countries-geo', String(args['countries-geo']));
  if (args.source) pyArgs.push('--source', String(args.source));
  if (args.strict) pyArgs.push('--strict');
  if (args.list) pyArgs.push('--list');
  const code = runPython(pyArgs);
  if (code !== 0) process.exit(code);
  if (args.list) return;

  // web bundler
  const dist = path.resolve(out);
  const ds = path.join(dist,'dataset.json');
  const webDsPath = path.join(dist,'dataset.web.json');
  if (fs.existsSync(webDsPath)) {
    try {
      const { buildWeb } = await import('./build_web.mjs');
      const datasetWeb = JSON.parse(fs.readFileSync(webDsPath,'utf8'));
      const htmlPath = buildWeb({ repoRoot: repo, outDir: dist, datasetWeb, config: { generatedBy: 'wrappear' } });
      console.log(`    wrote ${htmlPath}`);
    } catch (e) {
      console.error('    warn[WEB_BUILD]:', e.message);
    }
  } else {
    console.log('    warn[WEB_BUILD]: dataset.web.json no encontrado, no se generó index.html');
  }
  if (fs.existsSync(ds)) {
    const readme = path.join(dist,'README.txt');
    if (!fs.existsSync(readme)) {
      fs.writeFileSync(readme, `Wrappear output\n\n- index.html: wrapped estático (autocontenido)\n- dataset.json: métricas calculadas (fuente de verdad)\n- dataset.web.json: dataset adaptado a la plantilla web\n- report.json: cobertura y avisos\n\nGenerado localmente. No se subió nada.\n`);
    }
    console.log(`    wrote ${readme}`);
  }
  console.log('Build OK.');
}

const argv = process.argv.slice(2);
const args = parseArgs(argv);
const cmd = args._[0];
if (!cmd || args.help || cmd === 'help' || cmd === '--help') { usage(); process.exit(0); }
if (cmd === 'doctor') cmdDoctor();
else if (cmd === 'build') await cmdBuild(args);
else { console.error('Comando desconocido:', cmd); usage(); process.exit(2); }
