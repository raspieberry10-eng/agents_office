"""A project's own backend: the Developer agent designs the data, the office's API engine (cloud/convex/api.ts)
serves and checks it. The design is cleaned here, so a wrong answer from a model cannot break the project.
"""
import hashlib
import html
import json
import re
import secrets
from pathlib import Path

from . import cloud

TEMPLATES = Path(__file__).parent / "templates"
TYPES = ("text", "number", "date", "time", "tel", "email", "textarea", "choice", "ref")

TASK = """Goal: {goal}
Design the data of this app. Reply with JSON only, in this shape:
{{"title": "short app name", "link": "menu word such as Book or Order",
 "collections": [
  {{"name": "doctors", "label": "Our doctors", "kind": "catalog",
    "fields": [{{"name": "name", "label": "Name", "type": "text", "required": true}}],
    "seed": [{{"name": "General Physician"}}]}},
  {{"name": "appointments", "label": "Book an appointment", "kind": "request",
    "fields": [{{"name": "patient", "label": "Your name", "type": "text", "required": true}},
               {{"name": "doctor", "label": "Doctor", "type": "ref", "from": "doctors", "required": true}},
               {{"name": "date", "label": "Date", "type": "date", "required": true}}]}}]}}
Rules: "catalog" = things the owner lists (its first field is "name"); "request" = what visitors send.
1 or 2 catalogs and 1 or 2 requests that fit THIS goal, at most 6 fields each. Types: {types}.
"choice" needs "options". "ref" needs "from" (a catalog). Give 4 seed rows per catalog.
The seed must not invent names of people, businesses or brands, addresses, phone numbers or prices:
use plain generic words such as "Branch 1", "Morning class" or "General Physician". Never ask visitors for passwords or card details."""

FALLBACK = {"title": "Our app", "link": "Order", "collections": [
    {"name": "items", "label": "What we offer", "kind": "catalog", "seed": [],
     "fields": [{"name": "name", "label": "Name", "type": "text", "required": True},
                {"name": "description", "label": "Description", "type": "textarea"}]},
    {"name": "requests", "label": "Send a request", "kind": "request",
     "fields": [{"name": "name", "label": "Your name", "type": "text", "required": True},
                {"name": "phone", "label": "Phone", "type": "tel", "required": True},
                {"name": "message", "label": "Message", "type": "textarea"}]}]}


PEOPLE = re.compile(r"trainer|teacher|coach|instructor|owner|manager|staff|driver|contact|address|location")


def _word(value):
    return re.sub(r"[^a-z0-9_]", "", str(value).lower().replace(" ", "_"))[:30]


def clean_design(answer):
    """A safe design from a model's answer, or None if it is not usable."""
    found = re.search(r"\{.*\}", answer, re.S)
    try:
        raw = json.loads(found.group(0))
        out, names = [], set()
        for c in raw["collections"][:4]:
            name, kind = _word(c["name"]), c["kind"]
            if not name or name == "schema" or name in names or kind not in ("catalog", "request"):
                continue
            fields, seen = [], set()
            for f in c["fields"][:6]:
                key, type_ = _word(f["name"]), f.get("type", "text")
                if not key or key in seen or re.search(r"password|card|cvv|cvc", key):
                    continue
                field = {"name": key, "label": str(f.get("label") or key.title())[:40],
                         "type": type_ if type_ in TYPES else "text", "required": bool(f.get("required"))}
                if field["type"] == "choice":
                    field["options"] = [str(o)[:60] for o in f.get("options", [])][:12]
                    if not field["options"]:
                        field["type"] = "text"
                if field["type"] == "ref":
                    field["from"] = _word(f.get("from", ""))
                fields.append(field)
                seen.add(key)
            if kind == "catalog" and (not fields or fields[0]["name"] != "name"):
                fields = [{"name": "name", "label": "Name", "type": "text", "required": True}] + \
                         [f for f in fields if f["name"] != "name"]
            if not fields:
                continue
            if kind == "request" and not any(f["type"] == "email" for f in fields):
                fields = [f for f in fields if f["name"] != "email"] + \
                         [{"name": "email", "label": "Email (for a confirmation)", "type": "email", "required": False}]
            seed = []
            if kind == "catalog":
                keys = {f["name"] for f in fields if f["type"] in ("text", "textarea")
                        and not PEOPLE.search(f["name"])}  # no made-up people or addresses
                for row in c.get("seed", [])[:8]:
                    kept = {k: str(v)[:200] for k, v in row.items() if k in keys}
                    if kept.get("name"):
                        seed.append(kept)
            names.add(name)
            out.append({"name": name, "label": str(c.get("label") or name.title())[:50], "kind": kind,
                        "fields": fields, "seed": seed})
        catalogs = {c["name"] for c in out if c["kind"] == "catalog"}
        for c in out:
            for f in c["fields"]:
                if f["type"] == "ref" and f["from"] not in catalogs:
                    f["type"] = "text"
        if not any(c["kind"] == "request" for c in out):
            return None
        return {"title": str(raw.get("title") or "Our app")[:60], "link": str(raw.get("link") or "Order")[:20],
                "collections": out}
    except (AttributeError, ValueError, KeyError, TypeError):
        return None


