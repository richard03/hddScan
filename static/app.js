'use strict';

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// Pořadí odpovídá classify.LEVELS (index v poli sizes).
const LEVELS = [
  ['system', 'Systém', 'Nemazat. Bez těchto souborů systém nemusí fungovat.'],
  ['app', 'Programy', 'Nemazat ručně. Místo uvolníte odinstalováním programu.'],
  ['personal', 'Osobní data', 'Důležité. Mažte jen to, co opravdu nechcete, nebo máte zálohované.'],
  ['other', 'Neurčeno', 'Aplikace nepozná, k čemu slouží. Před smazáním ověřte.'],
  ['review', 'Ke kontrole', 'Často zbytečné: stažené soubory, instalátory, archivy, zálohy. Projděte je.'],
  ['temp', 'Postradatelné', 'Obvykle lze smazat: dočasné soubory, mezipaměti, koš.'],
];
const LEVEL = Object.fromEntries(LEVELS.map(([id, label, advice]) => [id, { label, advice }]));
const NOTES = {
  map: 'Čím větší blok, tím víc místa zabírá. Kliknutím na složku vstoupíte dovnitř. Pásy barev ukazují smíšený obsah.',
  cleanup: 'Celé složky, které lze obvykle smazat nebo stojí za kontrolu. Procenta jsou podíl na všem proskenovaném, pruh srovnává s největší položkou.',
  top: 'Největší jednotlivé soubory (nejvýše 500). Procenta jsou podíl na všem proskenovaném, pruh srovnává s největší položkou.',
};

const state = { info: null, scan: null, tab: 'map', level: null, path: null, picked: null };  // picked = cesta vybraného souboru
let mapData = null;  // { items, rest_count, rest_size, self, error, small } právě zobrazené mapy
let viewToken = 0;  // odpověď pro už opuštěný pohled se zahodí

// ------------------------------------------------------------------ volání Pythonu

const DESKTOP = location.hostname === 'hddscan-app.example' || location.href === 'about:blank';
const isMac = () => state.info?.platform === 'darwin';
const bridgeReady = new Promise(resolve => {
  if (window.pywebview?.api?.request) resolve();
  else window.addEventListener('pywebviewready', () => resolve(), { once: true });
});

async function api(path, body) {
  const method = body === undefined ? 'GET' : 'POST';
  let status, data = null;
  if (DESKTOP) {
    await bridgeReady;
    ({ status, data } = await window.pywebview.api.request(method, path, body ?? null));
  } else {
    const r = await fetch(path, body === undefined ? {} : {
      method, headers: { 'X-HddScan': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    status = r.status;
    try { data = await r.json(); } catch { /* prázdná odpověď */ }
  }
  if (status < 200 || status >= 300) throw new Error(data?.error || `Chyba aplikace (${status})`);
  return data;
}

let toastTimer;
function toast(msg) {
  $('#toast').textContent = msg;
  $('#toast').className = 'show';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($('#toast').className = ''), 5000);
}
const guarded = fn => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } };

// ------------------------------------------------------------------ formátování

const num = (n, d = 0) => n.toLocaleString('cs-CZ', { minimumFractionDigits: d, maximumFractionDigits: d });
function fmtSize(n) {
  const units = ['B', 'kB', 'MB', 'GB', 'TB'];
  let i = 0;
  while (n >= 1000 && i < units.length - 1) { n /= isMac() ? 1000 : 1024; i++; }
  return num(n, i > 1 && n < 100 ? 1 : 0) + ' ' + units[i];
}
const fmtDate = ts => (ts > 0 ? new Date(ts * 1000).toLocaleDateString('cs-CZ') : '');
function fmtPct(x) {
  const p = Math.min(100, x * 100);
  return p > 0 && p < 0.1 ? '<0,1 %' : num(p, p < 10 ? 1 : 0) + ' %';
}
const dot = lv => `<span class="dot" style="--c:var(--${lv})"></span>`;

