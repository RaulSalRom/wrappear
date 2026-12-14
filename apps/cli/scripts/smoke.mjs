import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const r = spawnSync(process.execPath,[path.join(root,'src/index.js'),'--help'],{encoding:'utf8'});
if (r.status !== 0) { console.error(r.stderr||r.stdout); process.exit(r.status||1); }
if (!/wrappear/i.test(r.stdout)) { console.error('unexpected help'); process.exit(1); }
console.log('ok');
