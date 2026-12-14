/**
 * 渲染进程逻辑：调后端 API，驱动七个页面。
 * 主线：识别 -> 确认 -> 入册 -> 名录；四大深度功能：复习/相似种/推荐/年鉴。
 */
const API = 'http://127.0.0.1:5000';
const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

let state = { imagePath: null, candidates: [], species: [], locations: [] };

async function api(path, options = {}) {
  const res = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json' }, ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `请求失败 ${res.status}`);
  return data;
}

function toast(msg, isError = false) {
  const el = $('#toast');
  el.textContent = msg;
  el.style.background = isError ? '#c0392b' : '';
  el.classList.remove('hidden');
  setTimeout(() => el.classList.add('hidden'), 2600);
}

function showStatus(msg, type = 'info') {
  const el = $('#rec-status');
  el.textContent = msg;
  el.className = `status ${type}`;
}

/* ---------- 导航 ---------- */
function switchPage(page) {
  $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.page === page));
  $$('.page').forEach((p) => p.classList.toggle('active', p.id === `page-${page}`));
  const loaders = {
    library: loadLibrary, recognize: loadLocations, review: loadReview,
    discover: loadDiscoverSelect, stats: loadStats, timeline: loadTimeline, manage: loadManage,
  };
  (loaders[page] || (() => {}))();
}
$$('.nav-item').forEach((b) => b.addEventListener('click', () => switchPage(b.dataset.page)));
$('#goto-recognize').addEventListener('click', () => switchPage('recognize'));
$('#goto-review').addEventListener('click', () => switchPage('review'));
$$('[data-goto]').forEach((b) => b.addEventListener('click', () => switchPage(b.dataset.goto)));

/* ---------- 名录 ---------- */
async function loadLibrary() {
  try {
    const [obs, species, due] = await Promise.all([
      api('/api/observations'), api('/api/species'), api('/api/review/due'),
    ]);
    state.species = species;
    $('#due-badge').textContent = due.length;
    $('#library-empty').classList.toggle('hidden', obs.length > 0);
    $('#library-groups').innerHTML = '';
    if (obs.length === 0) return;

    const seen = new Set(obs.map((o) => o.species_id));
    const groups = {};
    species.filter((s) => seen.has(s.id)).forEach((s) => {
      (groups[s.family || '未分类'] ||= []).push(s);
    });
    $('#library-summary').textContent = `已记录 ${obs.length} 次 · ${seen.size} 个鸟种`;
    Object.keys(groups).sort().forEach((family) => {
      const div = document.createElement('div');
      div.className = 'family-group';
      div.innerHTML = `<div class="family-title">${family}</div>` +
        groups[family].map((s) => `<div class="species-item">
          <span class="species-name">${s.name_cn}</span>
          <span class="species-latin">${s.name_latin || ''}</span>
          <button class="mini-btn" data-similar="${s.id}">看相似种</button>
        </div>`).join('');
      $('#library-groups').appendChild(div);
    });
    $$('[data-similar]').forEach((b) => b.addEventListener('click', () => {
      $('#discover-select').value = b.dataset.similar;
      switchPage('discover');
      showSimilar(+b.dataset.similar);
    }));
  } catch (e) { toast('加载名录失败：' + e.message, true); }
}

/* ---------- 识别 ---------- */
async function loadLocations() {
  try {
    state.locations = await api('/api/locations');
    $('#rec-location').innerHTML = '<option value="">（暂不指定）</option>' +
      state.locations.map((l) => `<option value="${l.id}">${l.name}</option>`).join('');
    // 拉取识别模式，在按钮上标注
    const st = await api('/api/recognize/status');
    const btn = $('#recognize-btn');
    if (st.mode === 'clip') {
      btn.textContent = '🔍 开始识别（本地 AI 模型）';
      btn.classList.add('ai-mode');
      btn.title = 'ChineseCLIP 本地识别，无需联网';
    } else {
      btn.textContent = '🔍 开始识别（演示模式）';
      btn.classList.remove('ai-mode');
      btn.title = st.fallback_reason || '模型不可用，使用演示数据';
    }
  } catch (e) { /* 静默 */ }
}

