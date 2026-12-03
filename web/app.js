const $ = id => document.getElementById(id);
const state = { kind: 'model', page: 1, version: -1, session: null, status: null, items: [], total: 0, viewer: null, detail: null, detailEpoch: 0, types: '', busy: false, category: 'all', review: false, selecting: false, selected: new Set(), reviewRevision: -1 };
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const bytes = size => size < 1024 ? size + ' B' : size < 1048576 ? (size / 1024).toFixed(1) + ' KB' : size < 1073741824 ? (size / 1048576).toFixed(1) + ' MB' : (size / 1073741824).toFixed(2) + ' GB';
const formatLabel = ext => ext === 'MESHY' ? 'Source model' : ext;
const fileUrl = id => '/api/file?id=' + encodeURIComponent(id) + '&v=' + state.version;
let viewerModule, searchTimer, requestId = 0, polling = false;
const thumbCache = new Map(), thumbStarted = new Set();
function viewer() { return viewerModule ??= import('/viewer.bundle.js'); }
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Catalog-Token': state.session.token }, body: JSON.stringify(body) });
  let data; try { data = await response.json(); } catch { throw Error('The catalog server is unavailable.'); }
  if (!response.ok) throw Error(data.error || 'The request failed.');
  return data;
}
function notice(message) { $('status').textContent = message; }
async function refreshStatus() {
  if (polling) return; polling = true;
  try {
    const status = await api('/api/status'); state.status = status;
    $('model-count').textContent = status.models.toLocaleString(); $('image-count').textContent = status.images.toLocaleString();
    $('subtitle').textContent = status.root_name ? status.root_name + ' · Every file has its own entry.' : 'Choose a folder. See what’s inside.';
    $('rescan').disabled = status.scanning || !status.root_name;
    notice(status.scanning ? 'Scanning directory… ' + status.visited.toLocaleString() + ' files checked.' : status.error || (status.root_name ? 'Scan complete · ' + status.visited.toLocaleString() + ' files checked · Browsing keeps originals intact.' : ''));
    $('scan-issues').hidden = !status.errors.length && !status.skipped_symlinks;
    $('issue-text').textContent = (status.skipped_symlinks ? status.skipped_symlinks + ' symbolic links skipped.\n' : '') + status.errors.map(x => x.path + ': ' + x.error).join('\n');
    const types = status.types.join(',');
    if (types !== state.types) { const selected = $('type').value; state.types = types; $('type').replaceChildren(new Option('Every format', ''), ...status.types.map(x => new Option(formatLabel(x), x))); if (status.types.includes(selected)) $('type').value = selected; }
    if (status.version !== state.version) { state.selected.clear(); state.version = status.version; state.page = 1; thumbCache.clear(); thumbStarted.clear(); await loadPage(); }
    if (status.review.revision !== state.reviewRevision) { state.reviewRevision = status.review.revision; await loadPage(); }
    $('analyze-exact').disabled = status.scanning || status.review.running || !status.root_name;
    if (status.review.running) $('review-progress').textContent = 'Checking matching-size model files by SHA-256…';
    else if (!visualBusy) $('review-progress').textContent = (status.review.checked ? status.review.checked + ' candidate files checked. ' : '') + (status.review.visual_checked ? status.review.visual_checked + ' model previews analyzed. ' : '') + (status.review.error || '');
    if (!$('categories').children.length && status.categories) renderCategories(status.categories);
    if (status.scanning && state.items.length) { state.items = []; $('grid').replaceChildren(); }
    $('empty').hidden = status.scanning || Boolean(status.root_name && status.models + status.images);
    if (status.root_name && status.models + status.images === 0 && !status.scanning) { $('empty').hidden = false; $('empty').querySelector('h2').textContent = 'No model files found.'; $('empty').querySelector('p').textContent = 'Choose another directory, or check the scan details above.'; }
  } catch (error) { notice(error.message); } finally { polling = false; }
}
async function loadPage() {
  const id = ++requestId;
  const query = new URLSearchParams({ kind: state.kind, page: String(state.page), limit: '48', q: $('search').value, type: state.kind === 'model' ? $('type').value : '', folder: $('folder-filter').value, category: state.kind === 'model' ? state.category : 'all', sort: $('sort').value, review: state.kind === 'model' && state.review ? $('review-mode').value : '' });
  try {
    const data = await api('/api/catalog?' + query);
    if (id !== requestId) return;
    if (state.page > 1 && (state.page - 1) * 48 >= data.total) { state.page = 1; return loadPage(); }
    state.items = data.items; state.total = data.total; render();
  } catch (error) { notice(error.message); }
}
const observer = new IntersectionObserver(entries => {
  for (const observed of entries) {
    if (!observed.isIntersecting) continue;
    observer.unobserve(observed.target);
    const entry = state.items.find(x => x.id === observed.target.dataset.id);
    if (entry) createThumb(entry, observed.target);
  }
}, { rootMargin: '150px' });
function render() {
  observer.disconnect();
  $('results').textContent = state.total ? state.total.toLocaleString() + ' ' + (state.kind === 'model' ? 'model files' : 'preview images') + ' · Showing ' + ((state.page - 1) * 48 + 1) + '–' + Math.min(state.page * 48, state.total) : (state.status?.root_name ? 'No matching files.' : '');
  $('grid').innerHTML = state.items.map(x => {
    const image = x.kind === 'image' ? fileUrl(x.id) : x.preview_id ? fileUrl(x.preview_id) : thumbCache.get(state.version + ':' + x.id);
    return `<div class="selectable-card ${state.selected.has(x.id) ? 'selected' : ''}">${state.selecting && x.kind === 'model' ? `<label class="select-marker"><input type="checkbox" data-select="${x.id}" aria-label="Select ${esc(x.title)} (${esc(x.path)})" ${state.selected.has(x.id) ? 'checked' : ''}></label>` : ''}<button class="card" data-id="${x.id}" aria-label="View ${esc(x.title)} (${esc(x.path)})"><div class="cover">${image ? `<img loading="lazy" src="${esc(image)}" alt="${esc(x.title)}">` : `<div class="placeholder"><b>◇</b><span>${x.previewable ? '3D preview' : 'Open file details'}</span></div>`}<span class="format">${esc(formatLabel(x.ext))}</span></div><div class="card-body"><div class="group-badge">${state.review ? esc(({name_group:'Same name / prompt',exact_group:'Exact file group',visual_group:'Similar appearance'})[$('review-mode').value] + ' · ' + String(x[$('review-mode').value] || '').slice(1,9)) : ''}</div><div class="card-title">${esc(x.title)}</div><div class="card-path" title="${esc(x.path)}">${esc(x.path)}</div><div class="card-meta"><span>${bytes(x.bytes)}</span><span>${x.triangles ? x.triangles.toLocaleString() + ' triangles' : x.kind === 'model' ? 'Original file' : 'Preview'}</span></div></div></button></div>`;
  }).join('');
  for (const card of $('grid').querySelectorAll('.card')) {
    const entry = state.items.find(x => x.id === card.dataset.id);
    if (entry.kind === 'model' && !entry.preview_id && entry.previewable && entry.bytes <= 32 * 1024 * 1024) observer.observe(card);
  }
  updateSelection();
  const pages = Math.max(1, Math.ceil(state.total / 48)); $('page').textContent = 'Page ' + state.page + ' of ' + pages;
  $('previous').disabled = state.page <= 1; $('next').disabled = state.page >= pages;
}
async function createThumb(entry, card) {
  const version = state.version, key = version + ':' + entry.id;
  if (thumbStarted.has(key)) return; thumbStarted.add(key);
  const label = card.querySelector('.placeholder span'); if (label) label.textContent = 'Building preview…';
  try {
    const image = await (await viewer()).thumbnail(entry, fileUrl(entry.id));
    if (version !== state.version) return; thumbCache.set(key, image);
    if (card.isConnected) { const img = new Image(); img.alt = entry.title; img.src = image; card.querySelector('.placeholder')?.replaceWith(img); }
  } catch { if (label?.isConnected) label.textContent = 'Tap to open model'; }
}
async function chooseFolder() {
  if (!state.session?.can_choose) return notice('Choose the directory on the computer running the catalog.');
  $('folder-error').textContent = ''; $('folder-dialog').showModal();
  await browseFolder($('root-path').value || undefined);
}
async function browseFolder(path) {
  try {
    const data = await api('/api/browse' + (path ? '?path=' + encodeURIComponent(path) : ''));
    $('browsing-path').textContent = data.path; $('root-path').value = data.path; $('folder-up').dataset.path = data.parent;
    $('folder-list').innerHTML = data.children.length ? data.children.map(x => `<button type="button" data-path="${esc(x.path)}">${esc(x.name)}</button>`).join('') : '<div class="muted">No subdirectories. You can scan this directory.</div>';
    $('folder-error').textContent = '';
  } catch (error) { $('folder-error').textContent = error.message; }
}
function closeDetail() { state.detailEpoch++; detailAbort?.abort(); state.viewer?.dispose(); state.viewer = null; $('viewer').replaceChildren(); $('detail-dialog').close(); }
function detail(entry) {
  detailAbort?.abort(); state.detailEpoch++; state.detail = entry; state.viewer?.dispose(); state.viewer = null; $('viewer').replaceChildren(); $('viewer-message').textContent = '';
  $('copy-id').textContent = 'Copy ID';
  $('detail-type').textContent = formatLabel(entry.ext) + ' · ' + (entry.kind === 'model' ? 'Model file' : 'Preview image');
  $('detail-title').textContent = entry.title; $('detail-path').textContent = entry.path;
  $('detail-data').innerHTML = `<dt>Catalog file ID</dt><dd id="detail-id" class="mono">${esc(entry.id)}</dd><dt>File size</dt><dd>${bytes(entry.bytes)}</dd><dt>Modified</dt><dd>${esc(new Date(entry.modified).toLocaleString())}</dd>${entry.triangles ? `<dt>Triangles</dt><dd>${entry.triangles.toLocaleString()}</dd>` : ''}${entry.source_id ? `<dt>Source model ID</dt><dd class="mono">${esc(entry.source_id)}</dd>` : ''}`;
  const image = entry.kind === 'image' ? fileUrl(entry.id) : entry.preview_id ? fileUrl(entry.preview_id) : thumbCache.get(state.version + ':' + entry.id);
  $('detail-image').hidden = !image; if (image) { $('detail-image').src = image; $('detail-image').alt = entry.title; }
  $('load-model').hidden = !entry.previewable || entry.kind !== 'model'; $('load-model').disabled = false; $('load-model').textContent = 'View in 3D';
  $('download').href = '/api/download?id=' + entry.id; $('download').download = entry.name;
  $('view-controls').hidden = true; $('wireframe').textContent = 'Wireframe'; $('wireframe').dataset.on = '';
  $('detail-note').textContent = entry.preview_note || (entry.kind === 'model' && !entry.previewable ? 'This format can be cataloged and downloaded. Use its original application to open the 3D geometry.' : '');
  if (!image) $('viewer-message').textContent = entry.previewable ? 'Open the 3D preview to rotate and inspect this model.' : 'Download the original to open it in its 3D application.';
  $('open-studio').hidden = !state.session?.studio?.available || entry.kind !== 'model' || !state.session.studio.formats.includes(entry.ext); $('open-studio').disabled=false; $('open-studio').textContent='Open in Bambu Studio';
  $('detail-trash').hidden = entry.kind !== 'model' || !state.session?.can_trash; $('show-photo').hidden = !image;
  $('detail-dialog').showModal();
}
async function loadDetail() {
  detailAbort?.abort(); detailAbort = new AbortController();
  const entry = state.detail, epoch = state.detailEpoch;
  $('load-model').disabled = true; $('viewer-message').textContent = 'Loading 3D geometry…';
  try {
    const result = await (await viewer()).openViewer($('viewer'), entry, fileUrl(entry.id), detailAbort.signal);
    if (epoch !== state.detailEpoch) { result?.dispose(); return; }
    state.viewer = result; $('detail-image').hidden = true; $('viewer-message').textContent = ''; $('view-controls').hidden = false; $('load-model').hidden = true;
    document.querySelectorAll('[data-rendered]').forEach(x=>x.remove());
    if (result) $('detail-data').insertAdjacentHTML('beforeend', `<dt data-rendered>3D bounds (model units)</dt><dd data-rendered>${result.bounds.map(x => Number(x.toPrecision(5))).join(' × ')}${entry.ext === 'STL' ? ' · STL does not specify units' : ''}</dd><dt data-rendered>Rendered triangles</dt><dd data-rendered>${result.triangles.toLocaleString()}</dd>`);
  } catch (error) { if (epoch === state.detailEpoch) { $('viewer-message').textContent = error.message; $('load-model').disabled = false; } }
}
$('choose').onclick = chooseFolder; $('empty-choose').onclick = chooseFolder;
$('folder-close').onclick = () => $('folder-dialog').close(); $('folder-up').onclick = () => browseFolder($('folder-up').dataset.path);
$('browse-path').onclick = () => browseFolder($('root-path').value);
$('folder-list').onclick = event => { const button = event.target.closest('[data-path]'); if (button) browseFolder(button.dataset.path); };
$('folder-form').onsubmit = async event => {
  event.preventDefault();
  try { await api('/api/scan', { path: $('root-path').value }); state.page = 1; state.category = 'all'; state.selected.clear(); state.review = false; $('duplicates').setAttribute('aria-pressed','false'); $('review-panel').hidden = true; $('categories').replaceChildren(); $('search').value = ''; $('folder-filter').value = ''; $('type').value = ''; $('folder-dialog').close(); await refreshStatus(); }
  catch (error) { $('folder-error').textContent = error.message; }
};
$('rescan').onclick = async () => { try { await api('/api/rescan', {}); await refreshStatus(); } catch (error) { notice(error.message); } };
for (const id of ['search', 'folder-filter']) $(id).oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { state.page = 1; loadPage(); }, 180); };
$('type').onchange = () => { state.page = 1; loadPage(); };
for (const [id, kind] of [['models-tab', 'model'], ['images-tab', 'image']]) $(id).onclick = () => { state.kind = kind; state.page = 1; $('models-tab').classList.toggle('active', kind === 'model'); $('images-tab').classList.toggle('active', kind === 'image'); $('type').hidden = kind !== 'model'; loadPage(); };
$('previous').onclick = () => { state.page--; loadPage(); document.querySelector('main').scrollIntoView(); };
$('next').onclick = () => { state.page++; loadPage(); document.querySelector('main').scrollIntoView(); };
$('grid').onclick = event => { const card = event.target.closest('[data-id]'); if (event.target.closest('.select-marker')) return; if (card) { const x = state.items.find(x => x.id === card.dataset.id); if (state.selecting && x.kind === 'model') toggleSelection(x.id); else detail(x); } };
$('detail-close').onclick = closeDetail; $('detail-dialog').addEventListener('cancel', event => { event.preventDefault(); closeDetail(); });
$('load-model').onclick = loadDetail; $('fit-model').onclick = () => state.viewer?.fit(); $('rotate-model').onclick = () => state.viewer?.rotate();
$('wireframe').onclick = () => { const on = !$('wireframe').dataset.on; $('wireframe').dataset.on = on ? '1' : ''; $('wireframe').textContent = on ? 'Solid view' : 'Wireframe'; state.viewer?.wireframe(on); };
let detailAbort, pendingPlan = null, operationBusy = false, visualBusy = false;
function renderCategories(categories) {
  $('categories').innerHTML = categories.map(x => `<button data-category="${esc(x.key)}" aria-pressed="${x.key === state.category}">${esc(x.label)}</button>`).join('');
}
function updateSelection() {
  $('select-mode').textContent = state.selecting ? 'Done selecting' : 'Select';
  $('select-mode').setAttribute('aria-pressed', String(state.selecting));
  $('selection-bar').hidden = !state.selecting;
  $('selection-count').textContent = state.selected.size + ' selected';
  $('trash-selected').disabled = !state.selected.size;
  $('trash-selected').textContent = state.selected.size ? 'Move ' + state.selected.size + ' to Trash' : 'Move selected to Trash';
}
function toggleSelection(id) {
  if (state.selected.has(id)) state.selected.delete(id);
  else if (state.selected.size < 100) state.selected.add(id);
  else notice('Select at most 100 model files per confirmation.');
  render();
}
$('grid').onchange = e => { if (e.target.matches('[data-select]')) toggleSelection(e.target.dataset.select); };
$('select-mode').onclick = () => { state.selecting = !state.selecting; if (!state.selecting) state.selected.clear(); render(); };
$('select-page').onclick = () => { for (const x of state.items) if (x.kind === 'model' && state.selected.size < 100) state.selected.add(x.id); render(); };
$('clear-selection').onclick = () => { state.selected.clear(); render(); };
$('categories').onclick = e => { const b = e.target.closest('[data-category]'); if (!b) return; state.category = b.dataset.category; for (const c of $('categories').children) c.setAttribute('aria-pressed', String(c === b)); state.page = 1; loadPage(); };
$('sort').onchange = () => { state.page = 1; loadPage(); };
function reviewNote() {
  const mode = $('review-mode').value;
  $('review-note').textContent = mode === 'name_group' ? 'Names and prompts are normalized; words such as design, designs, model and copy are ignored. Matching names are suggestions, not proof of identical geometry.' : mode === 'visual_group' ? 'Analyze available preview images for similar-looking designs. Suggestions only: different models can look alike. Missing previews are skipped; no models are removed.' : 'Check matching-size files with SHA-256. Exact copies have identical bytes and format. Variants remain separate files.';
  $('analyze-exact').hidden = mode !== 'exact_group'; $('analyze-visual').hidden = mode !== 'visual_group';
}
$('duplicates').onclick = () => { state.review = !state.review; $('duplicates').setAttribute('aria-pressed', String(state.review)); $('review-panel').hidden = !state.review; state.page = 1; reviewNote(); loadPage(); };
$('review-mode').onchange = () => { state.page = 1; reviewNote(); loadPage(); };
$('analyze-exact').onclick = async () => { try { await api('/api/review/exact', {}); await refreshStatus(); } catch (e) { notice(e.message); } };
// Compute a compact dHash in the browser. Files and signatures stay on this LAN.
async function imageSignature(id) {
  const image = new Image(); image.src = fileUrl(id); await image.decode();
  if (!image.naturalWidth || !image.naturalHeight) return null;
  const canvas = document.createElement('canvas'); canvas.width = 9; canvas.height = 8;
  const context = canvas.getContext('2d', { willReadFrequently: true });
  context.fillStyle = '#fff'; context.fillRect(0, 0, 9, 8); context.drawImage(image, 0, 0, 9, 8);
  const rgba = context.getImageData(0, 0, 9, 8).data;
  const gray = i => .299 * rgba[i*4] + .587 * rgba[i*4+1] + .114 * rgba[i*4+2];
  let bits = '', low = 255, high = 0;
  for (let y=0; y<8; y++) for (let x=0; x<8; x++) { const v=gray(y*9+x);low=Math.min(low,v);high=Math.max(high,v);bits += v > gray(y*9+x+1) ? '1' : '0'; }
  if (high-low < 12) return null;
  let hash='';for(let i=0;i<64;i+=4)hash+=parseInt(bits.slice(i,i+4),2).toString(16);
  return { hash, ratio: image.naturalWidth / image.naturalHeight };
}
$('analyze-visual').onclick = async () => {
  if (visualBusy) return; visualBusy = true; $('analyze-visual').disabled = true;
  try {
    const snapshot = await api('/api/review/items'), signatures = [], cache = new Map();
    const rows = snapshot.items.filter(x => x.preview_id).slice(0, 5000);
    for (const [i, x] of rows.entries()) {
      if (snapshot.version !== state.version) throw Error('The scan changed. Analyze previews again.');
      $('review-progress').textContent = 'Analyzing preview ' + (i+1) + ' of ' + rows.length + '…';
      if (!cache.has(x.preview_id)) { try { cache.set(x.preview_id, await imageSignature(x.preview_id)); } catch { cache.set(x.preview_id, null); } }
      const value = cache.get(x.preview_id); if (value) signatures.push({ id: x.id, ...value });
    }
    const answer = await api('/api/review/visual', { version: snapshot.version, signatures });
    $('review-progress').textContent = answer.checked + ' previews analyzed · ' + answer.groups + ' suggested groups · ' + (snapshot.items.length-answer.checked) + ' not analyzed (missing/blank/unreadable previews or above 5,000-preview limit).';
    await loadPage();
  } catch (e) { $('review-progress').textContent = e.message; }
  finally { visualBusy = false; $('analyze-visual').disabled = false; }
};
async function reviewOperation(action, ids) {
  try {
    pendingPlan = await api('/api/trash/preview', { action, ids });
    $('operation-title').textContent = (action === 'trash' ? 'Move to Trash: ' : 'Restore: ') + pendingPlan.entries.length + ' model files';
    $('operation-scope').textContent = pendingPlan.scope;
    $('operation-list').innerHTML = pendingPlan.entries.map(x => `<li><strong>${esc(x.title)}</strong><span class="mono">${esc(x.path)}</span><small>${bytes(x.bytes)} · ID ${esc(x.id)}</small></li>`).join('');
    $('operation-error').textContent = ''; $('operation-confirm').disabled = false;
    $('operation-confirm').textContent = action === 'trash' ? 'Move to Trash' : 'Restore files';
    $('operation-dialog').showModal();
  } catch (e) { notice(e.message); }
}
function cancelOperation() { if (operationBusy) return; pendingPlan = null; $('operation-dialog').close(); }
$('trash-selected').onclick = () => reviewOperation('trash', [...state.selected]);
$('detail-trash').onclick = () => { const id = state.detail.id; closeDetail(); reviewOperation('trash', [id]); };
$('open-studio').onclick = async () => { const entry=state.detail; $('open-studio').disabled=true; try { await api('/api/studio/open',{id:entry.id}); if(state.detail===entry) $('open-studio').textContent='Sent to Bambu Studio'; } catch(e) { if(state.detail===entry) $('viewer-message').textContent=e.message; } finally { if(state.detail===entry) $('open-studio').disabled=false; } };
$('copy-id').onclick = async () => { try { await navigator.clipboard.writeText(state.detail.id); $('copy-id').textContent='ID copied'; } catch { const range=document.createRange();range.selectNodeContents($('detail-id'));const selection=getSelection();selection.removeAllRanges();selection.addRange(range);$('copy-id').textContent='ID selected — copy'; } };
$('show-photo').onclick = () => { detailAbort?.abort(); state.detailEpoch++; state.viewer?.dispose(); state.viewer = null; $('viewer').replaceChildren(); $('detail-image').hidden = false; $('view-controls').hidden = true; $('load-model').hidden = !state.detail.previewable; $('load-model').disabled = false; $('viewer-message').textContent = ''; };
$('operation-close').onclick = cancelOperation; $('operation-cancel').onclick = cancelOperation;
$('operation-dialog').addEventListener('cancel', e => { e.preventDefault(); cancelOperation(); });
$('operation-confirm').onclick = async () => {
  if (!pendingPlan || operationBusy) return; operationBusy = true;
  for (const id of ['operation-confirm','operation-cancel','operation-close']) $(id).disabled = true;
  try {
    const result = await api('/api/trash/commit', { preview_token: pendingPlan.preview_token, confirm: true });
    pendingPlan = null; state.selected.clear(); $('operation-dialog').close();
    $('trash-error').textContent = result.failed.map(x => x.path + ': ' + x.error).join('\n');
    if (result.failed.length) { $('trash-list').replaceChildren(); $('trash-dialog').showModal(); }
    await refreshStatus(); notice((result.action === 'trash' ? 'Moved to Trash: ' : 'Restored: ') + result.moved.length + ' model files.' + (result.failed.length ? ' ' + result.failed.length + ' files could not be moved; see details.' : ''));
  } catch (e) { pendingPlan = null; $('operation-error').textContent = e.message + ' Review the file list again before retrying.'; }
  finally { operationBusy = false; for (const id of ['operation-cancel','operation-close']) $(id).disabled = false; }
};
$('show-trash').onclick = async () => {
  try {
    const result = await api('/api/trash'); $('trash-error').textContent = '';
    $('trash-list').innerHTML = result.items.length ? result.items.map(x => `<label class="trash-row"><input type="checkbox" data-restore="${esc(x.trash_id)}" ${x.restore_conflict ? 'disabled' : ''}><span><strong>${esc(x.title)}</strong><small>${esc(x.path)}</small><small>${x.restore_conflict ? 'Original path exists — restore blocked' : 'Moved ' + esc(new Date(x.trashed_at * 1000).toLocaleString())}</small></span></label>`).join('') : '<p>Trash is empty for this directory.</p>';
    $('restore-selected').disabled = true; $('trash-dialog').showModal();
  } catch (e) { notice(e.message); }
};
$('trash-close').onclick = () => $('trash-dialog').close();
$('trash-list').onchange = () => { const n = $('trash-list').querySelectorAll('[data-restore]:checked').length; $('restore-selected').disabled = !n || n > 100; $('trash-error').textContent = n > 100 ? 'Restore up to 100 files at a time.' : ''; };
$('restore-selected').onclick = () => { const ids = [...$('trash-list').querySelectorAll('[data-restore]:checked')].map(x => x.dataset.restore); $('trash-dialog').close(); reviewOperation('restore', ids); };

try {
  state.session = await api('/api/session'); $('select-mode').hidden = !state.session.can_trash; $('show-trash').hidden = !state.session.can_trash; $('choose').hidden = !state.session.can_choose; $('empty-choose').hidden = !state.session.can_choose;
  if (!state.session.can_choose) $('footer-access').textContent = 'Folder selection stays on the host computer. You can browse and scan the chosen folder again here.';
  await refreshStatus(); setInterval(refreshStatus, 1000);
} catch (error) { notice(error.message); }
