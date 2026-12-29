# MOVAREX chat

This repository is the Longevity Combo consultant and its edit chat.

## What to edit

- `static/` — customer chat page
- `app/main.py`, `app/prompt.py`, `app/knowledge.py` — customer chat backend
- `knowledge/longevity-combo/` — knowledge base used in the customer prompt
- `app/manage.py`, `static/manage.html`, `static/manage.js` — edit chat

## Rules

- Reply to the owner in Russian, short and concrete.
- Change only what the owner asked for.
- Do not read, print, or edit `.env`.
- Do not commit, push, revert, or restart services. The edit chat does that after you finish.
- After Python, prompt, or knowledge changes, the customer chat is restarted by the edit chat.
- Keep the customer bot grounded in the knowledge files. Do not invent device programs.
