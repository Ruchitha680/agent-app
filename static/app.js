const state = {
  conversations: [],
  models: [],
  conversationId: null,
  model: null,
  busy: false,
  editing: null,
};

const element = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let data = {};
  try {
    data = await response.json();
  } catch (_) {
    data = {};
  }
  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status})`);
  }
  return data;
}

function showError(message) {
  const box = element("error");
  box.textContent = message || "";
  box.hidden = !message;
}

function addMessage(role, content) {
  const wrapper = document.createElement("div");
  wrapper.className = `message ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = content || "";
  wrapper.append(bubble);
  element("messages").append(wrapper);
  wrapper.scrollIntoView({ behavior: "smooth", block: "end" });
}

function clearMessages() {
  element("messages").innerHTML = "";
}

function updateModelStatus() {
  const selected = state.models.find((item) => item.name === element("model-select").value);
  const status = element("model-status");
  if (!selected) {
    status.textContent = "No models available.";
    status.classList.add("warning");
    return;
  }
  status.textContent = selected.key_ready
    ? `${selected.model} at ${selected.base_url}`
    : `Key needed: set ${selected.key_env} and restart the server.`;
  status.classList.toggle("warning", !selected.key_ready);
}

function renderModels() {
  const select = element("model-select");
  select.innerHTML = "";
  state.models.forEach((model) => {
    const option = document.createElement("option");
    option.value = model.name;
    option.textContent = model.enabled ? model.name : `${model.name} (disabled)`;
    option.disabled = !model.enabled;
    select.append(option);
  });
  const valid = state.models.some((item) => item.name === state.model && item.enabled);
  if (!valid) {
    state.model = state.models.find((item) => item.enabled)?.name || null;
  }
  if (state.model) select.value = state.model;
  updateModelStatus();
  renderModelList();
}

function renderModelList() {
  const list = element("model-list");
  list.innerHTML = "";
  state.models.forEach((model) => {
    const row = document.createElement("div");
    row.className = "model-row";
    const info = document.createElement("div");
    info.className = "model-info";
    info.innerHTML = `<strong>${escapeHtml(model.name)}</strong>
      <span>${escapeHtml(model.model)} - ${escapeHtml(model.base_url)}</span>
      <small>${model.key_ready ? "key ready" : `needs ${escapeHtml(model.key_env)}`} - ${model.is_builtin ? "built-in" : "custom"}</small>`;

    const toggle = document.createElement("button");
    toggle.className = "ghost small";
    toggle.textContent = model.enabled ? "Disable" : "Enable";
    toggle.onclick = () => updateModel(model.name, { enabled: !model.enabled });

    const edit = document.createElement("button");
    edit.className = "ghost small";
    edit.textContent = "Edit";
    edit.onclick = () => fillModelForm(model);

    row.append(info, toggle, edit);
    if (!model.is_builtin) {
      const remove = document.createElement("button");
      remove.className = "ghost small";
      remove.textContent = "Delete";
      remove.onclick = () => deleteModel(model.name);
      row.append(remove);
    }
    list.append(row);
  });
}

function renderConversations() {
  const list = element("conversations");
  list.innerHTML = "";
  state.conversations.forEach((conversation) => {
    const row = document.createElement("div");
    row.className = `conversation${conversation.id === state.conversationId ? " active" : ""}`;
    const open = document.createElement("button");
    open.className = "conversation-open";
    open.innerHTML = `<span>${escapeHtml(conversation.title)}</span><small>${escapeHtml(conversation.model)}</small>`;
    open.onclick = () => openConversation(conversation.id);

    const remove = document.createElement("button");
    remove.className = "icon";
    remove.textContent = "x";
    remove.title = "Delete conversation";
    remove.onclick = () => deleteConversation(conversation.id);

    row.append(open, remove);
    list.append(row);
  });
}

async function loadModels() {
  const data = await api("/api/models");
  state.models = data.models;
  state.model = data.current;
  renderModels();
}

async function loadConversations() {
  const data = await api("/api/conversations");
  state.conversations = data.conversations;
  renderConversations();
}

async function openConversation(id) {
  try {
    const data = await api(`/api/conversations/${id}`);
    state.conversationId = id;
    element("chat-title").textContent = data.conversation.title;
    element("chat-meta").textContent = `model: ${data.conversation.model}`;
    if (state.models.some((item) => item.name === data.conversation.model && item.enabled)) {
      state.model = data.conversation.model;
      element("model-select").value = state.model;
      updateModelStatus();
    }
    clearMessages();
    data.messages.forEach((message) => {
      if (message.role === "user" || (message.role === "assistant" && message.content)) {
        addMessage(message.role, message.content);
      }
    });
    renderConversations();
  } catch (error) {
    showError(error.message);
  }
}

async function newChat() {
  try {
    const data = await api("/api/conversations", {
      method: "POST",
      body: JSON.stringify({ model: state.model }),
    });
    state.conversationId = data.conversation.id;
    clearMessages();
    element("chat-title").textContent = "New chat";
    element("chat-meta").textContent = `model: ${state.model}`;
    await loadConversations();
    element("prompt").focus();
  } catch (error) {
    showError(error.message);
  }
}

