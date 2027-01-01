const loginForm = document.getElementById("login-form");
const workspace = document.getElementById("workspace");
const passwordInput = document.getElementById("password");
const chat = document.getElementById("chat");
const form = document.getElementById("form");
const input = document.getElementById("input");
const send = document.getElementById("send");
const revertButton = document.getElementById("revert");
const greeting = "Здравствуйте. Напишите, что поменять: текст на странице, правило ответа или программу занятий.";
let knownRevision = null;
let reloadWhenIdle = false;
let busy = false;

function addMessage(text, kind) {
  const item = document.createElement("article");
  item.className = `message ${kind}`;
  const content = document.createElement("div");
  content.className = "message-content";
  const paragraph = document.createElement("p");
  paragraph.textContent = text;
  content.appendChild(paragraph);
  item.appendChild(content);
  chat.appendChild(item);
  chat.scrollTop = chat.scrollHeight;
  return item;
}

function lastSteps(steps) {
  const lines = steps && steps.length ? steps : ["Принял запрос"];
  return lines.slice(-5);
}

function renderSteps(pending, steps, titleText) {
  pending.replaceChildren();
  const content = document.createElement("div");
  content.className = "message-content";
  if (titleText) {
    const title = document.createElement("p");
    title.textContent = titleText;
    content.appendChild(title);
  }
  const list = document.createElement("ol");
  for (const step of lastSteps(steps)) {
    const item = document.createElement("li");
    item.textContent = step;
    list.appendChild(item);
  }
  content.appendChild(list);
  pending.appendChild(content);
  chat.scrollTop = chat.scrollHeight;
}

function renderProgress(pending, steps) {
  pending.className = "message bot progress";
  renderSteps(pending, steps, "Правка выполняется");
}

function renderFinished(pending, steps, answer, kind) {
  pending.className = `message ${kind} progress`;
  renderSteps(pending, steps, "");
  const content = pending.querySelector(".message-content");
  const text = document.createElement("p");
  text.textContent = answer;
  content.appendChild(text);
  chat.scrollTop = chat.scrollHeight;
}

function setBusy(nextBusy) {
  busy = nextBusy;
  send.disabled = nextBusy;
  revertButton.disabled = nextBusy;
  if (!nextBusy && reloadWhenIdle && !input.value.trim()) {
    location.reload();
  }
}

async function checkRevision() {
  try {
    const response = await fetch("/api/revision", { cache: "no-store" });
    if (!response.ok) return;
    const data = await response.json();
    if (!data || typeof data.revision !== "string" || !data.revision) return;
    if (knownRevision === null) {
      knownRevision = data.revision;
      return;
    }
    if (data.revision === knownRevision) return;
    if (busy || input.value.trim() || workspace.hidden) {
      reloadWhenIdle = true;
      return;
    }
    location.reload();
  } catch (error) {
    return;
  }
}

async function showWorkspace() {
  loginForm.hidden = true;
  workspace.hidden = false;
  await restoreChat();
  input.focus();
  if (reloadWhenIdle && !busy && !input.value.trim()) {
    location.reload();
  }
}

async function restoreChat() {
  chat.replaceChildren();
  try {
    const response = await fetch("/api/manage-history", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) {
      addMessage(greeting, "bot");
      return;
    }
    const messages = data.messages || [];
    if (!messages.length) {
      addMessage(greeting, "bot");
    } else {
      for (const message of messages) {
        addMessage(message.content, message.kind || (message.role === "user" ? "user" : "bot"));
      }
    }
    if (data.running_job_id) {
      setBusy(true);
      const pending = addMessage("", "bot");
      renderProgress(pending, ["Правка ещё выполняется"]);
      try {
        await poll(data.running_job_id, pending);
      } finally {
        setBusy(false);
        input.focus();
      }
    }
  } catch (error) {
    addMessage(greeting, "bot");
  }
}

async function poll(jobId, pending) {
  while (true) {
    try {
      const response = await fetch(`/api/jobs/${jobId}`, { cache: "no-store" });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Не удалось получить статус правки.");
      }
      if (data.status === "running") {
        renderProgress(pending, data.steps || []);
      }
      if (data.status === "done") {
        renderFinished(pending, data.steps || [], data.answer, "bot");
        return;
      }
      if (data.status === "error") {
        renderFinished(pending, data.steps || [], data.answer, "error");
        return;
      }
    } catch (error) {
      if (error instanceof TypeError) {
        renderProgress(pending, ["Жду, пока чат правок снова ответит"]);
      } else {
        throw error;
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
}

async function startJob(url, body) {
  setBusy(true);
  const pending = addMessage("", "bot");
  renderProgress(pending, ["Принял запрос"]);
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Не удалось начать правку.");
    }
    await poll(data.job_id, pending);
  } catch (error) {
    pending.textContent = error.message;
    pending.className = "message error";
  } finally {
    setBusy(false);
    input.focus();
  }
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const response = await fetch("/api/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password: passwordInput.value }),
  });
  const data = await response.json();
  if (!response.ok) {
    addLoginError(data.detail || "Не удалось войти.");
    return;
  }
  await showWorkspace();
});

function addLoginError(text) {
  let error = document.getElementById("login-error");
  if (!error) {
    error = document.createElement("p");
    error.id = "login-error";
    error.className = "login-error";
    loginForm.appendChild(error);
  }
  error.textContent = text;
}

function resizeInput() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 200) + "px";
}

input.addEventListener("input", resizeInput);

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) return;
  addMessage(message, "user");
  input.value = "";
  resizeInput();
  startJob("/api/jobs", { message });
});

revertButton.addEventListener("click", () => {
  addMessage("Вернуть прошлую правку", "user");
  startJob("/api/revert");
});

fetch("/api/session")
  .then((response) => response.json())
  .then((data) => {
    if (data.ok) showWorkspace();
  })
  .catch(() => {});

checkRevision();
setInterval(checkRevision, 5000);
