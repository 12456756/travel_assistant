const state = {
  apiBase: localStorage.getItem("ta_api_base") || "http://127.0.0.1:8000",
  userId: localStorage.getItem("ta_user_id") || "",
  sessionId: localStorage.getItem("ta_session_id") || "",
  messages: [],
  loading: false,
  latestResult: null,
};

const els = {
  loginPanel: document.getElementById("loginPanel"),
  sessionPanel: document.getElementById("sessionPanel"),
  statusPanel: document.getElementById("statusPanel"),
  userIdInput: document.getElementById("userIdInput"),
  loginBtn: document.getElementById("loginBtn"),
  logoutBtn: document.getElementById("logoutBtn"),
  sessionIdInput: document.getElementById("sessionIdInput"),
  createSessionBtn: document.getElementById("createSessionBtn"),
  newSessionBtn: document.getElementById("newSessionBtn"),
  resetSessionBtn: document.getElementById("resetSessionBtn"),
  currentUser: document.getElementById("currentUser"),
  currentSession: document.getElementById("currentSession"),
  chatTitle: document.getElementById("chatTitle"),
  chatSubtitle: document.getElementById("chatSubtitle"),
  apiBaseInput: document.getElementById("apiBaseInput"),
  messages: document.getElementById("messages"),
  messageInput: document.getElementById("messageInput"),
  sendBtn: document.getElementById("sendBtn"),
  stageText: document.getElementById("stageText"),
  intentText: document.getElementById("intentText"),
  decisionText: document.getElementById("decisionText"),
  finalizedText: document.getElementById("finalizedText"),
  draftJson: document.getElementById("draftJson"),
  planJson: document.getElementById("planJson"),
  planDrawer: document.getElementById("planDrawer"),
  togglePlanBtn: document.getElementById("togglePlanBtn"),
};

function init() {
  els.apiBaseInput.value = state.apiBase;
  els.userIdInput.value = state.userId;
  els.sessionIdInput.value = state.sessionId;

  bindEvents();
  renderShell();

  if (state.userId && state.sessionId) {
    enterSession(state.sessionId, false);
  }
}

function bindEvents() {
  els.loginBtn.addEventListener("click", login);
  els.userIdInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") login();
  });

  els.logoutBtn.addEventListener("click", logout);
  els.createSessionBtn.addEventListener("click", () => enterSession(els.sessionIdInput.value.trim(), true));
  els.sessionIdInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") enterSession(els.sessionIdInput.value.trim(), true);
  });

  els.newSessionBtn.addEventListener("click", createRandomSession);
  els.resetSessionBtn.addEventListener("click", resetCurrentSession);
  els.sendBtn.addEventListener("click", sendMessage);

  els.messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  });

  els.messageInput.addEventListener("input", autoResizeComposer);

  els.apiBaseInput.addEventListener("change", () => {
    state.apiBase = normalizeApiBase(els.apiBaseInput.value);
    els.apiBaseInput.value = state.apiBase;
    localStorage.setItem("ta_api_base", state.apiBase);
  });

  els.togglePlanBtn.addEventListener("click", () => {
    els.planDrawer.classList.toggle("collapsed");
    els.togglePlanBtn.textContent = els.planDrawer.classList.contains("collapsed") ? "展开" : "隐藏";
  });
}

function login() {
  const userId = els.userIdInput.value.trim();
  if (!userId) {
    showToast("请输入 user_id");
    return;
  }

  state.userId = userId;
  localStorage.setItem("ta_user_id", userId);
  renderShell();
  showToast(`已登录：${userId}`);
}

function logout() {
  state.userId = "";
  state.sessionId = "";
  state.messages = [];
  state.latestResult = null;
  localStorage.removeItem("ta_user_id");
  localStorage.removeItem("ta_session_id");
  renderShell();
  renderMessages();
  updateResultPanel(null);
}

function enterSession(sessionId, notify) {
  if (!state.userId) {
    showToast("请先登录 user_id");
    return;
  }
  if (!sessionId) {
    showToast("请输入 session_id");
    return;
  }

  state.sessionId = sessionId;
  localStorage.setItem("ta_session_id", sessionId);
  state.messages = [];
  state.latestResult = null;
  renderShell();
  renderMessages();
  updateResultPanel(null);
  if (notify) showToast(`已进入对话：${sessionId}`);
}

function createRandomSession() {
  if (!state.userId) {
    showToast("请先登录 user_id");
    return;
  }

  const timestamp = new Date().toISOString().replace(/[-:.TZ]/g, "").slice(0, 14);
  const random = Math.random().toString(36).slice(2, 8);
  const sessionId = `session_${timestamp}_${random}`;
  els.sessionIdInput.value = sessionId;
  enterSession(sessionId, true);
}

async function resetCurrentSession() {
  if (!canChat()) {
    showToast("请先登录并进入对话");
    return;
  }

  const ok = window.confirm(`确定删除当前对话 ${state.sessionId} 吗？Redis 中的 session 状态会被删除。`);
  if (!ok) return;

  try {
    const response = await fetch(`${state.apiBase}/trip/v1/conversation/sessions/${encodeURIComponent(state.userId)}/${encodeURIComponent(state.sessionId)}`, {
      method: "DELETE",
    });

    if (!response.ok) {
      throw new Error(await readError(response));
    }

    state.messages = [];
    state.latestResult = null;
    renderMessages();
    updateResultPanel(null);
    showToast("当前对话已重置");
  } catch (error) {
    showToast(`重置失败：${error.message}`);
  }
}

