import os
from pathlib import Path

import httpx2
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai_harness.coder import Coder
from pydantic_ai_harness.permissions import PermissionRule, Permissions

from app.proxy import proxy_url

ROOT = Path(__file__).resolve().parent.parent

CODER_INSTRUCTIONS = """
You edit the MOVAREX project for a non-technical owner.
Read the relevant files, make the requested change, and answer in Russian.
Do not commit, push, revert, or restart services.
Do not read or edit .env.
""".strip()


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
        ],
    )


def run_coder(message: str, history: list[ModelMessage]) -> tuple[str, list[ModelMessage]]:
    agent = build_agent()
    prompt = (
        "Владелец проекта написал:\n"
        f"{message}\n\n"
        "Если это просьба изменить программу, внеси правку. "
        "Если это вопрос, ответь по текущему коду. "
        "В конце коротко напиши по-русски, что сделано."
    )
    result = agent.run_sync(prompt, message_history=history or None)
    answer = str(result.output).strip() or "Правка закончена."
    return answer, list(result.all_messages())
