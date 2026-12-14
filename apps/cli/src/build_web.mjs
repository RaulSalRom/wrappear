import fs from 'node:fs';
import path from 'node:path';

function read(p){ return fs.readFileSync(p); }
function escJsonForScript(obj){
  return JSON.stringify(obj).replace(/<\//g,'<\\/');
}

export function buildWeb({repoRoot, outDir, datasetWeb, config={}}) {
  const webSrc = path.join(repoRoot,'packages/web/src');
  const fontsDir = path.join(repoRoot,'packages/web/assets/fonts');
  const template = read(path.join(webSrc,'template.html')).toString('utf8');
  let css = read(path.join(webSrc,'style.css')).toString('utf8');
  const js = read(path.join(webSrc,'app.js')).toString('utf8');

  // inline fonts if present
  const fontSgPath = path.join(fontsDir,'SpaceGrotesk-700.woff2');
  const fontInterPath = path.join(fontsDir,'Inter-400.woff2');
  const fontSg = fs.existsSync(fontSgPath) ? read(fontSgPath).toString('base64') : '';
  const fontInter = fs.existsSync(fontInterPath) ? read(fontInterPath).toString('base64') : '';
  css = css.replace('__FONT_SG__', fontSg).replace('__FONT_INTER__', fontInter);

  const lang = (datasetWeb?.ui?.lang) || (datasetWeb?.meta?.lang) || 'es';
  const name = (datasetWeb?.ui?.name) || 'Your year';
  const year = (datasetWeb?.ui?.year) || (datasetWeb?.meta?.year) || '';
  const title = `Wrapped ${year} · ${name}`;
  const desc = lang==='es'
    ? `Wrapped ${year}: ${datasetWeb?.totals?.sessions||0} actividades, ${Math.round(datasetWeb?.totals?.moving_h||0)} horas, ${Math.round(datasetWeb?.totals?.distance_km||0)} km. Calculado localmente con wrappear.`
    : `Wrapped ${year}: ${datasetWeb?.totals?.sessions||0} activities, ${Math.round(datasetWeb?.totals?.moving_h||0)} hours, ${Math.round(datasetWeb?.totals?.distance_km||0)} km. Computed locally with wrappear.`;

  const html = template
    .replaceAll('__LANG__', lang)
    .replaceAll('__PAGE_TITLE__', escapeHtml(title))
    .replaceAll('__META_DESCRIPTION__', escapeHtml(desc))
    .replace('__CSS__', css)
    .replace('__DATA_JSON__', escJsonForScript(datasetWeb))
    .replace('__CONFIG_JSON__', escJsonForScript(config))
    .replace('__JS__', js);

  fs.mkdirSync(outDir,{recursive:true});
  const outPath = path.join(outDir,'index.html');
  fs.writeFileSync(outPath, html);
  return outPath;
}

function escapeHtml(s){
  return String(s).replace(/[&<>"']/g, c=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));
}
