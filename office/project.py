"""A complete project: a React app with its own GitHub repo, deployed on Vercel.

GitHub and Vercel are used through their APIs with GITHUB_TOKEN and VERCEL_TOKEN (see .env). A missing
token only skips that step; the files are always saved on this computer.
"""
import base64
import hashlib
import html
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

from . import backend, cloud, config, design as designer, errors, react_site, security, selftest, site

PAGES = {  # file -> what belongs on it
    "index.html": "the home page: a hero, the main offer and links to the other pages",
    "about.html": "the story of the business and how it works",
    "services.html": "what is offered, as cards or a table",
    "contact.html": "one order or contact <form> with named fields and a submit button",
}
BRIEF = ("Use no external links, images or fonts. Never ask for passwords or card details. "
         "Customers read these pages, so never write 'needs input' or 'TBD', whatever other rules say: leave out any "
         "fact you were not given (prices, hours, areas, phone, address) and never invent it.")


def _code(answer, start=None):
    """The file inside a model's answer, without code fences."""
    text = re.sub(r"^```\w*\s*\n|\n```\s*$", "", answer.strip())
    if start == "html":
        found = re.search(r"(<!doctype html.*?</html>|<html.*?</html>)", text, flags=re.S | re.I)
        return found.group(1) if found else None
    return text


def page_problems(name, page, existing=(), need_form=None):
    if need_form is None:
        need_form = name == "contact.html"
    found = [p for p in site.problems(page) if need_form or ("form" not in p and "button" not in p)]
    for link in re.findall(r"<a\b[^>]*\bhref=[\"']([^\"'#:?]+\.html)", page, re.I):
        if link.lstrip("./") not in PAGES and link.lstrip("./") not in existing:
            found.append(f"it links to {link}, which does not exist")
    if "style.css" not in page:
        found.append('it does not use <link rel="stylesheet" href="style.css">')
    return found


def quiet(message, code=""):
    pass


def make_file(developer, reviewer, name, task, read, check, say=quiet, fallback=None, writer="Developer agent"):
    """The Developer agent (or `writer`) writes one file. If it fails, the QA agent says how to fix it and it is written again."""
    advice = ""
    for attempt in range(1, 5):
        try:
            text = read(developer.invoke({"task": task + advice}))
        except Exception as e:
            errors.record(f"writing {name} (attempt {attempt})", e)
            if errors.fatal(e) or attempt == 4:  # no agent can fix a wrong key or an empty limit
                if fallback is None:
                    raise
                say(f"{name}: the AI models cannot answer ({str(e)[:100]}). Using a ready-made simple version.")
                return fallback
            say(f"Error while writing {name} ({str(e)[:100]}). The {writer} is trying again...")
            time.sleep(5)
            continue
        found = check(text) if text else ["the file was cut off or missing"]
        if not found:
            return text
        problem = "; ".join(found)
        say(f"QA agent found a problem in {name}: {problem}")
        try:
            tip = reviewer.invoke({"task": f"The file {name} failed these checks: {problem}. "
                                           "Tell the developer in one or two sentences how to fix it."})
        except Exception:
            tip = "Fix exactly these problems."
        say(f"QA agent -> {writer}: {tip[:300]}")
        advice += f"\nYour last {name} {config.RETRY_MARK}: {problem}. QA says: {tip}"
    if fallback is None:
        raise RuntimeError(f"the agents could not fix {name} ({'; '.join(found)}), please approve again")
    say(f"The agents could not fix {name}. Using a ready-made simple version.")
    return fallback


def in_time(jobs, seconds, say):
    """Run {name: (work, fallback)} side by side. What is not ready after `seconds` gets its fallback."""
    pool = ThreadPoolExecutor(len(jobs))
    futures = {name: pool.submit(work) for name, (work, _) in jobs.items()}
    wait(futures.values(), timeout=None if seconds is None else max(seconds, 0))
    pool.shutdown(wait=False, cancel_futures=True)
    done = {}
    for name, future in futures.items():
        if future.done():
            done[name] = future.result()
        else:
            say(f"No time left for {name}. Using a ready-made simple version.")
            done[name] = jobs[name][1]
    return done


