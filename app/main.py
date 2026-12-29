import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel, Field

from app.knowledge import load_knowledge
from app.prompt import SYSTEM_PROMPT

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
KNOWLEDGE = load_knowledge()

app = FastAPI(title="MOVAREX Longevity Combo")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(default_factory=list)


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
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, str | bool]:
    return {
        "ok": True,
        "model": os.getenv("VSEGPT_MODEL", "deepseek/deepseek-chat"),
        "has_api_key": bool(os.getenv("VSEGPT_API_KEY", "").strip()),
    }


@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict[str, str]:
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
    return {"answer": answer}