$('#choose-image').addEventListener('click', async () => {
  if (window.birdApi && window.birdApi.chooseImage) {
    const p = await window.birdApi.chooseImage();
    if (p) setImage(p);
  } else {
    const p = prompt('输入图片绝对路径（浏览器调试用）');
    if (p) setImage(p);
  }
});

function setImage(path) {
  state.imagePath = path;
  $('#image-path').textContent = path;
  $('#recognize-btn').disabled = false;
  $('#rec-results').innerHTML = '';
  $('#explain-card').style.display = 'none';
  $('#rec-status').classList.add('hidden');
}

$('#recognize-btn').addEventListener('click', async () => {
  const btn = $('#recognize-btn');
  btn.disabled = true;
  showStatus('识别中…（本地引擎无需联网）', 'info');
  $('#rec-results').innerHTML = '';
  try {
    const data = await api('/api/recognize', {
      method: 'POST', body: JSON.stringify({ image_path: state.imagePath }),
    });
    state.candidates = data.candidates;
    if (!data.candidates.length) {
      showStatus('没有识别到鸟，请重拍或手动选种。', 'error');
      return;
    }
    const modeLabel = data.mode === 'clip' ? '本地 AI 模型' : '演示模式';
    showStatus(`[${modeLabel}] 识别到 ${data.candidates.length} 个候选，请确认鸟种：`, 'info');
    $('#rec-results').innerHTML = data.candidates.map((c, i) => `
      <div class="candidate">
        <div>
          <div class="candidate-name">${i + 1}. ${c.name_cn}</div>
          <div class="candidate-meta">${c.family || ''} · 置信度 ${(c.confidence * 100).toFixed(0)}%</div>
          <div class="conf-bar"><i style="width:${c.confidence * 100}%"></i></div>
        </div>
        <button class="btn primary" data-confirm="${c.species_id}">确认</button>
      </div>`).join('');
    $$('[data-confirm]').forEach((b) => b.addEventListener('click', () => confirmSpecies(+b.dataset.confirm)));
  } catch (e) {
    showStatus('识别失败：' + e.message, 'error');
  } finally { btn.disabled = false; }
});

async function confirmSpecies(speciesId) {
  const c = state.candidates.find((x) => x.species_id === speciesId);
  try {
    await api('/api/observations', {
      method: 'POST',
      body: JSON.stringify({
        species_id: speciesId, observed_at: new Date().toISOString().slice(0, 16),
        location_id: $('#rec-location').value || null, photo_path: state.imagePath,
        note: $('#rec-note').value, confidence: c ? c.confidence : null, confirmed_by_human: 1,
      }),
    });
    toast(`已入册：${c ? c.name_cn : '观察记录'}`);
    const ex = await api('/api/explain', {
      method: 'POST', body: JSON.stringify({ species_id: speciesId }),
    });
    $('#explain-card').style.display = 'block';
    $('#explain-text').textContent = ex.text;
    $('#rec-results').innerHTML = '';
    showStatus('记录成功，已更新名录与统计。', 'info');
  } catch (e) { toast('保存失败：' + e.message, true); }
}

/* ---------- 复习中心（遗忘曲线） ---------- */
async function loadReview() {
  try {
    const due = await api('/api/review/due');
    $('#review-empty').classList.toggle('hidden', due.length > 0);
    $('#review-list').innerHTML = due.map((r) => `
      <div class="card review-card">
        <div class="review-info">
          <div class="review-name">${r.name_cn} <span class="tag">${r.family}</span></div>
          <div class="review-meta">逾期 ${r.overdue_days} 天 · 掌握度 ${r.mastery_rate}% · 优先级 ${r.priority}</div>
        </div>
        <div class="review-actions">
          <button class="btn forget" data-rating="0" data-sid="${r.species_id}">忘记</button>
          <button class="btn fuzzy" data-rating="3" data-sid="${r.species_id}">模糊</button>
          <button class="btn remember" data-rating="5" data-sid="${r.species_id}">记得</button>
        </div>
      </div>`).join('');
    $$('#review-list [data-rating]').forEach((b) => b.addEventListener('click', async () => {
      try {
        const res = await api('/api/review', {
          method: 'POST',
          body: JSON.stringify({ species_id: +b.dataset.sid, rating: +b.dataset.rating }),
        });
        toast(`已记录，下次复习：${res.next_review}（间隔 ${res.interval_days} 天）`);
        loadReview();
      } catch (e) { toast('复习记录失败：' + e.message, true); }
    }));
  } catch (e) { toast('加载复习清单失败：' + e.message, true); }
}
$('#refresh-review').addEventListener('click', loadReview);

