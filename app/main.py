import json
import os
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel, Field

from app.knowledge import load_knowledge
from app.prompt import SYSTEM_PROMPT
from app.revision import files_revision

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
HISTORY_FILE = ROOT / "chat_history.json"
KNOWLEDGE = load_knowledge()

app = FastAPI(title="MOVAREX Longevity Combo")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(default_factory=list)
    chat_id: str | None = None


def now_ts() -> float:
    return time.time()


def new_chat_id() -> str:
    return uuid.uuid4().hex


def clean_messages(raw: object) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    messages: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content})
    return messages


def chat_title(messages: list[dict[str, str]]) -> str:
    for item in messages:
        if item["role"] == "user":
            text = " ".join(item["content"].split())
            return text[:48] + ("…" if len(text) > 48 else "")
    return "Новый чат"


def empty_chat() -> dict:
    stamp = now_ts()
    return {
        "id": new_chat_id(),
        "title": "Новый чат",
        "updated_at": stamp,
        "messages": [],
    }


def migrate_store(payload: object) -> dict:
    if isinstance(payload, list):
        chat = empty_chat()
        chat["messages"] = clean_messages(payload)
        chat["title"] = chat_title(chat["messages"])
        return {"active_id": chat["id"], "chats": [chat]}
    if not isinstance(payload, dict):
        chat = empty_chat()
        return {"active_id": chat["id"], "chats": [chat]}

    chats: list[dict] = []
    for item in payload.get("chats") or []:
        if not isinstance(item, dict):
            continue
        chat_id = item.get("id")
        if not isinstance(chat_id, str) or not chat_id:
            continue
        messages = clean_messages(item.get("messages"))
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            title = chat_title(messages)
        updated = item.get("updated_at")
        chats.append(
            {
                "id": chat_id,
                "title": title,
                "updated_at": float(updated) if isinstance(updated, (int, float)) else now_ts(),
                "messages": messages,
            }
        )
    if not chats:
        chats = [empty_chat()]
    active_id = payload.get("active_id")
    if not isinstance(active_id, str) or active_id not in {chat["id"] for chat in chats}:
        active_id = chats[0]["id"]
    return {"active_id": active_id, "chats": chats}


def load_store() -> dict:
    if not HISTORY_FILE.exists():
        store = migrate_store(None)
        save_store(store)
        return store
    try:
        payload = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        payload = None
    store = migrate_store(payload)
    if payload != store:
        save_store(store)
    return store


def save_store(store: dict) -> None:
    HISTORY_FILE.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")


def get_chat(store: dict, chat_id: str | None = None) -> dict:
    wanted = chat_id or store["active_id"]
    for chat in store["chats"]:
        if chat["id"] == wanted:
            return chat
    raise HTTPException(status_code=404, detail="Чат не найден.")


def public_chats(store: dict) -> list[dict[str, str | float]]:
    chats = sorted(store["chats"], key=lambda item: item["updated_at"], reverse=True)
    return [
        {"id": chat["id"], "title": chat["title"], "updated_at": chat["updated_at"]}
        for chat in chats
    ]


def get_client() -> OpenAI:
    api_key = os.getenv("VSEGPT_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Не задан VSEGPT_API_KEY. Добавьте ключ в файл .env.",
        )
    return OpenAI(
        api_key=api_key,
        base_url=os.getenv("VSEGPT_BASE_URL", "https://api.vsegpt.ru/v1"),
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/health")
def health() -> dict[str, str | bool]:
    return {
        "ok": True,
        "model": os.getenv("VSEGPT_MODEL", "deepseek/deepseek-chat"),
        "has_api_key": bool(os.getenv("VSEGPT_API_KEY", "").strip()),
    }


@app.get("/api/revision")
def revision() -> dict[str, str]:
    return {
        "revision": files_revision(
            [
                STATIC_DIR / "index.html",
                STATIC_DIR / "app.js",
                STATIC_DIR / "styles.css",
            ]
        )
    }


@app.get("/api/chats")
def list_chats() -> dict:
    store = load_store()
    return {"active_id": store["active_id"], "chats": public_chats(store)}


@app.post("/api/chats")
def create_chat() -> dict:
    store = load_store()
    current = get_chat(store)
    if not current["messages"]:
        store["active_id"] = current["id"]
        save_store(store)
        return {"active_id": current["id"], "chat": {"id": current["id"], "title": current["title"]}, "messages": []}
    chat = empty_chat()
    store["chats"].append(chat)
    store["active_id"] = chat["id"]
    save_store(store)
    return {"active_id": chat["id"], "chat": {"id": chat["id"], "title": chat["title"]}, "messages": []}


@app.post("/api/chats/{chat_id}/select")
def select_chat(chat_id: str) -> dict:
    store = load_store()
    chat = get_chat(store, chat_id)
    store["active_id"] = chat["id"]
    save_store(store)
    return {"active_id": chat["id"], "messages": chat["messages"]}


@app.get("/api/history")
def get_history() -> dict[str, list[dict[str, str]]]:
    store = load_store()
    return {"messages": get_chat(store)["messages"]}


@app.post("/api/clear")
def clear_history() -> dict[str, bool]:
    store = load_store()
    chat = get_chat(store)
    chat["messages"] = []
    chat["title"] = "Новый чат"
    chat["updated_at"] = now_ts()
    save_store(store)
    return {"ok": True}




@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict:
    from app.forms import parse_form, extract_text_without_form
    
    history = [
        {"role": item.role, "content": item.content.strip()}
        for item in payload.messages
        if item.role in {"user", "assistant"} and item.content.strip()
    ]
    if not history or history[-1]["role"] != "user":
        raise HTTPException(status_code=400, detail="Нужен вопрос пользователя.")

    client = get_client()
    model = os.getenv("VSEGPT_MODEL", "deepseek/deepseek-chat")
    try:
        completion = client.chat.completions.create(
            model=model,
            temperature=0.3,
            max_tokens=1800,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT.format(knowledge=KNOWLEDGE)},
                *history[-12:],
            ],
            extra_headers={"X-Title": "MOVAREX Combo Chat"},
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ошибка модели: {exc}") from exc

    answer = (completion.choices[0].message.content or "").strip()
    if not answer:
        raise HTTPException(status_code=502, detail="Модель вернула пустой ответ.")

    # Проверяем, есть ли форма в ответе
    form = parse_form(answer)
    text_without_form = extract_text_without_form(answer) if form else answer

    history.append({"role": "assistant", "content": answer})
    store = load_store()
    current = get_chat(store, payload.chat_id)
    current["messages"] = history
    current["title"] = chat_title(history)
    current["updated_at"] = now_ts()
    store["active_id"] = current["id"]
    save_store(store)

    # Возвращаем ответ с формой, если она есть
    result = {"answer": text_without_form}
    if form:
        result["form"] = form
    
    return result
