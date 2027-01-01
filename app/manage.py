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
from app.revision import files_revision
from app.manage_store import (
    append_chat,
    load_chat,
    load_coder_history,
    load_jobs,
    load_sessions,
    save_coder_history,
    save_jobs,
    save_sessions,
)
from app.repo import (
    RepoError,
    assert_git_writable,
    changed_files,
    commit_changes,
    current_head,
    head_files,
    is_dirty,
    last_coder_commit,
    manage_code_changed,
    protect_runtime_files,
    push_if_enabled,
    restart_chat,
    restore,
    revert_commit,
    schedule_manage_restart,
    verify_edit,
    wait_for_health,
)

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
load_dotenv(ROOT / ".env")

app = FastAPI(title="MOVAREX edit chat")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

_lock = threading.Lock()
_sessions: set[str] = load_sessions()
_history: list[ModelMessage] = load_coder_history()
_jobs: dict[str, dict] = load_jobs()
save_jobs(_jobs)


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
        "вернуть прошлую правку",
    }


def persist_jobs() -> None:
    save_jobs(_jobs)


def set_job(job_id: str, **fields: object) -> None:
    with _lock:
        job = _jobs[job_id]
        job.update(fields)
        persist_jobs()


def add_step(job_id: str, text: str) -> None:
    line = " ".join(text.split())
    if not line:
        return
    with _lock:
        job = _jobs[job_id]
        steps = list(job.get("steps") or [])
        if steps and steps[-1] == line:
            return
        steps.append(line)
        job["steps"] = steps[-5:]
        persist_jobs()


def remember_answer(answer: str, kind: str) -> None:
    append_chat("assistant", answer, kind)


def apply_edit(job_id: str, message: str) -> tuple[str, bool]:
    global _history

    add_step(job_id, "Проверяю, что git доступен для записи")
    assert_git_writable()
    add_step(job_id, "Проверяю, что в проекте нет незакоммиченных файлов")
    if is_dirty():
        raise RepoError("В проекте есть незакоммиченные изменения. Сначала сохраните или уберите их.")

    head = current_head()
    add_step(job_id, "Агент начал правку")
    answer, history = run_coder(message, _history, on_progress=lambda line: add_step(job_id, line))
    _history = history
    save_coder_history(_history)

    ignored = protect_runtime_files()
    files = changed_files()
    if not files:
        return answer, False

    try:
        add_step(job_id, "Перезапускаю консультанта")
        restart_chat()
        wait_for_health()
        add_step(job_id, "Проверяю, что правка применилась")
        checked = verify_edit(files)
    except Exception as exc:
        restore(head)
        try:
            restart_chat()
            wait_for_health()
        except Exception:
            pass
        raise RepoError(f"Правка не применена, файлы возвращены назад. {exc}") from exc

    add_step(job_id, "Сохраняю правку в git")
    short = " ".join(message.split())[:72]
    commit = commit_changes(f"coder: {short}")
    push_note = push_if_enabled()
    file_list = ", ".join(files)
    ignore_note = ""
    if ignored:
        ignore_note = "В .gitignore добавлено: " + ", ".join(ignored) + ".\n"
    restart_needed = manage_code_changed(files)
    if restart_needed:
        add_step(job_id, "После ответа чат правок перезапустится")
    return (
        f"{answer}\n\n"
        f"Изменены файлы: {file_list}.\n"
        f"{ignore_note}"
        f"Проверено: {', '.join(checked)}.\n"
        f"Коммит: {commit[:8]}. {push_note}"
    ), restart_needed


