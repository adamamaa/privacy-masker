"use strict";

// ---------- 상태 ----------
const state = {
  images: [],          // {id, name, width, height, status, error, items: [...] }
  currentId: null,
  style: "solid",
  resultMode: false,
  fit: true,
  categories: [],      // [{key,label,color}]
  settings: null,
  ocrReady: false,
  selectedItemId: null,
};
const queue = [];
let queueRunning = false;

const $ = (id) => document.getElementById(id);
const els = {
  thumbList: $("thumbList"), dropzone: $("dropzone"), viewer: $("viewer"), stage: $("stage"),
  img: $("mainImg"), canvas: $("overlay"), tooltip: $("tooltip"), busy: $("busy"),
  catList: $("catList"), findingList: $("findingList"), status: $("ocrStatus"),
  toggleViewBtn: $("toggleViewBtn"), fitBtn: $("fitBtn"), styleWarn: $("styleWarn"),
};

// ---------- 도우미 ----------
function toast(msg, isError = false) {
  const t = document.createElement("div");
  t.className = "toast" + (isError ? " error" : "");
  t.textContent = msg;
  $("toasts").appendChild(t);
  setTimeout(() => t.remove(), isError ? 6000 : 3000);
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    let msg = `요청 실패 (${res.status})`;
    try { const j = await res.json(); if (j.message) msg = j.message; } catch (_) { /* 무시 */ }
    throw new Error(msg);
  }
  return res;
}
const jsonBody = (obj) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(obj) });

function catInfo(key) {
  return state.categories.find((c) => c.key === key) || { key, label: key, color: "#111827" };
}
function current() { return state.images.find((i) => i.id === state.currentId) || null; }
function uid() { return Math.random().toString(16).slice(2, 10); }
function checkedBoxes(img) { return img.items.filter((it) => it.checked).map((it) => it.box); }
function hexToRgba(hex, a) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}
function downloadBlob(blob, filename) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function maskedName(name) {
  const stem = name.replace(/\.[^.]+$/, "") || "image";
  return `${stem}_masked.png`;
}

// ---------- 초기화 ----------
async function init() {
  try {
    state.categories = await (await api("/api/categories")).json();
    state.settings = await (await api("/api/settings")).json();
    state.style = state.settings.default_style || "solid";
    document.querySelector(`input[name=style][value=${state.style}]`).checked = true;
    updateStyleWarn();
  } catch (e) { toast(e.message, true); }
  checkHealth();
  bindEvents();
  render();
}

async function checkHealth() {
  try {
    const h = await (await api("/api/health")).json();
    state.ocrReady = h.ocr_ready;
    els.status.className = "status " + (h.ocr_ready ? "ok" : "bad");
    els.status.querySelector(".text").textContent = h.ocr_ready ? "OCR 준비됨" : h.message;
  } catch (e) {
    els.status.className = "status bad";
    els.status.querySelector(".text").textContent = "서버에 연결할 수 없습니다.";
  }
  render();
}

// ---------- 업로드와 탐지 ----------
async function addFiles(fileList) {
  const files = Array.from(fileList).filter((f) => f.type.startsWith("image/") || /\.(png|jpe?g|webp|bmp)$/i.test(f.name));
  if (!files.length) return;
  if (!state.ocrReady) { toast("OCR 을 사용할 수 없어 분석할 수 없습니다. 상단 안내를 확인하세요.", true); return; }
  const fd = new FormData();
  for (const f of files) fd.append("files", f, f.name || `붙여넣기_${Date.now()}.png`);
  try {
    const body = await (await api("/api/images", { method: "POST", body: fd })).json();
    for (const r of body.rejected) toast(`${r.name}: ${r.reason}`, true);
    for (const im of body.images) {
      state.images.push({ id: im.image_id, name: im.name, width: im.width, height: im.height, status: "wait", items: [] });
      queue.push(im.image_id);
    }
    if (!state.currentId && body.images.length) state.currentId = body.images[0].image_id;
    render();
    runQueue();
  } catch (e) { toast(e.message, true); }
}