/* ---------- 发现相似种 ---------- */
async function loadDiscoverSelect() {
  try {
    if (!state.species.length) state.species = await api('/api/species');
    const sel = $('#discover-select');
    if (sel.options.length <= 1) {
      sel.innerHTML = '<option value="">请选择…</option>' +
        state.species.map((s) => `<option value="${s.id}">${s.name_cn}（${s.family}）</option>`).join('');
    }
  } catch (e) { toast('加载鸟种失败：' + e.message, true); }
}
$('#discover-select').addEventListener('change', (e) => {
  if (e.target.value) showSimilar(+e.target.value);
});
async function showSimilar(sid) {
  try {
    const list = await api('/api/similar/' + sid);
    $('#discover-empty').classList.add('hidden');
    if (!list.length) {
      $('#discover-results').innerHTML = '<div class="empty small"><p>没有找到易混淆的相似种。</p></div>';
      return;
    }
    $('#discover-results').innerHTML = list.map((r) => `
      <div class="card similar-card">
        <div class="similar-head">
          <div class="similar-name">${r.name_cn} <span class="tag">${r.family}</span></div>
          <div class="sim-score">相似度 <b>${(r.similarity * 100).toFixed(0)}%</b></div>
        </div>
        <div class="sim-bar"><i style="width:${r.similarity * 100}%"></i></div>
        <p class="sim-compare">${r.comparison}</p>
      </div>`).join('');
  } catch (e) { toast('加载相似种失败：' + e.message, true); }
}

/* ---------- 统计 ---------- */
async function loadStats() {
  try {
    const s = await api('/api/stats');
    $('#stat-obs').textContent = s.total_observations;
    $('#stat-species').textContent = s.total_species;
    $('#stat-locations').textContent = s.map_points.length;
    const max = Math.max(1, ...s.by_family.map((f) => f.cnt));
    $('#family-chart').innerHTML = s.by_family.length
      ? s.by_family.map((f) => `<div class="bar-row">
          <span class="bar-label">${f.family}</span>
          <span class="bar-track"><span class="bar-fill" style="width:${f.cnt / max * 100}%"></span></span>
          <span class="bar-num">${f.cnt}</span>
        </div>`).join('')
      : '<p class="muted">暂无数据，先去记录一只鸟。</p>';
    renderMap(s.map_points);
    $('#map-list').innerHTML = s.map_points.length
      ? s.map_points.map((p) => `<div>📍 ${p.name} · ${p.cnt} 次</div>`).join('')
      : '<p class="muted">暂无地点数据。</p>';
  } catch (e) { toast('加载统计失败：' + e.message, true); }
}