def _products(answer):
    """The product list inside a model's answer, or None if it is not usable."""
    found = re.search(r"\[.*\]", answer, re.S)
    try:
        rows = json.loads(found.group(0)) if found else []
        return [{"name": str(r["name"])[:80], "price": 0, "description": str(r.get("description", ""))[:300]}
                for r in rows][:8] or None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def starter_products(developer, reviewer, goal, say=quiet):
    """What the shop starts with. Prices are left to the Owner, who sets them in the admin panel."""
    say("Database agent is choosing the first products for the shop...")
    task = (f"Goal: {goal}\nWrite only a JSON list of 6 products or services this business would offer, like "
            '[{"name": "..", "description": "one short sentence"}]. No prices, no brand names.')
    work = lambda: make_file(developer, reviewer, "products.json", task, _products,
                             lambda rows: [], say, fallback=[], writer="Database agent")
    return in_time({"products": (work, [])}, 30, say)["products"]


def _api(url, token, body=None, method=None):
    request = urllib.request.Request(url, None if body is None else json.dumps(body).encode(),
                                     {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                                      "User-Agent": "agentic-office", "Accept": "application/json"}, method=method)
    for attempt in range(1, 4):  # network trouble and busy servers usually pass
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                return json.load(reply)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 409 or attempt == 3:
                if e.code in (401, 403):
                    raise RuntimeError("the token was refused: put a new one in the .env file") from e
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
        time.sleep(3 * attempt)


def push_to_github(name, goal, files, token):
    """A new public repository with one commit per file (the Owner can make it private later). Returns its link."""
    repo = _api("https://api.github.com/user/repos", token,
                {"name": name, "description": goal[:200], "private": False, "auto_init": False})
    for path, text in files.items():
        _api(f"https://api.github.com/repos/{repo['full_name']}/contents/{path}", token,
             {"message": f"Add {path}", "content": base64.b64encode(text.encode()).decode()}, "PUT")
    return repo["html_url"]


def public_link(name, state, token):
    """The project's own address. The other aliases can ask visitors to log in to Vercel."""
    found = list(state.get("alias") or [])
    try:
        domains = _api(f"https://api.vercel.com/v9/projects/{name}/domains", token)["domains"]
        found += [d["name"] for d in domains]
    except Exception as e:
        errors.record("reading the project's address", e)
    return "https://" + (min(found, key=len) if found else state["url"])


def deploy_to_vercel(name, files, token):
    """A new Vercel project for these static files. Returns the live link once it is ready."""
    made = _api("https://api.vercel.com/v13/deployments", token, {
        "name": name, "target": "production",
        "projectSettings": {"framework": "vite" if "package.json" in files else None},  # Vercel builds React apps
        "files": [{"file": path, "data": text} for path, text in files.items()]})
    for _ in range(40):
        state = _api(f"https://api.vercel.com/v13/deployments/{made['id']}", token)
        if state.get("readyState") == "READY":
            return public_link(name, state, token)
        if state.get("readyState") in ("ERROR", "CANCELED"):
            raise RuntimeError("Vercel could not deploy it")
        time.sleep(3)
    raise RuntimeError("Vercel is still deploying, check the Vercel dashboard")


def explain(devops, label, problem, say):
    """The DevOps agent says in simple words what went wrong. The message is all it is given: no tokens."""
    try:
        advice = devops.invoke({"task": f"Deploying to {label} failed with: {problem}. Say what the Owner should check."})
        say(f"DevOps agent: {advice[:300]}")
    except Exception as e:  # advice is a bonus, never a reason to stop
        errors.record("DevOps advice", e)