async function runQueue() {
  if (queueRunning) return;
  queueRunning = true;
  while (queue.length) {
    const id = queue.shift();
    const img = state.images.find((i) => i.id === id);
    if (!img) continue;
    img.status = "busy";
    render();
    try {
      const d = await (await api(`/api/images/${id}/detect`, { method: "POST" })).json();
      const keep = img.items.filter((it) => it.source === "manual" || it.source === "same_text");
      img.items = d.findings.concat(keep);
      img.status = "done";
    } catch (e) {
      img.status = "error";
      img.error = e.message;
      toast(`${img.name}: ${e.message}`, true);
    }
    render();
  }
  queueRunning = false;
}

// ---------- 그리기 ----------
function render() {
  renderThumbs();
  renderViewer();
  renderPanels();
  const has = state.images.length > 0;
  for (const id of ["copyBtn", "saveBtn", "zipBtn", "sameTextBtn", "toggleViewBtn", "fitBtn"]) $(id).disabled = !has;
}

function renderThumbs() {
  const list = els.thumbList;
  list.innerHTML = "";
  for (const im of state.images) {
    const b = document.createElement("button");
    b.className = "thumb" + (im.id === state.currentId ? " active" : "");
    const status = { wait: "대기", busy: "분석 중…", done: `✓ ${im.items.filter((i) => i.checked).length}`, error: "오류" }[im.status];
    const cls = im.status === "error" ? "err" : im.status === "done" ? "done" : "";
    b.innerHTML = `<img alt="" src="/api/images/${im.id}/original"><div class="meta"><span class="name"></span><span class="badge ${cls}">${status}</span></div>`;
    b.querySelector(".name").textContent = im.name;
    b.title = im.error || im.name;
    b.onclick = () => selectImage(im.id);
    list.appendChild(b);
  }
}

let shownSrcFor = null;
let resultUrl = null;
let resultTimer = null;
let resultSeq = 0;

function renderViewer() {
  const im = current();
  els.dropzone.classList.toggle("hidden", !!im);
  els.viewer.classList.toggle("hidden", !im);
  els.dropzone.style.opacity = state.ocrReady ? "1" : ".5";
  if (!im) return;
  els.viewer.classList.toggle("fit", state.fit);
  els.viewer.classList.toggle("result-mode", state.resultMode);
  els.fitBtn.textContent = state.fit ? "원래 크기" : "화면에 맞추기";
  els.toggleViewBtn.textContent = state.resultMode ? "원본 보기" : "결과 보기";
  els.busy.classList.toggle("hidden", im.status !== "busy" && im.status !== "wait");

  if (state.resultMode) {
    scheduleResult();
  } else if (shownSrcFor !== `orig:${im.id}`) {
    shownSrcFor = `orig:${im.id}`;
    els.img.src = `/api/images/${im.id}/original`;
  }
  drawOverlay();
}

function scheduleResult() {
  clearTimeout(resultTimer);
  resultTimer = setTimeout(loadResult, 300);
}

async function loadResult() {
  const im = current();
  if (!im || !state.resultMode) return;
  const seq = ++resultSeq;
  try {
    const res = await api(`/api/images/${im.id}/render`, jsonBody({ boxes: checkedBoxes(im), style: state.style }));
    const blob = await res.blob();
    if (seq !== resultSeq || !state.resultMode) return;
    if (resultUrl) URL.revokeObjectURL(resultUrl);
    resultUrl = URL.createObjectURL(blob);
    shownSrcFor = `result:${im.id}`;
    els.img.src = resultUrl;
  } catch (e) { toast(e.message, true); }
}

function scale() {
  const im = current();
  if (!im || !els.img.clientWidth) return 1;
  return els.img.clientWidth / im.width;
}

function drawOverlay() {
  const im = current();
  const c = els.canvas;
  if (!im || !els.img.complete || !els.img.clientWidth) return;
  const w = els.img.clientWidth, h = els.img.clientHeight;
  const dpr = window.devicePixelRatio || 1;
  c.style.width = w + "px";
  c.style.height = h + "px";
  c.width = Math.round(w * dpr);
  c.height = Math.round(h * dpr);
  const ctx = c.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const k = scale();
  for (const it of im.items) {
    const [x, y, bw, bh] = it.box.map((v) => v * k);
    const color = catInfo(it.category).color;
    ctx.lineWidth = it.id === state.selectedItemId ? 3 : 2;
    ctx.strokeStyle = color;
    if (it.checked) {
      ctx.setLineDash([]);
      ctx.fillStyle = hexToRgba(color, 0.4);
      ctx.fillRect(x, y, bw, bh);
    } else {
      ctx.setLineDash([5, 4]);
    }
    ctx.strokeRect(x, y, bw, bh);
  }
  ctx.setLineDash([]);
  if (drag && drag.moved) {
    ctx.strokeStyle = "#111827";
    ctx.setLineDash([4, 3]);
    ctx.strokeRect(drag.x0, drag.y0, drag.x1 - drag.x0, drag.y1 - drag.y0);
    ctx.setLineDash([]);
  }
}