/** Skládaný pruh podle důležitosti; width = podíl na celé šířce (0–1). */
function stack(sizes, width) {
  const total = sizes.reduce((a, b) => a + b, 0);
  if (!total) return '';
  const parts = sizes.map((v, i) => (v / total * width > 0.002
    ? `<i style="--c:var(--${LEVELS[i][0]});flex:${v}" title="${esc(LEVELS[i][1])}: ${fmtSize(v)}"></i>` : '')).join('');
  return `<span class="stack" style="width:${Math.min(100, width * 100)}%">${parts}</span>`;
}
const oneLevel = (lv, size) => LEVELS.map(l => (l[0] === lv ? size : 0));

// ------------------------------------------------------------------ postranní panel

async function loadInfo() {
  state.info = await api('/api/info');
  $('#version').textContent = `Verze ${state.info.version}`;
  renderDrives();
}

function renderDrives() {
  $('#drives').innerHTML = state.info.drives.map(d => `
    <button class="drive${state.scan?.path === d.path ? ' active' : ''}" data-path="${esc(d.path)}" title="Skenovat ${esc(d.path)}">
      <b>${esc(d.label || 'Místní disk')}${isMac() ? '' : ` (${esc(d.path.slice(0, 2))})`}</b>
      <span class="meter"><i style="width:${(d.total - d.free) / d.total * 100}%"></i></span>
      <small>Volné: ${fmtSize(d.free)} z ${fmtSize(d.total)}</small>
    </button>`).join('');
}

function renderLegend() {
  const { sizes } = state.scan.root;
  $('#legend').innerHTML = LEVELS.map(([id, label, advice], i) => `
    <button class="lvl${state.level === id ? ' active' : ''}" data-level="${id}" aria-pressed="${state.level === id}" title="${esc(advice)}">
      ${dot(id)}<span class="label">${label}</span><span class="num">${fmtSize(sizes[i])}</span></button>`).join('');
}

// ------------------------------------------------------------------ skenování

/** section: welcome | progress | live (běžící sken s průběžnou mapou) | result */
function show(section) {
  const live = section === 'live', result = live || section === 'result';
  $('#welcome').hidden = section !== 'welcome';
  $('#progress').hidden = !live && section !== 'progress';
  $('#progress').classList.toggle('compact', live);
  $('#result').hidden = !result;
  $('#summary').hidden = live;
  $('#legendBox').hidden = !result;
  if (!result) $('#detail').hidden = true;
  document.querySelectorAll('.tabs button').forEach(b => {
    b.disabled = live && b.dataset.tab !== 'map';
    b.title = b.disabled ? 'K dispozici po dokončení skenování' : '';
  });
}

let pollTimer, pollSeq = 0;

const startScan = guarded(async path => {
  clearTimeout(pollTimer);
  pollSeq++;
  try {
    state.scan = await api('/api/scan', { path });
  } catch (e) {
    if (state.scan?.status === 'running') poll();  // předchozí sken běží dál
    throw e;
  }
  viewToken++;
  refreshSeq++;
  state.level = state.path = state.picked = mapData = null;
  renderDrives();
  poll();
});

async function poll() {
  clearTimeout(pollTimer);
  const seq = ++pollSeq;
  let s;
  try { s = await api('/api/scan'); } catch (e) { toast(e.message); return; }
  if (seq !== pollSeq) return;
  state.scan = s;
  const live = !!state.path;  // průběžná mapa už je zobrazená
  if (s.status === 'running') {
    renderProgress(s);
    if (live) {
      s.root.sizes.forEach((v, i) => { $('#legend').children[i].querySelector('.num').textContent = fmtSize(v); });
      if (Date.now() >= mapDue) refreshMap();
    } else if (s.root.size) {
      show('live');
      state.path = s.path;
      setTab('map');
    } else show('progress');
    pollTimer = setTimeout(poll, 400);
  } else if (s.status === 'done') {
    show('result');
    renderSummary();
    if (live) {  // zůstat ve složce, kterou má uživatel otevřenou
      renderLegend();
      renderNote();
      refreshMap(true);
    } else {
      state.path = s.path;
      setTab('map');
    }
  } else {
    show('welcome');
    if (s.message) toast(s.message);
  }
}

