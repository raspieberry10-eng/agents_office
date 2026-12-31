"""A complete project from the Developer agent: several pages, its own GitHub repo, deployed on Vercel.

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

from . import backend, cloud, config, errors, security, selftest, site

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


# The ready-made design. Used as it is when time is short, and if the agent cannot write one.
DESIGN_CSS = """*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;font-family:"Segoe UI",system-ui,sans-serif;background:#f6f8f5;color:#1f2a24;line-height:1.7}
header{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.95);box-shadow:0 2px 16px rgba(16,60,40,.09);padding:14px max(20px,calc(50% - 540px));display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
header h1{margin:0;font-size:1.45rem;font-weight:800;color:#136f4a}
nav{display:flex;flex-wrap:wrap;gap:6px}
nav a{color:#2c3b33;text-decoration:none;font-weight:600;padding:7px 16px;border-radius:999px;transition:.2s}
nav a:hover{background:#136f4a;color:#fff}
main{max-width:1120px;margin:0 auto;padding:30px 20px 50px}
h1,h2,h3{line-height:1.25;margin-top:0}
main h2{font-size:1.9rem;margin:44px 0 14px;text-align:center}
main h2::after{content:"";display:block;width:56px;height:4px;border-radius:4px;background:#f59e0b;margin:10px auto 0}
a{color:#136f4a}
.hero{background:radial-gradient(circle at 85% 15%,rgba(255,255,255,.18),transparent 40%),linear-gradient(135deg,#0f5c3d,#1a9563);color:#fff;border-radius:26px;padding:76px 28px;text-align:center;box-shadow:0 22px 50px rgba(15,92,61,.28)}
.hero h1,.hero h2{font-size:clamp(2rem,5vw,3.2rem);margin:0 0 14px}
.hero h2::after{display:none}
.hero p{font-size:1.15rem;max-width:620px;margin:0 auto 24px;opacity:.95}
.hero a:not(.button){color:#fff}
.button,button{display:inline-block;background:#f59e0b;color:#1f1500;border:0;border-radius:999px;padding:13px 30px;font:inherit;font-weight:700;text-decoration:none;cursor:pointer;box-shadow:0 8px 18px rgba(245,158,11,.32);transition:.2s}
.button:hover,button:hover{transform:translateY(-2px);background:#fbb02d}
main>p,main>section>p{text-align:center;max-width:720px;margin-left:auto;margin-right:auto}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:22px;margin:26px 0}
.card,main>section:not(.hero):not(.grid)>article{background:#fff;border:1px solid #e3ebe5;border-radius:20px;padding:28px 24px;box-shadow:0 10px 28px rgba(16,60,40,.07);text-align:center;transition:.2s}
.card:hover{transform:translateY(-5px);box-shadow:0 18px 38px rgba(16,60,40,.14)}
.card>:first-child{font-size:1.25rem}
.icon{font-size:2.6rem;line-height:1;margin-bottom:10px}
ul,ol{max-width:720px;margin:16px auto;padding:0;list-style:none}
main li{background:#fff;border:1px solid #e3ebe5;border-left:5px solid #1a9563;border-radius:12px;padding:12px 18px;margin:10px 0}
.card ul li{border:0;border-top:1px solid #eef2ef;border-radius:0;padding:8px 0;margin:0}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 10px 28px rgba(16,60,40,.07)}
th,td{padding:14px 18px;border-bottom:1px solid #e9efeb;text-align:left}
th{background:#136f4a;color:#fff}
form{background:#fff;border:1px solid #e3ebe5;border-radius:22px;padding:32px;max-width:580px;margin:26px auto;box-shadow:0 16px 40px rgba(16,60,40,.1)}
label{display:block;font-weight:600;margin-top:8px}
input,select,textarea{display:block;width:100%;font:inherit;padding:13px 14px;margin:6px 0 14px;border:1px solid #cfdcd3;border-radius:12px;background:#fbfdfb}
input:focus,select:focus,textarea:focus{outline:3px solid rgba(26,149,99,.25);border-color:#1a9563}
input[type=checkbox],input[type=radio]{display:inline-block;width:auto;margin-right:8px}
form button{width:100%}
footer{text-align:center;padding:34px 20px;background:#10261c;color:#b9cbc0}
footer a{color:#fff}
"""
CLASSES = ('<header><h1>name</h1><nav>links</nav></header>, then <main> starting with <section class="hero"><h2>..</h2>'
           '<p>..</p><a class="button" href="contact.html">..</a></section>, then <h2> headings each followed by '
           '<div class="grid"> of 3 or more <div class="card"><div class="icon">one emoji</div><h3>..</h3><p>..</p></div>, '
           'and a <footer>. Also styled: table, form')


def plain_page(name, goal):
    """A small page that always passes the checks, used only when the agents could not write one."""
    title = html.escape(goal)
    menu = "".join(f'<a href="{p}">{p[:-5].replace("index", "home").title()}</a>' for p in PAGES)
    cards = "".join(f'<div class="card"><h3><a href="{p}">{p[:-5].title()}</a></h3><p>Contact us to know more.</p></div>'
                    for p in PAGES if p not in (name, "index.html"))
    body = (f'<section class="hero"><h2>{title}</h2><a class="button" href="contact.html">Contact us</a></section>'
            f'<div class="grid">{cards}</div>')
    if name == "contact.html":
        body = ('<form><input name="name" placeholder="Your name" required><input name="phone" placeholder="Phone" '
                'required><textarea name="message" placeholder="Your order or message"></textarea>'
                '<button type="submit">Send</button></form>')
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" '
            f'content="width=device-width, initial-scale=1"><title>{title}</title><link rel="stylesheet" '
            f'href="style.css"></head><body><header><h1>{title}</h1><nav>{menu}</nav></header><main>{body}</main></body></html>')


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


def write_files(developer, reviewer, goal, report, say=quiet, limit=None):
    """The Developer agent writes the style sheet, then the pages (side by side) to match it.

    `limit` is the number of seconds there are for this, when the host cuts long jobs off.
    """
    end = None if limit is None else time.time() + limit
    left = lambda: None if end is None else end - time.time()
    about = f"{BRIEF}\nGoal: {goal}\nCompany report:\n{report}"
    if limit is None:
        say("Writing style.css (colors and design)...")
        css = make_file(developer, reviewer, "style.css",
                        f"{about}\nWrite only the file style.css: a good looking, mobile friendly design for these "
                        f"parts: {CLASSES}.", _code,
                        lambda text: [] if "{" in text and text.count("{") == text.count("}") else ["it is incomplete"],
                        say, fallback=DESIGN_CSS)
    else:  # writing a style sheet would use up the time and tokens the pages need
        say("Online time is limited: using the office's ready-made design for style.css.")
        css = DESIGN_CSS
    say(f"Done: style.css ({len(css):,} characters)", css)
    files = {"style.css": css}
    menu = ", ".join(PAGES)
    jobs = {}
    for name, what in PAGES.items():
        task = (f"{about}\nThe site has these pages: {menu}. Every page has the same header menu linking to all "
                f'of them and uses <link rel="stylesheet" href="style.css">. Use these parts: {CLASSES}. Keep the page '
                f'under 120 lines, with no <style> of its own. The style sheet:\n{css[:3000]}\n'
                f"Write only the file {name}: {what}. Reply with the HTML only.")
        say(f"Writing {name}: {what}...")

        def one(name=name, task=task):
            page = make_file(developer, reviewer, name, task, lambda answer: _code(answer, "html"),
                             lambda text: page_problems(name, text), say, fallback=plain_page(name, goal))
            say(f"Done: {name} ({len(page):,} characters), checks passed", page)
            return page

        jobs[name] = (one, plain_page(name, goal))
    pages = in_time(jobs, left(), say)
    # a page that fell back to the ready-made one gets one more try while there is time
    again = {n: jobs[n] for n, page in pages.items() if page == plain_page(n, goal)}
    if again and (end is None or left() > 45):
        say(f"Trying once more: {', '.join(again)}")
        pages.update(in_time(again, left(), say))
    for name, page in pages.items():  # a safety net if a model still wrote it
        files[name] = re.sub(r"needs input", "ask us", page, flags=re.I)
    return files


def with_style(files):
    """The home page with the style sheet inside, for places that hold only one file."""
    return files["index.html"].replace("</head>", f"<style>{files['style.css']}</style></head>")


# The shop and admin pages are fixed, tested code, not written by a model. They show all data as text, never as HTML.
TEMPLATES = Path(__file__).parent / "templates"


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


def connect_database(files, goal, slug, products=()):
    """Connect the website to its APIs: contact form, shop with cart, admin panel. Returns the admin password."""
    base = cloud._settings()[0].replace(".convex.cloud", ".convex.site")
    password = secrets.token_urlsafe(9)  # shown once to the Owner; only its hash is stored
    cloud._call("mutation", "sites:publish", {"slug": slug, "goal": goal[:300], "html": with_style(files),
                                              "adminKey": hashlib.sha256(password.encode()).hexdigest(),
                                              "products": list(products)})
    script = site.SAVE_FORMS.replace('var slug = location.pathname.split("/").pop();\n    ', "")
    script = script.replace('"/submit/" + slug', json.dumps(f"{base}/submit/{slug}"))
    files["contact.html"] = site.add_to_body(files["contact.html"], script)
    for name in PAGES:  # every page written by the agent gets the Shop link in its menu
        if 'href="shop.html"' not in files[name]:
            files[name] = files[name].replace("</nav>", '<a href="shop.html">Shop</a></nav>', 1)
    for name in ("shop.html", "admin.html"):
        page = (TEMPLATES / name).read_text(encoding="utf-8")
        files[name] = page.replace("API_URL", json.dumps(base)).replace("SITE_SLUG", json.dumps(slug))
    # the backend's endpoints, kept with the code in the repository
    files["backend/API.md"] = "\n".join([
        f"# APIs of this project\n\nBase address: {base}\n",
        f"- `GET /products/{slug}` list of products (public)",
        f"- `POST /submit/{slug}` send an order or a contact message",
        f"- `POST /manage/{slug}` admin: orders and products (needs the admin password)",
        "\nThe database and the code that serves these APIs are the office's API engine (Convex).",
    ]) + "\n"
    return password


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
    """A new private repository with one commit per file. Returns its link."""
    repo = _api("https://api.github.com/user/repos", token,
                {"name": name, "description": goal[:200], "private": True, "auto_init": False})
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
        "name": name, "target": "production", "projectSettings": {"framework": None},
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


def build(developer, reviewer, goal, report, run_id, sites_folder, say=quiet, limit=None, own=False, team="", planner=None, devops=None):
    planner = planner or developer
    brief = goal  # what the backend and products are designed from
    if team:
        names = ", ".join(line.split(":")[0] for line in team.splitlines() if ":" in line)
        say(f"Developer agent is using the team's notes: {names}", team)
        brief = f"{goal}\nNotes of the team, follow their plan:\n{team[:1800]}"
        report = f"{report}\nNotes of the team, follow their plan:\n{team[:1800]}"
    files = write_files(developer, reviewer, goal, report, say, limit)
    say("Security agent is checking the pages...")
    unsafe = security.clean_pages(files)  # before anything is published
    for problem in unsafe:
        say(f"Security agent: {problem}")
    say(f"Security agent: {f'{len(unsafe)} problems repaired' if unsafe else 'no scripts, outside links or password fields found'}")
    name = f"office-run-{int(run_id)}-{secrets.token_hex(3)}"
    checks, notes = ["4 pages and a style sheet", "links between pages work"], []
    password = None
    if own and cloud.enabled():  # this project gets its own data and APIs
        design = design_backend(planner, reviewer, brief, say)
        say("Database agent is creating the database and APIs...")
        # a problem here never stops the build: a simpler backend is tried, then the website goes live without one
        for attempt, chosen in enumerate((design, backend.ready_made(goal)), 1):
            try:
                changed = dict(files)  # kept only if everything worked
                password = backend.connect(changed, goal, name, chosen, with_style)
            except Exception as e:
                errors.record(f"creating the backend (attempt {attempt})", e)
                problem = str(e)[:150]
                say(f"Error in the backend ({problem[:100]}). " + ("The Database agent is trying a simpler one..."
                    if attempt == 1 else "Carrying on with the website."))
                continue
            files, design = changed, chosen
            checks.append(f"own backend: {', '.join(c['name'] for c in design['collections'])}")
            break
        else:
            notes.append(f"Database not connected: {problem}")
    elif own:
        notes.append("Database not connected: set CONVEX_URL and OFFICE_SECRET")
    elif cloud.enabled():
        say("Database agent is connecting the order form and admin page to the database...")
        try:
            products = starter_products(planner, reviewer, brief, say)
            password = connect_database(files, goal, name, products)
            checks.append(f"shop with cart ({len(products)} products), contact form and admin panel connected to the database")
        except Exception as e:
            notes.append(f"Database not connected: {str(e)[:150]}")
    files["README.md"] = f"# {goal}\n\nBuilt by the Developer agent of Agentic Office. Check it before real use.\n"
    say("QA agent is testing the project before it goes live...")
    passed, found = selftest.before(files)
    for problem in found:
        say(f"Test: {problem}")
    say(f"Tests before going live: {passed} passed, {len(found)} repaired or noted")
    checks.append(f"{passed} automatic tests before going live")
    leaked = security.hide_secrets(files)
    for problem in leaked:
        say(f"Security agent: {problem}")
    say(f"Security agent: {'keys removed before going live' if leaked else 'no keys or passwords in the code'}")
    checks.append("security checks on the pages and keys")
    say("Saving the files on this computer...")
    folder = sites_folder / name
    folder.mkdir(parents=True, exist_ok=True)
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8")
    out = {"file": "index.html", "content": with_style(files), "folder": str(folder), "checks": checks, "notes": notes}
    if password:
        out["admin_password"] = password
        out["app" if own else "shop"] = True
    release(name, goal, files, devops, out, notes, say)
    if out.get("link"):
        say("QA agent is testing the live website and its APIs...")
        base = cloud._settings()[0].replace(".convex.cloud", ".convex.site") if password else None
        try:
            passed, found = selftest.live(out["link"], files, selftest.apis(base, name, design if own else None) if base else ())
        except Exception as e:  # the website is live: a failed test run must not lose its links
            errors.record("testing the live website", e)
            passed, found = 0, [f"the tests could not run: {str(e)[:100]}"]
        out["tests"] = f"{passed} passed, {len(found)} failed"
        say(f"Tests on the live website: {out['tests']}")
        for problem in found:
            notes.append(f"Test failed: {problem}")
            say(f"Test failed: {problem}")
    return out