function renderPanels() {
  const im = current();
  // 카테고리
  els.catList.innerHTML = "";
  if (!im || !im.items.length) {
    els.catList.innerHTML = `<p class="empty">${im ? (im.status === "done" ? "탐지된 개인정보가 없습니다. 놓친 곳은 드래그로 직접 가리세요." : "분석이 끝나면 표시됩니다.") : "이미지를 불러오면 표시됩니다."}</p>`;
  } else {
    const groups = {};
    for (const it of im.items) (groups[it.category] = groups[it.category] || []).push(it);
    const order = state.categories.map((c) => c.key);
    const keys = Object.keys(groups).sort((a, b) => order.indexOf(a) - order.indexOf(b));
    for (const key of keys) {
      const items = groups[key];
      const on = items.filter((i) => i.checked).length;
      const row = document.createElement("div");
      row.className = "cat-row";
      row.innerHTML = `<label><input type="checkbox"><span class="swatch"></span><span class="lbl"></span><span class="count"></span></label><button class="btn small" title="모든 이미지의 이 카테고리에 같은 상태 적용">전체</button>`;
      const cb = row.querySelector("input");
      cb.checked = on === items.length;
      cb.indeterminate = on > 0 && on < items.length;
      row.querySelector(".swatch").style.background = catInfo(key).color;
      row.querySelector(".lbl").textContent = catInfo(key).label;
      row.querySelector(".count").textContent = items.length;
      cb.onchange = () => { items.forEach((i) => { i.checked = cb.checked; }); afterChange(); };
      row.querySelector("button").onclick = () => {
        const val = items.every((i) => i.checked);
        let n = 0;
        for (const other of state.images) for (const it of other.items) if (it.category === key) { it.checked = val; n++; }
        toast(`모든 이미지의 ${catInfo(key).label} ${n}곳을 ${val ? "가림" : "가리지 않음"}으로 맞췄습니다.`);
        afterChange();
      };
      els.catList.appendChild(row);
    }
  }
  // 탐지 목록
  els.findingList.innerHTML = "";
  if (!im) return;
  const sorted = im.items.slice().sort((a, b) => a.box[1] - b.box[1] || a.box[0] - b.box[0]);
  for (const it of sorted) {
    const row = document.createElement("div");
    row.className = "finding-row" + (it.confidence === "low" ? " low" : "") + (it.id === state.selectedItemId ? " selected" : "");
    row.innerHTML = `<label><input type="checkbox"><span class="swatch"></span><span class="txt"></span></label><span class="cat"></span>`;
    const cb = row.querySelector("input");
    cb.checked = it.checked;
    cb.onchange = () => { it.checked = cb.checked; afterChange(); };
    row.querySelector(".swatch").style.background = catInfo(it.category).color;
    row.querySelector(".txt").textContent = it.preview || catInfo(it.category).label;
    row.querySelector(".cat").textContent = catInfo(it.category).label + (it.confidence === "low" ? " · 낮음" : "");
    row.onmouseenter = () => { state.selectedItemId = it.id; drawOverlay(); };
    els.findingList.appendChild(row);
  }
}

function afterChange() {
  renderPanels();
  renderThumbs();
  drawOverlay();
  if (state.resultMode) scheduleResult();
}

function selectImage(id) {
  state.currentId = id;
  state.selectedItemId = null;
  render();
}

// ---------- 캔버스 조작 ----------
let drag = null;

function canvasPoint(ev) {
  const r = els.canvas.getBoundingClientRect();
  return { x: ev.clientX - r.left, y: ev.clientY - r.top };
}

