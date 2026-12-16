/* AI START */
const loginView = document.querySelector("#login");
const appView = document.querySelector("#app");
const taskList = document.querySelector("#task-list");
const editor = document.querySelector("#editor");
let currentPlanId = null;
let payload = null;
let filter = "all";
let selectedId = null;

async function api(url, options = {}) {
  const response = await fetch(url, {
    credentials: "same-origin",
    headers: options.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || "请求失败");
  }
  return data;
}

function showError(id, error) {
  const node = document.querySelector(id);
  node.hidden = !error;
  node.textContent = error ? error.message : "";
}

function dateLabel(task) {
  if (!task.planned_start && !task.planned_end) return "未安排日期";
  if (task.planned_start === task.planned_end) return task.planned_start;
  return `${task.planned_start || "?"} – ${task.planned_end || "?"}`;
}

function stateLabel(state) {
  if (state === "done") return "已完成";
  if (state === "overdue") return "已过计划";
  return "未完成";
}

async function enter() {
  const plans = await api("/api/plans");
  currentPlanId = plans.plans[0]?.id || null;
  loginView.hidden = true;
  appView.hidden = false;
  /* AI START */
  window.scrollTo(0, 0);
  /* AI END */
  if (!currentPlanId) {
    await createPlan();
  }
  await load();
}

async function load() {
  payload = await api(`/api/plans/${currentPlanId}`);
  document.querySelector("#plan-title").textContent = payload.plan.title;
  document.querySelector("#plan-summary").textContent = payload.plan.summary;
  const progress = payload.progress;
  document.querySelector("#stats").innerHTML = [
    ["已完成", progress.done],
    ["未完成", progress.open],
    ["已过计划", progress.overdue],
  ].map(([label, value]) => `<article class="card stat"><span>${label}</span><b>${value}</b></article>`).join("");
  renderList();
  if (selectedId) fillEditor(payload.tasks.find((task) => task.id === selectedId));
}

function renderList() {
  const tasks = payload.tasks.filter((task) => filter === "all" || task.state === filter);
  taskList.innerHTML = tasks.map((task) => `
    <button type="button" class="task ${task.id === selectedId ? "on" : ""}" data-id="${task.id}">
      <span class="badge ${task.state}">${stateLabel(task.state)}${task.attachments.length ? ` · ${task.attachments.length} 个附件` : ""}</span>
      <strong>${escapeHtml(task.name)}</strong>
      <small>${dateLabel(task)}</small>
    </button>
  `).join("") || `<p class="muted">这个筛选下没有任务。</p>`;
}

function fillEditor(task) {
  editor.hidden = false;
  document.querySelector("#editor-title").textContent = task ? "编辑任务" : "新建任务";
  document.querySelector("#name").value = task?.name || "";
  document.querySelector("#description").value = task?.description || "";
  document.querySelector("#pass-requirement").value = task?.pass_requirement || "";
  document.querySelector("#planned-start").value = task?.planned_start || "";
  document.querySelector("#planned-end").value = task?.planned_end || "";
  document.querySelector("#note").value = task?.note || "";
  document.querySelector("#completed-line").textContent = task?.completed_at ? `完成时间 ${task.completed_at}` : "还没有完成时间";
  document.querySelector("#toggle-done").textContent = task?.completed_at ? "撤销完成" : "标记完成";
  document.querySelector("#toggle-done").hidden = !task;
  document.querySelector("#delete-task").hidden = !task;
  document.querySelector("#upload-form").hidden = !task;
  const files = document.querySelector("#files");
  files.innerHTML = (task?.attachments || []).map((file) => `
    <div class="file">
      <a href="/api/attachments/${file.id}" target="_blank">${escapeHtml(file.original_name)}</a>
      <button type="button" class="ghost" data-file="${file.id}">移除</button>
    </div>
  `).join("");
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
}

document.querySelector("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  showError("#login-error", null);
  try {
    await api("/api/login", {
      method: "POST",
      body: JSON.stringify({ password: document.querySelector("#password").value }),
    });
    await enter();
  } catch (error) {
    showError("#login-error", error);
  }
});

document.querySelector("#logout").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST", body: "{}" });
  location.reload();
});

document.querySelector("#filters").addEventListener("click", (event) => {
  const button = event.target.closest("[data-filter]");
  if (!button) return;
  filter = button.dataset.filter;
  document.querySelectorAll(".chip").forEach((chip) => chip.classList.toggle("on", chip === button));
  renderList();
});

taskList.addEventListener("click", (event) => {
  const button = event.target.closest("[data-id]");
  if (!button) return;
  selectedId = Number(button.dataset.id);
  renderList();
  fillEditor(payload.tasks.find((task) => task.id === selectedId));
});

document.querySelector("#new-task").addEventListener("click", () => {
  selectedId = null;
  renderList();
  fillEditor(null);
});

document.querySelector("#task-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  showError("#form-error", null);
  const body = {
    name: document.querySelector("#name").value,
    description: document.querySelector("#description").value,
    pass_requirement: document.querySelector("#pass-requirement").value,
    planned_start: document.querySelector("#planned-start").value,
    planned_end: document.querySelector("#planned-end").value,
    note: document.querySelector("#note").value,
  };
  try {
    if (selectedId) {
      await api(`/api/tasks/${selectedId}`, { method: "PATCH", body: JSON.stringify(body) });
    } else {
      const created = await api(`/api/plans/${currentPlanId}/tasks`, { method: "POST", body: JSON.stringify(body) });
      selectedId = created.id;
    }
    await load();
  } catch (error) {
    showError("#form-error", error);
  }
});

document.querySelector("#toggle-done").addEventListener("click", async () => {
  const task = payload.tasks.find((item) => item.id === selectedId);
  if (!task) return;
  await api(`/api/tasks/${selectedId}/complete`, {
    method: "POST",
    body: JSON.stringify({ done: !task.completed_at }),
  });
  await load();
});

document.querySelector("#delete-task").addEventListener("click", async () => {
  if (!selectedId || !confirm("删除这条任务和它的附件？")) return;
  await api(`/api/tasks/${selectedId}`, { method: "DELETE" });
  selectedId = null;
  editor.hidden = true;
  await load();
});

document.querySelector("#upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.querySelector("#file");
  if (!selectedId || !input.files.length) return;
  const form = new FormData();
  for (const file of input.files) form.append("file", file, file.name);
  await api(`/api/tasks/${selectedId}/attachments`, { method: "POST", body: form });
  input.value = "";
  await load();
});

document.querySelector("#files").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-file]");
  if (!button) return;
  await api(`/api/attachments/${button.dataset.file}`, { method: "DELETE" });
  await load();
});

async function createPlan() {
  const title = prompt("新计划的名称");
  if (!title) return;
  const created = await api("/api/plans", {
    method: "POST",
    body: JSON.stringify({ title, summary: "" }),
  });
  currentPlanId = created.id;
  selectedId = null;
  await load();
}

document.querySelector("#new-plan").addEventListener("click", createPlan);

api("/api/me").then(enter).catch(() => {});
/* AI END */
