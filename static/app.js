const chat = document.getElementById("chat");
const form = document.getElementById("form");
const input = document.getElementById("input");
const send = document.getElementById("send");
const history = [];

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
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  ask(input.value);
});

document.querySelectorAll("[data-hint]").forEach((button) => {
  button.addEventListener("click", () => ask(button.dataset.hint));
});