async function deleteConversation(id) {
  if (!window.confirm("Delete this conversation?")) return;
  try {
    await api(`/api/conversations/${id}`, { method: "DELETE" });
    if (state.conversationId === id) {
      state.conversationId = null;
      clearMessages();
      element("chat-title").textContent = "New chat";
      element("chat-meta").textContent = "";
    }
    await loadConversations();
  } catch (error) {
    showError(error.message);
  }
}

function fillModelForm(model) {
  const form = element("model-form");
  const values = {
    name: model.name,
    base_url: model.base_url,
    model: model.model,
    key_env: model.key_env,
    key_default: model.key_default || "",
    about: model.about || "",
  };
  Object.entries(values).forEach(([key, value]) => {
    form.elements[key].value = value;
  });
  form.elements["enabled"].checked = Boolean(model.enabled);
  state.editing = model.name;
  form.querySelector('button[type="submit"]').textContent = "Update model";
}

function resetModelForm() {
  const form = element("model-form");
  form.reset();
  form.elements["enabled"].checked = true;
  state.editing = null;
  form.querySelector('button[type="submit"]').textContent = "Save model";
}

async function updateModel(name, changes) {
  try {
    await api(`/api/models/${encodeURIComponent(name)}`, {
      method: "PUT",
      body: JSON.stringify(changes),
    });
    await loadModels();
  } catch (error) {
    showError(error.message);
  }
}

async function deleteModel(name) {
  if (!window.confirm(`Delete model '${name}'?`)) return;
  try {
    await api(`/api/models/${encodeURIComponent(name)}`, { method: "DELETE" });
    if (state.editing === name) resetModelForm();
    await loadModels();
  } catch (error) {
    showError(error.message);
  }
}

element("new-chat").onclick = newChat;
element("manage-models").onclick = () => element("model-dialog").showModal();
element("close-dialog").onclick = () => element("model-dialog").close();
element("reset-form").onclick = resetModelForm;

element("model-select").addEventListener("change", async (event) => {
  state.model = event.target.value;
  updateModelStatus();
  if (!state.conversationId) return;
  try {
    await api(`/api/conversations/${state.conversationId}`, {
      method: "PUT",
      body: JSON.stringify({ model: state.model }),
    });
    await loadConversations();
  } catch (error) {
    showError(error.message);
  }
});

element("model-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const data = {
    name: form.elements["name"].value.trim(),
    base_url: form.elements["base_url"].value.trim(),
    model: form.elements["model"].value.trim(),
    key_env: form.elements["key_env"].value.trim() || "LLM_API_KEY",
    key_default: form.elements["key_default"].value.trim(),
    about: form.elements["about"].value.trim(),
    enabled: form.elements["enabled"].checked,
  };
  try {
    const path = state.editing
      ? `/api/models/${encodeURIComponent(state.editing)}`
      : "/api/models";
    await api(path, { method: state.editing ? "PUT" : "POST", body: JSON.stringify(data) });
    resetModelForm();
    await loadModels();
  } catch (error) {
    showError(error.message);
  }
});

element("prompt").addEventListener("input", (event) => {
  const field = event.target;
  field.style.height = "auto";
  field.style.height = `${Math.min(field.scrollHeight, 160)}px`;
});

element("prompt").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    element("chat-form").requestSubmit();
  }
});

element("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (state.busy) return;
  const question = element("prompt").value.trim();
  if (!question) return;

  state.busy = true;
  element("send").disabled = true;
  showError("");
  element("prompt").value = "";
  element("prompt").style.height = "auto";
  addMessage("user", question);
  const pending = document.createElement("div");
  pending.className = "message assistant thinking";
  pending.textContent = "Thinking...";
  element("messages").append(pending);

  try {
    const result = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        message: question,
        conversation_id: state.conversationId,
        model: state.model,
      }),
    });
    pending.remove();
    state.conversationId = result.conversation_id;
    state.model = result.model;
    addMessage("assistant", result.answer);
    await loadConversations();
    if (element("chat-title").textContent === "New chat") {
      await openConversation(state.conversationId);
    } else {
      element("model-select").value = state.model;
      updateModelStatus();
    }
  } catch (error) {
    pending.remove();
    showError(error.message);
  } finally {
    state.busy = false;
    element("send").disabled = false;
    element("prompt").focus();
  }
});

async function init() {
  try {
    const health = await api("/api/health");
    element("backend-status").textContent = health.ok
      ? `backend online - ${health.database}`
      : "backend error";
    await loadModels();
    await loadConversations();
    if (state.conversations.length) {
      await openConversation(state.conversations[0].id);
    } else {
      await newChat();
    }
  } catch (error) {
    element("backend-status").textContent = "backend offline";
    showError(`Cannot reach backend: ${error.message}. Start it with .venv/bin/python server.py`);
  }
}

init();