def _field(name, label, type_="text", required=True, **more):
    return {"name": name, "label": label, "type": type_, "required": required, **more}


BOOKING_DESIGN = {"title": "Bookings", "link": "Book", "collections": [
    {"name": "options", "label": "What you can book", "kind": "catalog", "fields": [_field("name", "Name")],
     "seed": [{"name": "Standard"}, {"name": "Premium"}]},
    {"name": "bookings", "label": "Make a booking", "kind": "request", "fields": [
        _field("name", "Your name"), _field("phone", "Phone", "tel"), _field("option", "Choose", "ref", **{"from": "options"}),
        _field("date", "Date", "date"), _field("time", "Time", "time")]}]}


def ready_made(goal):
    """The backend used when the models cannot design one. A booking goal still gets a date and a time."""
    wanted = re.search(r"\bbook|appointment|reserv|\brent", goal, re.I)
    return clean_design(json.dumps(BOOKING_DESIGN if wanted else FALLBACK))


def connect(files, goal, slug, design, with_style):
    """Publish the design and its first data, and add the app and admin pages. Returns the admin password."""
    base = cloud._settings()[0].replace(".convex.cloud", ".convex.site")
    password = secrets.token_urlsafe(9)  # shown once to the Owner; only its hash is stored
    schema = {"collections": [{k: v for k, v in c.items() if k != "seed"} for c in design["collections"]]}
    seed = [{"collection": c["name"], "data": json.dumps(row)} for c in design["collections"] for row in c.get("seed", [])]
    link = f'<a href="app.html">{html.escape(design["link"])}</a>'
    for name in [n for n in files if n.endswith(".html")]:
        if 'href="app.html"' not in files[name]:
            files[name] = files[name].replace("</nav>", link + "</nav>", 1)
    # the contact page sends visitors to the app, where the forms match the database
    button = f'<p><a class="button" href="app.html">{html.escape(design["link"])}</a></p>'
    files["contact.html"] = re.sub(r"<form\b.*?</form>", lambda m: button, files["contact.html"], flags=re.S | re.I)
    cloud._call("mutation", "sites:publish", {"slug": slug, "goal": goal[:300], "html": with_style(files),
                                              "adminKey": hashlib.sha256(password.encode()).hexdigest(),
                                              "schema": json.dumps(schema), "records": seed})
    for source, name in (("app.html", "app.html"), ("manage.html", "admin.html")):
        page = (TEMPLATES / source).read_text(encoding="utf-8")
        page = page.replace("API_URL", json.dumps(base)).replace("SITE_SLUG", json.dumps(slug))
        files[name] = page.replace("APP_TITLE", html.escape(design["title"])).replace("APP_LINK", html.escape(design["link"]))
    # the backend's design and endpoints, kept with the code in the repository
    files["backend/schema.json"] = json.dumps(design, indent=2)
    lines = [f"# APIs of this project\n\nBase address: {base}\n"]
    for c in design["collections"]:
        if c["kind"] == "catalog":
            lines.append(f"- `GET /api/{slug}/{c['name']}` list (public)")
        else:
            fields = ", ".join(f["name"] + ("*" if f["required"] else "") for f in c["fields"])
            lines.append(f"- `POST /api/{slug}/{c['name']}` send, fields: {fields}")
    lines.append(f"- `POST /apimanage/{slug}` admin: list, add, edit, delete, status (needs the admin password)")
    lines.append("\nThe code that serves and checks these APIs is the office's API engine (Convex).")
    files["backend/API.md"] = "\n".join(lines) + "\n"
    return password
