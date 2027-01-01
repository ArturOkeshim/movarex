# MOVAREX chat

This repository is the Longevity Combo consultant and its edit chat.

## What to edit

- `static/index.html`, `static/app.js`, `static/styles.css` — customer chat page
- `app/main.py`, `app/prompt.py`, `app/forms.py`, `app/knowledge.py`, `app/revision.py` — customer chat backend
- `knowledge/longevity-combo/` — knowledge base used in the customer prompt
- `app/manage.py`, `app/coder_agent.py`, `app/repo.py`, `app/manage_store.py`, `static/manage.html`, `static/manage.js` — edit chat
- `AGENTS.md` — this project map
- `.gitignore`, `.env.example`, `DEPLOY.md`, `deploy/` — related files that must stay in sync with a change

## Current structure

- The consultant keeps several chats in `chat_history.json`. The left list switches chats. `Новый чат` opens another chat and does not erase the old ones.
- The consultant page uses `/api/chats`, `/api/history`, `/api/chat`, and `/api/revision`.
- If a program needs personal data, the model can return a `FORM` block. The page shows it as a card in the chat.
- A select with 4 or fewer options is shown as checkboxes. More than 4 options stay a dropdown. Every question also has `Другое` with a free-text answer.
- The consultant and edit chat use a light modern layout: left chat list, rounded composer, short progress log.
- Both pages poll `/api/revision`. If watched static files changed and the page is idle, the browser reloads.
- Edit-chat history, sessions, and jobs live in `data/`. The progress log shows the last 5 steps.

## Rules

- Reply to the owner in Russian, short and concrete.
- Change what the owner asked for, and also the related files needed to make that change complete.
- Do not read, print, or edit `.env`.
- Do not commit, push, revert, or restart services. The edit chat does that after you finish.
- After Python, prompt, or knowledge changes, the customer chat is restarted by the edit chat.
- After the edit chat changes its own Python files, it restarts itself after the answer is saved.
- Edit-chat history and job status live in `data/` and must stay gitignored.
- Keep the customer bot grounded in the knowledge files. Do not invent device programs.
- On the server, git must stay writable by the `movarex` service user. Do not change `.git` ownership.

## A change is complete only when

- A new history, log, cache, or data file is added to `.gitignore`.
- After `static/app.js`, `static/manage.js`, or `static/styles.css` changes, the version query in `static/index.html` or `static/manage.html` is updated so the browser does not keep the old file.
- A new setting is documented in `.env.example` and `DEPLOY.md`.
- A service start change is reflected in `deploy/` and `DEPLOY.md`.
- If the change adds or alters a lasting part of the consultant, the page, the knowledge base, or the edit chat, `AGENTS.md` is updated so the next edit sees the current structure.
- `git status` does not leave chat history, cache, or secrets among the files to commit.
