"""Claude designs each website: its styles and its Home, About and Services pages.

Booking, cart, login and admin code is not written here: it is tested once and shared by every website. A file that
fails a check is sent back to Claude; if it still fails, the website keeps the standard design.
"""
import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor

from . import config, errors
from .agents import claude, remove_thinking
from .react_site import CLAIMS, pages

PAGES = {"src/pages/Home.jsx": "Home", "src/pages/About.jsx": "About", "src/pages/Services.jsx": "Services"}
STYLES = "src/styles.css"
# the class names the shared parts of every website use: the style sheet has to cover them all
CLASSES = ("wrap band tint lead center prose grid card icon price button small light ghost pill actions hero cta "
           "notice side steps faq item open panel narrow note shop line mini stats rows row rowactions cal calhead "
           "day busy bar brand burger active").split()

MORE_TASK = """Goal: {goal}
The website already has Home, About, Services and Contact pages with this text:
{content}

Write 4 more detailed pages that this kind of business really needs (for example a clinic: Our care team, Treatments,
Patient guide, FAQ). Never invent facts, names of people, prices, numbers, addresses, opening hours, reviews, awards or
promises; explain in general, useful terms what a visitor should know. The website cannot take online payments.
Reply with JSON only:
{{"pages": [{{"menu": "one or two words", "title": "..", "lead": "one sentence",
  "sections": [{{"title": "..", "text": "a detailed paragraph", "items": [{{"icon": "one emoji", "title": "..", "text": ".."}}]}}]}}]}}
Give each page 3 sections, and 3 to 6 items in at least two of them."""

SHARED = """The website is a React (Vite) app. These parts already exist and must keep working:
- App.jsx renders: <div class="theme-.. look-.."><header class="bar"><a class="brand">..</a><button class="burger">
  <nav class="(open)"> links (the current one has class "active") and <a class="button small"> </nav></header>
  <main>page</main><footer><strong/><p/><a/></footer></div>
- "../ui.jsx" exports Section({{title, lead, children, tint}}) -> <section class="band (tint)"><div class="wrap">,
  Cards({{items}}) -> .grid > article.card > div.icon, h3, p   and   Faq({{items}}) -> .faq > .item(.open) > button, p
- The booking, shop, login and admin pages use: {classes}, plus label, input, select, textarea.
"""
PAGE_TASK = """Goal: {goal}
{shared}
The text of the website (src/content.json):
{content}

Write src/pages/{name}.jsx: a neat, clean, detailed {name} page designed for this business.
- Start it with: export default function {name}({props})
- Import only from "react", "../ui.jsx" and "../content.json". No images, links to other sites or new libraries.
- Show only text from content.json and plain section headings. Never invent facts, numbers, prices, names,
  reviews, addresses or opening hours.
- {extra}
Reply with the file only."""
EXTRA = {"Home": 'It gets the prop `main`: [path, label] of the booking or shop page, or null. Links are "#/path", '
                 '"#/services", "#/about", "#/contact". Give it several rich sections: a hero, reasons, services, how it '
                 "works, common questions and a closing call to action.",
         "About": "Give it an introduction, the values and a closing section.",
         "Services": 'It gets the prop `main` (as on Home, may be null). Show every service in detail.'}
STYLE_TASK = """Goal: {goal}
{shared}
Here are the pages that were written for this website:
{pages}

Write src/styles.css, the complete style sheet: a neat, clean, modern design with its own colours and spacing that
suit this business. Style every class listed above and every class the pages use. It must look right on a phone
(no sideways scrolling; the .burger shows and nav is hidden unless it has class "open") and have readable contrast.
System fonts only: no @import and no url(). Reply with the file only."""


def enabled():
    return bool(os.getenv("ANTHROPIC_API_KEY") and config.CLAUDE_MODEL)


def _file(answer):
    text = remove_thinking(answer).strip()
    found = re.search(r"```\w*\s*\n(.*?)```", text, re.S)
    return (found.group(1) if found else text).strip() + "\n"


def page_problems(name, code):
    found = []
    if f"export default function {name}" not in code:
        found.append(f"it does not start with export default function {name}")
    for source in re.findall(r"""(?:from|import)\s*\(?\s*["']([^"']+)["']""", code):
        if source not in ("react", "../ui.jsx", "../content.json"):
            found.append(f"it imports {source}, which is not allowed")
    for bad in ("http://", "https://", "dangerouslySetInnerHTML", "fetch(", "eval(", "<script", "<iframe",
                "<img", "localStorage", "document.cookie"):
        if bad in code:
            found.append(f"it uses {bad}, which is not allowed")
    claim = CLAIMS.search(re.sub(r"\{[^{}]*\}|<[^<>]*>", " ", code.split("return", 1)[-1]))
    if claim:
        found.append(f'it states "{claim.group(0)}", a claim nobody has checked')
    return found


