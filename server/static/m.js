/* AI START */
/* AI START */
const home = document.querySelector("#home");
const detail = document.querySelector("#detail");
const homeBody = document.querySelector("#home-body");
const detailBody = document.querySelector("#detail-body");
let plans = [];
let planId = null;
let payload = null;
let selectedId = null;
/* AI START */
const activeUploads = new Map();
const holds = new Map();
let noteTimer = null;
/* AI END */
/* AI START */
let listView = "all";
/* AI END */
/* AI START */
let loadedVersion = null;
let updateWaiting = false;
/* AI END */

async function api(url, options = {}) {
  const isForm = options.body instanceof FormData;
  const response = await fetch(url, {
    credentials: "same-origin",
    ...options,
    headers: isForm ? options.headers : { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "请求失败");
  return data;
}

function todayISO() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

function zhDate(iso) {
  if (!iso) return "未设截止日期";
  const [year, month, day] = iso.split("-").map(Number);
  const sameYear = year === new Date().getFullYear();
  return sameYear ? `${month}月${day}日` : `${year}年${month}月${day}日`;
}

function daySpan(iso) {
  const end = new Date(`${iso}T00:00:00`);
  const today = new Date(`${todayISO()}T00:00:00`);
  return Math.round((today - end) / 86400000);
}

function deadlineText(task) {
  if (!task.planned_end) return "未设截止日期";
  if (task.completed_at) return `完成于 ${task.completed_at.slice(0, 10)}`;
  const span = daySpan(task.planned_end);
  if (span > 0) return `已超时 ${span} 天 · 截止 ${zhDate(task.planned_end)}`;
  if (span === 0) return `今天截止 · ${zhDate(task.planned_end)}`;
  return `还有 ${-span} 天 · 截止 ${zhDate(task.planned_end)}`;
}

function tone(task) {
  if (task.state === "overdue") return "late";
  if (!task.completed_at && task.planned_end === todayISO()) return "today";
  return "";
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
}

function toast(message) {
  const node = document.querySelector("#toast");
  node.hidden = false;
  node.textContent = message;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { node.hidden = true; }, 1600);
}

async function boot() {
  /* AI START */
  await loadPlans();
  if (!planId) return;
  await refresh();
  /* AI START */
  home.hidden = false;
  watchVersion();
  setInterval(watchVersion, 15000);
  document.addEventListener("visibilitychange", () => {
    /* AI START */
    if (document.hidden) {
      saveNote();
      return;
    }
    loadPlans().then(() => { if (!unsaved()) return refresh(); }).catch(() => {});
    watchVersion();
    /* AI END */
  });
  /* AI END */
}

async function loadPlans() {
  /* AI START */
  plans = (await api("/api/plans")).plans;
  if (!plans.some((plan) => plan.id === planId)) planId = plans[0]?.id || null;
  const node = document.querySelector("#plan-switch");
  if (plans.length < 2) {
    node.hidden = true;
    node.innerHTML = "";
    return;
  }
  node.hidden = false;
  node.innerHTML = plans.map((plan) => `
    <button type="button" class="plan-chip ${plan.id === planId ? "on" : ""}" data-plan="${plan.id}">${escapeHtml(plan.title)}</button>
  `).join("");
  /* AI END */
}

async function refresh() {
  payload = await api(`/api/plans/${planId}`);
  document.querySelector("#plan-name").textContent = payload.plan.title;
  /* AI START */
  paintHolds();
  /* AI END */
  renderHome();
  if (selectedId && !detail.hidden) renderDetail();
}

function renderHome() {
  /* AI START */
  const tasks = payload.tasks.filter((task) => {
    if (listView === "done") return task.state === "done";
    if (listView === "open") return task.state !== "done";
    return true;
  });
  const late = tasks.filter((task) => task.state === "overdue");
  const due = tasks.filter((task) => task.state !== "done" && task.state !== "overdue" && task.planned_end === todayISO());
  const later = tasks.filter((task) => task.state === "open" && task.planned_end !== todayISO());
  const done = tasks.filter((task) => task.state === "done");
  const body = [
    section(late, true, "超时未完成"),
    section(due, false, ""),
    section(later, false, ""),
    section(done, false, ""),
  ].join("");
  homeBody.innerHTML = body || `<p class="empty">这里还没有任务。</p>`;
  /* AI END */
}

function section(tasks, late, title) {
  if (!tasks.length) return "";
  /* AI START */
  const heading = title ? `<h2>${title} ${tasks.length}</h2>` : "";
  return `<section class="group ${late ? "late" : ""}">${heading}${tasks.map(card).join("")}</section>`;
  /* AI END */
}

function card(task) {
  const kind = tone(task);
  /* AI START */
  const mark = task.completed_at ? `<span class="done-mark" aria-hidden="true">✓</span>` : "";
  return `
    <article class="card ${kind} ${task.completed_at ? "done" : ""}">
      <button type="button" class="open" data-open="${task.id}">
        <b>${escapeHtml(task.name)}</b>
        <span class="when">${deadlineText(task)}</span>
      </button>
      ${mark}
    </article>`;
  /* AI END */
}

function taskById(id) {
  return payload.tasks.find((task) => task.id === Number(id));
}

function renderDetail() {
  const task = taskById(selectedId);
  if (!task) return;
  const kind = tone(task);
  /* AI START */
  const draft = document.querySelector("#note");
  const keepNote = draft ? draft.value : null;
  const images = task.attachments.filter((file) => String(file.mime || "").startsWith("image/"));
  const others = task.attachments.filter((file) => !String(file.mime || "").startsWith("image/"));
  document.querySelector("#detail-state").textContent = task.completed_at ? "已完成" : "未完成";
  document.querySelector("#finish-task").textContent = task.completed_at ? "标为未完成" : "标记完成";
  detailBody.innerHTML = `
    <h2>${escapeHtml(task.name)}</h2>
    <p class="deadline ${kind}">${deadlineText(task)}</p>
    <h3>通过要求</h3>
    <p>${escapeHtml(task.pass_requirement || "还没有写通过要求")}</p>
    <h3>任务内容</h3>
    <p>${escapeHtml(task.description || "还没有描述")}</p>
    <h3>进度备注</h3>
    <textarea id="note">${escapeHtml(keepNote ?? task.note ?? "")}</textarea>
    <p class="note-hint">写完会自动保存</p>
    <h3>附件</h3>
    <div class="shots">${images.map((file) => `
      <div class="shot">
        <a href="/api/attachments/${file.id}" target="_blank"><img alt="" src="/api/attachments/${file.id}"></a>
        <button type="button" class="remove" data-remove="${file.id}">删除</button>
      </div>`).join("")}</div>
    ${others.map((file) => `
      <div class="file-row">
        <a href="/api/attachments/${file.id}">${escapeHtml(file.original_name)}</a>
        <button type="button" class="remove" data-remove="${file.id}">删除</button>
      </div>`).join("")}
    <div id="uploads"></div>
    <label class="file-btn">添加图片或文件<input id="files" type="file" accept="image/*,.pdf,.txt,.doc,.docx,.zip" multiple></label>
  `;
  renderUploads();
  document.querySelector("#note").addEventListener("input", () => {
    clearTimeout(noteTimer);
    noteTimer = setTimeout(saveNote, 600);
  });
  document.querySelector("#note").addEventListener("blur", () => {
    clearTimeout(noteTimer);
    saveNote();
  });
  document.querySelector("#files").addEventListener("change", (event) => {
    const files = Array.from(event.target.files || []);
    event.target.value = "";
    files.forEach(uploadFile);
  });
  /* AI END */
}

function openTask(id) {
  selectedId = Number(id);
  home.hidden = true;
  detail.hidden = false;
  renderDetail();
  window.scrollTo(0, 0);
}

/* AI START */
homeBody.addEventListener("click", (event) => {
  const open = event.target.closest("[data-open]");
  if (open) openTask(open.dataset.open);
});

document.querySelector("#status-menu").addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (!button) return;
  listView = button.dataset.view;
  document.querySelectorAll("#status-menu .plan-chip").forEach((chip) => {
    chip.classList.toggle("on", chip === button);
  });
  renderHome();
});
/* AI END */

