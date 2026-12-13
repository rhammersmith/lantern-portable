const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const gb = n => !n ? '' : n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? Math.round(n / 1e6) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';
let FREE = 0, GUARD = 3 * 1024 ** 3, catStart = 0;
const J = async (url, opt) => { const r = await fetch(url, opt); const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || j.detail || r.statusText); return j; };
const post = (url, body) => J(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });

document.querySelectorAll('.tabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('.tabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('main section').forEach(s => s.classList.toggle('hidden', s.id !== 'tab-' + b.dataset.tab));
  ({ rec: loadRec, cat: () => {}, addons: loadAddons, inst: loadInst, jobs: loadJobs })[b.dataset.tab]();
});

async function loadSpace() {
  try {
    const d = await J('/api/dl/installed'); FREE = d.free; GUARD = d.guard;
    const st = await J('/api/portable/status');
    const fs = st.disk.fs || '?';
    let warn = '';
    if (/^(fat32|fat|vfat|msdos)$/i.test(fs)) warn = ' <b class="err">This drive is FAT32: files over 4 GB (the AI model, big books) can\'t be saved. Reformat as exFAT.</b>';
    $('space').innerHTML = `<b>${gb(FREE)}</b> free on this drive (${esc(fs)}). Lantern always keeps ${Math.round(GUARD / 1024 ** 3)} GB free.${warn}`;
  } catch (e) { $('space').textContent = 'Could not read free space.'; }
  if ($('core-list')) loadCore(true);
}
function fits(size) { return !size || FREE - size >= GUARD; }

function zimRow(it, why) {
  const can = fits(it.size);
  const btn = it.installed ? '<button disabled>Installed</button>'
    : `<button class="primary" ${can ? '' : 'disabled title="Not enough free space"'} data-meta4="${esc(it.meta4)}" data-title="${esc(it.title)}">Download ${gb(it.size)}</button>`;
  return `<li>${it.thumb ? `<img src="${esc(it.thumb)}" alt="" loading="lazy" onerror="this.remove()">` : ''}
    <div class="meta"><b>${esc(it.title)}</b><span class="small">${esc(why || it.summary)}</span>
    <div class="small muted">${esc(it.language)} · ${esc(it.flavour || it.category || '')} · ${it.articles ? it.articles.toLocaleString() + ' articles · ' : ''}${esc(it.updated)} · ${esc(it.file)}${can ? '' : ' · <span class="err">not enough space</span>'}</div></div>${btn}</li>`;
}
function wireDownloads(root) {
  root.querySelectorAll('button[data-meta4]').forEach(b => b.onclick = async () => {
    b.disabled = true; b.textContent = 'Adding…';
    try { await post('/api/dl/zim', { meta4: b.dataset.meta4, title: b.dataset.title }); b.textContent = 'Queued ✓'; loadJobs(); }
    catch (e) { b.textContent = 'Error'; alert(e.message); b.disabled = false; }
  });
}

let recLoaded = false;
let coreLoaded = false;
let coreStatus = {};

function coreRow(p) {
  const st = coreStatus[p.filename];
  const bad = st && !st.ok;
  const can = fits(p.size);
  let btn;
  if (p.installed && !bad) btn = '<button disabled>Installed</button>';
  else {
    const label = bad ? 'Download again' : `Download ${gb(p.size)}`;
    const replace = bad ? ' data-replace="1"' : '';
    btn = `<button class="primary" data-core="${esc(p.filename)}"${replace} ${can ? '' : 'disabled title="Not enough free space"'}>${label}</button>`;
  }
  const flag = bad ? ` · <span class="err">${esc(st.status === 'mismatch' ? 'checksum does not match' : st.status)}</span>` : '';
  return `<li><div class="meta"><b>${esc(p.title)}</b><span class="small">${esc(p.description)}</span>
    <div class="small muted">${esc(p.category)} · ${esc(p.filename)} · SHA-256 ${esc((p.sha256 || '').slice(0, 12))}…${flag}${can || p.installed ? '' : ' · <span class="err">not enough space</span>'}</div></div>${btn}</li>`;
}

function wireCore(root) {
  root.querySelectorAll('button[data-core]').forEach(b => b.onclick = async () => {
    b.disabled = true; b.textContent = 'Adding…';
    try {
      await post('/api/dl/zim', { file: b.dataset.core, replace: b.dataset.replace === '1' });
      b.textContent = 'Queued ✓';
      loadJobs();
    } catch (e) { b.textContent = 'Error'; alert(e.message); b.disabled = false; }
  });
}

