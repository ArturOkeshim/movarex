import os
import re
import shutil
import subprocess
import sys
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


def assert_git_writable() -> None:
    git_dir = ROOT / ".git"
    if not git_dir.exists():
        raise RepoError("Проект не является git-репозиторием.")

    paths = [git_dir, git_dir / "objects"]
    index = git_dir / "index"
    if index.exists():
        paths.append(index)
    objects = git_dir / "objects"
    if objects.is_dir():
        paths.extend(path for path in objects.iterdir() if path.is_dir() and len(path.name) == 2)

    blocked = [
        str(path.relative_to(ROOT))
        for path in paths
        if path.exists() and not os.access(path, os.W_OK)
    ]
    if blocked:
        shown = ", ".join(blocked[:5])
        raise RepoError(
            "Чат правок не может записывать в git: нет прав на "
            f"{shown}. Каталог .git должен принадлежать пользователю сервиса movarex."
        )


def current_head() -> str:
    return run_git("rev-parse", "HEAD").stdout.strip()


def changed_files() -> list[str]:
    result = run_git("status", "--porcelain")
    files: list[str] = []
    for line in result.stdout.splitlines():
        path = line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if path:
            files.append(path)
    return files


def is_runtime_path(path: str) -> bool:
    name = Path(path).name
    return (
        path == "data"
        or path.startswith("data/")
        or name.startswith("chat_history")
        or name.endswith(".log")
        or path in {".bash_history", ".python_history", ".env"}
        or path == ".cache"
        or path.startswith(".cache/")
    )


def is_ignored(path: str) -> bool:
    result = run_git("check-ignore", "-q", path, check=False)
    return result.returncode == 0


def protect_runtime_files() -> list[str]:
    added: list[str] = []
    gitignore = ROOT / ".gitignore"
    current = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    lines = current.splitlines()
    for path in changed_files():
        if not is_runtime_path(path) or is_ignored(path):
            continue
        pattern = "chat_history*" if Path(path).name.startswith("chat_history") else path
        if pattern not in lines:
            lines.append(pattern)
            added.append(pattern)
    if added:
        text = "\n".join(lines).rstrip() + "\n"
        gitignore.write_text(text, encoding="utf-8")
    return added


def restore(head: str) -> None:
    run_git("reset", "--hard", head)
    run_git("clean", "-fd")


def commit_changes(message: str) -> str:
    run_git("add", "-A")
    staged = [
        path.strip()
        for path in run_git("diff", "--cached", "--name-only").stdout.splitlines()
        if path.strip()
    ]
    blocked = [path for path in staged if is_runtime_path(path)]
    if blocked:
        run_git("reset")
        raise RepoError("В коммит попали рабочие файлы: " + ", ".join(blocked))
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


def head_files() -> list[str]:
    result = run_git("show", "--name-only", "--format=", "HEAD")
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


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
            response = httpx2.get(url, timeout=3, trust_env=False)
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


def chat_base_url() -> str:
    health = os.getenv("CHAT_HEALTH_URL", "http://127.0.0.1:8080/api/health").strip()
    if health.endswith("/api/health"):
        return health[: -len("/api/health")]
    return health.rstrip("/")


def manage_base_url() -> str:
    health = os.getenv("MANAGE_HEALTH_URL", "http://127.0.0.1:8081/api/health").strip()
    if health.endswith("/api/health"):
        return health[: -len("/api/health")]
    return health.rstrip("/")


def project_python() -> str:
    venv_python = ROOT / ".venv" / "bin" / "python"
    if venv_python.exists():
        return str(venv_python)
    return sys.executable


def manage_code_changed(files: list[str]) -> bool:
    manage_files = {
        "app/manage.py",
        "app/coder_agent.py",
        "app/repo.py",
        "app/proxy.py",
        "app/manage_store.py",
        "app/revision.py",
        "app/__init__.py",
    }
    return any(path in manage_files for path in files)


def compile_python_files(files: list[str]) -> None:
    py_files = [path for path in files if path.endswith(".py") and (ROOT / path).exists()]
    if not py_files:
        return
    result = subprocess.run(
        [project_python(), "-m", "py_compile", *py_files],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "ошибка синтаксиса").strip()
        raise RepoError(f"Новый Python-код не запускается: {detail}")