document.querySelector("#back").addEventListener("click", () => {
  /* AI START */
  clearTimeout(noteTimer);
  saveNote();
  detail.hidden = true;
  home.hidden = false;
  selectedId = null;
  renderHome();
  refresh().catch((error) => toast(error.message));
  /* AI END */
});

document.querySelector("#finish-task").addEventListener("click", () => {
  const task = taskById(selectedId);
  if (!task) return;
  /* AI START */
  const uploads = Array.from(activeUploads.values()).filter((item) => item.taskId === task.id && !item.settled);
  const wantDone = !task.completed_at;
  if (wantDone && !task.attachments.length && !uploads.length) {
    toast("标记完成前需要上传附件");
    return;
  }
  const hold = holdOf(task.id);
  hold.done = wantDone;
  hold.donePending = true;
  hold.stamp = nowStamp();
  hold.doneToken = (hold.doneToken || 0) + 1;
  const token = hold.doneToken;
  paintHolds();
  toast(wantDone ? "已完成" : "已改回未完成");
  detail.hidden = true;
  home.hidden = false;
  selectedId = null;
  renderHome();
  syncComplete(task.id, wantDone, token, uploads);
  /* AI END */
});

/* AI START */
function saveNote() {
  /* AI START */
  const task = taskById(selectedId);
  const note = document.querySelector("#note");
  if (!task || !note) return;
  rememberNote(task.id, note.value);
  /* AI END */
}