function renderProgress(s) {
  $('#progTitle').textContent = `Procházím ${s.path}`;
  $('#progBar').className = 'prog' + (s.used ? '' : ' unknown');
  $('#progBar div').style.width = s.used ? Math.min(99, s.bytes / s.used * 100) + '%' : '';
  $('#progStats').textContent = `${num(s.files)} souborů, ${num(s.dirs)} složek, ${fmtSize(s.bytes)}`
    + (s.used ? ` z ${fmtSize(s.used)}` : '');
  $('#progCurrent').textContent = s.current;
}

function renderSummary() {
  const s = state.scan, r = s.root, missing = s.used - r.size;
  let gap = '';
  if (isMac()) {
    if (s.errors) gap = `<p>Nepřístupné složky (${num(s.errors)}) nejsou započítané. Oprávnění můžete upravit v Nastavení systému → Soukromí a zabezpečení → Úplný přístup k disku.</p>`;
    if (Math.abs(missing) > 1 << 30 && s.used) gap += '<p>Součet se může lišit od obsazeného místa kvůli snímkům APFS, sdíleným blokům a systémovým datům.</p>';
  } else if (missing > 1 << 30) {
    gap = `<p>${fmtSize(missing)} obsazeného místa není ve složkách vidět: body obnovení, vnitřní data disku`
      + (s.errors ? ` a složky bez přístupu (${num(s.errors)}).` : '.')
      + (state.info.admin ? '' : ' Část z nich se ukáže, když aplikaci spustíte jako správce.') + '</p>';
  } else if (s.errors) gap = `<p>Složek bez přístupu: ${num(s.errors)}. Jejich obsah není započítaný.</p>`;
  $('#summary').innerHTML = `<div class="line"><h1><span class="ellipsis" title="${esc(s.path)}">${esc(s.path)}</span>&ensp;${fmtSize(r.size)}</h1>
    <span class="muted">${num(r.files)} souborů, ${num(r.dirs)} složek</span><span class="spacer"></span>
    <button class="btn" id="rescanBtn">Skenovat znovu</button></div>${stack(r.sizes, 1)}${gap}`;
  $('#rescanBtn').onclick = () => startScan(s.path);
}

// ------------------------------------------------------------------ pohledy

const levelQuery = () => (state.level ? `&level=${state.level}` : '');

function renderNote() {
  $('#tabNote').textContent = (state.scan.status === 'running' ? 'Průběžný stav, velikosti ještě porostou. ' : '')
    + NOTES[state.tab] + (state.level ? ` Zobrazeno jen: ${LEVEL[state.level].label}.` : '');
}

const setTab = guarded(async tab => {
  state.tab = tab;
  state.picked = null;
  document.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-selected', b.dataset.tab === tab));
  renderLegend();
  renderNote();
  for (const id of ['crumbs', 'map']) $('#' + id).hidden = tab !== 'map';
  for (const id of ['head', 'rows']) $('#' + id).hidden = tab === 'map';
  if (tab === 'map') return openFolder(state.path);
  const token = ++viewToken, box = $('#rows');
  $('#detail').hidden = true;
  box.innerHTML = '<div class="empty">Načítám…</div>';
  let items = await api(tab === 'top' ? '/api/top-files?' + levelQuery() : '/api/cleanup');
  if (tab === 'cleanup') items = items.filter(i => !state.level || i.level === state.level);
  if (token !== viewToken) return;
  box.innerHTML = items.length ? '' : '<div class="empty">Nic takového tu není.</div>';
  box.scrollTop = 0;
  for (const it of items) box.append(rowEl(it, items[0].size));
});

