# Agentic Office

A small virtual company of AI agents built with LangChain: an Owner gives a goal, the CEO plans a task for each of five department heads (COO, CFO, CSO, CTO, CMO), the heads work in parallel, and the CEO reports back.

## Run

```powershell
pip install -r requirements.txt
$env:GROQ_API_KEY = "your-key"        # free key from console.groq.com
$env:PYTHONIOENCODING = "utf-8"
python main.py
```

Open http://localhost:8000. One run makes 34 model requests. To stay inside Groq's free tokens-per-minute limit they are paced at 8 a minute (`OFFICE_REQUESTS_PER_MINUTE`), so a run takes about 4 minutes.

## Layout

```
main.py                 entry point
office/
  config.py             model, port, the five heads, shared rules
  agents.py             make_agent(role): prompt | model | parser
  workflow.py           build_office(): the LangChain chain
  server.py             web server (/api/config, /api/run)
  static/               index.html, style.css, app.js (the animated dashboard)
examples/demo.py        the original 12-line terminal demo
```

## Login

Set `OFFICE_PASSWORD` to require a sign-in (user name `owner`, or set `OFFICE_USER`). Without it the app is open.

## Flow

The office is one LangChain chain in `office/workflow.py`:
CEO plans -> five departments in parallel (specialists, then the head reviews and may send one note back)
-> heads ask each other up to 3 questions -> CEO report -> the Owner approves or rejects actions.

- **Tracking** (`office/db.py`, SQLite): PENDING -> ASSIGNED -> IN_PROGRESS -> UNDER_REVIEW / REVISION -> COMPLETED, FAILED.
- **Tools** (`office/tools.py`): after one approval, four agents write one file (`office-results.md`). Nothing is executed or sent.
- **History**: runs and an activity log. Stored in `data/office.db`; on Vercel in `/tmp`, so it is temporary there.

33 agent roles from the blueprint: CEO, 5 department heads and 27 specialists (listed in `office/config.py`).

## Not built yet

A permanent hosted database, emergency stop, tools that act outside the app.