function holdOf(taskId) {
  if (!holds.has(taskId)) holds.set(taskId, {});
  return holds.get(taskId);
}

function nowStamp() {
  const now = new Date();
  const pad = (value) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

function openState(task) {
  if (task.planned_end && task.planned_end < todayISO()) return "overdue";
  return "open";
}

function paintHolds() {
  if (!payload) return;
  payload.tasks.forEach((task) => {
    const hold = holds.get(task.id);
    if (!hold) return;
    if (hold.done !== undefined) {
      task.completed_at = hold.done ? (hold.stamp || task.completed_at || nowStamp()) : null;
      task.state = hold.done ? "done" : openState(task);
    }
    if (hold.note !== undefined) task.note = hold.note;
  });
  const done = payload.tasks.filter((task) => task.state === "done").length;
  const overdue = payload.tasks.filter((task) => task.state === "overdue").length;
  document.querySelector("#plan-progress").textContent = `已完成 ${done} / ${payload.tasks.length}，超时 ${overdue}`;
}

function rememberNote(taskId, value) {
  const task = taskById(taskId);
  if (!task) return;
  const hint = document.querySelector(".note-hint");
  if (value === (task.note || "") && !holds.get(taskId)?.notePending) {
    if (hint && selectedId === taskId) hint.textContent = "已保存";
    return;
  }
  const hold = holdOf(taskId);
  hold.note = value;
  hold.notePending = true;
  hold.noteToken = (hold.noteToken || 0) + 1;
  const token = hold.noteToken;
  task.note = value;
  if (hint && selectedId === taskId) hint.textContent = "已保存";
  api(`/api/tasks/${taskId}`, {
    method: "PATCH",
    body: JSON.stringify({ note: value }),
  }).then(() => {
    const current = holds.get(taskId);
    if (!current || current.noteToken !== token) return;
    current.notePending = false;
    delete current.note;
    if (!current.donePending) holds.delete(taskId);
    if (updateWaiting && !unsaved()) location.reload();
  }).catch((error) => toast(error.message));
}

function syncComplete(taskId, wantDone, token, uploads) {
  /* AI START */
  const finish = async () => {
    if (wantDone && uploads.length) {
      const saved = (await Promise.all(uploads.map((item) => item.done))).some(Boolean);
      const current = holds.get(taskId);
      if (!current || current.doneToken !== token) return;
      const task = taskById(taskId);
      if (!saved && !(task && task.attachments.length)) {
        current.donePending = false;
        delete current.done;
        if (!current.notePending) holds.delete(taskId);
        if (task) {
          task.completed_at = null;
          task.state = openState(task);
        }
        paintHolds();
        renderHome();
        toast("附件上传失败，完成已取消");
        return;
      }
    }
    await api(`/api/tasks/${taskId}/complete`, {
      method: "POST",
      body: JSON.stringify({ done: wantDone }),
    });
    const current = holds.get(taskId);
    if (!current || current.doneToken !== token) return;
    current.donePending = false;
    delete current.done;
    if (!current.notePending) holds.delete(taskId);
    await refresh();
  };
  finish().catch((error) => {
    const current = holds.get(taskId);
    if (!current || current.doneToken !== token) return;
    current.donePending = false;
    delete current.done;
    if (!current.notePending) holds.delete(taskId);
    toast(error.message);
    refresh().catch(() => {});
  });
  /* AI END */
}

function renderUploads() {
  const host = document.querySelector("#uploads");
  if (!host) return;
  host.replaceChildren(...Array.from(activeUploads.values(), (item) => item.row));
}

function uploadFile(file) {
  /* AI START */
  const taskId = selectedId;
  const key = `${Date.now()}-${Math.random()}`;
  const preview = String(file.type || "").startsWith("image/") ? URL.createObjectURL(file) : "";
  const row = document.createElement("div");
  row.className = "upload-row";
  row.innerHTML = `
    ${preview ? `<img class="upload-preview" alt="">` : ""}
    <span class="upload-name"></span>
    <div class="bar"><i></i></div>
    <em>0%</em>
    <button type="button" class="remove" data-cancel="${key}">删除</button>
  `;
  if (preview) row.querySelector("img").src = preview;
  row.querySelector(".upload-name").textContent = file.name;
  let finishUpload;
  const done = new Promise((resolve) => { finishUpload = resolve; });
  const item = { row, settled: false, sent: false, done, preview, xhr: null, taskId };
  activeUploads.set(key, item);
  renderUploads();
  const markSent = () => {
    if (item.sent) return;
    item.sent = true;
    row.querySelector("em")?.remove();
    row.querySelector(".bar")?.remove();
  };
  const form = new FormData();
  form.append("file", file, file.name);
  const xhr = new XMLHttpRequest();
  item.xhr = xhr;
  xhr.open("POST", `/api/tasks/${taskId}/attachments`);
  xhr.upload.onprogress = (event) => {
    if (!event.lengthComputable) return;
    const pct = Math.round((event.loaded / event.total) * 100);
    const bar = row.querySelector("i");
    const label = row.querySelector("em");
    if (bar) bar.style.width = `${pct}%`;
    if (pct >= 100) markSent();
    else if (label) label.textContent = `${pct}%`;
  };
  xhr.upload.onload = markSent;
  xhr.onload = () => {
    if (xhr.status >= 200 && xhr.status < 300) {
      markSent();
      let saved = null;
      try { saved = JSON.parse(xhr.responseText).attachments?.[0] || null; } catch { saved = null; }
      const task = taskById(taskId);
      if (task && saved) {
        task.attachments.push({
          id: saved.id,
          original_name: file.name,
          mime: file.type || "application/octet-stream",
          size: saved.size,
        });
      }
      item.settled = true;
      const button = row.querySelector("[data-cancel]");
      if (button && saved) {
        button.dataset.remove = String(saved.id);
        delete button.dataset.cancel;
      }
      activeUploads.delete(key);
      finishUpload(true);
      return;
    }
    item.settled = true;
    item.sent = true;
    let message = "上传失败";
    try { message = JSON.parse(xhr.responseText).error || message; } catch { /* keep default */ }
    const label = row.querySelector("em");
    if (label) label.textContent = message;
    else toast(message);
    finishUpload(false);
  };
  xhr.onerror = () => {
    item.settled = true;
    item.sent = true;
    const label = row.querySelector("em");
    if (label) label.textContent = "上传失败";
    else toast("上传失败");
    finishUpload(false);
  };
  xhr.onabort = () => {
    item.settled = true;
    finishUpload(false);
  };
  xhr.send(form);
  /* AI END */
}

detailBody.addEventListener("click", async (event) => {
  /* AI START */
  const cancel = event.target.closest("[data-cancel]");
  if (cancel) {
    const item = activeUploads.get(cancel.dataset.cancel);
    if (!item) return;
    item.xhr?.abort();
    item.row.remove();
    if (item.preview) URL.revokeObjectURL(item.preview);
    activeUploads.delete(cancel.dataset.cancel);
    return;
  }
  /* AI END */
  const button = event.target.closest("[data-remove]");
  if (!button) return;
  /* AI START */
  const fileId = Number(button.dataset.remove);
  const task = taskById(selectedId);
  button.closest(".shot, .file-row, .upload-row")?.remove();
  if (task) task.attachments = task.attachments.filter((file) => file.id !== fileId);
  api(`/api/attachments/${fileId}`, { method: "DELETE" }).catch((error) => {
    toast(error.message);
    refresh().catch(() => {});
  });
  /* AI END */
});
/* AI END */

/* AI START */
boot().catch((error) => toast(error.message));

/* AI START */
function unsaved() {
  if (Array.from(activeUploads.values()).some((item) => !item.settled)) return true;
  if (Array.from(holds.values()).some((hold) => hold.notePending || hold.donePending)) return true;
  if (detail.hidden || !selectedId) return false;
  const task = taskById(selectedId);
  const note = document.querySelector("#note");
  if (!task || !note) return false;
  return note.value !== (task.note || "");
}

async function watchVersion() {
  try {
    const data = await fetch("/api/version", { cache: "no-store" }).then((response) => response.json());
    if (!loadedVersion) {
      loadedVersion = data.version;
      return;
    }
    if (data.version === loadedVersion) return;
    if (unsaved()) {
      updateWaiting = true;
      toast("有新版本，保存后会更新");
      return;
    }
    location.reload();
  } catch {
    return;
  }
}

document.querySelector("#plan-switch").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-plan]");
  if (!button) return;
  planId = Number(button.dataset.plan);
  selectedId = null;
  detail.hidden = true;
  home.hidden = false;
  await refresh();
  loadPlans();
});

/* AI START */
/* AI END */
/* AI END */
/* AI END */
