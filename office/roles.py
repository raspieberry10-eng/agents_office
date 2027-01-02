"""Each agent's job file (office/roles/<ID>.md): its profile, duties and output. The agent reads it before it works.

A file of the same name kept on the MCP memory server (see upload) is used instead of the one here.
Write the files again with: python -m office.roles
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import errors, mcp
from .config import DELIVERABLES, HEADS, SPECIALISTS

FOLDER = Path(__file__).parent / "roles"
TAG = "agentic-office-role"
LIMIT = 6000  # characters an agent reads: the free models take little text

CEO = ("Chief Executive Officer", "Owner", "turning the Owner's goal into tasks and reporting the result",
       "one task for each department and the final report to the Owner")


def agents():
    """{id: (name, reports to, job, output)}"""
    out = {"CEO": CEO}
    for head, role in HEADS.items():
        out[head] = (role, "CEO", "leading the department and checking its specialists' work",
                     "the department's answer to the CEO")
    for sid, (name, head, job) in SPECIALISTS.items():
        out[sid] = (name, head, job, DELIVERABLES.get(sid, "the Marketing Plan"))
    return out


def files():
    """{id: text of its job file}, the memory server's copy first."""
    found = {path.stem: path.read_text(encoding="utf-8") for path in FOLDER.glob("*.md")}
    if mcp.enabled():
        try:
            for m in json.loads(mcp.call("list_memories", {"tag": TAG}))["memories"]:
                agent = m["memory_key"][len(TAG) + 1:]
                if agent in found and str(m["content"]).strip():
                    found[agent] = str(m["content"])
        except Exception as e:  # the files here are enough
            errors.record("reading the job files", e)
    return found


def note(found, agent):
    """The job file as part of an agent's instructions."""
    return f"\nYour job file, follow it:\n{found[agent][:LIMIT]}\n" if agent in found else ""


OUTPUT = FOLDER.parent.parent / "outputs"


def save_output(run_id, agent, goal, result):
    """Each agent's work as its own .md file: outputs/run-<number>/<agent>.md. Not online: nothing is kept there."""
    if os.getenv("VERCEL") or agent not in agents():
        return
    name, _, job, output = agents()[agent]
    try:
        folder = OUTPUT / f"run-{int(run_id)}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-") + ".md")).write_text(
            f"# {name}\n\n**Goal:** {goal}\n**Responsibility:** {job}\n**Delivers:** {output}\n\n{result}\n",
            encoding="utf-8")
    except OSError as e:  # the run never stops for a file
        errors.record(f"saving the work of {agent}", e)


def put(agent, text):
    """The Owner's own job file for one agent: kept on the memory server, and in the project on a laptop."""
    text = str(text).replace("\r\n", "\n").strip()
    if agent not in agents():
        raise ValueError("unknown agent")
    if not text or len(text) > LIMIT:
        raise ValueError(f"the file must hold text, at most {LIMIT} characters")
    if mcp.enabled():
        mcp.call("create_memory", {"key": f"{TAG}-{agent}", "content": text, "tag": TAG})
    elif os.getenv("VERCEL"):
        raise ValueError("the memory server is not connected, so the file cannot be kept online")
    if not os.getenv("VERCEL"):
        (FOLDER / f"{agent}.md").write_text(text + "\n", encoding="utf-8")


def upload():
    """Put every job file on the MCP memory server, where it can be edited."""
    for path in sorted(FOLDER.glob("*.md")):
        mcp.call("create_memory", {"key": f"{TAG}-{path.stem}", "content": path.read_text(encoding="utf-8"), "tag": TAG})
        print("uploaded", path.stem)


def write_all():
    from .agents import claude
    writer = claude("You write job files for AI agents that work as employees. Markdown only, no code fence.")

    def one(item):
        agent, (name, boss, job, output) = item
        text = writer.invoke({"task":
            f"Write the job file of the AI agent '{name}' (reports to: {boss}). Its work: {job}. It hands over: {output}.\n"
            "It is an office that plans and builds websites and small software projects for an Owner. The agent only "
            "reads text and writes text: it cannot post, pay, send, browse or sign in anywhere.\n"
            "Use exactly these headings: # " + name + ", ## Job profile (purpose and the experience level it works at), "
            "## Responsibilities, ## Duties for every goal, ## Inputs, ## Output, ## Quality checks, ## Never.\n"
            "Short bullets, 220 words at most in all. No invented company names, numbers or dates."}).strip()
        (FOLDER / f"{agent}.md").write_text(text + "\n", encoding="utf-8")
        print(agent, len(text))

    with ThreadPoolExecutor(6) as team:
        list(team.map(one, agents().items()))


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    write_all()
