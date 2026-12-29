"""The tools that produce real files. They run only after the Owner approves.

Four agents each write one section of a single Markdown file, and each may write only its own section.
The Developer agent can also write a one-page website, saved as sites/run-<id>/index.html. When Convex is
set up, the approved page is also published online and its forms are saved in the database (see site.py).
"""
import os
import re
from pathlib import Path

from . import cloud, project, site
from .agents import make_agent
from .config import SPECIALISTS

FILE = "office-results.md"
TOOL = "results_file"
WEBSITE = "website"
PROJECT = "project"
TOOLS = (TOOL, WEBSITE, PROJECT)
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
    writers = ", ".join(SPECIALISTS[aid][0] for aid, _, _ in SECTIONS.values())
    return [{"tool": TOOL, "title": "Project plan, budget, web page and launch post", "file": FILE, "agent": writers},
            {"tool": WEBSITE, "title": "Build the website and publish it online (public link)", "file": "index.html",
             "agent": SPECIALISTS["DEV"][0]},
            {"tool": PROJECT, "title": "Build a full project: several pages, GitHub repo and Vercel deploy",
             "file": "4 pages", "agent": SPECIALISTS["DEV"][0]}]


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


def extract_page(answer):
    """The HTML page inside a model's answer, or None if it is missing or cut off."""
    found = re.search(r"(<!doctype html.*?</html>|<html.*?</html>)", answer, flags=re.S | re.I)
    return found.group(1) if found else None


def build_website(goal, report, run_id):
    name, _, _ = SPECIALISTS["DEV"]
    developer = make_agent(name, (
        "Write a complete, good looking, mobile friendly one-page website for the goal. Put all CSS and "
        "JavaScript inside the file and use no external links or images. Include a header, a section about "
        "what is offered and one order or contact <form> with named fields and a submit button. Do not write "
        "code that sends the form: that is added for you. Never ask for passwords or card details. Reply with "
        "the HTML file only, from <!DOCTYPE html> to </html>."), coding=True)
    task = f"Goal: {goal}\nCompany report:\n{report}"
    page, found = None, ["the page was cut off or missing"]
    for _ in range(3):  # write, check, and send it back with what failed
        answer = extract_page(developer.invoke({"task": task}))
        if answer:
            page, found = answer, site.problems(answer)
            if not found:
                break
        task = (f"Goal: {goal}\nCompany report:\n{report}\nYour last page failed these checks, fix them: "
                f"{'; '.join(found)}")
    if found:
        raise RuntimeError("the website failed its checks (" + "; ".join(found) + "), please approve again")
    folder = SITES / f"run-{int(run_id)}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(page, encoding="utf-8")
    out = {"file": "index.html", "content": page, "folder": str(folder),
           "checks": ["complete page with an order form", "no external files"]}
    if cloud.enabled():
        try:
            out["link"], out["site"], live = site.publish(goal, page, run_id)
            out["checks"] += live
        except Exception as e:  # the file is still there to download
            out["publish_error"] = str(e)[:200]
    return out


def build_project(goal, report, run_id):
    developer = make_agent(SPECIALISTS["DEV"][0], "Write exactly the one file you are asked for, complete, "
                           "with no explanation. " + project.BRIEF, coding=True)
    return project.build(developer, goal, report, run_id, SITES)


def run_tool(tool, goal, report, run_id=0):
    if tool == PROJECT:
        return build_project(goal, report, run_id)
    if tool == WEBSITE:
        return build_website(goal, report, run_id)
    if tool != TOOL:
        raise ValueError("unknown tool")
    parts = [f"# {goal}", f"## CEO report\n\n{report}"]
    parts += [write_section(section, goal, report) for section in SECTIONS]
    return {"file": FILE, "content": "\n\n".join(parts) + "\n"}
