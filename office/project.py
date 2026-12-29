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

from . import cloud, errors, site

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


def page_problems(name, page):
    found = [p for p in site.problems(page) if name == "contact.html" or "<form" not in p]
    for link in re.findall(r"<a\b[^>]*\bhref=[\"']([^\"'#:?]+\.html)", page, re.I):
        if link.lstrip("./") not in PAGES:
            found.append(f"it links to {link}, which does not exist")
    if "style.css" not in page:
        found.append('it does not use <link rel="stylesheet" href="style.css">')
    return found


def quiet(message, code=""):
    pass


def make_file(developer, reviewer, name, task, read, check, say=quiet, fallback=None):
    """The Developer agent writes one file. If it fails, the QA agent says how to fix it and it is written again."""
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
            say(f"Error while writing {name} ({str(e)[:100]}). The Developer agent is trying again...")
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
        say(f"QA agent -> Developer agent: {tip[:300]}")
        advice = f"\nYour last {name} failed these checks: {problem}. QA says: {tip}"
    if fallback is None:
        raise RuntimeError(f"the agents could not fix {name} ({'; '.join(found)}), please approve again")
    say(f"The agents could not fix {name}. Using a ready-made simple version.")
    return fallback


# The ready-made design. Used as it is when time is short, and if the agent cannot write one.
DESIGN_CSS = """*{box-sizing:border-box}
body{margin:0;font-family:system-ui,"Segoe UI",sans-serif;background:#faf7f2;color:#26221d;line-height:1.65}
header{background:#1f2a37;color:#fff;padding:18px max(20px,calc(50% - 480px));display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
header h1{margin:0;font-size:1.35rem}
nav a{color:#e8edf3;text-decoration:none;margin-right:18px;font-weight:600}
nav a:hover{color:#ffb454}
main{max-width:1000px;margin:0 auto;padding:28px 20px}
h1,h2,h3{line-height:1.25}
a{color:#b45309}
.hero{background:linear-gradient(135deg,#b45309,#7c2d12);color:#fff;border-radius:18px;padding:56px 32px;text-align:center}
.hero h2{font-size:2.2rem;margin:0 0 10px}
.button,button{display:inline-block;background:#d97706;color:#fff;border:0;border-radius:10px;padding:12px 24px;font:inherit;font-weight:700;text-decoration:none;cursor:pointer}
.button:hover,button:hover{background:#b45309}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:18px;margin:26px 0}
.card{background:#fff;border:1px solid #eadfce;border-radius:14px;padding:22px;box-shadow:0 8px 24px rgba(60,40,10,.07)}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden}
th,td{padding:12px 14px;border-bottom:1px solid #eadfce;text-align:left}
th{background:#f3e9da}
form{background:#fff;border:1px solid #eadfce;border-radius:14px;padding:24px;max-width:560px;margin:20px auto}
label{display:block;font-weight:600;margin-top:10px}
input,select,textarea{display:block;width:100%;font:inherit;padding:11px 12px;margin:6px 0 12px;border:1px solid #d8c9b3;border-radius:10px}
footer{text-align:center;padding:26px;color:#7a6f61;border-top:1px solid #eadfce}
"""
CLASSES = "header with h1 and nav, main, .hero, .grid with .card, table, form, .button, footer"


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
    for name, page in in_time(jobs, left(), say).items():  # a safety net if a model still wrote it
        files[name] = re.sub(r"needs input", "ask us", page, flags=re.I)
    return files


def with_style(files):
    """The home page with the style sheet inside, for places that hold only one file."""
    return files["index.html"].replace("</head>", f"<style>{files['style.css']}</style></head>")


