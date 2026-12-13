/* First-run guide. Shown until an AI model is installed, or the user skips.
   When the 12 core-library ZIMs are already in data/zims, they stay marked installed. */
const setup$ = id => document.getElementById(id);
const setupEsc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const setupGb = n => !n ? '' : n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? Math.round(n / 1e6) + ' MB' : '';
const SETUP_STATE = { queued: 'Waiting', downloading: 'Downloading', verifying: 'Checking', installing: 'Installing', done: 'Done', error: 'Failed', paused: 'Paused', pausing: 'Pausing…', cancelling: 'Cancelling…', cancelled: 'Cancelled' };
let setupPlan = null;
const setupSeenDone = new Set();

function setupFits(size) {
  if (!setupPlan || !size) return true;
  return setupPlan.free_bytes - size >= setupPlan.guard_bytes;
}

async function setupJson(url, opt) {
  const r = await fetch(url, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || j.detail || r.statusText);
  return j;
}

function renderSetup(plan) {
  setupPlan = plan;
  const card = setup$('setup');
  const again = setup$('setup-again');
  if (!card) return;
  const againNote = setup$('setup-again-note');
  if (againNote) {
    againNote.textContent = plan.core_library_ready
      ? 'The core library is on this drive. The AI model is not.'
      : 'No AI model or library books on this drive yet.';
  }
  if (!plan.show) {
    card.classList.add('hidden');
    if (again) again.classList.toggle('hidden', !plan.can_reopen);
    return;
  }
  if (again) again.classList.add('hidden');
  card.classList.remove('hidden');
  setup$('setup-why').textContent = plan.explain || '';
  const disk = [plan.disk_explain, plan.space_note].filter(Boolean).join(' ');
  setup$('setup-disk').textContent = disk;
  const hint = setup$('setup-hint');
  if (hint) {
    hint.textContent = plan.core_library_ready
      ? 'The core library is already on this drive, so Library works now. Skip if you will copy the AI model on yourself, or if this computer has no internet. You can open this guide again from the home page.'
      : 'Skip if you will copy the .gguf and .zim files onto this drive yourself, or if this computer has no internet. You can open this guide again from the home page.';
  }
  const model = plan.recommended_addon || {};
  const modelBox = model.id ? `<li><input type="checkbox" data-addon="${setupEsc(model.id)}" ${model.fits ? 'checked' : 'disabled'}>
    <div class="meta"><b>${setupEsc(model.title)}</b>
    <div class="small muted">About ${setupEsc(setupGb(model.size_hint))}${model.fits ? '' : ' · <span class="err">not enough space</span>'}</div></div></li>` : '';
  const zims = plan.core_zims || [];
  const pending = zims.filter(z => !z.installed);
  let libraryNote = '';
  if (plan.core_library_ready) {
    libraryNote = `<li><div class="meta"><b>Core library</b><span class="small">Installed (${plan.core_library_total} books). Open Library. These books do not need to be downloaded again. Wikipedia, maps, and other books stay optional in Downloads.</span></div></li>`;
  } else if (zims.some(z => z.installed)) {
    libraryNote = `<li><div class="meta"><b>Core library</b><span class="small">${plan.core_library_installed} of ${plan.core_library_total} books are already on this drive.</span></div></li>`;
  }
  const zimBoxes = pending.map(z => {
    const ok = setupFits(z.size);
    const detail = [z.category, setupGb(z.size)].filter(Boolean).join(' · ');
    return `<li><input type="checkbox" data-zim="${setupEsc(z.name)}" ${ok ? 'checked' : 'disabled'}>
      <div class="meta"><b>${setupEsc(z.title || z.why || z.name)}</b>
      <div class="small muted">${setupEsc(detail)}${ok ? '' : ' · <span class="err">not enough space</span>'}</div></div></li>`;
  }).join('');
  setup$('setup-choices').innerHTML = modelBox + libraryNote + zimBoxes;
  const go = setup$('setup-go');
  if (go) go.textContent = pending.length ? 'Download starter set' : 'Download the AI model';
}

async function loadSetup() {
  try {
    renderSetup(await setupJson('/api/portable/setup'));
  } catch (e) {}
}

async function refreshSetupJobs() {
  const list = setup$('setup-jobs');
  const card = setup$('setup');
  if (!list || !card || card.classList.contains('hidden')) return;
  let jobs = [];
  try { jobs = await setupJson('/api/dl/jobs'); } catch (e) { return; }
  let finished = false;
  list.innerHTML = jobs.map(j => {
    if (j.state === 'done' && j.id && !setupSeenDone.has(j.id)) { setupSeenDone.add(j.id); finished = true; }
    const pct = j.total ? Math.min(100, 100 * j.done / j.total) : 0;
    return `<li><div class="meta"><b>${setupEsc(j.title)}</b><span class="small">${setupEsc(SETUP_STATE[j.state] || j.state)} · ${setupEsc(setupGb(j.done))} of ${setupEsc(setupGb(j.total))}${j.speed ? ' · ' + setupEsc(setupGb(j.speed)) + '/s' : ''}</span>
      ${j.error ? `<div class="small err">${setupEsc(j.error)}</div>` : ''}<div class="prog"><div style="width:${pct.toFixed(1)}%"></div></div></div></li>`;
  }).join('');
  if (finished) loadSetup();
}

async function startSetup() {
  const msg = setup$('setup-msg');
  const go = setup$('setup-go');
  const addon = document.querySelector('#setup-choices input[data-addon]:checked');
  const zims = [...document.querySelectorAll('#setup-choices input[data-zim]:checked')].map(el => el.dataset.zim);
  const body = { zims };
  if (addon) body.addon_id = addon.dataset.addon;
  if (!body.addon_id && !zims.length) { msg.textContent = 'Choose a model or a book first, or open Downloads.'; return; }
  go.disabled = true;
  msg.textContent = 'Starting the download…';
  try {
    const res = await setupJson('/api/portable/setup/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const problems = (res.errors || []).map(e => e.error).filter(Boolean);
    msg.textContent = problems.length ? problems.join(' ') : 'Download started. Progress is below, and also under Downloads.';
    if (problems.length) go.disabled = false;
    refreshSetupJobs();
  } catch (e) {
    msg.textContent = e.message;
    go.disabled = false;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const go = setup$('setup-go');
  const skip = setup$('setup-skip');
  const reopen = setup$('setup-reopen');
  if (go) go.addEventListener('click', startSetup);
  if (skip) skip.addEventListener('click', async () => {
    try { renderSetup(await setupJson('/api/portable/setup/skip', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })); }
    catch (e) { setup$('setup-msg').textContent = e.message; }
  });
  if (reopen) reopen.addEventListener('click', async () => {
    try { renderSetup(await setupJson('/api/portable/setup/skip', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ skipped: false }) })); }
    catch (e) {}
  });
  loadSetup();
  setInterval(refreshSetupJobs, 2000);
});
