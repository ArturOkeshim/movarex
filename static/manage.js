const loginForm = document.getElementById("login-form");
const workspace = document.getElementById("workspace");
const passwordInput = document.getElementById("password");
const chat = document.getElementById("chat");
const form = document.getElementById("form");
const input = document.getElementById("input");
const send = document.getElementById("send");
const revertButton = document.getElementById("revert");

function addMessage(text, kind) {
  const item = document.createElement("article");
  item.className = `message ${kind}`;
  item.textContent = text;
  chat.appendChild(item);
  chat.scrollTop = chat.scrollHeight;
  return item;
}

function showWorkspace() {
  loginForm.hidden = true;
  workspace.hidden = false;
  input.focus();
}

async function poll(jobId, pending) {
  while (true) {
    const response = await fetch(`/api/jobs/${jobId}`);
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Не удалось получить статус правки.");
    }
    if (data.status === "done") {
      pending.textContent = data.answer;
      pending.className = "message bot";
      return;
    }
    if (data.status === "error") {
      pending.textContent = data.answer;
      pending.className = "message error";
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
}

async function startJob(url, body) {
  send.disabled = true;
  revertButton.disabled = true;
  const pending = addMessage("Правка выполняется. Это может занять несколько минут.", "bot");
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
    send.disabled = false;
    revertButton.disabled = false;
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
  showWorkspace();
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

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) return;
  addMessage(message, "user");
  input.value = "";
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