def release(name, goal, files, devops, out, notes, say):
    """The DevOps agent's job: push the code to GitHub, then put it live on Vercel."""
    for label, variable, key in (("GitHub", "GITHUB_TOKEN", "repo"), ("Vercel", "VERCEL_TOKEN", "link")):
        token = os.getenv(variable)
        if not token:
            notes.append(f"{label} skipped: add {variable} to the .env file")
            continue
        say(f"DevOps agent is {'creating the repository and pushing the code to' if key == 'repo' else 'deploying to'} {label}...")
        # a second deploy to Vercel is safe; a second new GitHub repository is not
        attempts = 1 if key == "repo" else 2
        for attempt in range(1, attempts + 1):
            try:
                out[key] = push_to_github(name, goal, files, token) if key == "repo" else deploy_to_vercel(name, files, token)
            except Exception as e:
                errors.record(f"{label} (attempt {attempt})", e)
                problem = str(e)[:150]
                say(f"{label} failed: {problem}")
                if devops:
                    explain(devops, label, problem, say)
                if attempt < attempts:
                    say("DevOps agent is trying the deploy again...")
                    time.sleep(5)
                else:
                    notes.append(f"{label} failed: {problem}")
            else:
                say(f"Done: {label} {out[key]}")
                break


def design_backend(developer, reviewer, goal, say=quiet):
    """The Developer agent decides what data and APIs this project needs."""
    say("Database agent is designing the backend: data, forms and APIs...")
    task = backend.TASK.format(goal=goal, types=", ".join(backend.TYPES))
    spare = backend.ready_made(goal.split("\n")[0])
    work = lambda: make_file(developer, reviewer, "backend.json", task, backend.clean_design,
                             lambda design: [], say, fallback=spare, writer="Database agent")
    design = in_time({"backend design": (work, spare)}, 45, say)["backend design"]
    if design is spare:
        say("Using a simple ready-made backend design.")
    for c in design["collections"]:
        say(f"Backend: {c['label']} ({c['kind']}): {', '.join(f['name'] for f in c['fields'])}")
    return design


def features(mode, design=None):
    """What the website can do, so that the content does not promise more."""
    if mode == "shop":
        return "visitors add products to a cart, send an order with name, phone, address and optional email, or send a message."
    if mode == "own":
        forms = "; ".join(f"the form '{c['label']}' with only these fields: {', '.join(f['label'] for f in c['fields'])}"
                          for c in design["collections"] if c["kind"] == "request")
        return f"visitors send {forms}. The owner sees each one and sets its status."
    return "it only shows information."


def next_design():
    """The number after the design of the newest project, so two websites in a row never look the same."""
    token = os.getenv("GITHUB_TOKEN")
    try:
        repos = _api("https://api.github.com/user/repos?sort=created&per_page=30", token)
        newest = next(r["full_name"] for r in repos if r["name"].startswith("office-run-"))
        got = _api(f"https://api.github.com/repos/{newest}/contents/src/content.json", token)
        return int(json.loads(base64.b64decode(got["content"]))["layout"]["n"]) + 1
    except Exception:  # no earlier project to follow
        return secrets.randbelow(react_site.DESIGNS)


def write_content(developer, reviewer, goal, report, say=quiet, limit=None, can="it only shows information."):
    """The Developer agent writes what the React app shows, and picks its colours."""
    say("Developer agent is writing the content of the React app...")
    task = react_site.TASK.format(goal=goal, report=report[:2500], features=can, themes=", ".join(react_site.THEMES))
    spare = react_site.ready_made(goal)
    work = lambda: make_file(developer, reviewer, "content.json", task, react_site.clean, lambda content: [],
                             say, fallback=spare)
    content = in_time({"the content": (work, spare)}, limit, say)["the content"]
    content.update(react_site.design(next_design()))  # chosen here: a model tends to pick the same one every time
    say(f"Done: content for {content['brand']}, {content['theme']} theme, {content['look']} design, "
        f"{content['layout']['hero']} layout",
        json.dumps(content, indent=2))
    return content


