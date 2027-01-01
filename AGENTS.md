# MOVAREX chat

This repository is the Longevity Combo consultant and its edit chat.

## What to edit

- `static/` — customer chat page
- `app/main.py`, `app/prompt.py`, `app/knowledge.py` — customer chat backend
- `knowledge/longevity-combo/` — knowledge base used in the customer prompt
- `app/manage.py`, `app/coder_agent.py`, `app/repo.py`, `app/manage_store.py`, `static/manage.html`, `static/manage.js` — edit chat
- `.gitignore`, `.env.example`, `DEPLOY.md`, `deploy/` — related files that must stay in sync with a change

## Rules

- Reply to the owner in Russian, short and concrete.
- Change what the owner asked for, and also the related files needed to make that change complete.
- Do not read, print, or edit `.env`.
- Do not commit, push, revert, or restart services. The edit chat does that after you finish.
- After Python, prompt, or knowledge changes, the customer chat is restarted by the edit chat.
- After the edit chat changes its own Python files, it restarts itself after the answer is saved.
- Edit-chat history and job status live in `data/` and must stay gitignored.
- Keep the customer bot grounded in the knowledge files. Do not invent device programs.

## A change is complete only when

- A new history, log, cache, or data file is added to `.gitignore`.
- After `static/app.js`, `static/manage.js`, or `static/styles.css` changes, the version query in `static/index.html` or `static/manage.html` is updated so the browser does not keep the old file.
- A new setting is documented in `.env.example` and `DEPLOY.md`.
- A service start change is reflected in `deploy/` and `DEPLOY.md`.
- `git status` does not leave chat history, cache, or secrets among the files to commit.