async function sendMessage() {
  if (!canChat() || state.loading) return;

  const text = els.messageInput.value.trim();
  if (!text) return;

  appendMessage("user", text);
  els.messageInput.value = "";
  autoResizeComposer();
  setLoading(true);

  const loadingId = appendMessage("assistant", "正在思考中...", true);

  try {
    const response = await fetch(`${state.apiBase}/trip/v1/conversation/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        user_id: state.userId,
        session_id: state.sessionId,
        message: text,
      }),
    });

    if (!response.ok) {
      throw new Error(await readError(response));
    }

    const result = await response.json();
    replaceMessage(loadingId, result.message || "");
    state.latestResult = result;
    updateResultPanel(result);
  } catch (error) {
    replaceMessage(loadingId, `调用失败：${error.message}`);
  } finally {
    setLoading(false);
  }
}

function appendMessage(role, content, temporary = false) {
  const id = `${Date.now()}_${Math.random().toString(36).slice(2)}`;
  state.messages.push({ id, role, content, temporary });
  renderMessages();
  return id;
}

function replaceMessage(id, content) {
  const item = state.messages.find((message) => message.id === id);
  if (item) {
    item.content = content;
    item.temporary = false;
    renderMessages();
  }
}

function renderShell() {
  const loggedIn = Boolean(state.userId);
  const inSession = Boolean(state.userId && state.sessionId);

  els.loginPanel.classList.toggle("hidden", loggedIn);
  els.sessionPanel.classList.toggle("hidden", !loggedIn);
  els.statusPanel.classList.toggle("hidden", !inSession);

  els.currentUser.textContent = state.userId || "-";
  els.currentSession.textContent = state.sessionId || "-";
  els.sessionIdInput.value = state.sessionId || els.sessionIdInput.value;

  if (!loggedIn) {
    els.chatTitle.textContent = "请先登录";
    els.chatSubtitle.textContent = "输入 user_id 后再创建或进入一个对话。";
  } else if (!inSession) {
    els.chatTitle.textContent = `你好，${state.userId}`;
    els.chatSubtitle.textContent = "请输入 session_id 进入对话，或创建一个随机新对话。";
  } else {
    els.chatTitle.textContent = `对话：${state.sessionId}`;
    els.chatSubtitle.textContent = `当前用户：${state.userId}`;
  }

  els.messageInput.disabled = !inSession || state.loading;
  els.sendBtn.disabled = !inSession || state.loading;
}

function renderMessages() {
  if (state.messages.length === 0) {
    els.messages.innerHTML = `
      <div class="empty-state">
        <div class="empty-icon">✈</div>
        <h3>开始你的旅行规划</h3>
        <p>例如：我想去杭州玩三天，喜欢美食，住舒适型，自驾。</p>
      </div>
    `;
    return;
  }

  els.messages.innerHTML = state.messages
    .map((message) => {
      const roleLabel = message.role === "user" ? "你" : "AI";
      return `
        <article class="message ${message.role}">
          <div class="avatar">${roleLabel}</div>
          <div class="bubble">${escapeHtml(message.content)}</div>
        </article>
      `;
    })
    .join("");

  els.messages.scrollTop = els.messages.scrollHeight;
}

function updateResultPanel(result) {
  if (!result) {
    els.stageText.textContent = "-";
    els.intentText.textContent = "-";
    els.decisionText.textContent = "-";
    els.finalizedText.textContent = "-";
    els.draftJson.textContent = "{}";
    els.planJson.textContent = "null";
    return;
  }

  els.stageText.textContent = result.stage || "-";
  els.intentText.textContent = result.intent?.intent || "-";
  els.decisionText.textContent = result.decision?.action || "-";
  els.finalizedText.textContent = String(Boolean(result.finalized));
  els.draftJson.textContent = JSON.stringify(result.draft || {}, null, 2);
  els.planJson.textContent = JSON.stringify(result.latest_plan || null, null, 2);
}

function setLoading(loading) {
  state.loading = loading;
  els.messageInput.disabled = loading || !canChat();
  els.sendBtn.disabled = loading || !canChat();
  els.sendBtn.textContent = loading ? "等待" : "发送";
}

function canChat() {
  return Boolean(state.userId && state.sessionId);
}

function autoResizeComposer() {
  els.messageInput.style.height = "auto";
  els.messageInput.style.height = `${Math.min(els.messageInput.scrollHeight, 160)}px`;
}

function normalizeApiBase(value) {
  return (value || "http://127.0.0.1:8000").trim().replace(/\/+$/, "");
}

async function readError(response) {
  try {
    const data = await response.json();
    if (typeof data.detail === "string") return data.detail;
    return JSON.stringify(data.detail || data);
  } catch {
    return `${response.status} ${response.statusText}`;
  }
}

function showToast(message) {
  const old = document.querySelector(".toast");
  if (old) old.remove();

  const toast = document.createElement("div");
  toast.className = "toast";
  toast.textContent = message;
  document.body.appendChild(toast);

  setTimeout(() => {
    toast.remove();
  }, 2400);
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

init();
