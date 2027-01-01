import json
import time
from pathlib import Path

from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
HISTORY_FILE = DATA_DIR / "manage_history.json"
CHAT_FILE = DATA_DIR / "manage_chat.json"
SESSIONS_FILE = DATA_DIR / "manage_sessions.json"
JOBS_FILE = DATA_DIR / "manage_jobs.json"
SESSION_TTL_SEC = 60 * 60 * 12
CHAT_LIMIT = 200
JOB_LIMIT = 20


def _read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path: Path, payload) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_coder_history() -> list[ModelMessage]:
    raw = _read_json(HISTORY_FILE, [])
    if not raw:
        return []
    try:
        return list(ModelMessagesTypeAdapter.validate_python(raw))
    except Exception:
        return []


def save_coder_history(history: list[ModelMessage]) -> None:
    payload = json.loads(ModelMessagesTypeAdapter.dump_json(history))
    _write_json(HISTORY_FILE, payload)


def load_chat() -> list[dict[str, str]]:
    raw = _read_json(CHAT_FILE, [])
    if not isinstance(raw, list):
        return []
    messages: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        kind = item.get("kind") or ("user" if role == "user" else "bot")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content, "kind": kind})
    return messages[-CHAT_LIMIT:]


def save_chat(messages: list[dict[str, str]]) -> None:
    _write_json(CHAT_FILE, messages[-CHAT_LIMIT:])


def append_chat(role: str, content: str, kind: str) -> list[dict[str, str]]:
    messages = load_chat()
    messages.append({"role": role, "content": content, "kind": kind})
    save_chat(messages)
    return messages


def load_sessions() -> set[str]:
    raw = _read_json(SESSIONS_FILE, {})
    if not isinstance(raw, dict):
        return set()
    now = time.time()
    alive = {
        token: created
        for token, created in raw.items()
        if isinstance(token, str) and isinstance(created, (int, float)) and now - created < SESSION_TTL_SEC
    }
    if alive != raw:
        _write_json(SESSIONS_FILE, alive)
    return set(alive)


def save_sessions(tokens: set[str]) -> None:
    raw = _read_json(SESSIONS_FILE, {})
    now = time.time()
    payload = {}
    for token in tokens:
        created = raw.get(token, now) if isinstance(raw, dict) else now
        if isinstance(created, (int, float)) and now - created < SESSION_TTL_SEC:
            payload[token] = created
    _write_json(SESSIONS_FILE, payload)


def load_jobs() -> dict[str, dict]:
    raw = _read_json(JOBS_FILE, {})
    if not isinstance(raw, dict):
        return {}
    jobs: dict[str, dict] = {}
    for job_id, job in raw.items():
        if not isinstance(job_id, str) or not isinstance(job, dict):
            continue
        status = job.get("status")
        if status == "running":
            status = "error"
            job = {
                **job,
                "status": status,
                "answer": "Чат правок перезапустился во время правки. Напишите запрос ещё раз.",
            }
        jobs[job_id] = {
            "status": status if status in {"running", "done", "error"} else "error",
            "answer": str(job.get("answer") or ""),
            "steps": [str(step) for step in job.get("steps") or [] if str(step).strip()],
        }
    return jobs


def save_jobs(jobs: dict[str, dict]) -> None:
    items = list(jobs.items())[-JOB_LIMIT:]
    _write_json(JOBS_FILE, dict(items))