function rowEl(it, largest) {
  const el = document.createElement('div'), share = it.size / state.scan.root.size;
  el.className = `row ${it.type}`;
  el.item = it;
  el.tabIndex = 0;
  el.setAttribute('role', 'listitem');
  el.innerHTML = `<span class="name">${dot(it.level)}
      <span class="text" title="${esc(LEVEL[it.level].label)}: ${esc(it.path)}">${esc(it.name)}<small>${esc(parentPath(it.path))}</small></span></span>
    <span class="barcell"><span class="track">${stack(oneLevel(it.level, it.size), it.size / largest)}</span></span>
    <span class="pct">${fmtPct(share)}</span><span class="size">${fmtSize(it.size)}</span><span class="date">${fmtDate(it.mtime)}</span>`;
  return el;
}
const parentPath = p => isMac() ? p.slice(0, p.lastIndexOf('/')) || '/'
  : p.slice(0, p.lastIndexOf('\\')).replace(/^([A-Za-z]:)$/, '$1\\');

// ------------------------------------------------------------------ mapa bloků

const GAP = 2, CAPTION = 23, MIN_AREA = 260;  // px; menší bloky se spojí do „menší položky“

const fetchFolder = path => api(`/api/children?path=${encodeURIComponent(path)}${levelQuery()}`);

const openFolder = guarded(async path => {
  const token = ++viewToken;
  const data = await fetchFolder(path);
  if (token !== viewToken) return;
  state.path = path;
  state.picked = null;
  mapData = data;
  renderDetail(data.self);
  renderCrumbs();
  renderMap();
});

const REFRESH_MS = 2000;
let mapDue = 0, refreshSeq = 0, pointerDown = false;

/** Překreslí otevřenou složku podle běžícího skenu; final = naposledy, s úplnými součty. */
async function refreshMap(final = false) {
  const seq = ++refreshSeq, token = viewToken, path = state.path;
  let data;
  mapDue = Date.now() + 5000;  // kdyby odpověď uvázla, po této době ji nahradí nový dotaz
  try { data = await fetchFolder(path); } catch (e) {
    if (final) toast(e.message);
    return;
  } finally { if (seq === refreshSeq) mapDue = Date.now() + REFRESH_MS; }
  if (seq !== refreshSeq) return;
  if (token !== viewToken || path !== state.path) {  // uživatel mezitím přešel jinam
    if (final) refreshMap(true);
    return;
  }
  // nepřekreslovat pod rukama: rozdělané kliknutí by se ztratilo, „menší položky“ by se zavřely
  if (!final && (pointerDown || mapData?.small)) return;
  const newCrumbs = !mapData || mapData.small;
  mapData = data;
  if (newCrumbs) renderCrumbs();
  if (!state.picked) {
    const focused = document.activeElement.closest('#detail button')?.id;
    renderDetail(data.self);
    if (focused) $('#' + focused).focus();
  }
  renderMap();
}

/** Mapa jen z položek, které byly v nadřazené mapě příliš malé. */
function openSmall(rest) {
  mapData = { ...mapData, items: rest.items, rest_count: rest.beyondCount, rest_size: rest.beyondSize, small: true };
  renderCrumbs();
  renderMap();
}

function renderCrumbs() {
  const sep = isMac() ? '/' : '\\';
  const root = state.scan.path, inside = state.path.slice(root.length).split(sep).filter(Boolean);
  const crumbs = [[root, root]];
  for (const part of inside) {
    const parent = crumbs.at(-1)[1];
    crumbs.push([part, parent + (parent.endsWith(sep) ? '' : sep) + part]);
  }
  if (mapData.small) crumbs.push(['menší položky', null]);
  const up = crumbs.at(-2)?.[1];
  $('#crumbs').innerHTML = `<button class="up" ${up ? `data-path="${esc(up)}"` : 'disabled'}>↑ O úroveň výš</button>`
    + crumbs.map(([name, path], i) => (i === crumbs.length - 1 ? `<b>${esc(name)}</b>`
      : `<button data-path="${esc(path)}">${esc(name)}</button><span class="muted">›</span>`)).join('');
}

