import os
import subprocess
import time
from pathlib import Path

import httpx2

ROOT = Path(__file__).resolve().parent.parent
GIT_AUTHOR = (
    "-c",
    "user.name=MOVAREX Coder",
    "-c",
    "user.email=coder@movarex.local",
)


class RepoError(RuntimeError):
    pass


def run_git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *GIT_AUTHOR, *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "git error").strip()
        raise RepoError(detail)
    return result


def is_dirty() -> bool:
    result = run_git("status", "--porcelain")
    return bool(result.stdout.strip())


def current_head() -> str:
    return run_git("rev-parse", "HEAD").stdout.strip()


def changed_files() -> list[str]:
    result = run_git("status", "--porcelain")
    files: list[str] = []
    for line in result.stdout.splitlines():
        path = line[3:].strip()
        if path:
            files.append(path)
    return files


def restore(head: str) -> None:
    run_git("reset", "--hard", head)
    run_git("clean", "-fd")


def commit_changes(message: str) -> str:
    run_git("add", "-A")
    run_git("commit", "-m", message)
    return current_head()


def push_if_enabled() -> str:
    if os.getenv("GIT_PUSH", "0").strip() != "1":
        return "Пуш выключен: GIT_PUSH не равен 1."
    result = run_git("push", "origin", "HEAD", check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "push failed").strip()
        return f"Коммит создан, пуш не прошёл: {detail}"
    return "Коммит отправлен в origin."


def last_coder_commit() -> str | None:
    result = run_git("log", "--grep=^coder:", "-n", "1", "--format=%H", check=False)
    commit = result.stdout.strip()
    return commit or None


def revert_commit(commit: str) -> None:
    run_git("revert", "--no-edit", commit)


def restart_chat() -> None:
    command = os.getenv("CHAT_RESTART_COMMAND", "").strip()
    if command:
        result = subprocess.run(
            command,
            cwd=ROOT,
            shell=True,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "restart failed").strip()
            raise RepoError(detail)
        return

    script = ROOT / "scripts" / "restart_chat.sh"
    result = subprocess.run(
        ["bash", str(script)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "restart failed").strip()
        raise RepoError(detail)


def wait_for_health(timeout_sec: float = 30) -> dict:
    url = os.getenv("CHAT_HEALTH_URL", "http://127.0.0.1:8080/api/health").strip()
    deadline = time.time() + timeout_sec
    last_error = "нет ответа"
    while time.time() < deadline:
        try:
            response = httpx2.get(url, timeout=3)
            if response.status_code == 200:
                payload = response.json()
                if payload.get("ok") is True:
                    return payload
                last_error = str(payload)
            else:
                last_error = f"HTTP {response.status_code}"
        except Exception as exc:
            last_error = str(exc)
        time.sleep(1)
    raise RepoError(f"Консультант не ответил после перезапуска: {last_error}")
