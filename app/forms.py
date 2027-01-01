"""Утилиты для работы с формами в ответах модели."""
import re


def split_options(raw: str) -> list[str]:
    options: list[str] = []
    current: list[str] = []
    depth = 0
    for char in raw:
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        if char == "," and depth == 0:
            option = "".join(current).strip()
            if option:
                options.append(option)
            current = []
            continue
        current.append(char)
    option = "".join(current).strip()
    if option:
        options.append(option)
    return options


def parse_form(text: str) -> dict | None:
    """Извлекает форму из ответа модели в формате ```FORM...```."""
    match = re.search(r'```FORM\s*\n(.*?)\n```', text, re.DOTALL)
    if not match:
        return None
    
    form_text = match.group(1)
    lines = [line.strip() for line in form_text.split('\n') if line.strip()]
    
    form = {"title": "", "description": "", "fields": []}
    current_field = None
    
    for line in lines:
        if line.startswith('title:'):
            form["title"] = line[6:].strip()
        elif line.startswith('description:'):
            form["description"] = line[12:].strip()
        elif line.startswith('fields:'):
            continue
        elif line.startswith('- name:'):
            if current_field:
                form["fields"].append(current_field)
            current_field = {"name": line[7:].strip()}
        elif current_field and line.startswith('label:'):
            current_field["label"] = line[6:].strip()
        elif current_field and line.startswith('type:'):
            current_field["type"] = line[5:].strip()
        elif current_field and line.startswith('required:'):
            current_field["required"] = line[9:].strip().lower() == "true"
        elif current_field and line.startswith('options:'):
            options_str = line[8:].strip()
            if options_str.startswith("[") and options_str.endswith("]"):
                options_str = options_str[1:-1]
                current_field["options"] = split_options(options_str)
    
    if current_field:
        form["fields"].append(current_field)
    
    return form if form["fields"] else None


def extract_text_without_form(text: str) -> str:
    """Удаляет блок ```FORM...``` из текста."""
    return re.sub(r'```FORM\s*\n.*?\n```', '', text, flags=re.DOTALL).strip()
