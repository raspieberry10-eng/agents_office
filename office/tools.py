"""The tools that produce real files. They run only after the Owner approves.

Four agents each write one section of a single Markdown file, and each may write only its own section.
The Developer agent can also build a full project of several pages (see project.py).
"""
import os
import re
from pathlib import Path

from . import cloud, errors, project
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


# which kind of project the goal asks for: booking words win, then selling words
BOOKING = re.compile(r"\b(booking|bookings|appointments?|reservations?|reserve|rent|rental)\b|\bbook (a|an|your|the|online)\b", re.I)
SELLING = re.compile(r"\b(shop|shopping|store|grocery|groceries|mart|sell|selling|buy|products?|cart|bakery|delivery|e-?commerce|dukaan)\b", re.I)


def proposals(goal=""):
    """The one thing the Owner approves. The goal decides which kind of project it is."""
    developer = SPECIALISTS["DEV"][0]
    online = os.getenv("VERCEL")
    if online and not (os.getenv("GITHUB_TOKEN") and os.getenv("VERCEL_TOKEN")):  # a project could not be kept
        writers = ", ".join(SPECIALISTS[aid][0] for aid, _, _ in SECTIONS.values())
        return [{"tool": TOOL, "title": "Project plan, budget, web page and launch post", "file": FILE, "agent": writers}]
    shop = bool(SELLING.search(goal)) and not BOOKING.search(goal)
    if shop or not cloud.enabled():  # without the database only a website can be built
        kind, tool = "website and online shop" if cloud.enabled() else "website", PROJECT
    else:
        kind, tool = "website with booking and request forms", OWN
    return [{"tool": tool, "title": f"Build my project: {kind}, backend and database, admin panel, GitHub and Vercel" if cloud.enabled()
             else "Build my project: website, GitHub and Vercel", "file": "live link", "agent": developer}]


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
                           "with no explanation. " + project.BRIEF, coding=True, fast=bool(os.getenv("VERCEL")), lead=True)
    return developer, make_agent(SPECIALISTS["QA"][0], "Answer in one or two short sentences.", coding=True)


def build_project(goal, report, run_id, say, own=False, team=""):
    developer, reviewer = coders()
    # Vercel stops a request after 300 seconds: leave time for the database, GitHub and the deploy
    limit = 200 if os.getenv("VERCEL") else None
    planner = make_agent(SPECIALISTS["DB"][0], "Reply with exactly the JSON you are asked for, nothing else.",
                         coding=True, fast=True)
    devops = make_agent(SPECIALISTS["DEVOPS"][0], "Answer in one short sentence, in simple words.", fast=True)
    return project.build(developer, reviewer, goal, report, run_id, SITES, say, limit, own, team, planner, devops)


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
