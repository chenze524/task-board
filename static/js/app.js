/* ============================================================
   任务看板 · 前端逻辑

   整体思路：
   1. 页面只负责「展示」，数据全部来自后端 REST API；
   2. 每次增 / 删 / 改之后，重新调用 refresh() 拉取最新列表和统计，
      保证界面和服务端数据永远一致（不用手动拼状态）；
   3. 用户输入通过 textContent 写入 DOM，而不是拼 innerHTML 字符串，
      从根本上避免 XSS 注入。
   ============================================================ */

// ---------- 页面元素 ----------
const els = {
  form: document.getElementById("task-form"),
  input: document.getElementById("task-input"),
  priority: document.getElementById("task-priority"),
  list: document.getElementById("task-list"),
  empty: document.getElementById("empty-state"),
  emptyText: document.getElementById("empty-text"),
  filters: document.querySelectorAll(".filter"),
  clearDone: document.getElementById("clear-done"),
  countAll: document.getElementById("count-all"),
  countActive: document.getElementById("count-active"),
  countDone: document.getElementById("count-done"),
  rate: document.getElementById("rate"),
  ring: document.getElementById("ring-progress"),
  statTotal: document.getElementById("stat-total"),
  statActive: document.getElementById("stat-active"),
  statDone: document.getElementById("stat-done"),
  toast: document.getElementById("toast"),
};

const PRIORITY_LABEL = { high: "高优先级", medium: "中优先级", low: "低优先级" };

// 当前筛选状态：all / active / done
const state = { status: "all" };

// 环形图周长（2πr，r=52），用于计算 stroke-dashoffset
const RING_CIRCUMFERENCE = 2 * Math.PI * 52;


// ---------- 工具函数 ----------

/**
 * 统一的请求封装：
 * - 自动带上 JSON 请求头
 * - 非 2xx 响应时抛出带后端提示语的错误，交给调用方 catch
 */
async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  let data = null;
  try {
    data = await res.json();
  } catch (_) {
    // 响应体不是 JSON（极少见），data 保持 null
  }

  if (!res.ok) {
    throw new Error((data && data.error) || `请求失败（HTTP ${res.status}）`);
  }
  return data;
}