async function loadCore(force) {
  if (coreLoaded && !force) return;
  try {
    const d = await J('/api/dl/core-library');
    coreLoaded = true;
    const missing = (d.packs || []).filter(p => !p.installed).length;
    $('core-count').textContent = d.ready ? '· installed' : `· ${d.installed || 0} of ${d.total || 0}`;
    $('core-blurb').textContent = `${d.summary || ''} ${d.license || ''}`.trim();
    const all = $('core-all');
    all.classList.toggle('hidden', missing === 0);
    all.textContent = missing ? `Download ${missing} missing` : 'Download missing packs';
    $('core-list').innerHTML = (d.packs || []).map(coreRow).join('') || '<li class="muted">No core library packs in this build.</li>';
    wireCore($('core-list'));
  } catch (e) {
    $('core-blurb').textContent = e.message;
    coreLoaded = false;
  }
}

$('core-all').onclick = async () => {
  const b = $('core-all');
  b.disabled = true; b.textContent = 'Adding…';
  try { await post('/api/dl/core-library/missing'); b.textContent = 'Queued ✓'; loadJobs(); }
  catch (e) { alert(e.message); b.disabled = false; loadCore(true); }
};
$('core-verify').onclick = async () => {
  const b = $('core-verify');
  b.disabled = true; b.textContent = 'Checking…';
  $('core-verify-msg').textContent = 'Checking each file against the library-2026-12 checksums…';
  try {
    const d = await post('/api/dl/core-library/verify');
    coreStatus = Object.fromEntries((d.packs || []).map(p => [p.filename, p]));
    const bad = (d.packs || []).filter(p => !p.ok);
    $('core-verify-msg').textContent = bad.length
      ? bad.map(p => `${p.title || p.filename}: ${p.status}`).join(' · ')
      : `All ${(d.packs || []).length} packs match.`;
    await loadCore(true);
  } catch (e) { $('core-verify-msg').textContent = e.message; }
  b.disabled = false; b.textContent = 'Verify SHA-256';
};

async function loadRec() {
  loadCore(false);
  if (recLoaded) return; recLoaded = true;
  try {
    const rec = await J('/api/dl/recommended');
    const rows = await Promise.all(rec.map(async r => {
      try {
        const d = await J('/api/dl/catalog?count=5&name=' + encodeURIComponent(r.name));
        // several flavours can share a name (maxi / nopic / mini): list them all, smallest last
        return d.items.sort((a, b) => b.size - a.size).map(it => zimRow(it, r.why)).join('');
      } catch (e) { return `<li class="muted">${esc(r.name)}: ${esc(e.message)}</li>`; }
    }));
    $('rec-list').innerHTML = rows.join('') || '<li class="muted">Nothing found.</li>';
    wireDownloads($('rec-list'));
  } catch (e) { $('rec-list').innerHTML = `<li class="err">${esc(e.message)}</li>`; recLoaded = false; }
}

async function search(more) {
  if (!more) catStart = 0;
  const p = new URLSearchParams({ q: $('q').value.trim(), lang: $('lang').value, category: $('category').value, start: catStart, count: 30 });
  $('cat-total').textContent = 'Searching…';
  try {
    const d = await J('/api/dl/catalog?' + p);
    const html = d.items.map(it => zimRow(it)).join('');
    if (more) $('cat-list').insertAdjacentHTML('beforeend', html); else $('cat-list').innerHTML = html;
    catStart = d.start + d.items.length;
    $('cat-total').textContent = `${d.total.toLocaleString()} books match` + (d.total ? ` · showing ${catStart}` : '');
    $('more').classList.toggle('hidden', catStart >= d.total);
    wireDownloads($('cat-list'));
  } catch (e) { $('cat-total').innerHTML = `<span class="err">${esc(e.message)}</span>`; }
}
$('go').onclick = () => search(false); $('more').onclick = () => search(true);
$('q').addEventListener('keydown', e => { if (e.key === 'Enter') search(false); });
J('/api/dl/languages').then(ls => { $('lang').insertAdjacentHTML('beforeend', ls.map(l => `<option value="${esc(l.code)}">${esc(l.name)}</option>`).join('')); }).catch(() => {});
J('/api/dl/categories').then(cs => { $('category').insertAdjacentHTML('beforeend', cs.map(c => `<option>${esc(c)}</option>`).join('')); }).catch(() => {});

