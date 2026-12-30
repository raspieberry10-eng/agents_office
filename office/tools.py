"""The tools that produce real files. They run only after the Owner approves.

Four agents each write one section of a single Markdown file, and each may write only its own section.
The Developer agent can also build a full project of several pages (see project.py).
"""
import os
import re
from pathlib import Path

from . import errors, project
from .agents import make_agent
from .config import SPECIALISTS

FILE = "office-results.md"
TOOL = "results_file"
PROJECT = "project"
OWN = "project_backend"
TOOLS = (TOOL, PROJECT, OWN)
# Vercel can only write to /tmp
SITES = Path("/tmp/sites") if os.getenv("VERCEL") else Path(__file__).parent.parent / "sites"

# section -> (the only agent allowed to write it, title, instructions)
SECTIONS = {
    "project_plan": ("PM", "Project plan",
                     "Write a short project plan: phases, milestones, owners and risks. Use ### for sub-headings."),
    "budget_sheet": ("BUDGET", "Budget",
                     "Reply ONLY with a Markdown table: Item | Category | Estimated amount | Notes. At most 12 rows."),
    "starter_page": ("DEV", "Starter web page",
                     "Reply ONLY with one small, self-contained HTML page (under 60 lines, no external links) "
                     "as a first mock-up of this product."),
    "launch_post": ("WRITER", "Launch post", "Write one short launch announcement, without a main heading."),
}


def check_permission(agent_id, section):
    """Enforced by the server: a prompt alone is not a security boundary."""
    if section not in SECTIONS or SECTIONS[section][0] != agent_id:
        raise PermissionError(f"{agent_id} is not allowed to write {section}")


def proposals():
    """What the Owner can approve. Online, a full project is kept in GitHub and Vercel, so both tokens are needed."""
    writers = ", ".join(SPECIALISTS[aid][0] for aid, _, _ in SECTIONS.values())
    found = [{"tool": TOOL, "title": "Project plan, budget, web page and launch post", "file": FILE, "agent": writers},
            {"tool": PROJECT, "title": "Build a full project: several pages, GitHub repo and Vercel deploy",
             "file": "4 pages", "agent": SPECIALISTS["DEV"][0]},
            {"tool": OWN, "title": "Build a project with its own backend: database, APIs, admin panel, GitHub and Vercel",
             "file": "full stack", "agent": SPECIALISTS["DEV"][0]}]
    if os.getenv("VERCEL") and not (os.getenv("GITHUB_TOKEN") and os.getenv("VERCEL_TOKEN")):
        return found[:1]
    return found


def write_section(section, goal, report):
    aid, title, how = SECTIONS[section]
    check_permission(aid, section)
    name, _, job = SPECIALISTS[aid]
    text = make_agent(f"{name} (your job: {job})", how).invoke(
        {"task": f"Goal: {goal}\nCompany report:\n{report}"})
    text = re.sub(r"^```\w*\s*\n|\n```\s*$", "", text.strip())  # drop code fences
    if section == "starter_page":
        text = f"```html\n{text}\n```"
    return f"## {title}\n\n*Written by the {name}*\n\n{text}"


def coders():
    """The Developer agent, and the QA agent that checks its work."""
    developer = make_agent(SPECIALISTS["DEV"][0], "Write exactly the one file you are asked for, complete, "
                           "with no explanation. " + project.BRIEF, coding=True, fast=bool(os.getenv("VERCEL")))
    return developer, make_agent(SPECIALISTS["QA"][0], "Answer in one or two short sentences.")


def build_project(goal, report, run_id, say, own=False, team=""):
    developer, reviewer = coders()
    # Vercel stops a request after 300 seconds: leave time for the database, GitHub and the deploy
    limit = 200 if os.getenv("VERCEL") else None
    planner = make_agent(SPECIALISTS["DEV"][0], "Reply with exactly the JSON you are asked for, nothing else.",
                         coding=True, fast=True)
    return project.build(developer, reviewer, goal, report, run_id, SITES, say, limit, own, team, planner)


def run_tool(tool, goal, report, run_id=0, say=project.quiet, team=""):
    if tool == PROJECT:
        return build_project(goal, report, run_id, say, team=team)
    if tool == OWN:
        return build_project(goal, report, run_id, say, own=True, team=team)
    if tool != TOOL:
        raise ValueError("unknown tool")
    parts = [f"# {goal}", f"## CEO report\n\n{report}"]
    for section, (aid, title, _) in SECTIONS.items():
        say(f"{SPECIALISTS[aid][0]} is writing: {title}...")
        for attempt in range(1, 4):
            try:
                parts.append(write_section(section, goal, report))
                break
            except Exception as e:
                errors.record(f"section {title} (attempt {attempt})", e)
                if errors.fatal(e) or attempt == 3:  # finish the file anyway
                    parts.append(f"## {title}\n\nThis section could not be written: {str(e)[:150]}")
                    say(f"{title} could not be written, carrying on with the rest.")
                    break
                say(f"Error ({str(e)[:100]}). {SPECIALISTS[aid][0]} is trying again...")
        say(f"Done: {title}", parts[-1])
    return {"file": FILE, "content": "\n\n".join(parts) + "\n"}