# The admin page is fixed code, not written by a model. Orders are shown as text only, never as HTML.
ADMIN = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Admin: orders</title>
<style>
body{font-family:system-ui,sans-serif;max-width:720px;margin:40px auto;padding:0 16px;color:#1c1a17}
input,button{font:inherit;padding:8px 12px;border-radius:8px;border:1px solid #ccc}
button{cursor:pointer}li{border:1px solid #ddd;border-radius:10px;padding:12px;margin:10px 0;list-style:none;overflow-wrap:anywhere}
ul{padding:0}
</style>
</head>
<body>
<h1>Orders</h1>
<form id="login"><input id="password" type="password" placeholder="Admin password" required> <button>Sign in</button></form>
<p id="note"></p>
<ul id="list"></ul>
<script>
var url = ADMIN_URL, password = "";
function line(parent, text) {
  parent.appendChild(document.createElement("div")).textContent = text;
}
async function load(remove) {
  var note = document.getElementById("note"), list = document.getElementById("list");
  try {
    var reply = await fetch(url, { method: "POST", body: JSON.stringify({ password: password, remove: remove }) });
    if (!reply.ok) throw new Error(reply.status === 401 ? "Wrong password." : "Could not load the orders.");
    var orders = await reply.json();
    note.textContent = orders.length + " order(s)";
    list.textContent = "";
    orders.forEach(function (order) {
      var item = list.appendChild(document.createElement("li")), data = JSON.parse(order.data);
      line(item, new Date(order.created).toLocaleString());
      Object.keys(data).forEach(function (k) { line(item, k + ": " + data[k]); });
      var done = item.appendChild(document.createElement("button"));
      done.textContent = "Done (remove)";
      done.onclick = function () { load(order.id); };
    });
  } catch (error) {
    note.textContent = error.message;
  }
}
document.getElementById("login").onsubmit = function (event) {
  event.preventDefault();
  password = document.getElementById("password").value;
  load();
};
</script>
</body>
</html>
"""


def connect_database(files, goal, slug):
    """Send the contact form to Convex and add the admin page. Returns the admin password."""
    base = cloud._settings()[0].replace(".convex.cloud", ".convex.site")
    password = secrets.token_urlsafe(9)  # shown once to the Owner; only its hash is stored
    cloud._call("mutation", "sites:publish", {"slug": slug, "goal": goal[:300], "html": with_style(files),
                                              "adminKey": hashlib.sha256(password.encode()).hexdigest()})
    script = site.SAVE_FORMS.replace('var slug = location.pathname.split("/").pop();\n    ', "")
    script = script.replace('"/submit/" + slug', json.dumps(f"{base}/submit/{slug}"))
    files["contact.html"] = site.add_to_body(files["contact.html"], script)
    files["admin.html"] = ADMIN.replace("ADMIN_URL", json.dumps(f"{base}/admin/{slug}"))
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


def deploy_to_vercel(name, files, token):
    """A new Vercel project for these static files. Returns the live link once it is ready."""
    made = _api("https://api.vercel.com/v13/deployments", token, {
        "name": name, "target": "production", "projectSettings": {"framework": None},
        "files": [{"file": path, "data": text} for path, text in files.items()]})
    for _ in range(40):
        state = _api(f"https://api.vercel.com/v13/deployments/{made['id']}", token)
        if state.get("readyState") == "READY":
            aliases = state.get("alias") or []
            return "https://" + (min(aliases, key=len) if aliases else state["url"])
        if state.get("readyState") in ("ERROR", "CANCELED"):
            raise RuntimeError("Vercel could not deploy it")
        time.sleep(3)
    raise RuntimeError("Vercel is still deploying, check the Vercel dashboard")


def build(developer, reviewer, goal, report, run_id, sites_folder, say=quiet, limit=None):
    files = write_files(developer, reviewer, goal, report, say, limit)
    name = f"office-run-{int(run_id)}-{secrets.token_hex(3)}"
    checks, notes = ["4 pages and a style sheet", "links between pages work"], []
    password = None
    if cloud.enabled():
        say("Connecting the order form and admin page to the database...")
        try:
            password = connect_database(files, goal, name)
            checks.append("contact form and admin page connected to the database")
        except Exception as e:
            notes.append(f"Database not connected: {str(e)[:150]}")
    files["README.md"] = f"# {goal}\n\nBuilt by the Developer agent of Agentic Office. Check it before real use.\n"
    say("Saving the files on this computer...")
    folder = sites_folder / name
    folder.mkdir(parents=True, exist_ok=True)
    for path, text in files.items():
        (folder / path).write_text(text, encoding="utf-8")
    out = {"file": "index.html", "content": with_style(files), "folder": str(folder), "checks": checks, "notes": notes}
    if password:
        out["admin_password"] = password
    for label, variable, step, key in (("GitHub", "GITHUB_TOKEN", push_to_github, "repo"),
                                       ("Vercel", "VERCEL_TOKEN", deploy_to_vercel, "link")):
        token = os.getenv(variable)
        if not token:
            notes.append(f"{label} skipped: add {variable} to the .env file")
            continue
        say(f"{'Creating the repository and pushing the code to' if key == 'repo' else 'Deploying to'} {label}...")
        try:
            out[key] = step(name, goal, files, token) if key == "repo" else step(name, files, token)
        except Exception as e:
            notes.append(f"{label} failed: {str(e)[:150]}")
            say(f"{label} failed: {str(e)[:150]}")
        else:
            say(f"Done: {label} {out[key]}")
    return out
