/* WRAPPEAR — generic wrapped renderer (data-driven) */
(() => {
  'use strict';
  const D = window.WRAPPED || {};
  const CFG = window.WRAPPEAR_CONFIG || {};
  const LANG = (D.ui && D.ui.lang) || (D.meta && D.meta.lang) || 'es';
  const T = {
    es: {
      startCta: 'Toca para empezar', startNote: 'Desliza para avanzar', scroll: 'Desliza',
      sections: ['Intro','Tiempo','Deportes','Mapa','Desnivel','Pulso','Récords','Ficha','Cierre'],
      time:'Tiempo', sports:'Deportes', where:'Dónde', elev:'Desnivel', pulse:'Pulso', records:'Récords', share:'Para compartir',
      hours:'horas', hoursUnit:'h', moving:'en movimiento.', sessions:'sesiones', activeDays:'días activos', ofDays:'de los días', avg:'de media',
      hoursByMonth:'Horas por mes', perSport:'Horas por deporte', kmBySport:'km por deporte',
      noData:'Sin datos', noHr:'registros de frecuencia cardiaca', noHrCopy:'Tu export no guarda datos de pulso para estas actividades. No hay media, ni máxima, ni zonas. No lo inventamos.',
      calories:'gastadas según tu export', biggestClimb:'Mayor subida', longestRoute:'La ruta reina',
      method:'Metodología y datos', back:'Volver al inicio ↑', downloadCard:'Descargar ficha',
      madeWith:'Calculado localmente con wrappear. Sin datos inventados.', source:'Fuente: export de actividad.', notAff:'No afiliado a las plataformas de origen.',
      gpsRoutes:'rutas GPS', noGps:'sin GPS', borders:'fronteras', country:'país', countries:'países',
      everest:'Everest', elevGain:'de subida acumulada.', topClimbs:'Las subidas más grandes',
      yourYear:'Tu año', inMotion:'en movimiento.', summary:'Tu resumen,', inOneImage:'en una imagen.',
      end:'Fin.', noKm:'distancia no registrada', swimTime:'se mide en tiempo', noGpsNote:'Actividades sin GPS (piscina/gimnasio/interior): no se les asigna país.',
      partial:'Rango real del export', realData:'DATOS REALES', exportLabel:'EXPORT',
      km:'km', days:'días', sessionsWord:'sesiones',
    },
    en: {
      startCta: 'Tap to start', startNote: 'Scroll to continue', scroll: 'Scroll',
      sections: ['Intro','Time','Sports','Map','Elevation','Pulse','Records','Card','End'],
      time:'Time', sports:'Sports', where:'Where', elev:'Elevation', pulse:'Pulse', records:'Records', share:'Share',
      hours:'hours', hoursUnit:'h', moving:'moving.', sessions:'sessions', activeDays:'active days', ofDays:'of days', avg:'avg session',
      hoursByMonth:'Hours by month', perSport:'Hours by sport', kmBySport:'km by sport',
      noData:'No data', noHr:'heart rate records', noHrCopy:'Your export has no heart-rate data for these activities. No average, max, or zones. Nothing invented.',
      calories:'burned according to your export', biggestClimb:'Biggest climb', longestRoute:'The big route',
      method:'Method & data', back:'Back to top ↑', downloadCard:'Download card',
      madeWith:'Computed locally with wrappear. No invented data.', source:'Source: activity export.', notAff:'Not affiliated with the source platforms.',
      gpsRoutes:'GPS routes', noGps:'no GPS', borders:'borders', country:'country', countries:'countries',
      everest:'Everest', elevGain:'of climbing.', topClimbs:'Biggest climbs',
      yourYear:'Your year', inMotion:'in motion.', summary:'Your summary,', inOneImage:'in one image.',
      end:'The end.', noKm:'distance not recorded', swimTime:'measured by time', noGpsNote:'Activities without GPS (pool/gym/indoor): no country assigned.',
      partial:'Actual export range', realData:'REAL DATA', exportLabel:'EXPORT',
      km:'km', days:'days', sessionsWord:'sessions',
    }
  }[LANG] || T.en;

  const $ = (s, r=document) => r.querySelector(s);
  const $$ = (s, r=document) => [...r.querySelectorAll(s)];
  const clamp01 = v => Math.max(0, Math.min(1, v));
  const easeOut = v => 1 - Math.pow(1 - v, 3);
  const easeInOut = v => v < .5 ? 4*v*v*v : 1 - Math.pow(-2*v + 2, 3)/2;
  const nf = (dec) => new Intl.NumberFormat(LANG==='es'?'es-ES':'en-US', {minimumFractionDigits:dec, maximumFractionDigits:dec, useGrouping:'always'});
  const fmt = (v, dec=0) => (v==null||Number.isNaN(Number(v))) ? '—' : nf(dec).format(Number(v));
  const get = (path) => path.split('.').reduce((o,k)=> (o==null?undefined:o[k]), D);

  const totals = D.totals || {};
  const sports = D.sports || [];
  const months = D.months || [];
  const daily = D.daily || [];
  const records = D.records || {};
  const geo = D.geo || D.countries ? {countries: D.countries || [], ...(D.geo||{})} : {countries:[]};
  const countries = D.countries || geo.countries || [];
  const ui = D.ui || {};
  const name = ui.name || (D.athlete||{}).name || T.yourYear;
  const year = ui.year || D.year || (D.meta||{}).year || '';
  const range = D.range || (D.meta||{}).range || {};
  const rangeLabel = ui.range_label || '';
  const warnings = D.warnings || [];
  const coverage = D.coverage || {};
  const hrAvail = !!ui.hr_available;
  const hasGps = !!ui.has_gps;
  const maps = D.maps || {};

  function sportColor(s){ return s.color || '#FF7A1A'; }
  function topByHours(){ return [...sports].sort((a,b)=> (b.hours||0)-(a.hours||0)); }
  function maxMonth(){ return Math.max(1, ...months.map(m=>m.hours||0)); }

  function esc(s){ return String(s??'').replace(/[&<>"]/g, c=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;' }[c])); }

  function heroSportLine(){
    const t = topByHours()[0];
    if (!t) return '';
    return `${esc(t.label)} · ${fmt(t.hours,1)} h`;
  }
  function buildScenes(){
    const main = $('#scenes');
    const sportRows = topByHours().map(s => {
      const km = (s.distance_coverage === 0 || s.km == null) ? `<span class="muted">${T.noKm}</span>` : `${fmt(s.km, s.km>=100?0:1)} ${T.km}`;
      const pct = maxMonthHoursSports() ? (s.hours/maxMonthHoursSports()*100) : 0;
      return `<div class="sport-row">
        <div class="sport-meta"><span class="dot" style="background:${sportColor(s)}"></span><span class="name">${esc(s.label)}</span><span class="sessions">${s.sessions} ${T.sessionsWord}</span></div>
        <div class="sport-bar"><i style="width:0%;background:linear-gradient(90deg,${sportColor(s)},var(--amber))" data-w="${pct}"></i></div>
        <div class="sport-stats"><b>${fmt(s.hours,1)} h</b><span class="km">${km}</span><span class="pct">${fmt(s.share_hours||0,1)}%</span></div>
      </div>`;
    }).join('');

    const monthBars = months.map(m => {
      const h = maxMonth();
      const pct = h ? (m.hours/h*100) : 0;
      return `<div class="month"><div class="mv">${m.hours?fmt(m.hours, m.hours>=10?0:1):'0'}</div><div class="track"><div class="fill" style="height:0%" data-h="${pct}"></div></div><div class="ml">${esc(m.label)}</div></div>`;
    }).join('');

    const heatCells = buildHeatCells();
    const climbRows = (D.top_climbs||[]).slice(0,5).map((c, i) => {
      const max = Math.max(1, ...(D.top_climbs||[]).map(x=>x.value||0));
      const pct = max?((c.value||0)/max*100):0;
      return `<div class="climb"><span class="cm">${esc(c.date||'')}</span><span class="cb"><i data-w="${pct}" style="width:0%"></i></span><span class="cv">${fmt(c.value,0)} m</span></div>`;
    }).join('') || `<div class="muted">${T.noData}</div>`;

    const countryRows = countries.length ? countries.map(c => `
      <div class="country-row"><div class="country-name"><span class="dot" style="background:var(--orange)"></span>${esc(c.name||c.iso||'')}</div><div class="country-meta">${c.activities||0} · ${fmt(c.km||0,0)} ${T.km}</div></div>
    `).join('') : `<div class="muted">${LANG==='es'?'Sin países detectados por GPS.':'No GPS-detected countries.'}</div>`;

    const recordCards = (ui.record_cards||[]).map((c,i) => `
      <div class="record-card" data-anim="up" data-delay="${0.12 + i*0.04}">
        <div class="rv">${esc(c.value)}${c.unit?` <small>${esc(c.unit)}</small>`:''}</div>
        <div class="rl">${esc(c.label)}</div>
        <div class="rd">${esc(c.date||'')}</div>
      </div>`).join('');

    const longestRide = records.longest_ride;
    const heroRecord = longestRide ? `
      <div class="record-hero" data-anim="up" data-delay="0.08">
        <div class="rh-k">${T.longestRoute} · ${esc(D.labels?.longest_ride||'')}</div>
        <div class="rh-v">${fmt(longestRide.value, (longestRide.value%1)?2:0)} <span>${esc(longestRide.unit||'km')}</span></div>
        <div class="rh-d">${esc(longestRide.name||'')}${longestRide.elev_m?` · ${fmt(longestRide.elev_m,0)} m`:''}${longestRide.hours?` · ${fmt(longestRide.hours,2)} h`:''}</div>
      </div>` : (records.longest_session ? `
      <div class="record-hero" data-anim="up" data-delay="0.08">
        <div class="rh-k">${LANG==='es'?'Sesión más larga':'Longest session'} · ${esc(D.labels?.longest_session||'')}</div>
        <div class="rh-v">${esc(records.longest_session.value||'')}</div>
        <div class="rh-d">${esc(records.longest_session.name||'')}</div>
      </div>` : '');

    const warningLines = warnings.filter(w=>w.code!=='GEO_SKIPPED').map(w=>`<li>${esc(w.message)}</li>`).join('');
    const methodLines = (D.method||[]).map(m=>`<li>${esc(m)}</li>`).join('');

    const distanceNote = ui.has_distance ? '' : `<p class="note" data-anim="fade" data-delay="0.42">${LANG==='es'?'No hay distancia total registrada en este periodo.':'No total distance recorded in this period.'}</p>`;

    const hrBlock = hrAvail ? `
      <div class="honesty" data-anim="up" data-delay="0.16">
        <div class="big-zero">${fmt((coverage.hr||{}).activities_with_hr||0,0)}<span>${T.noHr}</span></div>
        <p>${LANG==='es'?'Se detectaron registros de pulso en tu export.':'Heart-rate records were found in your export.'}</p>
      </div>` : `
      <svg class="flatline" viewBox="0 0 600 100" preserveAspectRatio="none" aria-hidden="true">
        <path class="base" d="M0 65 H600"/>
        <path id="flatPath" d="M0 65 H600"/>
      </svg>
      <div class="honesty" data-anim="up" data-delay="0.16">
        <div class="big-zero">0<span>${T.noHr}</span></div>
        <p>${T.noHrCopy}</p>
      </div>`;

    const mapSection = hasGps ? `
      <div class="map-card" id="mapCard" data-anim="fade" data-delay="0.18">
        <div class="world-mini" id="worldMini" aria-label="World map"></div>
      </div>
      <div class="country-list" data-anim="up" data-delay="0.28">${countryRows}</div>
      <p class="note" data-anim="fade" data-delay="0.38"><b>${geo.gps_activities|| (coverage.gps||{}).with_track || 0}</b> ${T.gpsRoutes} · <b>${geo.no_gps_activities ?? ((totals.sessions||0) - ((coverage.gps||{}).with_track||0))}</b> ${T.noGps}. ${T.noGpsNote}</p>
    ` : `
      <div class="honesty" data-anim="up" data-delay="0.16">
        <div class="big-zero">0<span>GPS</span></div>
        <p>${LANG==='es'?'No hay tracks GPS en este export. Por eso no mostramos mapa ni países.':'No GPS tracks in this export, so no map or countries are shown.'}</p>
      </div>`;

    const topSport = topByHours()[0];
    const introLead = LANG==='es'
      ? `${fmt(totals.sessions,0)} entrenamientos. ${fmt(totals.moving_h,0)} horas. <strong>${fmt(totals.distance_km,0)} km registrados</strong>${totals.elev_m?` y <strong>${fmt(totals.elev_m,0)} m</strong> de desnivel`:''}. Todo calculado con tu export. <span class="accent">Ni un dato inventado.</span>`
      : `${fmt(totals.sessions,0)} activities. ${fmt(totals.moving_h,0)} hours. <strong>${fmt(totals.distance_km,0)} km recorded</strong>${totals.elev_m?` and <strong>${fmt(totals.elev_m,0)} m</strong> of climbing`:''}. Computed from your export. <span class="accent">No invented data.</span>`;

    main.innerHTML = `
  <section class="scene scene-intro" data-scene="0">
    <div class="scene-inner">
      <div class="intro-top">
        <div class="intro-year">WRAPPED <b>${esc(String(year).slice(-2))}</b></div>
        <div class="intro-year" style="text-align:right;color:var(--ink-3)">${esc(T.exportLabel)} · ${esc(rangeLabel)}<br>${esc(T.realData)}</div>
      </div>
      <h1 class="intro-title" data-anim="up" data-delay="0.06">${esc(name)},<br><span class="thin">${LANG==='es'?'tu':'your'}</span> <span class="accent">${esc(year)}</span><br><span class="thin">${T.inMotion}</span></h1>
      <p class="lead" data-anim="up" data-delay="0.2">${introLead}</p>
      <div class="intro-bottom" data-anim="up" data-delay="0.34">
        <div class="intro-stats">
          <div class="intro-stat"><div class="n" data-count="totals.sessions">${fmt(totals.sessions,0)}</div><div class="l">${T.sessions}</div></div>
          <div class="intro-stat"><div class="n" data-count="totals.moving_h" data-dec="0">${fmt(totals.moving_h,0)}</div><div class="l">${T.hours}</div></div>
          <div class="intro-stat"><div class="n" data-count="totals.distance_km" data-dec="0">${fmt(totals.distance_km,0)}</div><div class="l">${T.km}</div></div>
          <div class="intro-stat"><div class="n" data-count="totals.elev_m" data-format="int">${fmt(totals.elev_m,0)}</div><div class="l">m</div></div>
        </div>
        <div class="scroll-cue"><i></i> ${T.scroll}</div>
      </div>
    </div>
  </section>

  <section class="scene" data-scene="1">
    <div class="scene-top"><span class="brand">WRAPPED <b>${esc(String(year).slice(-2))}</b></span><span class="idx"><b>01</b> / 07</span></div>
    <div class="scene-inner">
      <div class="kicker" data-anim="fade" data-delay="0">${T.time}</div>
      <h2 class="display huge" data-anim="up" data-delay="0.04"><span data-count="totals.moving_h" data-dec="0">${fmt(totals.moving_h,0)}</span><span class="unit">${T.hoursUnit}</span></h2>
      <p class="lead" data-anim="up" data-delay="0.12">${T.moving} <strong>${fmt((totals.moving_h||0)/24,1)}</strong> ${LANG==='es'?'días de reloj.':'full days.'}</p>
      <div class="chips" data-anim="up" data-delay="0.2">
        <div class="chip accent"><div class="v" data-count="totals.active_days">${fmt(totals.active_days,0)}</div><div class="k">${T.activeDays}</div></div>
        <div class="chip"><div class="v"><span data-count="totals.active_days_pct" data-dec="1">${fmt(totals.active_days_pct,1)}</span>%</div><div class="k">${T.ofDays}</div></div>
        <div class="chip"><div class="v" data-count="totals.sessions">${fmt(totals.sessions,0)}</div><div class="k">${T.sessions}</div></div>
        <div class="chip"><div class="v"><span data-count="totals.avg_session_min">${fmt(totals.avg_session_min,0)}</span>′</div><div class="k">${T.avg}</div></div>
      </div>
      <div class="panel" data-anim="up" data-delay="0.28">
        <div class="panel-head"><span class="panel-title">${T.hoursByMonth}</span><span class="panel-sub">${esc(rangeLabel)}</span></div>
        <div class="months" id="months">${monthBars}</div>
        <div class="heat-wrap"><div class="heat" id="heat" aria-label="Activity heatmap">${heatCells}</div></div>
      </div>
    </div>
  </section>

  <section class="scene" data-scene="2">
    <div class="scene-top"><span class="brand">WRAPPED <b>${esc(String(year).slice(-2))}</b></span><span class="idx"><b>02</b> / 07</span></div>
    <div class="scene-inner">
      <div class="kicker" data-anim="fade" data-delay="0">${T.sports}</div>
      <h2 class="display big" data-anim="up" data-delay="0.04"><span data-count="totals.distance_km" data-dec="0">${fmt(totals.distance_km,0)}</span><span class="unit">${T.km}</span></h2>
      <p class="lead" data-anim="up" data-delay="0.12">${topSport ? `<strong>${esc(topSport.label)}</strong> ${LANG==='es'?'lideró tu año en tiempo.':'led your year by time.'}` : ''} ${distanceNote}</p>
      <div class="panel" data-anim="up" data-delay="0.24">
        <div class="panel-head"><span class="panel-title">${T.perSport}</span><span class="panel-sub">${sports.length}</span></div>
        <div class="sport-list" id="sports">${sportRows}</div>
      </div>
      <p class="note" data-anim="fade" data-delay="0.42">${(ui.no_distance_sports||[]).length ? `<b>${esc(ui.no_distance_sports.map(s=>s.label).join(', '))}</b>: ${T.noKm} (${T.swimTime}).` : ''}</p>
    </div>
  </section>

  <section class="scene" data-scene="3">
    <div class="scene-top"><span class="brand">WRAPPED <b>${esc(String(year).slice(-2))}</b></span><span class="idx"><b>03</b> / 07</span></div>
    <div class="scene-inner">
      <div class="kicker" data-anim="fade" data-delay="0">${T.where}</div>
      <h2 class="display big" data-anim="up" data-delay="0.04"><span>${fmt(countries.length,0)}</span><span class="unit">${countries.length===1?T.country:T.countries}</span></h2>
      <p class="lead" data-anim="up" data-delay="0.12">${hasGps ? (LANG==='es'?`Detectado a partir de tus tracks GPS.`:`Detected from your GPS tracks.`) : (LANG==='es'?`Sin GPS, sin mapa.`:`No GPS, no map.`)}</p>
      ${mapSection}
    </div>
  </section>

  <section class="scene" data-scene="4">
    <div class="scene-top"><span class="brand">WRAPPED <b>${esc(String(year).slice(-2))}</b></span><span class="idx"><b>04</b> / 07</span></div>
    <div class="scene-inner">
      <div class="kicker" data-anim="fade" data-delay="0">${T.elev}</div>
      <h2 class="display big" data-anim="up" data-delay="0.04"><span data-count="totals.elev_m" data-format="int">${fmt(totals.elev_m,0)}</span><span class="unit">m</span></h2>
      <p class="lead" data-anim="up" data-delay="0.12">${T.elevGain} <strong>${fmt((totals.elev_m||0)/8849,2)} × ${T.everest}</strong>.</p>
      <div class="panel" data-anim="up" data-delay="0.24">
        <div class="panel-head"><span class="panel-title">${T.topClimbs}</span><span class="panel-sub">m</span></div>
        <div class="climb-list" id="climbs">${climbRows}</div>
      </div>
    </div>
  </section>

  <section class="scene" data-scene="5">
    <div class="scene-top"><span class="brand">WRAPPED <b>${esc(String(year).slice(-2))}</b></span><span class="idx"><b>05</b> / 07</span></div>
    <div class="scene-inner">
      <div class="kicker" data-anim="fade" data-delay="0">${T.pulse}</div>
      <h2 class="display big" data-anim="up" data-delay="0.04">${hrAvail?fmt((coverage.hr||{}).activities_with_hr||0,0):'0'}<span class="unit">${LANG==='es'?'con pulso':'with HR'}</span></h2>
      ${hrBlock}
      <div class="kcal-grid">
        <div class="kcal-main" data-anim="up" data-delay="0.26"><div class="n"><span data-count="totals.calories" data-format="int">${fmt(totals.calories,0)}</span><span>kcal</span></div><div class="l">${T.calories}</div></div>
      </div>
    </div>
  </section>

  <section class="scene" data-scene="6">
    <div class="scene-top"><span class="brand">WRAPPED <b>${esc(String(year).slice(-2))}</b></span><span class="idx"><b>06</b> / 07</span></div>
    <div class="scene-inner">
      <div class="kicker" data-anim="fade" data-delay="0">${T.records}</div>
      <h2 class="display mid" data-anim="up" data-delay="0.04">${LANG==='es'?'Tus mejores marcas.':'Your best marks.'}</h2>
      ${heroRecord}
      <div class="record-grid" id="recordGrid">${recordCards}</div>
      <p class="note" data-anim="fade" data-delay="0.48">${LANG==='es'?'Calculado a partir de tus actividades reales. Sin estimaciones.':'Computed from your real activities. No estimates.'}</p>
    </div>
  </section>

  <section class="scene" data-scene="7">
    <div class="scene-top"><span class="brand">WRAPPED <b>${esc(String(year).slice(-2))}</b></span><span class="idx"><b>07</b> / 07</span></div>
    <div class="scene-inner">
      <h2 class="display outro-title" data-anim="up" data-delay="0.04">${T.end.replace('.','')}<span>.</span></h2>
      <p class="lead" data-anim="up" data-delay="0.14"><strong>${fmt(totals.moving_h,0)} h · ${fmt(totals.distance_km,0)} km · ${fmt(totals.elev_m,0)} m · ${fmt(totals.sessions,0)} ${T.sessions}.</strong> ${LANG==='es'?'Ese fue tu año.':'That was your year.'}</p>
      <div class="method" data-anim="fade" data-delay="0.32">
        <details>
          <summary>${T.method}</summary>
          <ul>${methodLines || warningLines || `<li>${esc(T.madeWith)}</li>`}</ul>
        </details>
      </div>
      <p class="note" data-anim="fade" data-delay="0.4">${esc(T.madeWith)} · ${esc(T.notAff)}</p>
      <div class="share-actions" style="align-items:flex-start" data-anim="fade" data-delay="0.45">
        <button class="btn ghost" id="backTop">${T.back}</button>
      </div>
    </div>
  </section>`;
  }

  function maxMonthHoursSports(){ return Math.max(1, ...sports.map(s=>s.hours||0)); }

  function buildHeatCells(){
    if (!daily.length) return '';
    // render as small blocks; CSS expects .heat grid
    const maxH = Math.max(1, ...daily.map(d=>d.h||0));
    return daily.map(d => {
      const a = d.h>0 ? (0.18 + 0.82*(d.h/maxH)) : 0.06;
      const cls = d.h>0 ? 'on' : '';
      return `<i class="${cls}" title="${esc(d.d)}: ${fmt(d.h,2)}h" style="opacity:${a.toFixed(2)}"></i>`;
    }).join('');
  }

  function applyOverlay(){
    $('#ov-year').textContent = String(year).slice(-2);
    $('#ov-name').textContent = name.toUpperCase();
    $('#ov-eyebrow').textContent = `${fmt(totals.sessions,0)} ${T.sessions} · ${fmt(totals.moving_h,0)} ${T.hours} · ${fmt(totals.distance_km,0)} ${T.km}`;
    $('#ov-title').innerHTML = `${esc(name)},<br>${LANG==='es'?'tu':'your'} ${esc(year)} <em>${T.inMotion}</em>`;
    $('#ov-sub').innerHTML = LANG==='es'
      ? `Un repaso a tu año, calculado con tus datos reales.<br>Sin filtros. Sin inventos.`
      : `A look back at your year, computed from your real data.<br>No filters. No made-up numbers.`;
    $('#ov-cta').textContent = T.startCta;
    $('#ov-note').textContent = T.startNote;
    document.title = `Wrapped ${year} · ${name}`;
    const meta = document.querySelector('meta[name="description"]');
    if (meta) meta.setAttribute('content', `Wrapped ${year}: ${totals.sessions||0} activities, ${Math.round(totals.moving_h||0)} hours, ${Math.round(totals.distance_km||0)} km. Computed locally with wrappear.`);

    // route art
    const route = maps.routeArt || '';
    const start = maps.routeArtStart || [0,0];
    const rp = $('#ov-route'); if (rp) rp.setAttribute('d', route);
    const rs = $('#ov-route-start'); if (rs) { rs.setAttribute('cx', start[0]); rs.setAttribute('cy', start[1]); if(!route) rs.style.display='none'; }
    if (!route && rp) rp.style.display='none';
  }

  function applyBindings(){
    $$('[data-bind]').forEach(el => {
      const path = el.dataset.bind;
      const v = get(path);
      if (v == null) return;
      if (typeof v === 'number') {
        const dec = el.dataset.dec ? Number(el.dataset.dec) : (el.dataset.format==='int'?0:0);
        el.textContent = fmt(v, dec);
      } else {
        el.textContent = v;
      }
    });
  }

  function buildWorld(){
    const host = $('#worldMini');
    if (!host) return;
    const svg = (maps.world || maps.zoomCountries || '');
    if (!svg) { host.style.display='none'; return; }
    host.innerHTML = `<svg viewBox="0 0 1000 520" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <g class="world-base">${svg}</g>
    </svg>`;
  }

  function animateCounts(){
    $$('[data-count]').forEach(el => {
      const path = el.dataset.count;
      const target = Number(get(path) || 0);
      const dec = el.dataset.dec != null ? Number(el.dataset.dec) : (String(target).includes('.') ? 1 : 0);
      const dur = 1400;
      const t0 = performance.now();
      const step = (now) => {
        const p = clamp01((now - t0)/dur);
        const e = easeOut(p);
        const val = target * e;
        el.textContent = (el.dataset.format==='int') ? fmt(Math.round(val),0) : fmt(val, dec);
        if (p < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
  }

  function revealOnScroll(){
    const obs = new IntersectionObserver((entries) => {
      entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); obs.unobserve(e.target); } });
    }, {threshold: 0.12});
    $$('[data-anim], .scene').forEach(el => obs.observe(el));
  }

  function wireUI(){
    const startBtn = $('#start-btn');
    const overlay = $('#start-overlay');
    startBtn?.addEventListener('click', () => {
      overlay.classList.add('hidden');
      document.body.classList.add('started');
      animateCounts();
      setTimeout(()=>overlay.remove(), 800);
    });
    $('#backTop')?.addEventListener('click', () => window.scrollTo({top:0, behavior:'smooth'}));

    // progress + dots
    const scenes = $$('.scene');
    const dots = $('#dots');
    dots.innerHTML = scenes.map((_,i)=>`<button aria-label="Section ${i+1}" data-dot="${i}"></button>`).join('');
    dots.addEventListener('click', (e)=>{
      const b = e.target.closest('[data-dot]'); if(!b) return;
      scenes[Number(b.dataset.dot)]?.scrollIntoView({behavior:'smooth'});
    });
    const onScroll = () => {
      const h = document.documentElement;
      const max = h.scrollHeight - h.clientHeight;
      const p = max>0 ? (h.scrollTop / max) : 0;
      $('#progress i').style.width = (p*100)+'%';
      let idx = 0;
      scenes.forEach((s,i)=>{ const r=s.getBoundingClientRect(); if(r.top < innerHeight*0.5 && r.bottom > innerHeight*0.3) idx=i; });
      $$('#dots button').forEach((b,i)=>b.classList.toggle('active', i===idx));
    };
    document.addEventListener('scroll', onScroll, {passive:true});
    onScroll();

    // bars animation
    const animateBars = (root=document) => {
      root.querySelectorAll('[data-w]').forEach(el=> el.style.width = el.dataset.w+'%');
      root.querySelectorAll('[data-h]').forEach(el=> el.style.height = el.dataset.h+'%');
    };
    const barObs = new IntersectionObserver((entries)=>{
      entries.forEach(e=>{
        if(!e.isIntersecting) return;
        animateBars(e.target);
        barObs.unobserve(e.target);
      });
    }, {threshold:0.2});
    $$('.scene').forEach(s=>barObs.observe(s));
    // also animate on start click for first scene
    document.getElementById('start-btn')?.addEventListener('click', ()=> setTimeout(()=>animateBars(document), 300));
  }

  function init(){
    buildScenes();
    applyOverlay();
    applyBindings();
    buildWorld();
    wireUI();
    revealOnScroll();
    // make first scene visible
    $$('.scene').forEach((s,i)=>{ if(i===0) s.classList.add('in'); });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
