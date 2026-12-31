# CLAUDE.md

Late Check-in is a night desk for twelve invented holiday homes. A guest writes at 2 a.m. that the door code doesn't work; an AI agent
reads it, looks things up, and answers, or wakes the person on duty. The AI reads and writes, code decides. The agent runs on GitHub
against a real Redis, Milvus, n8n and Nginx, and in the visitor's browser, where it plays back the recorded answers of a real
model. It is an independent, open-source showcase project. Status, decisions and what is next: `TASKS.md`. Keep it up to date as you
work.

## Hard rules

- **An exam is locked, and it runs once.** There were three. Each fingerprint (`exam/exam*.sha256`) was committed before the version of the
  agent that sat it, and each result was committed as it came out. The third one was the last. From now on, nothing in `nightdesk/` that
  changes answers may change without saying so on the page. The recordings fit only the prompts and forms that they were made with.
- **The grader shares no code with the agent**, and no AI grades anything.
- Every number the page or the README publishes comes from a real run, with its date and where it ran. Never invent, round up or
  hand-edit a result.
- What code can decide, the AI doesn't: who may have a code, whether somebody can stay longer, whether Farah is woken. The rules are in
  `world/night-rules.md`. If a rule changes, change it there first.
- No real companies or people in code, copy or data. Kelp Lane Homes, Port Otter, the guests and Farah are invented, and the page says so.
  Hostaway, Airtable, n8n and the others are named only as the technology they are. Their stand-ins follow the public documentation; say
  "stand-in" wherever one appears.
- Recordings are labelled as recordings.
- Plain words on the page: the readers are not engineers. Technical detail goes behind "For engineers".
- Keep personal context out of tracked files.
- Pushes to `main` that pass go online by themselves. Ask the owner before a force push, a secret or a spend. Commits use the noreply
  address in this repo's git config.

## Layout

- `world/`: the homes, their house books, the bookings, the town guide and the night rules.
- `exam/`: the conversations, the grader, the plain chatbot, and the program that runs both.
- `nightdesk/`: the agent (LangGraph), its web address (FastAPI) and its worker (Redis).
- `standins/`: Hostaway, Airtable, the door locks and Farah's phone.
- `n8n/`: the three workflows. `deploy/`: everything together in Docker. `recordings/`: what the model answered, by the hash of what it was
  asked.
- `page/`: the demo (Vue). Its data in `page/src/data/` comes from `page/scripts/export.py`; never edit it by hand. `page/scripts/pack.py`
  packs the agent for the browser.
- `tests/night.py`: the whole night on GitHub, with workers that are killed.

## Environment (Windows dev machine)

- Python 3.14 with uv (`uv sync --all-extras`), Node 26. No Docker: what needs it runs on GitHub.
- The model is gpt-oss-20b in llama.cpp on the graphics card, which other programs share. Say so before a long run, and never close them.
- Before finishing: `ruff check .`, `ruff format --check .`, `mypy`, `pytest`, `python page/scripts/export.py --check`, and in `page/`
  `npm run check`. LF line endings.