async function loadAddons() {
  try {
    const list = await J('/api/dl/addons');
    $('addon-list').innerHTML = list.map(a => `<li><div class="meta"><b>${esc(a.title)}</b><span class="small">${esc(a.summary)}</span>
      <div class="small muted">About ${gb(a.size_hint)} · License: <a href="${esc(a.license_url)}" target="_blank" rel="noopener">${esc(a.license)}</a> · ${esc(a.attribution)} · <a href="${esc(a.source)}" target="_blank" rel="noopener">source</a></div></div>
      ${a.installed ? `<button data-del="${esc(a.id)}">Remove</button>` : `<button class="primary" data-add="${esc(a.id)}" ${fits(a.size_hint) ? '' : 'disabled title="Not enough free space"'}>Download</button>`}</li>`).join('');
    $('addon-list').querySelectorAll('[data-add]').forEach(b => b.onclick = async () => {
      b.disabled = true; b.textContent = 'Adding…';
      try { await post('/api/dl/addon/' + b.dataset.add); b.textContent = 'Queued ✓'; loadJobs(); } catch (e) { alert(e.message); b.disabled = false; b.textContent = 'Download'; }
    });
    $('addon-list').querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
      if (!confirm('Remove this add-on from the drive? You can download it again later.')) return;
      try { await J('/api/dl/addon/' + b.dataset.del, { method: 'DELETE' }); loadAddons(); loadSpace(); } catch (e) { alert(e.message); }
    });
  } catch (e) { $('addon-list').innerHTML = `<li class="err">${esc(e.message)}</li>`; }
}

async function loadInst() {
  const d = await J('/api/dl/installed');
  $('inst-list').innerHTML = d.zims.map(z => `<li><div class="meta"><b>${esc(z.file)}</b><span class="small muted">${gb(z.size)}</span></div><button data-file="${esc(z.file)}">Delete</button></li>`).join('') || '<li class="muted">No books yet.</li>';
  $('inst-list').querySelectorAll('[data-file]').forEach(b => b.onclick = async () => {
    if (!confirm(`Delete ${b.dataset.file} from this drive?`)) return;
    try { await J('/api/dl/zim/' + encodeURIComponent(b.dataset.file), { method: 'DELETE' }); loadInst(); loadSpace(); } catch (e) { alert(e.message); }
  });
}
$('rescan').onclick = async () => { await post('/api/dl/rescan'); loadInst(); };

const STATE = { queued: 'Waiting', downloading: 'Downloading', verifying: 'Checking', installing: 'Installing', done: 'Done', error: 'Failed', paused: 'Paused', pausing: 'Pausing…', cancelling: 'Cancelling…', cancelled: 'Cancelled' };
async function loadJobs() {
  let jobs = [];
  try { jobs = await J('/api/dl/jobs'); } catch (e) { return; }
  const active = jobs.filter(j => !['done', 'cancelled', 'error'].includes(j.state)).length;
  $('njobs').textContent = active ? `(${active})` : '';
  $('job-list').innerHTML = jobs.map(j => {
    const pct = j.total ? Math.min(100, 100 * j.done / j.total) : 0;
    const btns = [];
    if (['queued', 'downloading'].includes(j.state)) btns.push(`<button data-j="${j.id}" data-a="pause">Pause</button>`);
    if (['paused', 'error'].includes(j.state)) btns.push(`<button class="primary" data-j="${j.id}" data-a="resume">Resume</button>`);
    if (!['done', 'cancelled'].includes(j.state)) btns.push(`<button data-j="${j.id}" data-a="cancel">Cancel</button>`);
    else btns.push(`<button data-j="${j.id}" data-a="dismiss">Clear</button>`);
    return `<li><div class="meta"><b>${esc(j.title)}</b><span class="small">${STATE[j.state] || j.state} · ${gb(j.done)} of ${gb(j.total)}${j.speed ? ' · ' + gb(j.speed) + '/s' : ''}</span>
      ${j.error ? `<div class="small err">${esc(j.error)}</div>` : ''}<div class="prog"><div style="width:${pct.toFixed(1)}%"></div></div></div>${btns.join(' ')}</li>`;
  }).join('') || '<li class="muted">Nothing downloading.</li>';
  $('job-list').querySelectorAll('[data-j]').forEach(b => b.onclick = async () => {
    if (b.dataset.a === 'cancel' && !confirm('Cancel this download and delete the partial file?')) return;
    try { await post(`/api/dl/jobs/${b.dataset.j}/${b.dataset.a}`); } catch (e) { alert(e.message); }
    loadJobs();
  });
  if (jobs.some(j => j.state === 'done')) { loadSpace(); loadCore(true); }
}
loadSpace(); loadRec(); loadJobs(); setInterval(loadJobs, 2000);