def apply_revert(job_id: str) -> tuple[str, bool]:
    add_step(job_id, "Проверяю, что откат сейчас возможен")
    assert_git_writable()
    if is_dirty():
        raise RepoError("В проекте есть незакоммиченные изменения. Откат сейчас недоступен.")

    commit = last_coder_commit()
    if not commit:
        raise RepoError("Коммитов правок пока нет.")

    head = current_head()
    add_step(job_id, "Отменяю последнюю правку")
    revert_commit(commit)
    files = head_files()
    try:
        add_step(job_id, "Перезапускаю консультанта")
        restart_chat()
        wait_for_health()
        add_step(job_id, "Проверяю консультанта после отката")
        verify_edit(files or ["app/main.py"])
    except Exception as exc:
        restore(head)
        try:
            restart_chat()
            wait_for_health()
        except Exception:
            pass
        raise RepoError(f"Откат не завершён, проект возвращён назад. {exc}") from exc

    push_note = push_if_enabled()
    restart_needed = manage_code_changed(files)
    if restart_needed:
        add_step(job_id, "После ответа чат правок перезапустится")
    return f"Последняя правка отменена. Консультант перезапущен. {push_note}", restart_needed


def run_job(job_id: str, message: str) -> None:
    restart_needed = False
    try:
        if wants_revert(message):
            answer, restart_needed = apply_revert(job_id)
        else:
            answer, restart_needed = apply_edit(job_id, message)
        if restart_needed:
            note = schedule_manage_restart()
            answer = f"{answer}\n{note}"
        set_job(job_id, status="done", answer=answer)
        remember_answer(answer, "bot")
    except Exception as exc:
        answer = str(exc)
        if "DeferredToolRequests" in answer:
            answer = (
                "Правка остановилась: агент запросил подтверждение команды, "
                "а чат правок такие подтверждения не спрашивает. Повторите запрос."
            )
        elif "insufficient permission" in answer and ".git/objects" in answer:
            answer = (
                "Чат правок не смог записать в git: нет прав на каталог .git. "
                "На сервере этот каталог должен принадлежать пользователю movarex."
            )
        set_job(job_id, status="error", answer=answer)
        remember_answer(answer, "error")


def start_job(message: str) -> str:
    with _lock:
        if any(job["status"] == "running" for job in _jobs.values()):
            raise HTTPException(status_code=409, detail="Предыдущая правка ещё выполняется.")
        job_id = uuid.uuid4().hex
        _jobs[job_id] = {"status": "running", "answer": "", "steps": ["Принял запрос"]}
        persist_jobs()
    append_chat("user", message, "user")
    thread = threading.Thread(target=run_job, args=(job_id, message), daemon=True)
    thread.start()
    return job_id


@app.get("/")
def index() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "manage.html",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/health")
def health() -> dict[str, str | bool]:
    return {
        "ok": True,
        "has_password": bool(manage_password()),
        "has_openrouter_key": bool(os.getenv("OPENROUTER_API_KEY", "").strip()),
        "model": os.getenv("CODER_MODEL", "openrouter:anthropic/claude-sonnet-4.5"),
    }


@app.get("/api/revision")
def revision() -> dict[str, str]:
    return {
        "revision": files_revision(
            [
                STATIC_DIR / "manage.html",
                STATIC_DIR / "manage.js",
                STATIC_DIR / "styles.css",
            ]
        )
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
    save_sessions(_sessions)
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


@app.get("/api/manage-history")
def manage_history(request: Request) -> dict:
    require_session(request)
    running_job_id = None
    with _lock:
        for job_id, job in _jobs.items():
            if job.get("status") == "running":
                running_job_id = job_id
                break
    return {"messages": load_chat(), "running_job_id": running_job_id}


@app.post("/api/jobs")
def create_job(payload: JobRequest, request: Request) -> dict[str, str]:
    require_session(request)
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Нужен текст правки.")
    return {"job_id": start_job(message)}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, request: Request) -> dict:
    require_session(request)
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Задача не найдена.")
    return {
        "status": job["status"],
        "answer": job["answer"],
        "steps": job.get("steps") or [],
    }


@app.post("/api/revert")
def revert(request: Request) -> dict[str, str]:
    require_session(request)
    return {"job_id": start_job("Вернуть прошлую правку")}