/** Squarified treemap: obdélníky s plochou úměrnou velikosti a poměrem stran co nejblíž čtverci. */
function squarify(items, x, y, w, h) {
  const total = items.reduce((a, i) => a + i.size, 0), out = [];
  if (!total || w <= 0 || h <= 0) return out;
  const scale = w * h / total;
  const worst = (sum, max, min, side) => Math.max(side * side * max / (sum * sum), sum * sum / (side * side * min));
  let i = 0;
  while (i < items.length) {
    const side = Math.min(w, h), first = items[i].size * scale;
    let sum = first, n = 1;
    while (i + n < items.length) {
      const a = items[i + n].size * scale;
      const prev = items[i + n - 1].size * scale;
      if (worst(sum + a, first, a, side) > worst(sum, first, prev, side)) break;
      sum += a;
      n++;
    }
    const thick = sum / side;
    let pos = 0;
    for (const it of items.slice(i, i + n)) {
      const len = it.size * scale / thick;
      out.push(w >= h ? { it, x, y: y + pos, w: thick, h: len } : { it, x: x + pos, y, w: len, h: thick });
      pos += len;
    }
    if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; }
    i += n;
  }
  return out;
}

/** Položky pro plochu w × h: ty, které by nebyly vidět, nahradí jeden blok se součtem jejich velikosti. */
function visibleItems(data, w, h) {
  const all = data.items.filter(i => i.size > 0);
  const total = all.reduce((a, i) => a + i.size, 0) + data.rest_size;
  const limit = total * MIN_AREA / (w * h);
  let shown = all.filter(i => i.size >= limit);
  if (!shown.length || all.length - shown.length === 1 && !data.rest_count) shown = all;
  const hidden = all.slice(shown.length), size = hidden.reduce((a, i) => a + i.size, 0) + data.rest_size;
  if (!size) return shown;
  const rest = { type: 'rest', items: hidden, beyondCount: data.rest_count, beyondSize: data.rest_size, size,
    count: hidden.length + data.rest_count, name: `${num(hidden.length + data.rest_count)} menších položek` };
  return [...shown, rest].sort((a, b) => b.size - a.size);
}

/** Složka se smíšeným obsahem: svislé pásy barev v poměru, v jakém je obsah důležitý. */
function mixBackground(sizes) {
  const total = sizes.reduce((a, b) => a + b, 0), stops = [];
  let from = 0;
  sizes.forEach((v, i) => {
    const to = from + v / total * 100;
    if (v) stops.push(`color-mix(in srgb, var(--${LEVELS[i][0]}) 34%, var(--panel)) ${from}% ${to}%`);
    from = to;
  });
  return `linear-gradient(90deg, ${stops.join(', ')})`;
}

function blockEl({ it, x, y, w, h }, share) {
  const el = document.createElement('div');
  w -= GAP; h -= GAP;
  if (w < 1 || h < 1) return null;
  el.className = `block ${it.type}`;
  el.item = it;
  el.share = share;
  el.tabIndex = 0;
  el.setAttribute('role', 'button');
  el.setAttribute('aria-label', `${it.name}, ${fmtSize(it.size)}` + (it.level ? `, ${LEVEL[it.level].label}` : ''));
  el.style.cssText = `left:${x}px;top:${y}px;width:${w}px;height:${h}px;` + (it.level ? `--c:var(--${it.level})` : '');
  if (it.type === 'dir' && !state.level) el.style.background = mixBackground(it.sizes);
  if (w > 44 && h > 22) {
    const icon = it.type === 'dir' ? '📁 ' : '';
    el.innerHTML = `<div class="cap"><b>${icon}${esc(it.name)}</b>${h > 38 || w > 190 ? `<span>${fmtSize(it.size)}</span>` : ''}</div>`;
  }
  return el;
}

