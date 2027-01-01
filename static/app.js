const chat = document.getElementById("chat");
const form = document.getElementById("form");
const input = document.getElementById("input");
const send = document.getElementById("send");
const newChatBtn = document.getElementById("newChat");
const history = [];
let knownRevision = null;
let reloadWhenIdle = false;

const initialMessage = `Здравствуйте. Я помогу собрать программу занятий на Longevity Combo: какие накладки поставить, какой режим выбрать и как начать.

Можно сразу написать, что беспокоит, например: «болит поясница, аппарат уже есть, есть стопы и накладка на живот».`;

function addMessage(text, kind) {
  const item = document.createElement("article");
  item.className = `message ${kind}`;
  item.textContent = text;
  chat.appendChild(item);
  chat.scrollTop = chat.scrollHeight;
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
      body: JSON.stringify({ messages: history }),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Не удалось получить ответ.");
    }
    history.push({ role: "assistant", content: data.answer });
    addMessage(data.answer, "bot");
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
  button.addEventListener("click", () => ask(button.dataset.hint));
});

newChatBtn.addEventListener("click", async () => {
  if (!confirm("Начать новый чат? Текущая история будет очищена.")) return;
  
  try {
    const response = await fetch("/api/clear", { method: "POST", cache: "no-store" });
    if (!response.ok) throw new Error("Не удалось очистить историю.");
    
    // Очищаем локальную историю и интерфейс
    history.length = 0;
    chat.innerHTML = "";
    addMessage(initialMessage, "bot");
  } catch (error) {
    alert("Ошибка: " + error.message);
  }
});

// Загружаем историю при загрузке страницы
async function loadHistory() {
  // Сначала показываем приветственное сообщение
  addMessage(initialMessage, "bot");
  
  try {
    const response = await fetch("/api/history", { cache: "no-store" });
    const data = await response.json();
    
    if (data.messages && data.messages.length > 0) {
      // Восстанавливаем историю
      data.messages.forEach((msg) => {
        history.push(msg);
        const kind = msg.role === "user" ? "user" : "bot";
        addMessage(msg.content, kind);
      });
    }
  } catch (error) {
    console.error("Не удалось загрузить историю:", error);
  }
}

loadHistory();
checkRevision();
setInterval(checkRevision, 5000);