def publish_data(goal, slug, content, **data):
    """Save the project in the database. Returns the admin password, shown once; only its hash is stored."""
    password = secrets.token_urlsafe(9)
    address = f"https://{slug}.vercel.app"
    page = (f'<!DOCTYPE html><meta charset="UTF-8"><meta http-equiv="refresh" content="0;url={address}">'
            f'<title>{html.escape(content["brand"])}</title><a href="{address}">Open the website</a>')
    cloud._call("mutation", "sites:publish", {"slug": slug, "goal": goal[:300], "html": page,
                                              "adminKey": hashlib.sha256(password.encode()).hexdigest(), **data})
    return password


def api_notes(base, slug, design=None):
    """The APIs of the project, kept with its code."""
    lines = [f"# APIs of this project\n\nBase address: {base}\n"]
    if design is None:
        lines += [f"- `GET /products/{slug}` list of products (public)",
                  f"- `POST /submit/{slug}` send an order or a contact message",
                  f"- `POST /manage/{slug}` admin: orders and products (needs the admin password)"]
    else:
        for c in design["collections"]:
            if c["kind"] == "catalog":
                lines.append(f"- `GET /api/{slug}/{c['name']}` list (public)")
            else:
                fields = ", ".join(f["name"] + ("*" if f["required"] else "") for f in c["fields"])
                lines.append(f"- `POST /api/{slug}/{c['name']}` send, fields: {fields}")
        lines.append(f"- `POST /apimanage/{slug}` admin: list, add, edit, delete, status (needs the admin password)")
    lines.append("\nThe database and the code that serves these APIs are the office's API engine (Convex).")
    return "\n".join(lines) + "\n"


DESIGN_BY = 170  # online: the second by which Claude's pages and design must be ready


