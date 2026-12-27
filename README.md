# MOVAREX: чат-бот Longevity Combo

Простой веб-чат, который отвечает по аппарату Longevity Combo и собирает пошаговую программу занятий.

## Что внутри

- `knowledge/longevity-combo/` — отдельная база знаний по аппарату
- `app/` — сервер чата
- `static/` — веб-страница

## Запуск

1. Создайте виртуальное окружение и установите зависимости:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2. Скопируйте `.env.example` в `.env` и укажите ключ VseGPT:

```env
VSEGPT_API_KEY=ваш_ключ
VSEGPT_BASE_URL=https://api.vsegpt.ru/v1
VSEGPT_MODEL=deepseek/deepseek-chat
```

3. Запустите сервер:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

4. Откройте `http://IP_СЕРВЕРА:8080`.

Модель можно сменить через `VSEGPT_MODEL`, не меняя код.

## Сервер

Пошаговая выкладка в `/opt/movarex`, файлы systemd и nginx: [DEPLOY.md](DEPLOY.md).

Чат на сервере: `http://89.169.2.71:18473`.

## Как обновлять ответы

Правьте файлы в `knowledge/longevity-combo/` и перезапустите сервер. Бот читает эту папку при старте.