function renderMap() {
  const box = $('#map'), w = box.clientWidth, h = box.clientHeight;
  const focused = document.activeElement.closest('#map .block')?.item.path;
  hideTip();
  box.innerHTML = '';
  if (!mapData || !w || !h) return;
  const items = visibleItems(mapData, w, h), total = items.reduce((a, i) => a + i.size, 0);
  if (!total) {
    box.innerHTML = `<div class="empty">${mapData.error ? 'Obsah složky nelze přečíst (chybí oprávnění).'
      : state.level ? 'Nic takového tu není.' : 'Složka nezabírá žádné místo.'}</div>`;
    return;
  }
  for (const r of squarify(items, 0, 0, w, h)) {
    const el = blockEl(r, r.it.size / total);
    if (!el) continue;
    box.append(el);
    const iw = r.w - GAP - 6, ih = r.h - GAP - CAPTION - 4;
    if (!r.it.inner || iw < 80 || ih < 40) continue;
    const kids = visibleItems(r.it.inner, iw, ih);
    if (!kids.length) continue;
    el.classList.add('nested');
    el.style.background = '';
    for (const k of squarify(kids, 4, CAPTION - 2, iw, ih)) {
      const kid = blockEl(k, k.it.size / total);
      if (kid) el.append(kid);
    }
  }
  for (const el of box.querySelectorAll('.block')) {  // výběr a fokus přežijí překreslení
    if (!el.item.path) continue;
    if (el.item.path === state.picked) el.classList.add('selected');
    if (el.item.path === focused) el.focus();
  }
}

function activateBlock(el) {
  const it = el.item, outer = el.parentElement.closest('.block');
  if (it.type === 'dir') openFolder(it.path);
  else if (it.type === 'file') select(el);
  else if (outer) openFolder(outer.item.path);  // „menší položky“ uvnitř složky: ukázat celou složku
  else if (it.items.length) openSmall(it);
  else toast('Jde o velmi malé soubory, jednotlivě se nezobrazují.');
}

const hideTip = () => { $('#tip').hidden = true; };
function showTip(e) {
  const el = e.target.closest('.block'), tip = $('#tip');
  if (!el) { hideTip(); return; }
  const it = el.item;
  tip.innerHTML = `<b>${esc(it.name)}</b>${fmtSize(it.size)} <span>· ${fmtPct(el.share)} zobrazené složky`
    + (it.level ? ` · ${it.type === 'dir' ? 'převažuje: ' : ''}${LEVEL[it.level].label}` : '') + '</span>';
  tip.hidden = false;
  const r = tip.getBoundingClientRect();
  tip.style.left = Math.max(4, Math.min(e.clientX + 14, innerWidth - r.width - 6)) + 'px';
  tip.style.top = (e.clientY + 18 + r.height > innerHeight ? e.clientY - r.height - 10 : e.clientY + 18) + 'px';
}

function select(el) {
  document.querySelector('#result .selected')?.classList.remove('selected');
  el.classList.add('selected');
  state.picked = el.item.path;
  renderDetail(el.item);
}