/* ---------- 离线中国地图标点 ---------- */
function renderMap(points) {
  const box = $('#china-map');
  if (!box || typeof CHINA_MAP === 'undefined') return;
  const pr = CHINA_MAP.projection;
  const project = (lon, lat) => ({
    x: (lon - pr.lonMin) / (pr.lonMax - pr.lonMin) * pr.w,
    y: (pr.latMax - lat) / (pr.latMax - pr.latMin) * pr.h,
  });

  const land = CHINA_MAP.paths.map((d) => `<path d="${d}" class="map-land"/>`).join('');
  // 只渲染有经纬度的地点标记
  const markers = points.filter((p) => p.latitude != null && p.longitude != null).map((p) => {
    const { x, y } = project(p.longitude, p.latitude);
    const r = Math.min(18, 8 + p.cnt * 1.5);
    return `<g class="map-marker" data-name="${p.name}" data-cnt="${p.cnt}" tabindex="0">
      <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}" class="map-dot"/>
      <text x="${x.toFixed(1)}" y="${(y + 3).toFixed(1)}" class="map-dot-text">${p.cnt}</text>
      <title>${p.name} · ${p.cnt} 次观察</title>
    </g>`;
  }).join('');

  box.innerHTML = `<svg viewBox="${CHINA_MAP.viewBox}" class="map-svg" preserveAspectRatio="xMidYMid meet">
    ${land}${markers}
  </svg>`;
  // 点击/悬浮标记弹提示
  box.querySelectorAll('.map-marker').forEach((m) => {
    const show = () => toast(`${m.dataset.name} · ${m.dataset.cnt} 次观察`);
    m.addEventListener('click', show);
  });
}

/* ---------- 观鸟年鉴 ---------- */
async function loadTimeline() {
  try {
    const d = await api('/api/timeline');
    $('#yearbook-text').textContent = d.yearbook;
    $('#timeline-empty').classList.toggle('hidden', d.items.length > 0);
    $('#timeline-list').innerHTML = d.timeline.map((g) => `
      <div class="timeline-group">
        <div class="timeline-month">${g.month}</div>
        <div class="timeline-items">
          ${g.records.map((r) => `<div class="timeline-item">
            <span class="timeline-dot">🐦</span>
            <div>
              <div class="timeline-name">${r.species_name}</div>
              <div class="timeline-sub">${r.observed_at} · ${r.location_name || '未指定地点'} ${r.note ? '· ' + r.note : ''}</div>
            </div>
          </div>`).join('')}
        </div>
      </div>`).join('');
  } catch (e) { toast('加载年鉴失败：' + e.message, true); }
}

/* ---------- 数据管理 ---------- */
async function loadManage() {
  try {
    const obs = await api('/api/observations');
    $('#manage-count').textContent = obs.length;
    $('#manage-empty').classList.toggle('hidden', obs.length > 0);
    $('#manage-list').innerHTML = obs.map((o) => `
      <div class="record-row" data-id="${o.id}">
        <div>
          <div class="record-main">${o.species_name || '未知鸟种'}</div>
          <div class="record-sub">${o.observed_at} · ${o.location_name || '未指定地点'} · ${o.note || '无备注'}</div>
        </div>
        <div class="record-actions">
          <button class="btn danger" data-del="${o.id}">删除</button>
        </div>
      </div>`).join('');
    $$('[data-del]').forEach((b) => b.addEventListener('click', async () => {
      if (!confirm('确定删除这条观察记录？')) return;
      try {
        await api('/api/observations/' + b.dataset.del, { method: 'DELETE' });
        toast('已删除'); loadManage();
      } catch (e) { toast('删除失败：' + e.message, true); }
    }));
  } catch (e) { toast('加载记录失败：' + e.message, true); }
}

/* ---------- 导出名录 CSV ---------- */
$('#export-btn').addEventListener('click', () => {
  const a = document.createElement('a');
  a.href = API + '/api/export.csv';
  a.download = '观鸟手账_名录.csv';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  toast('名录已导出为 CSV');
});

/* 启动：支持 #page-xxx 深链接，便于演示直达某页；#discover-N 自动选第 N 只鸟 */
const hashRaw = location.hash.replace('#', '');
const hashPage = hashRaw.split('-')[0];
if (hashPage === 'discover' && hashRaw.includes('-')) {
  const sid = +hashRaw.split('-')[1];
  switchPage('discover');
  setTimeout(() => { $('#discover-select').value = sid; showSimilar(sid); }, 300);
} else if (hashPage && ['library','recognize','review','discover','stats','timeline','manage'].includes(hashPage)) {
  switchPage(hashPage);
} else {
  loadLibrary();
}
