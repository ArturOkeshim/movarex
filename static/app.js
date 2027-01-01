const chat = document.getElementById("chat");
const form = document.getElementById("form");
const input = document.getElementById("input");
const send = document.getElementById("send");
const newChatBtn = document.getElementById("newChat");
const chatList = document.getElementById("chatList");
const history = [];
let activeChatId = null;
let knownRevision = null;
let reloadWhenIdle = false;

// Настройка marked для безопасного рендеринга
marked.setOptions({
  breaks: true,
  gfm: true,
  sanitize: false,
  smartLists: true,
});

const initialMessage = `Здравствуйте. Я помогу собрать программу занятий на Longevity Combo: какие накладки поставить, какой режим выбрать и как начать.

Можно сразу написать, что беспокоит, например: «болит поясница, аппарат уже есть, есть стопы и накладка на живот».`;

function addMessage(text, kind) {
  const item = document.createElement("article");
  item.className = `message ${kind}`;
  
  const content = document.createElement("div");
  content.className = "message-content";
  
  // Рендерим markdown
  if (kind === "bot" || kind === "error") {
    content.innerHTML = marked.parse(text);
  } else {
    content.textContent = text;
  }
  
  item.appendChild(content);
  chat.appendChild(item);
  chat.scrollTop = chat.scrollHeight;
}

function addForm(formData) {
  const item = document.createElement("article");
  item.className = "message form-message";
  
  const content = document.createElement("div");
  content.className = "message-content";
  
  const title = document.createElement("div");
  title.className = "form-title";
  title.textContent = formData.title;
  content.appendChild(title);
  
  if (formData.description) {
    const desc = document.createElement("div");
    desc.className = "form-description";
    desc.textContent = formData.description;
    content.appendChild(desc);
  }
  
  const formEl = document.createElement("form");
  formEl.className = "dynamic-form";
  
  formData.fields.forEach((field) => {
    const fieldWrapper = document.createElement("div");
    fieldWrapper.className = "form-field";
    
    const label = document.createElement("label");
    label.textContent = field.label + (field.required ? " *" : "");
    fieldWrapper.appendChild(label);
    
    let inputEl;
    if (field.type === "select" && field.options) {
      inputEl = document.createElement("select");
      inputEl.name = field.name;
      inputEl.required = field.required || false;
      
      const emptyOption = document.createElement("option");
      emptyOption.value = "";
      emptyOption.textContent = "Выберите...";
      inputEl.appendChild(emptyOption);
      
      field.options.forEach((option) => {
        const opt = document.createElement("option");
        opt.value = option;
        opt.textContent = option;
        inputEl.appendChild(opt);
      });
    } else if (field.type === "number") {
      inputEl = document.createElement("input");
      inputEl.type = "number";
      inputEl.name = field.name;
      inputEl.required = field.required || false;
    } else {
      inputEl = document.createElement("input");
      inputEl.type = "text";
      inputEl.name = field.name;
      inputEl.required = field.required || false;
    }
    
    fieldWrapper.appendChild(inputEl);
    formEl.appendChild(fieldWrapper);
  });
  
  const submitBtn = document.createElement("button");
  submitBtn.type = "submit";
  submitBtn.textContent = "Отправить";
  submitBtn.className = "form-submit-btn";
  formEl.appendChild(submitBtn);
  
  formEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    const formDataObj = new FormData(formEl);
    const values = {};
    formDataObj.forEach((value, key) => {
      values[key] = value;
    });
    
    // Формируем текстовое представление ответа
    const formattedValues = formData.fields.map((field) => {
      return field.label + ": " + (values[field.name] || "не указано");
    }).join("\n");
    
    // Скрываем форму
    item.remove();
    
    // Отправляем ответ
    await ask(formattedValues);
  });
  
  content.appendChild(formEl);
  item.appendChild(content);
  chat.appendChild(item);
  chat.scrollTop = chat.scrollHeight;
}

function renderMessages(messages) {
  history.length = 0;
  chat.innerHTML = "";
  addMessage(initialMessage, "bot");
  for (const msg of messages || []) {
    history.push(msg);
    addMessage(msg.content, msg.role === "user" ? "user" : "bot");
  }
}

function renderChatList(chats, selectedId) {
  chatList.replaceChildren();
  for (const item of chats || []) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chat-list-item" + (item.id === selectedId ? " active" : "");
    button.textContent = item.title || "Новый чат";
    button.addEventListener("click", () => selectChat(item.id));
    chatList.appendChild(button);
  }
}

async function refreshChats() {
  const response = await fetch("/api/chats", { cache: "no-store" });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || "Не удалось загрузить список чатов.");
  }
  activeChatId = data.active_id || activeChatId;
  renderChatList(data.chats || [], activeChatId);
}

async function selectChat(chatId) {
  const response = await fetch(`/api/chats/${chatId}/select`, {
    method: "POST",
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || "Не удалось переключить чат.");
  }
  activeChatId = data.active_id;
  renderMessages(data.messages || []);
  await refreshChats();
  input.focus();
}

async function ask(text) {
  const question = text.trim();
  if (!question) return;

  addMessage(question, "user");
  history.push({ role: "user", content: question });
  input.value = "";
  send.disabled = true;

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: history, chat_id: activeChatId }),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Не удалось получить ответ.");
    }
    
    // Добавляем текстовый ответ, если он есть
    if (data.answer) {
      history.push({ role: "assistant", content: data.answer });
      addMessage(data.answer, "bot");
    }
    
    // Добавляем форму, если она есть
    if (data.form) {
      addForm(data.form);
    }
    
    await refreshChats();
  } catch (error) {
    addMessage(error.message, "error");
  } finally {
    send.disabled = false;
    input.focus();
    if (reloadWhenIdle && !input.value.trim()) {
      location.reload();
    }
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
    if (send.disabled || input.value.trim()) {
      reloadWhenIdle = true;
      return;
    }
    location.reload();
  } catch (error) {
    return;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  ask(input.value);
});

document.querySelectorAll("[data-hint]").forEach((button) => {
  button.addEventListener("click", () => {
    input.value = button.dataset.hint;
    input.focus();
  });
});

newChatBtn.addEventListener("click", async () => {
  try {
    const response = await fetch("/api/chats", {
      method: "POST",
      cache: "no-store",
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Не удалось создать чат.");
    }
    activeChatId = data.active_id;
    renderMessages([]);
    await refreshChats();
    input.focus();
  } catch (error) {
    alert("Ошибка: " + error.message);
  }
});

// Авторазмер textarea
input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 200) + "px";
});

// Инициализация
(async () => {
  try {
    await refreshChats();
    const response = await fetch("/api/history", { cache: "no-store" });
    const data = await response.json();
    renderMessages(data.messages || []);
    input.focus();
  } catch (error) {
    console.error("Ошибка загрузки:", error);
    addMessage(initialMessage, "bot");
  }
})();

checkRevision();
setInterval(checkRevision, 5000);