function hitTest(px, py) {
  const im = current();
  if (!im) return null;
  const k = scale();
  let best = null;
  for (const it of im.items) {
    const [x, y, w, h] = it.box.map((v) => v * k);
    if (px >= x && px <= x + w && py >= y && py <= y + h) {
      if (!best || w * h < best.box[2] * best.box[3] * k * k) best = it;
    }
  }
  return best;
}

function bindCanvas() {
  const c = els.canvas;
  c.addEventListener("mousedown", (ev) => {
    if (ev.button !== 0) return;
    const p = canvasPoint(ev);
    drag = { x0: p.x, y0: p.y, x1: p.x, y1: p.y, moved: false };
  });
  window.addEventListener("mousemove", (ev) => {
    if (drag) {
      const p = canvasPoint(ev);
      drag.x1 = p.x; drag.y1 = p.y;
      if (Math.abs(drag.x1 - drag.x0) > 5 || Math.abs(drag.y1 - drag.y0) > 5) drag.moved = true;
      drawOverlay();
    }
  });
  window.addEventListener("mouseup", () => {
    if (!drag) return;
    const d = drag;
    drag = null;
    const im = current();
    if (!im) return;
    if (d.moved) {
      const k = scale();
      const x = Math.min(d.x0, d.x1) / k, y = Math.min(d.y0, d.y1) / k;
      const w = Math.abs(d.x1 - d.x0) / k, h = Math.abs(d.y1 - d.y0) / k;
      const box = [Math.max(0, Math.round(x)), Math.max(0, Math.round(y)), Math.round(w), Math.round(h)];
      const item = { id: uid(), category: "manual", label: "직접 지정", confidence: "high", box, preview: "직접 지정", checked: true, source: "manual" };
      im.items.push(item);
      state.selectedItemId = item.id;
      afterChange();
    } else {
      const hit = hitTest(d.x0, d.y0);
      if (hit) {
        hit.checked = !hit.checked;
        state.selectedItemId = hit.id;
        afterChange();
      } else {
        state.selectedItemId = null;
        drawOverlay();
      }
    }
  });
  c.addEventListener("mousemove", (ev) => {
    const p = canvasPoint(ev);
    const hit = drag ? null : hitTest(p.x, p.y);
    if (!hit) { els.tooltip.classList.add("hidden"); return; }
    const conf = { high: "높음", medium: "중간", low: "낮음" }[hit.confidence] || "";
    els.tooltip.textContent = `${catInfo(hit.category).label} · ${hit.preview} · 신뢰도 ${conf}`;
    els.tooltip.style.left = p.x + 12 + "px";
    els.tooltip.style.top = p.y + 12 + "px";
    els.tooltip.classList.remove("hidden");
  });
  c.addEventListener("mouseleave", () => els.tooltip.classList.add("hidden"));
  els.img.addEventListener("load", drawOverlay);
  new ResizeObserver(drawOverlay).observe(els.img);
}

// ---------- 내보내기 ----------
async function renderCurrentBlob() {
  const im = current();
  const res = await api(`/api/images/${im.id}/render`, jsonBody({ boxes: checkedBoxes(im), style: state.style }));
  return res.blob();
}

async function copyCurrent() {
  const im = current();
  if (!im) return;
  try {
    const blob = await renderCurrentBlob();
    await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
    toast("가린 이미지를 복사했습니다. 붙여넣기(Ctrl+V)로 쓰세요.");
  } catch (e) {
    toast("복사하지 못했습니다. [현재 이미지 저장]을 이용하세요. (" + e.message + ")", true);
  }
}

async function saveCurrent() {
  const im = current();
  if (!im) return;
  try { downloadBlob(await renderCurrentBlob(), maskedName(im.name)); } catch (e) { toast(e.message, true); }
}

async function saveZip() {
  const ready = state.images.filter((i) => i.status === "done");
  if (!ready.length) { toast("분석이 끝난 이미지가 없습니다.", true); return; }
  if (ready.length < state.images.length) toast(`분석이 끝난 ${ready.length}장만 저장합니다.`);
  try {
    const res = await api("/api/export", jsonBody({ items: ready.map((i) => ({ image_id: i.id, boxes: checkedBoxes(i) })), style: state.style }));
    const cd = res.headers.get("Content-Disposition") || "";
    const m = cd.match(/filename="([^"]+)"/);
    downloadBlob(await res.blob(), m ? m[1] : "masked.zip");
  } catch (e) { toast(e.message, true); }
}

