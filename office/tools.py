"""The tool that produces a real file. It runs only after the Owner approves.

Four agents each write one section of a single Markdown file, and each may write only its own section.
Nothing here runs code, sends messages or spends money.
"""
import re

from .agents import make_agent
from .config import SPECIALISTS

FILE = "office-results.md"
TOOL = "results_file"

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
    return [{"tool": TOOL, "title": "Project plan, budget, web page and launch post", "file": FILE, "agent": writers}]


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


def run_tool(tool, goal, report):
    if tool != TOOL:
        raise ValueError("unknown tool")
    parts = [f"# {goal}", f"## CEO report\n\n{report}"]
    parts += [write_section(section, goal, report) for section in SECTIONS]
    return {"file": FILE, "content": "\n\n".join(parts) + "\n"}