def style_problems(code):
    found = [f"there is no style for .{name}" for name in ("bar", "hero", "card", "button", "panel", "band", "grid")
             if not re.search(rf"\.{name}\b", code)]
    if code.count("{") != code.count("}"):
        found.append("the braces do not match: the file may be cut off")
    if "@import" in code or "url(" in code or "<" in code.replace("<=", ""):
        found.append("it uses @import, url() or HTML, which is not allowed")
    return found


def build_error(files, folder):
    """Build the whole website on this computer; returns the error, or "". Skipped where there is no Node (online)."""
    npm, npx = shutil.which("npm"), shutil.which("npx")
    if os.getenv("VERCEL") or not npm or not npx:
        return ""
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8")
    try:
        if not (folder / "node_modules").exists():
            subprocess.run([npm, "install", "--silent"], cwd=folder, capture_output=True, timeout=240, check=True)
        result = subprocess.run([npx, "vite", "build"], cwd=folder, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError) as e:  # the check could not run: Vercel still builds it
        errors.record("checking the design", e)
        return ""
    return "" if result.returncode == 0 else (result.stderr or result.stdout)[-900:]


def _write(agent, name, task, check, say):
    advice = ""
    for attempt in (1, 2, 3):
        code = _file(agent.invoke({"task": task + advice}))
        found = check(code)
        if not found:
            return code
        say(f"QA agent found a problem in {name}: {'; '.join(found)[:200]}")
        advice = (f"\nYour last file {config.RETRY_MARK}: {'; '.join(found)}. Reply with the whole corrected file.\n"
                  f"Your last file:\n{code}")
    raise ValueError(f"{name} still fails the checks")


def more_pages(goal, content, say):
    """Extra pages that fit this business, or [] when Claude could not write them."""
    say("Developer agent (Claude) is writing more pages for this business...")
    agent = claude("You are the Developer agent and a clear business writer. Reply with JSON only.")
    try:
        answer = agent.invoke({"task": MORE_TASK.format(goal=goal, content=json.dumps(content, ensure_ascii=False))})
        made = pages(json.loads(re.search(r"\{.*\}", remove_thinking(answer), re.S).group(0))["pages"])
    except Exception as e:
        errors.record("writing more pages", e)
        made = []
    say(f"Done: {len(made)} more pages: {', '.join(p['menu'] for p in made)}" if made else
        "The extra pages could not be written; the website goes on without them.")
    return made


def write(goal, files, content, folder, say):
    """Claude's own design as {path: code}, or {} when it could not be made to pass."""
    agent = claude("You are the Developer agent, a careful front-end designer. Write exactly the one file asked for, "
                   "complete, with no explanation.")
    shared = SHARED.format(classes=", ".join("." + name for name in CLASSES))
    say("Developer agent (Claude) is designing the pages...")
    try:
        with ThreadPoolExecutor(len(PAGES)) as team:
            jobs = {path: team.submit(_write, agent, path, PAGE_TASK.format(
                goal=goal, shared=shared, name=name, content=json.dumps(content, ensure_ascii=False), extra=EXTRA[name],
                props="" if name == "About" else "{ main }"), lambda code, name=name: page_problems(name, code), say)
                for path, name in PAGES.items()}
            made = {path: job.result() for path, job in jobs.items()}
        say("Developer agent (Claude) is writing the styles...")
        pages = "\n\n".join(f"// {path}\n{code}" for path, code in made.items())
        made[STYLES] = _write(agent, STYLES, STYLE_TASK.format(goal=goal, shared=shared, pages=pages), style_problems, say)
        for attempt in (1, 2, 3):
            say("QA agent is building the website to test the new design...")
            problem = build_error({**files, **made}, folder)
            if not problem:
                return made
            broken = next((path for path in made if path.rsplit("/", 1)[-1] in problem), STYLES)
            say(f"QA agent: the build failed in {broken}. The Developer agent is fixing it...")
            made[broken] = _file(agent.invoke({"task": f"This file stops the build:\n{made[broken]}\nThe error:\n{problem}\n"
                                                       "Reply with the whole corrected file only."}))
            if broken != STYLES and page_problems(PAGES[broken], made[broken]):
                break
    except Exception as e:
        errors.record("designing the website", e)
        say(f"Claude could not finish the design ({str(e)[:100]}).")
    say("Using the standard design, so the website still goes live.")
    return {}