def build(developer, reviewer, goal, report, run_id, sites_folder, say=quiet, limit=None, own=False, team="", planner=None, devops=None):
    planner = planner or developer
    started = time.time()

    def left(most):
        """Seconds Claude may take. Online the request ends at 300, and GitHub and Vercel still need their time."""
        return max(0, min(most, DESIGN_BY - (time.time() - started))) if os.getenv("VERCEL") else None

    brief = goal  # what the content, backend and products are designed from
    if team:
        names = ", ".join(line.split(":")[0] for line in team.splitlines() if ":" in line)
        say(f"Developer agent is using the team's notes: {names}", team)
        brief = f"{goal}\nNotes of the team, follow their plan:\n{team[:1800]}"
        report = f"{report}\nNotes of the team, follow their plan:\n{team[:1800]}"
    name = f"office-run-{int(run_id)}-{secrets.token_hex(3)}"
    checks, notes = ["React app with routing"], []
    password, design, mode = None, None, "none"
    base = cloud._settings()[0].replace(".convex.cloud", ".convex.site") if cloud.enabled() else ""
    link_word = "Book"
    if own and cloud.enabled():  # this project gets its own data and APIs
        design = design_backend(planner, reviewer, brief, say)
    content = write_content(developer, reviewer, goal, report, say, limit,
                            features("own" if design else "shop" if cloud.enabled() and not own else "none", design))
    if designer.enabled():
        content["pages"] = in_time({"the extra pages": (lambda: designer.more_pages(brief[:2000], content, say), [])},
                                   left(45), say)["the extra pages"]
    if design:
        say("Database agent is creating the database and APIs...")
        # a problem here never stops the build: a simpler backend is tried, then the website goes live without one
        for attempt, chosen in enumerate((design, backend.ready_made(goal)), 1):
            try:
                schema = {"collections": [{k: v for k, v in c.items() if k != "seed"} for c in chosen["collections"]]}
                seed = [{"collection": c["name"], "data": json.dumps(row)} for c in chosen["collections"]
                        for row in c.get("seed", [])]
                password = publish_data(goal, name, content, schema=json.dumps(schema), records=seed)
            except Exception as e:
                errors.record(f"creating the backend (attempt {attempt})", e)
                problem = str(e)[:150]
                say(f"Error in the backend ({problem[:100]}). " + ("The Database agent is trying a simpler one..."
                    if attempt == 1 else "Carrying on with the website."))
                continue
            design, mode, link_word = chosen, "own", chosen["link"]
            checks.append(f"own backend: {', '.join(c['name'] for c in design['collections'])}")
            break
        else:
            notes.append(f"Database not connected: {problem}")
    elif own:
        notes.append("Database not connected: set CONVEX_URL and OFFICE_SECRET")
    elif cloud.enabled():
        try:
            products = starter_products(planner, reviewer, brief, say)
            say("Database agent is saving the products in the database...")
            password = publish_data(goal, name, content, products=list(products))
            mode = "shop"
            checks.append(f"shop with cart ({len(products)} products), contact form and admin panel connected to the database")
        except Exception as e:
            notes.append(f"Database not connected: {str(e)[:150]}")
    say("Developer agent is putting the React app together...")
    files = react_site.files(content, {"api": base, "slug": name, "mode": mode, "link": link_word})
    standard = dict(files)  # kept, in case the new design cannot be built online
    made = {}
    if designer.enabled():
        work = lambda: designer.write(brief[:2000], files, content, sites_folder / ".check", say)
        made = in_time({"the new design": (work, {})}, left(100), say)["the new design"]
        if made:
            files.update(made)
            checks.append("own design written by Claude and test-built")
    if mode == "own":
        files["backend/schema.json"] = json.dumps(design, indent=2)
    if password:
        files["backend/API.md"] = api_notes(base, name, design if mode == "own" else None)
    files["README.md"] = (f"# {goal}\n\nA React app (Vite) built by Agentic Office. Run it with `npm install` and "
                          "`npm run dev`. Check it before real use.\n")
    say("Security agent is checking the code...")
    leaked = security.hide_secrets(files)
    for problem in leaked:
        say(f"Security agent: {problem}")
    say(f"Security agent: {'keys removed before going live' if leaked else 'no keys or passwords in the code'}")
    checks.append("security check for keys")
    say("QA agent is testing the project before it goes live...")
    passed, found = selftest.before(files)
    for problem in found:
        say(f"Test: {problem}")
    say(f"Tests before going live: {passed} passed, {len(found)} noted")
    checks.append(f"{passed} automatic tests before going live")
    say("Saving the files on this computer...")
    folder = sites_folder / name
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8")
    out = {"file": "index.html", "content": files["src/content.json"], "folder": str(folder), "checks": checks,
           "notes": notes}
    if password:
        out["admin_password"] = password
        out["app" if mode == "own" else "shop"] = True
    release(name, goal, files, devops, out, notes, say)
    token = os.getenv("VERCEL_TOKEN")
    if made and token and not out.get("link"):  # Vercel could not build Claude's design: the standard one goes live
        say("DevOps agent is deploying the standard design instead...")
        try:
            files.update({path: standard[path] for path in made})
            out["link"] = deploy_to_vercel(name, files, token)
            notes.append("The new design did not build online, so the standard design is live")
        except Exception as e:
            errors.record("deploying the standard design", e)
    if out.get("link"):
        say("QA agent is testing the live website and its APIs...")
        try:
            passed, found = selftest.live(out["link"], files, selftest.apis(base, name, design if mode == "own" else None)
                                          if password else ())
        except Exception as e:  # the website is live: a failed test run must not lose its links
            errors.record("testing the live website", e)
            passed, found = 0, [f"the tests could not run: {str(e)[:100]}"]
        out["tests"] = f"{passed} passed, {len(found)} failed"
        say(f"Tests on the live website: {out['tests']}")
        for problem in found:
            notes.append(f"Test failed: {problem}")
            say(f"Test failed: {problem}")
    return out
