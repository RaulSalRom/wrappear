import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const dist = path.join(root,'dist');
fs.mkdirSync(dist,{recursive:true});
for (const f of ['index.js','build_web.mjs']) {
  fs.copyFileSync(path.join(root,'src',f), path.join(dist,f));
}
fs.chmodSync(path.join(dist,'index.js'), 0o755);
console.log('cli built');