def check_consultant_sources(files: list[str]) -> None:
    relevant = any(
        path.startswith("knowledge/") or path in {"app/main.py", "app/prompt.py", "app/knowledge.py"}
        for path in files
    )
    if not relevant:
        return
    result = subprocess.run(
        [
            project_python(),
            "-c",
            "from app.knowledge import load_knowledge; "
            "from app.prompt import SYSTEM_PROMPT; "
            "knowledge = load_knowledge(); "
            "assert knowledge.strip(); "
            "SYSTEM_PROMPT.format(knowledge=knowledge)",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "база знаний не загрузилась").strip()
        raise RepoError(f"Консультант не смог прочитать новые файлы: {detail}")


def fetch_text(url: str) -> str:
    response = httpx2.get(url, timeout=5, trust_env=False)
    if response.status_code != 200:
        raise RepoError(f"{url} не открылся: HTTP {response.status_code}")
    return response.text


def normalize_page_text(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n")


def assert_served_file(url: str, path: Path, label: str) -> None:
    served = normalize_page_text(fetch_text(url))
    disk = normalize_page_text(path.read_text(encoding="utf-8"))
    if served != disk:
        raise RepoError(f"{label} на сайте не совпадает с файлом на диске.")


def versioned_asset(html: str, name: str) -> str | None:
    match = re.search(rf"/static/{re.escape(name)}\?v=[^\"']+", html)
    return match.group(0) if match else None


def check_page_ids(html: str, script: str) -> None:
    html_ids = set(re.findall(r'id="([^"]+)"', html))
    script_ids = set(re.findall(r'getElementById\("([^"]+)"\)', script))
    created_ids = set(re.findall(r'\.id\s*=\s*"([^"]+)"', script))
    missing = sorted(script_ids - html_ids - created_ids)
    if missing:
        raise RepoError("На странице нет элементов, которые ищет скрипт: " + ", ".join(missing))


def manage_restart_command() -> str | None:
    command = os.getenv("MANAGE_RESTART_COMMAND", "").strip()
    if command:
        return command
    if shutil.which("systemctl") and subprocess.run(
        ["systemctl", "cat", "movarex-manage.service"],
        capture_output=True,
        check=False,
    ).returncode == 0:
        return None
    script = ROOT / "scripts" / "restart_manage.sh"
    if script.exists():
        return f"bash {script}"
    return None


def schedule_manage_restart() -> str:
    command = manage_restart_command()
    if not command:
        return "Новый код чата правок заработает после перезапуска movarex-manage."
    subprocess.Popen(
        ["bash", "-lc", f"sleep 3; {command}"],
        cwd=ROOT,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return "Чат правок перезапустится через несколько секунд, чтобы подхватить новый код."


def verify_edit(files: list[str]) -> list[str]:
    base = chat_base_url()
    checked: list[str] = ["консультант отвечает"]
    static_changed = any(path.startswith("static/") for path in files)
    consultant_static = any(
        path in {"static/index.html", "static/app.js", "static/styles.css"} for path in files
    )
    manage_static = any(path in {"static/manage.html", "static/manage.js", "static/styles.css"} for path in files)
    main_changed = "app/main.py" in files

    compile_python_files(files)
    if any(path.endswith(".py") for path in files):
        checked.append("новый Python-код компилируется")

    check_consultant_sources(files)
    if any(
        path.startswith("knowledge/") or path in {"app/main.py", "app/prompt.py", "app/knowledge.py"}
        for path in files
    ):
        checked.append("база знаний и правила ответа читаются")

    if static_changed or main_changed:
        page = fetch_text(f"{base}/")
        checked.append("страница открывается")
        if consultant_static or main_changed:
            assert_served_file(f"{base}/", ROOT / "static" / "index.html", "Страница консультанта")
            checked.append("страница совпадает с файлом")

    if consultant_static:
        page = fetch_text(f"{base}/")
        script_url = versioned_asset(page, "app.js")
        styles_url = versioned_asset(page, "styles.css")
        if not script_url or not styles_url:
            raise RepoError("В index.html нет версии для app.js или styles.css.")
        script = normalize_page_text(fetch_text(f"{base}{script_url}"))
        styles = normalize_page_text(fetch_text(f"{base}{styles_url}"))
        if script != normalize_page_text((ROOT / "static" / "app.js").read_text(encoding="utf-8")):
            raise RepoError("Отданный app.js не совпадает с файлом на диске.")
        if styles != normalize_page_text((ROOT / "static" / "styles.css").read_text(encoding="utf-8")):
            raise RepoError("Отданный styles.css не совпадает с файлом на диске.")
        check_page_ids(page, script)
        checked.append("новые файлы страницы отдаются")

    if main_changed:
        main_text = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
        if "/api/history" in main_text:
            history = httpx2.get(f"{base}/api/history", timeout=5, trust_env=False)
            if history.status_code != 200:
                raise RepoError(f"/api/history не ответил: HTTP {history.status_code}")
            payload = history.json()
            if not isinstance(payload.get("messages"), list):
                raise RepoError("/api/history вернул неожиданный ответ.")
            chats = httpx2.get(f"{base}/api/chats", timeout=5, trust_env=False)
            if chats.status_code != 200:
                raise RepoError(f"/api/chats не ответил: HTTP {chats.status_code}")
            chats_payload = chats.json()
            if not isinstance(chats_payload.get("chats"), list):
                raise RepoError("/api/chats вернул неожиданный ответ.")
            checked.append("/api/history отвечает")
            checked.append("список чатов открывается")

    if manage_static:
        manage_base = manage_base_url()
        manage_page = fetch_text(f"{manage_base}/")
        assert_served_file(f"{manage_base}/", ROOT / "static" / "manage.html", "Страница чата правок")
        script_url = versioned_asset(manage_page, "manage.js") or "/static/manage.js"
        manage_script = normalize_page_text(fetch_text(f"{manage_base}{script_url}"))
        if manage_script != normalize_page_text((ROOT / "static" / "manage.js").read_text(encoding="utf-8")):
            raise RepoError("Отданный manage.js не совпадает с файлом на диске.")
        check_page_ids(manage_page, manage_script)
        checked.append("страница чата правок совпадает с файлами")

    return checked
