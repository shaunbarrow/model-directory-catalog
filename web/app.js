const $ = id => document.getElementById(id);
const state = { kind: 'model', page: 1, version: -1, session: null, status: null, items: [], total: 0, viewer: null, detail: null, detailEpoch: 0, types: '', busy: false };
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const bytes = size => size < 1024 ? size + ' B' : size < 1048576 ? (size / 1024).toFixed(1) + ' KB' : size < 1073741824 ? (size / 1048576).toFixed(1) + ' MB' : (size / 1073741824).toFixed(2) + ' GB';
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
    notice(status.scanning ? 'Scanning directory… ' + status.visited.toLocaleString() + ' files checked.' : status.error || (status.root_name ? 'Scan complete · ' + status.visited.toLocaleString() + ' files checked · Originals kept intact.' : ''));
    $('scan-issues').hidden = !status.errors.length && !status.skipped_symlinks;
    $('issue-text').textContent = (status.skipped_symlinks ? status.skipped_symlinks + ' symbolic links skipped.\n' : '') + status.errors.map(x => x.path + ': ' + x.error).join('\n');
    const types = status.types.join(',');
    if (types !== state.types) { const selected = $('type').value; state.types = types; $('type').replaceChildren(new Option('Every format', ''), ...status.types.map(x => new Option(x, x))); if (status.types.includes(selected)) $('type').value = selected; }
    if (status.version !== state.version) { state.version = status.version; state.page = 1; thumbCache.clear(); thumbStarted.clear(); await loadPage(); }
    if (status.scanning && state.items.length) { state.items = []; $('grid').replaceChildren(); }
    $('empty').hidden = status.scanning || Boolean(status.root_name && status.models + status.images);
    if (status.root_name && status.models + status.images === 0 && !status.scanning) { $('empty').hidden = false; $('empty').querySelector('h2').textContent = 'No model files found.'; $('empty').querySelector('p').textContent = 'Choose another directory, or check the scan details above.'; }
  } catch (error) { notice(error.message); } finally { polling = false; }
}
async function loadPage() {
  const id = ++requestId;
  const query = new URLSearchParams({ kind: state.kind, page: String(state.page), limit: '48', q: $('search').value, type: state.kind === 'model' ? $('type').value : '', folder: $('folder-filter').value });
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
    return `<button class="card" data-id="${x.id}" aria-label="View ${esc(x.title)} (${esc(x.path)})"><div class="cover">${image ? `<img loading="lazy" src="${esc(image)}" alt="${esc(x.title)}">` : `<div class="placeholder"><b>◇</b><span>${x.previewable ? '3D preview' : 'Open file details'}</span></div>`}<span class="format">${esc(x.ext)}</span></div><div class="card-body"><div class="card-title">${esc(x.title)}</div><div class="card-path" title="${esc(x.path)}">${esc(x.path)}</div><div class="card-meta"><span>${bytes(x.bytes)}</span><span>${x.triangles ? x.triangles.toLocaleString() + ' triangles' : x.kind === 'model' ? 'Original file' : 'Preview'}</span></div></div></button>`;
  }).join('');
  for (const card of $('grid').querySelectorAll('.card')) {
    const entry = state.items.find(x => x.id === card.dataset.id);
    if (entry.kind === 'model' && !entry.preview_id && entry.previewable && entry.bytes <= 32 * 1024 * 1024) observer.observe(card);
  }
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
function closeDetail() { state.detailEpoch++; state.viewer?.dispose(); state.viewer = null; $('viewer').replaceChildren(); $('detail-dialog').close(); }
function detail(entry) {
  state.detailEpoch++; state.detail = entry; state.viewer?.dispose(); state.viewer = null; $('viewer').replaceChildren(); $('viewer-message').textContent = '';
  $('detail-type').textContent = entry.ext + ' · ' + (entry.kind === 'model' ? 'Model file' : 'Preview image');
  $('detail-title').textContent = entry.title; $('detail-path').textContent = entry.path;
  $('detail-data').innerHTML = `<dt>File size</dt><dd>${bytes(entry.bytes)}</dd><dt>Modified</dt><dd>${esc(new Date(entry.modified).toLocaleString())}</dd>${entry.triangles ? `<dt>Triangles</dt><dd>${entry.triangles.toLocaleString()}</dd>` : ''}${entry.source_id ? `<dt>Source model ID</dt><dd class="mono">${esc(entry.source_id)}</dd>` : ''}`;
  const image = entry.kind === 'image' ? fileUrl(entry.id) : entry.preview_id ? fileUrl(entry.preview_id) : thumbCache.get(state.version + ':' + entry.id);
  $('detail-image').hidden = !image; if (image) { $('detail-image').src = image; $('detail-image').alt = entry.title; }
  $('load-model').hidden = !entry.previewable || entry.kind !== 'model'; $('load-model').disabled = false; $('load-model').textContent = 'Open 3D preview';
  $('download').href = '/api/download?id=' + entry.id; $('download').download = entry.name;
  $('view-controls').hidden = true; $('wireframe').textContent = 'Wireframe'; $('wireframe').dataset.on = '';
  $('detail-note').textContent = entry.preview_note || (entry.kind === 'model' && !entry.previewable ? 'This format can be cataloged and downloaded. Use its original application to open the 3D geometry.' : '');
  if (!image) $('viewer-message').textContent = entry.previewable ? 'Open the 3D preview to rotate and inspect this model.' : 'Download the original to open it in its 3D application.';
  $('detail-dialog').showModal();
}
async function loadDetail() {
  const entry = state.detail, epoch = state.detailEpoch;
  $('load-model').disabled = true; $('viewer-message').textContent = 'Loading 3D geometry…';
  try {
    const result = await (await viewer()).openViewer($('viewer'), entry, fileUrl(entry.id));
    if (epoch !== state.detailEpoch) { result?.dispose(); return; }
    state.viewer = result; $('detail-image').hidden = true; $('viewer-message').textContent = ''; $('view-controls').hidden = false; $('load-model').hidden = true;
    if (result) $('detail-data').insertAdjacentHTML('beforeend', `<dt>3D bounds (model units)</dt><dd>${result.bounds.map(x => Number(x.toPrecision(5))).join(' × ')}${entry.ext === 'STL' ? ' · STL does not specify units' : ''}</dd><dt>Rendered triangles</dt><dd>${result.triangles.toLocaleString()}</dd>`);
  } catch (error) { if (epoch === state.detailEpoch) { $('viewer-message').textContent = error.message; $('load-model').disabled = false; } }
}
$('choose').onclick = chooseFolder; $('empty-choose').onclick = chooseFolder;
$('folder-close').onclick = () => $('folder-dialog').close(); $('folder-up').onclick = () => browseFolder($('folder-up').dataset.path);
$('browse-path').onclick = () => browseFolder($('root-path').value);
$('folder-list').onclick = event => { const button = event.target.closest('[data-path]'); if (button) browseFolder(button.dataset.path); };
$('folder-form').onsubmit = async event => {
  event.preventDefault();
  try { await api('/api/scan', { path: $('root-path').value }); state.page = 1; $('search').value = ''; $('folder-filter').value = ''; $('type').value = ''; $('folder-dialog').close(); await refreshStatus(); }
  catch (error) { $('folder-error').textContent = error.message; }
};
$('rescan').onclick = async () => { try { await api('/api/rescan', {}); await refreshStatus(); } catch (error) { notice(error.message); } };
for (const id of ['search', 'folder-filter']) $(id).oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { state.page = 1; loadPage(); }, 180); };
$('type').onchange = () => { state.page = 1; loadPage(); };
for (const [id, kind] of [['models-tab', 'model'], ['images-tab', 'image']]) $(id).onclick = () => { state.kind = kind; state.page = 1; $('models-tab').classList.toggle('active', kind === 'model'); $('images-tab').classList.toggle('active', kind === 'image'); $('type').hidden = kind !== 'model'; loadPage(); };
$('previous').onclick = () => { state.page--; loadPage(); document.querySelector('main').scrollIntoView(); };
$('next').onclick = () => { state.page++; loadPage(); document.querySelector('main').scrollIntoView(); };
$('grid').onclick = event => { const card = event.target.closest('[data-id]'); if (card) detail(state.items.find(x => x.id === card.dataset.id)); };
$('detail-close').onclick = closeDetail; $('detail-dialog').addEventListener('cancel', event => { event.preventDefault(); closeDetail(); });
$('load-model').onclick = loadDetail; $('fit-model').onclick = () => state.viewer?.fit(); $('rotate-model').onclick = () => state.viewer?.rotate();
$('wireframe').onclick = () => { const on = !$('wireframe').dataset.on; $('wireframe').dataset.on = on ? '1' : ''; $('wireframe').textContent = on ? 'Solid view' : 'Wireframe'; state.viewer?.wireframe(on); };
try {
  state.session = await api('/api/session'); $('choose').hidden = !state.session.can_choose; $('empty-choose').hidden = !state.session.can_choose;
  if (!state.session.can_choose) $('footer-access').textContent = 'Folder selection stays on the host computer. You can browse and scan the chosen folder again here.';
  await refreshStatus(); setInterval(refreshStatus, 1000);
} catch (error) { notice(error.message); }