/** 把 ISO 时间字符串转成「月-日 时:分」的本地时间显示 */
function formatTime(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

let toastTimer = null;

/** 底部轻提示，2 秒后自动隐藏 */
function showToast(message, isError = false) {
  els.toast.textContent = message;
  els.toast.classList.toggle("is-error", isError);
  els.toast.classList.add("is-show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => els.toast.classList.remove("is-show"), 2000);
}


// ---------- 渲染 ----------

/** 创建一条任务的 DOM 节点（用 DOM API 逐项赋值，避免 XSS） */
function createTaskElement(task) {
  const li = document.createElement("li");
  li.className = "task" + (task.done ? " is-done" : "");
  li.dataset.id = task.id;

  // 勾选按钮
  const check = document.createElement("button");
  check.type = "button";
  check.className = "check";
  check.setAttribute("aria-label", task.done ? "标记为未完成" : "标记为已完成");
  check.setAttribute("aria-pressed", String(task.done));
  check.innerHTML =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M5 12.5l4.2 4.2L19 7"></path></svg>';

  // 任务主体：标题 + 优先级徽章 + 创建时间
  const body = document.createElement("div");
  body.className = "task-body";

  const title = document.createElement("p");
  title.className = "task-title";
  title.textContent = task.title; // <- 关键：纯文本写入，不会被当成 HTML 执行

  const meta = document.createElement("div");
  meta.className = "task-meta";

  const badge = document.createElement("span");
  badge.className = `badge badge-${task.priority}`;
  badge.textContent = PRIORITY_LABEL[task.priority] || task.priority;

  const time = document.createElement("span");
  time.className = "task-time";
  time.textContent = formatTime(task.created_at);

  meta.append(badge, time);
  body.append(title, meta);

  // 删除按钮
  const del = document.createElement("button");
  del.type = "button";
  del.className = "delete";
  del.setAttribute("aria-label", `删除任务：${task.title}`);
  del.textContent = "×";

  li.append(check, body, del);
  return li;
}

/** 根据接口返回的数据刷新整个界面：任务列表 + 筛选计数 + 统计面板 */
function render(data) {
  const { items, stats } = data;

  // 1) 任务列表
  els.list.replaceChildren(...items.map(createTaskElement));

  // 2) 空状态文案随筛选条件变化
  if (items.length === 0) {
    els.empty.hidden = false;
    els.emptyText.textContent =
      state.status === "done"   ? "还没有已完成的任务，去勾选一条吧。" :
      state.status === "active" ? "没有进行中的任务，全部搞定啦。" :
                                  "还没有任务，先添加一条吧。";
  } else {
    els.empty.hidden = true;
  }

  // 3) 筛选标签计数（基于全部任务统计，而不是当前筛选结果）
  els.countAll.textContent = stats.total;
  els.countActive.textContent = stats.active;
  els.countDone.textContent = stats.done;
  els.clearDone.disabled = stats.done === 0;

  // 4) 统计面板
  const rate = stats.total ? Math.round((stats.done / stats.total) * 100) : 0;
  els.rate.textContent = `${rate}%`;
  els.ring.style.strokeDasharray = `${RING_CIRCUMFERENCE}`;
  els.ring.style.strokeDashoffset = `${RING_CIRCUMFERENCE * (1 - rate / 100)}`;

  els.statTotal.textContent = stats.total;
  els.statActive.textContent = stats.active;
  els.statDone.textContent = stats.done;

  // 5) 优先级分布条形图：以最多的那一类为满格
  const max = Math.max(1, ...Object.values(stats.by_priority));
  document.querySelectorAll(".bar-row").forEach((row) => {
    const count = stats.by_priority[row.dataset.priority] || 0;
    row.querySelector(".bar-fill").style.width = `${(count / max) * 100}%`;
    row.querySelector(".bar-value").textContent = count;
  });
}


// ---------- 数据操作 ----------

/** 按当前筛选条件重新拉取数据并渲染 */
async function refresh() {
  try {
    const data = await api(`/api/tasks?status=${state.status}`);
    render(data);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function addTask(title, priority) {
  await api("/api/tasks", {
    method: "POST",
    body: JSON.stringify({ title, priority }),
  });
  showToast("已添加");
  await refresh();
}

async function toggleTask(task, done) {
  await api(`/api/tasks/${task.id}`, {
    method: "PATCH",
    body: JSON.stringify({ done }),
  });
  await refresh();
}

async function deleteTask(task) {
  await api(`/api/tasks/${task.id}`, { method: "DELETE" });
  showToast("已删除");
  await refresh();
}

/** 清除已完成：获取已完成列表后逐个调用 DELETE 接口 */
async function clearDone() {
  const data = await api("/api/tasks?status=done");
  if (data.items.length === 0) return;
  await Promise.all(
    data.items.map((t) => api(`/api/tasks/${t.id}`, { method: "DELETE" }))
  );
  showToast(`已清除 ${data.items.length} 条已完成任务`);
  await refresh();
}


// ---------- 事件绑定 ----------

// 1. 提交表单：添加任务
els.form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const title = els.input.value.trim();
  if (!title) {
    showToast("请先输入任务标题", true);
    els.input.focus();
    return;
  }

  const submitBtn = els.form.querySelector("button[type=submit]");
  submitBtn.disabled = true;
  try {
    await addTask(title, els.priority.value);
    els.input.value = "";
    els.input.focus();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    submitBtn.disabled = false;
  }
});

// 2. 任务列表：事件委托（列表项是动态生成的，所以把监听挂在外层 ul 上）
els.list.addEventListener("click", async (e) => {
  const li = e.target.closest(".task");
  if (!li) return;
  const id = Number(li.dataset.id);

  try {
    if (e.target.closest(".check")) {
      await toggleTask({ id }, !li.classList.contains("is-done"));
    } else if (e.target.closest(".delete")) {
      await deleteTask({ id });
    }
  } catch (err) {
    showToast(err.message, true);
  }
});

// 3. 筛选标签切换
els.filters.forEach((btn) => {
  btn.addEventListener("click", () => {
    if (btn.dataset.status === state.status) return;
    state.status = btn.dataset.status;

    els.filters.forEach((b) => {
      const active = b === btn;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", String(active));
    });

    refresh();
  });
});

// 4. 清除已完成
els.clearDone.addEventListener("click", async () => {
  els.clearDone.disabled = true;
  try {
    await clearDone();
  } catch (err) {
    showToast(err.message, true);
  } finally {
    // 无论成功失败都刷新一次，让按钮禁用状态与真实数据保持一致
    await refresh();
  }
});


// ---------- 启动 ----------
refresh();