function renderDetail(it) {
  const isDir = it.type === 'dir';
  // u složky platí vysvětlení pro její umístění; obsah může mít i jiné úrovně (rozpis níže)
  const lv = isDir ? it.own_level : it.level;
  const rows = [];
  if (isDir) rows.push(['Souborů', num(it.files)], ['Složek', num(it.dirs)]);
  if (!isDir && it.logical > it.size * 1.05 + 4096) rows.push(['Plná velikost', fmtSize(it.logical)]);
  if (it.mtime > 0) rows.push([isDir ? 'Poslední změna uvnitř' : 'Změněno', fmtDate(it.mtime)]);
  const mix = isDir ? LEVELS.map(([id, label], i) => (it.sizes[i]
    ? `<dt>${dot(id)}${label}</dt><dd>${fmtSize(it.sizes[i])}</dd>` : '')).join('') : '';
  $('#detail').innerHTML = `<h2>${esc(it.name)}</h2><div class="path">${esc(it.path)}</div>
    <div class="big">${fmtSize(it.size)}</div>
    <div class="tag">${dot(lv)}${LEVEL[lv].label}</div><p>${esc(it.reason)}</p><p class="muted">${LEVEL[lv].advice}</p>
    <p id="links" hidden></p>
    ${mix ? `<b>Co je uvnitř</b><dl>${mix}</dl>` : ''}
    <dl>${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>
    <button class="btn primary wide" id="revealBtn">${isMac() ? 'Zobrazit ve Finderu' : 'Ukázat v Průzkumníku'}</button>
    <button class="btn wide" id="copyBtn">Kopírovat cestu</button>`;
  $('#revealBtn').onclick = guarded(() => api('/api/reveal', { path: it.path }));
  $('#copyBtn').onclick = guarded(async () => {
    if (DESKTOP && isMac()) await window.pywebview.api.copy_path(it.path);
    else await navigator.clipboard.writeText(it.path);
    toast('Cesta je zkopírovaná.');
  });
  $('#detail').hidden = false;
  if (!isDir) showLinks(it.path);
}

/** Pevné odkazy: smazání jednoho z názvů místo neuvolní. */
async function showLinks(path) {
  const el = $('#links');
  try {
    const { links } = await api('/api/links?path=' + encodeURIComponent(path));
    el.textContent = `Počet názvů souboru na různých místech (pevné odkazy): ${num(links)}. Místo se uvolní až smazáním všech.`;
    el.hidden = links < 2;
  } catch { /* jen doplňující údaj */ }
}

// ------------------------------------------------------------------ události

$('#drives').onclick = e => { const b = e.target.closest('.drive'); if (b) startScan(b.dataset.path); };
$('#legend').onclick = e => {
  const b = e.target.closest('.lvl');
  if (!b) return;
  state.level = state.level === b.dataset.level ? null : b.dataset.level;
  setTab(state.tab);
};
$('.tabs').onclick = e => { const b = e.target.closest('button'); if (b) setTab(b.dataset.tab); };
$('#cancelBtn').onclick = guarded(() => api('/api/scan/cancel', {}));
$('#rows').onclick = e => { const el = e.target.closest('.row'); if (el) select(el); };
$('#rows').onkeydown = e => {
  const el = e.target.closest('.row');
  const next = { ArrowDown: el?.nextElementSibling, ArrowUp: el?.previousElementSibling, Enter: el }[e.key];
  if (!next?.item) return;
  e.preventDefault();
  next.focus();
  select(next);
};
$('#map').onclick = e => { const el = e.target.closest('.block'); if (el) activateBlock(el); };
$('#map').onkeydown = e => {
  if (e.key !== 'Enter' && e.key !== ' ') return;
  e.preventDefault();
  if (e.target.item) activateBlock(e.target);
};
document.addEventListener('pointerdown', () => { pointerDown = true; });
for (const type of ['pointerup', 'pointercancel']) {
  document.addEventListener(type, () => setTimeout(() => { pointerDown = false; }));  // až po události click
}
window.addEventListener('blur', () => { pointerDown = false; });
$('#map').onpointermove = showTip;
$('#map').onpointerleave = hideTip;
$('#crumbs').onclick = e => { const b = e.target.closest('[data-path]'); if (b) openFolder(b.dataset.path); };
document.addEventListener('keydown', e => {
  if (e.key === 'Backspace' && !$('#result').hidden && state.tab === 'map') $('#crumbs .up').click();
});
new ResizeObserver(() => { if (state.tab === 'map') renderMap(); }).observe($('#map'));
$('#chooseBtn').onclick = guarded(async () => {
  const path = await window.pywebview.api.choose_folder();
  if (path) startScan(path);
});
$('#chooseBtn').hidden = !DESKTOP;

guarded(async () => { await loadInfo(); await poll(); })();