async function sameText() {
  const text = prompt("모든 이미지에서 찾아서 가릴 글자를 입력하세요.", "");
  if (!text || !text.trim()) return;
  try {
    const body = await (await api("/api/same-text", jsonBody({ text }))).json();
    let nImg = 0, nBox = 0;
    for (const [id, boxes] of Object.entries(body.matches)) {
      const im = state.images.find((i) => i.id === id);
      if (!im) continue;
      nImg++;
      for (const box of boxes) {
        nBox++;
        im.items.push({ id: uid(), category: "same_text", label: "같은 글자", confidence: "high", box, preview: text, checked: true, source: "same_text" });
      }
    }
    toast(nBox ? `${nImg}장에서 ${nBox}곳을 찾아 가렸습니다.` : "찾지 못했습니다. 띄어쓰기 없이 다시 입력해 보세요.");
    afterChange();
  } catch (e) { toast(e.message, true); }
}

async function clearAll() {
  if (!state.images.length) return;
  if (!confirm("불러온 이미지를 모두 지울까요?")) return;
  try {
    await api("/api/session", { method: "DELETE" });
    state.images = [];
    state.currentId = null;
    queue.length = 0;
    shownSrcFor = null;
    state.resultMode = false;
    els.img.removeAttribute("src");
    render();
    toast("모두 지웠습니다.");
  } catch (e) { toast(e.message, true); }
}

// ---------- 설정 ----------
const KIND_LABEL = { name: "이름", phone: "전화번호", email: "이메일", account: "계좌번호", card: "카드번호", address: "주소", other: "기타" };

function myInfoRow(kind = "name", value = "") {
  const row = document.createElement("div");
  row.className = "myinfo-row";
  const sel = document.createElement("select");
  for (const [k, l] of Object.entries(KIND_LABEL)) {
    const o = document.createElement("option");
    o.value = k; o.textContent = l; if (k === kind) o.selected = true;
    sel.appendChild(o);
  }
  const inp = document.createElement("input");
  inp.value = value;
  inp.placeholder = "예: 홍길동, 010-0000-0000";
  const warn = document.createElement("span");
  warn.className = "short";
  const upd = () => { warn.textContent = inp.value.trim().length > 0 && inp.value.trim().length <= 2 ? "짧으면 다른 글자도 가려질 수 있어요" : ""; };
  inp.oninput = upd; upd();
  const del = document.createElement("button");
  del.className = "btn small"; del.textContent = "삭제";
  del.onclick = () => row.remove();
  row.append(sel, inp, warn, del);
  return row;
}

function openSettings() {
  const s = state.settings || { my_info: [], custom_keywords: [], disabled_categories: [], default_style: "solid" };
  const rows = $("myInfoRows");
  rows.innerHTML = "";
  for (const it of s.my_info) rows.appendChild(myInfoRow(it.kind, it.value));
  if (!s.my_info.length) rows.appendChild(myInfoRow());
  $("customKeywords").value = s.custom_keywords.join("\n");
  const tg = $("catToggles");
  tg.innerHTML = "";
  for (const c of state.categories) {
    if (["my_info", "custom", "manual", "same_text"].includes(c.key)) continue;
    const l = document.createElement("label");
    l.innerHTML = `<input type="checkbox" value="${c.key}"><span class="swatch"></span><span></span>`;
    l.querySelector("input").checked = !s.disabled_categories.includes(c.key);
    l.querySelector(".swatch").style.background = c.color;
    l.querySelector("span:last-child").textContent = c.label;
    tg.appendChild(l);
  }
  const r = document.querySelector(`input[name=defStyle][value=${s.default_style}]`);
  if (r) r.checked = true;
  $("settingsModal").classList.remove("hidden");
}

