import hmac
import os
import secrets
import threading
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pydantic_ai.messages import ModelMessage

from app.coder_agent import run_coder
from app.repo import (
    RepoError,
    changed_files,
    commit_changes,
    current_head,
    is_dirty,
    last_coder_commit,
    push_if_enabled,
    restart_chat,
    restore,
    revert_commit,
    wait_for_health,
)

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
load_dotenv(ROOT / ".env")

app = FastAPI(title="MOVAREX edit chat")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

_lock = threading.Lock()
_sessions: set[str] = set()
_history: list[ModelMessage] = []
_jobs: dict[str, dict] = {}


class LoginRequest(BaseModel):
    password: str = Field(min_length=1)


class JobRequest(BaseModel):
    message: str = Field(min_length=1)


def manage_password() -> str:
    return os.getenv("MANAGE_PASSWORD", "").strip()


def require_session(request: Request) -> None:
    token = request.cookies.get("manage_session", "")
    if not token or token not in _sessions:
        raise HTTPException(status_code=401, detail="Нужен вход в чат правок.")


def wants_revert(message: str) -> bool:
    text = message.strip().lower()
    return text in {
        "верни прошлую версию",
        "верни предыдущую версию",
        "откати последнюю правку",
        "отменить последнюю правку",
    }


def set_job(job_id: str, **fields: object) -> None:
    with _lock:
        job = _jobs[job_id]
        job.update(fields)


def apply_edit(message: str) -> str:
    global _history

    if is_dirty():
        raise RepoError("В проекте есть незакоммиченные изменения. Сначала сохраните или уберите их.")

    head = current_head()
    answer, history = run_coder(message, _history)
    _history = history

    files = changed_files()
    if not files:
        return answer

    try:
        restart_chat()
        wait_for_health()
    except Exception as exc:
        restore(head)
        try:
            restart_chat()
            wait_for_health()
        except Exception:
            pass
        raise RepoError(f"Правка не применена, файлы возвращены назад. {exc}") from exc

    short = " ".join(message.split())[:72]
    commit = commit_changes(f"coder: {short}")
    push_note = push_if_enabled()
    file_list = ", ".join(files)
    return (
        f"{answer}\n\n"
        f"Изменены файлы: {file_list}.\n"
        f"Консультант перезапущен и отвечает.\n"
        f"Коммит: {commit[:8]}. {push_note}"
    )


def apply_revert() -> str:
    if is_dirty():
        raise RepoError("В проекте есть незакоммиченные изменения. Откат сейчас недоступен.")

    commit = last_coder_commit()
    if not commit:
        raise RepoError("Коммитов правок пока нет.")

    head = current_head()
    revert_commit(commit)
    try:
        restart_chat()
        wait_for_health()
    except Exception as exc:
        restore(head)
        try:
            restart_chat()
            wait_for_health()
        except Exception:
            pass
        raise RepoError(f"Откат не завершён, проект возвращён назад. {exc}") from exc

    push_note = push_if_enabled()
    return f"Последняя правка отменена. Консультант перезапущен. {push_note}"


def run_job(job_id: str, message: str) -> None:
    try:
        if wants_revert(message):
            answer = apply_revert()
        else:
            answer = apply_edit(message)
        set_job(job_id, status="done", answer=answer)
    except Exception as exc:
        set_job(job_id, status="error", answer=str(exc))


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "manage.html")


@app.get("/api/health")
def health() -> dict[str, str | bool]:
    return {
        "ok": True,
        "has_password": bool(manage_password()),
        "has_openrouter_key": bool(os.getenv("OPENROUTER_API_KEY", "").strip()),
        "model": os.getenv("CODER_MODEL", "openrouter:anthropic/claude-sonnet-4.5"),
    }


@app.post("/api/login")
def login(payload: LoginRequest, response: Response) -> dict[str, bool]:
    expected = manage_password()
    if not expected:
        raise HTTPException(status_code=503, detail="Не задан MANAGE_PASSWORD.")
    if not hmac.compare_digest(payload.password, expected):
        raise HTTPException(status_code=403, detail="Неверный пароль.")
    token = secrets.token_urlsafe(32)
    _sessions.add(token)
    response.set_cookie(
        "manage_session",
        token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 12,
    )
    return {"ok": True}


@app.get("/api/session")
def session(request: Request) -> dict[str, bool]:
    token = request.cookies.get("manage_session", "")
    return {"ok": bool(token and token in _sessions)}


@app.post("/api/jobs")
def create_job(payload: JobRequest, request: Request) -> dict[str, str]:
    require_session(request)
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Нужен текст правки.")

    with _lock:
        if any(job["status"] == "running" for job in _jobs.values()):
            raise HTTPException(status_code=409, detail="Предыдущая правка ещё выполняется.")
        job_id = uuid.uuid4().hex
        _jobs[job_id] = {"status": "running", "answer": ""}

    thread = threading.Thread(target=run_job, args=(job_id, message), daemon=True)
    thread.start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, request: Request) -> dict[str, str]:
    require_session(request)
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Задача не найдена.")
    return {"status": job["status"], "answer": job["answer"]}


@app.post("/api/revert")
def revert(request: Request) -> dict[str, str]:
    require_session(request)
    with _lock:
        if any(job["status"] == "running" for job in _jobs.values()):
            raise HTTPException(status_code=409, detail="Предыдущая правка ещё выполняется.")
        job_id = uuid.uuid4().hex
        _jobs[job_id] = {"status": "running", "answer": ""}
    thread = threading.Thread(target=run_job, args=(job_id, "верни прошлую версию"), daemon=True)
    thread.start()
    return {"job_id": job_id}
