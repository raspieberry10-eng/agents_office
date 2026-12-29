"""A complete project from the Developer agent: several pages, its own GitHub repo, deployed on Vercel.

GitHub and Vercel are used through their APIs with GITHUB_TOKEN and VERCEL_TOKEN (see .env). A missing
token only skips that step; the files are always saved on this computer.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import time
import urllib.request

from . import cloud, site

PAGES = {  # file -> what belongs on it
    "index.html": "the home page: a hero, the main offer and links to the other pages",
    "about.html": "the story of the business and how it works",
    "services.html": "what is offered, as cards or a table",
    "contact.html": "one order or contact <form> with named fields and a submit button",
}
BRIEF = ("Use no external links, images or fonts. Never ask for passwords or card details. "
         "Where a fact is unknown write 'needs input'.")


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


def write_files(developer, goal, report):
    """The Developer agent writes the style sheet, then each page to match it."""
    about = f"Goal: {goal}\nCompany report:\n{report}"
    css = _code(developer.invoke({"task": f"{about}\nWrite only the file style.css: a good looking, mobile "
                                          "friendly design with a header menu, hero, cards, table, form and footer."}))
    if "{" not in css or css.count("{") != css.count("}"):
        raise RuntimeError("the style sheet came back incomplete, please approve again")
    files = {"style.css": css}
    menu = ", ".join(PAGES)
    for name, what in PAGES.items():
        task = (f"{about}\nThe site has these pages: {menu}. Every page has the same header menu linking to all "
                f'of them and uses <link rel="stylesheet" href="style.css">. The style sheet:\n{css[:3000]}\n'
                f"Write only the file {name}: {what}. Reply with the HTML only.")
        found = ["the page was cut off or missing"]
        for _ in range(3):  # write, check, send back what failed
            page = _code(developer.invoke({"task": task}), "html")
            if page:
                found = page_problems(name, page)
                if not found:
                    break
            task += f"\nYour last {name} failed these checks, fix them: {'; '.join(found)}"
        if found:
            raise RuntimeError(f"{name} failed its checks ({'; '.join(found)}), please approve again")
        files[name] = page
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
    with urllib.request.urlopen(request, timeout=60) as reply:
        return json.load(reply)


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


def build(developer, goal, report, run_id, sites_folder):
    files = write_files(developer, goal, report)
    name = f"office-run-{int(run_id)}-{secrets.token_hex(3)}"
    checks, notes = ["4 pages and a style sheet", "links between pages work"], []
    password = None
    if cloud.enabled():
        try:
            password = connect_database(files, goal, name)
            checks.append("contact form and admin page connected to the database")
        except Exception as e:
            notes.append(f"Database not connected: {str(e)[:150]}")
    files["README.md"] = f"# {goal}\n\nBuilt by the Developer agent of Agentic Office. Check it before real use.\n"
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
        try:
            out[key] = step(name, goal, files, token) if key == "repo" else step(name, files, token)
        except Exception as e:
            notes.append(f"{label} failed: {str(e)[:150]}")
    return out
