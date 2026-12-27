from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge" / "longevity-combo"


def load_knowledge() -> str:
    if not KNOWLEDGE_DIR.exists():
        raise FileNotFoundError(f"Knowledge base not found: {KNOWLEDGE_DIR}")

    parts: list[str] = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        if text:
            parts.append(f"## Файл: {path.name}\n\n{text}")
    if not parts:
        raise FileNotFoundError(f"Knowledge base is empty: {KNOWLEDGE_DIR}")
    return "\n\n".join(parts)
