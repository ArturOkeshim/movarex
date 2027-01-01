import json
import os
from collections.abc import Callable
from pathlib import Path

import httpx2
from pydantic_ai import Agent, RunContext
from pydantic_ai.capabilities import HandleDeferredToolCalls
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    ModelMessage,
    PartStartEvent,
)
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.tools import DeferredToolRequests, DeferredToolResults, ToolDenied
from pydantic_ai_harness.coder import Coder
from pydantic_ai_harness.permissions import PermissionRule, Permissions

from app.proxy import proxy_url

ROOT = Path(__file__).resolve().parent.parent
DENIED_COMMAND = (
    "Команда не выполнена: чат правок не подтверждает сложные или запрещённые команды. "
    "Повтори более простой командой без $, обратных кавычек и нескольких строк."
)

CODER_INSTRUCTIONS = """
You edit the MOVAREX project for a non-technical owner.
Read the relevant files, make the requested change, and answer in Russian.
A change is complete only when related files are updated too:
- add new history, log, cache, or data files to .gitignore;
- after static/app.js, static/manage.js, or static/styles.css changes, bump the version query in static/index.html or static/manage.html;
- document a new setting in .env.example and DEPLOY.md;
- reflect a service start change in deploy/ and DEPLOY.md;
- if the change adds or alters a lasting part of the consultant, the page, the knowledge base, or the edit chat, update AGENTS.md so the next edit sees the current structure.
Before finishing, check git status and do not leave chat history, cache, or secrets among the changed files.
Runtime files of the edit chat live in data/ and are already gitignored.
Do not commit, push, revert, or restart services.
Do not read or edit .env.
Use simple shell commands: no `$`, backticks, or multiline scripts.
If a command is refused, retry with a simpler command.
""".strip()


def deny_deferred_calls(_ctx: RunContext, requests: DeferredToolRequests) -> DeferredToolResults:
    return DeferredToolResults(
        approvals={call.tool_call_id: ToolDenied(DENIED_COMMAND) for call in requests.approvals},
        calls={call.tool_call_id: DENIED_COMMAND for call in requests.calls},
    )


def build_agent() -> Agent:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Не задан OPENROUTER_API_KEY.")

    model_name = os.getenv("CODER_MODEL", "openrouter:anthropic/claude-sonnet-4.5").strip()
    model_name = model_name.removeprefix("openrouter:")
    proxy = proxy_url()
    if proxy:
        os.environ.setdefault("HTTPS_PROXY", proxy)
        os.environ.setdefault("HTTP_PROXY", proxy)
        http_client = httpx2.AsyncClient(proxy=proxy, timeout=180.0)
        provider = OpenRouterProvider(api_key=api_key, http_client=http_client)
    else:
        provider = OpenRouterProvider(api_key=api_key)

    model = OpenRouterModel(model_name, provider=provider)
    return Agent(
        model,
        capabilities=[
            Coder(
                working_dir=ROOT,
                instructions=CODER_INSTRUCTIONS,
                autonomy="high",
                sub_agents=False,
            ),
            Permissions(
                "full",
                rules=[
                    PermissionRule("deny", command="git commit", reason="Коммит делает чат правок."),
                    PermissionRule("deny", command="git push", reason="Пуш делает чат правок."),
                    PermissionRule("deny", command="git reset", reason="Откат делает чат правок."),
                    PermissionRule("deny", command="git revert", reason="Откат делает чат правок."),
                    PermissionRule("deny", command="systemctl", reason="Перезапуск делает чат правок."),
                ],
            ),
            HandleDeferredToolCalls(handler=deny_deferred_calls),
        ],
    )


def tool_args(raw: object) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


def short_text(value: object, limit: int = 80) -> str:
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def describe_tool_call(tool_name: str, args: dict) -> str:
    path = short_text(args.get("path") or args.get("file_path") or "")
    if tool_name == "read_file":
        return f"Читает файл {path}" if path else "Читает файл"
    if tool_name == "write_file":
        return f"Записывает файл {path}" if path else "Записывает файл"
    if tool_name == "edit_file":
        return f"Правит файл {path}" if path else "Правит файл"
    if tool_name == "list_files":
        return f"Смотрит список файлов {path}" if path and path != "." else "Смотрит список файлов"
    if tool_name == "grep":
        pattern = short_text(args.get("pattern") or "")
        if pattern and path and path != ".":
            return f"Ищет «{pattern}» в {path}"
        if pattern:
            return f"Ищет «{pattern}»"
        return "Ищет по проекту"
    if tool_name in {"shell", "run_command"}:
        command = short_text(args.get("command") or "")
        return f"Выполняет команду: {command}" if command else "Выполняет команду"
    return f"Делает шаг: {tool_name}"


def describe_event(event: object) -> str | None:
    if isinstance(event, FunctionToolCallEvent):
        if event.args_valid is False:
            return None
        return describe_tool_call(event.part.tool_name, tool_args(event.part.args))
    if isinstance(event, PartStartEvent) and getattr(event.part, "part_kind", "") == "thinking":
        return "Агент думает"
    return None


def run_coder(
    message: str,
    history: list[ModelMessage],
    on_progress: Callable[[str], None] | None = None,
) -> tuple[str, list[ModelMessage]]:
    agent = build_agent()
    prompt = (
        "Владелец проекта написал:\n"
        f"{message}\n\n"
        "Если это просьба изменить программу, внеси правку и обнови связанные файлы: "
        ".gitignore, версию статики в index.html, .env.example, DEPLOY.md, deploy/ или AGENTS.md, если это нужно. "
        "Если это вопрос, ответь по текущему коду. "
        "В конце коротко напиши по-русски, что сделано."
    )

    async def handle_events(_ctx: RunContext, events) -> None:
        async for event in events:
            line = describe_event(event)
            if line and on_progress:
                on_progress(line)

    result = agent.run_sync(
        prompt,
        message_history=history or None,
        event_stream_handler=handle_events if on_progress else None,
    )
    answer = str(result.output).strip() or "Правка закончена."
    return answer, list(result.all_messages())
