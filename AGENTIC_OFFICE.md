# Agentic Office: Project Report

*29 December 2026*

## Summary

Agentic Office is a virtual company of **34 AI agents**. The Owner gives one goal, the agents plan it by department, and the Owner receives one report. After the Owner's approval it can create a results file, and build and publish a simple website that collects orders.

**Stage:** working prototype. It is not yet ready for real users.

## The team

| Group | Agents |
|---|---|
| Executives (6) | CEO, COO, CFO, CSO, CTO, CMO |
| Operations (5) | Office Manager, Project Manager, Task Coordinator, Executive Assistant, Workflow Automation |
| Finance (5) | Bookkeeper, Financial Analyst, Accounts Payable, Accounts Receivable, Budget Analyst |
| Strategy (5) | Market Research, Business Analyst, Competitor Analysis, Strategic Planning, Business Intelligence |
| Technology (6) | Software Architect, Developer, QA Testing, DevOps, Database, Security Engineer |
| Marketing (6) | Content Writer, SEO Specialist, Social Media, Marketing Research, Advertising, Brand Manager |

## How it works

1. The Owner writes a goal.
2. The CEO gives one task to each of the five department heads.
3. Departments work at the same time. Specialists in a department work one after another.
4. Each head reviews the work and can send one piece back.
5. Heads can ask other departments questions (up to 3 per run).
6. The CEO writes the final report and lists the information still needed.
7. The Owner approves or rejects each action.

## What it produces

| Output | Content |
|---|---|
| CEO report | One point per department, plus what is needed from the Owner |
| Results file (after approval) | Report, project plan, budget table, starter web page, launch post |
| Website (after approval) | One-page site with an order form, automatic checks, a public link, and orders saved in a database |

## Features

- Task status tracking and manager review
- Messages between departments
- Owner approval before anything is created
- Login, history and activity log
- Automatic switching to another AI model when one reaches its limit

## Technology

| Part | Used |
|---|---|
| Agents and workflow | Python, LangChain |
| AI models | Groq (4 free models), OpenRouter (6 free backup models) |
| Database | SQLite, with Convex for lasting history and website orders |
| Screen | HTML, CSS, JavaScript |
| Hosting | Office app on Vercel; built websites on Convex |

## Testing so far

- One full run with all agents completed without errors (about 5 minutes).
- One website was built and published; a browser test filled its form and the entry was saved.

## Where it runs

- **Laptop:** the newest version, with all features.
- **Online:** https://agentsoffice-three.vercel.app has the latest code. Website publishing, saved orders and lasting history start once the database settings are added in Vercel.

## Limits

- Free AI plans limit how many runs are possible each day.
- Agents do not research live market data. Missing facts are marked "needs input".
- Websites are one page with a form, not full applications.
- The tools do not send emails, take payments or post on social media.
- One Owner account only.
- Goals are sent to outside AI services, so confidential information should not be entered.
- AI output can be wrong and should be checked by a person.

## Next steps

| Step | Needs |
|---|---|
| Switch on publishing and lasting history online | Database settings in Vercel |
| Stronger coding agent that builds full applications | Paid AI budget |
| Live web research | A search service (free plans exist) |
| Email and other real tools | Service accounts |
| Multiple users and permissions | Development time |
| Reliable daily use | Paid AI plan and a server |