async function saveSettings() {
  const my_info = Array.from(document.querySelectorAll(".myinfo-row"))
    .map((r) => ({ kind: r.querySelector("select").value, value: r.querySelector("input").value.trim() }))
    .filter((x) => x.value);
  const custom_keywords = $("customKeywords").value.split("\n").map((s) => s.trim()).filter(Boolean);
  const disabled_categories = Array.from(document.querySelectorAll("#catToggles input")).filter((i) => !i.checked).map((i) => i.value);
  const default_style = (document.querySelector("input[name=defStyle]:checked") || {}).value || "solid";
  try {
    const res = await api("/api/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ my_info, custom_keywords, disabled_categories, default_style }) });
    state.settings = await res.json();
    $("settingsModal").classList.add("hidden");
    toast("설정을 저장했습니다.");
    if (state.images.some((i) => i.status === "done") && confirm("새 설정으로 다시 분석할까요?")) {
      const body = await (await api("/api/redetect", { method: "POST" })).json();
      for (const im of state.images) {
        if (!body.findings[im.id]) continue;
        const keep = im.items.filter((it) => it.source === "manual" || it.source === "same_text");
        im.items = body.findings[im.id].concat(keep);
      }
      afterChange();
    }
  } catch (e) { toast(e.message, true); }
}

// ---------- 이벤트 ----------
function updateStyleWarn() { els.styleWarn.classList.toggle("hidden", state.style === "solid"); }

function setResultMode(on) {
  if (state.resultMode === on) return;
  state.resultMode = on;
  if (!on) shownSrcFor = null;
  renderViewer();
}

function bindEvents() {
  $("fileInput").onchange = (e) => { addFiles(e.target.files); e.target.value = ""; };
  $("fileInput2").onchange = (e) => { addFiles(e.target.files); e.target.value = ""; };
  for (const t of [els.stage, els.dropzone]) {
    t.addEventListener("dragover", (e) => { e.preventDefault(); els.dropzone.classList.add("over"); });
    t.addEventListener("dragleave", () => els.dropzone.classList.remove("over"));
    t.addEventListener("drop", (e) => { e.preventDefault(); els.dropzone.classList.remove("over"); addFiles(e.dataTransfer.files); });
  }
  document.addEventListener("paste", (e) => {
    if (!$("settingsModal").classList.contains("hidden")) return;
    const files = Array.from(e.clipboardData.items).filter((i) => i.kind === "file").map((i) => i.getAsFile()).filter(Boolean);
    if (files.length) { e.preventDefault(); addFiles(files); }
  });
  document.querySelectorAll("input[name=style]").forEach((r) => r.addEventListener("change", () => {
    state.style = r.value; updateStyleWarn(); if (state.resultMode) scheduleResult();
  }));
  els.toggleViewBtn.onclick = () => setResultMode(!state.resultMode);
  els.fitBtn.onclick = () => { state.fit = !state.fit; renderViewer(); };
  $("copyBtn").onclick = copyCurrent;
  $("saveBtn").onclick = saveCurrent;
  $("zipBtn").onclick = saveZip;
  $("sameTextBtn").onclick = sameText;
  $("clearBtn").onclick = clearAll;
  $("settingsBtn").onclick = openSettings;
  $("settingsCancel").onclick = () => $("settingsModal").classList.add("hidden");
  $("settingsSave").onclick = saveSettings;
  $("addMyInfo").onclick = () => $("myInfoRows").appendChild(myInfoRow());

  document.addEventListener("keydown", (e) => {
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
    if (!$("settingsModal").classList.contains("hidden")) {
      if (e.key === "Escape") $("settingsModal").classList.add("hidden");
      return;
    }
    if (typing) return;
    const idx = state.images.findIndex((i) => i.id === state.currentId);
    if (e.key === "ArrowRight" && idx >= 0 && idx < state.images.length - 1) selectImage(state.images[idx + 1].id);
    else if (e.key === "ArrowLeft" && idx > 0) selectImage(state.images[idx - 1].id);
    else if (e.key === " " && !e.repeat && current()) { e.preventDefault(); setResultMode(true); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "c" && current() && !window.getSelection().toString()) { e.preventDefault(); copyCurrent(); }
    else if (e.key === "Delete" && current() && state.selectedItemId) {
      const im = current();
      const it = im.items.find((i) => i.id === state.selectedItemId);
      if (it && (it.source === "manual" || it.source === "same_text")) im.items = im.items.filter((i) => i !== it);
      else if (it) it.checked = false;
      state.selectedItemId = null;
      afterChange();
    }
  });
  document.addEventListener("keyup", (e) => { if (e.key === " ") setResultMode(false); });
  bindCanvas();
}

init();
