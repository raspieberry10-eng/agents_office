# Agentic Office

A virtual company of **33 AI agents**. You are the Owner: you give one goal, the agents plan it by department, and you receive one report. Nothing is created without your approval.

*Status as of 28 December 2026: working prototype.*

## 1. The team

**6 executive agents**

| Agent | Role |
|---|---|
| CEO | Gives tasks to the department heads and writes the final report |
| COO | Operations and delivery |
| CFO | Budget and finance |
| CSO | Strategy, market and competitors |
| CTO | Technology, testing and security |
| CMO | Marketing and launch |

**27 specialist agents**

| Department | Specialists |
|---|---|
| Operations (5) | Office Manager, Project Manager, Task Coordinator, Executive Assistant, Workflow Automation Agent |
| Finance (5) | Bookkeeper, Financial Analyst, Accounts Payable Agent, Accounts Receivable Agent, Budget Analyst |
| Strategy (5) | Market Research Agent, Business Analyst, Competitor Analysis Agent, Strategic Planning Agent, Business Intelligence Agent |
| Technology (6) | Software Architect, Developer Agent, QA Testing Agent, DevOps Agent, Database Agent, Security Engineer Agent |
| Marketing (6) | Content Writer Agent, SEO Specialist Agent, Social Media Agent, Marketing Research Agent, Advertising Agent, Brand Manager Agent |

## 2. How it works

1. The Owner writes a goal.
2. The CEO gives one task to each of the 5 department heads.
3. The departments work at the same time. Inside a department, specialists work one by one.
4. Each head checks the specialists' notes and can send one back to be redone.
5. Heads can ask other departments a question (up to 3 per run).
6. The CEO writes the final report and lists what is needed from the Owner.
7. The Owner approves or rejects actions.
8. Everything is recorded in the history and activity log.

## 3. Features

| Feature | What it does |
|---|---|
| Task tracking | Each task has a status: pending, assigned, in progress, under review, revision, completed or failed |
| Manager review | A head can return weak work once |
| Department messages | Only department heads can message each other |
| Owner approval | A tool runs only after approval, and only for its assigned agent |
| History | Past runs and an activity log |
| Model switching | If one AI model reaches its limit, the next one takes over |

## 4. The file the agents create

After one approval, the office creates **one file**, `office-results.md`:

| Section | Written by |
|---|---|
| CEO report | CEO |
| Project plan | Project Manager |
| Budget | Budget Analyst |
| Starter web page (HTML code) | Developer Agent |
| Launch post | Content Writer Agent |

It is a draft and should be checked by a person before use.

## 5. Technology

- **Python** and **LangChain** for the agents and workflow
- **Groq** free AI models: `gpt-oss-120b`, `gpt-oss-20b`, `qwen3.8-27b`, `gpt-oss-safeguard-20b`
- **SQLite** database
- **HTML, CSS, JavaScript** dashboard
- **Vercel** hosting: https://agentsoffice-three.vercel.app (history is temporary there)

## 6. Current limits

- The free AI plan limits the number of requests each day, and a run takes a few minutes.
- The agents do not check real market data. Where information is missing they are told to write "needs input".
- The tools only create files. They do not run code, send messages or spend money.
- Goals are sent to an outside AI service, so do not enter confidential information.
- The newest features were tested with a stand-in model and a few real requests. A full real run is still pending.

## 7. Still to build

- Stronger security (there is a simple Owner login, switched on by a password)
- A permanent hosted database
- Emergency stop
- Tools that act outside the app
- FastAPI and LangGraph, as proposed in the original blueprint
