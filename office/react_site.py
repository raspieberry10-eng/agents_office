"""The React app of a project.

The components in react_template/ are written and tested once. The Developer agent writes what goes into them
(content.json) and picks the colour theme, so a wrong answer from a model cannot break the build.
"""
import html
import json
import re
from pathlib import Path

TEMPLATE = Path(__file__).parent / "react_template"
THEMES = ("emerald", "indigo", "rose", "amber", "sky")
LOOKS = ("classic", "split", "editorial", "bold", "soft")  # the style: font, shapes and section order
HEROES = ("center", "left", "split", "cards")  # how the top of the home page is laid out
CARDS = ("grid", "rows", "tiles")  # how cards are laid out
DESIGNS = 60  # different combinations before one comes back


def design(n):
    """The design number n. The next number changes the style, the top and the cards, all three."""
    return {"look": LOOKS[n % len(LOOKS)],
            "layout": {"n": n % DESIGNS, "hero": HEROES[n % len(HEROES)], "cards": CARDS[n % len(CARDS)]}}
CONTENT = "src/content.json"

TASK = """Goal: {goal}
Company report:
{report}
What the website really does: {features}
Never promise anything else: no extra form fields, online payment, changing or cancelling online, instant
confirmation, opening hours, prices or delivery times, even if the report mentions them.
Never claim that a law or standard is met, or a certificate, award, encryption, guarantee or percentage.
Write the content of a modern business website. Reply with JSON only, in this shape:
{{"brand": "short business name", "tagline": "one short line", "theme": "one of {themes}", "notice": "",
 "hero": {{"title": "strong headline", "text": "two sentences", "cta": "button words"}},
 "highlights": [{{"icon": "one emoji", "title": "..", "text": "one or two sentences"}}],
 "services": [{{"icon": "one emoji", "title": "..", "text": "one or two sentences"}}],
 "steps": [{{"title": "..", "text": "one sentence"}}],
 "about": {{"title": "..", "paragraphs": ["..", ".."], "values": [{{"icon": "one emoji", "title": "..", "text": ".."}}]}},
 "faq": [{{"q": "..", "a": ".."}}],
 "contact": {{"title": "..", "text": "one sentence"}}}}
Give 3 highlights, 6 services, 3 steps, 3 values and 4 questions, all specific to this goal. "notice" is a
banner line and stays empty unless the Owner asks for one."""


# claims nobody has checked: a sentence that makes one is left out
CLAIMS = re.compile(r"hipaa|gdpr|\bpci\b|\biso\b|certifi|accredit|compliant|encrypt|securely|award|guarantee|\d+\s*%|#1|number one", re.I)


def _text(value, limit=300):
    """Plain text only: React shows it as text. Outside links and unchecked claims are removed."""
    value = re.sub(r"(https?://|www\.)\S+", "", str(value or ""))
    value = " ".join(s for s in re.split(r"(?<=[.!?])\s+", value) if not CLAIMS.search(s))
    return re.sub(r"needs input", "ask us", value, flags=re.I).strip()[:limit]


def _cards(rows, most):
    out = [{"icon": _text(r.get("icon"), 4) or "\u2728", "title": _text(r.get("title"), 70), "text": _text(r.get("text"))}
           for r in rows if isinstance(r, dict)]
    return [c for c in out if c["title"] and c["text"]][:most]  # a card left without words goes too


RESERVED = {"", "home", "about", "services", "contact", "book", "shop", "admin", "account"}


def pages(rows):
    """The extra pages of a business, made safe. Each gets its own address from its menu word."""
    out, used = [], set(RESERVED)
    for page in rows if isinstance(rows, list) else []:
        if not isinstance(page, dict):
            continue
        menu = _text(page.get("menu"), 24)
        slug = re.sub(r"[^a-z0-9]+", "-", menu.lower()).strip("-")
        sections = [{"title": _text(s.get("title"), 80), "text": _text(s.get("text"), 900),
                     "items": _cards(s.get("items") or [], 9)}
                    for s in page.get("sections") or [] if isinstance(s, dict)]
        sections = [s for s in sections if s["title"] and (s["text"] or s["items"])][:6]
        if slug and slug not in used and sections:
            used.add(slug)
            out.append({"slug": slug, "menu": menu, "title": _text(page.get("title"), 90) or menu,
                        "lead": _text(page.get("lead")), "sections": sections})
    return out[:5]


def clean(answer):
    """Safe content from a model's answer, or None if it is not usable."""
    found = re.search(r"\{.*\}", answer, re.S)
    try:
        raw = json.loads(found.group(0))
        hero, about, contact = raw["hero"], raw["about"], raw["contact"]
        out = {
            "brand": _text(raw.get("brand"), 40), "tagline": _text(raw.get("tagline"), 100),
            "theme": raw.get("theme") if raw.get("theme") in THEMES else "indigo",
            "notice": _text(raw.get("notice"), 160),
            "hero": {"title": _text(hero.get("title"), 90), "text": _text(hero.get("text")),
                     "cta": _text(hero.get("cta"), 30) or "Get started"},
            "highlights": _cards(raw.get("highlights", []), 6), "services": _cards(raw.get("services", []), 9),
            "steps": [{"title": _text(s.get("title"), 60), "text": _text(s.get("text"))}
                      for s in raw.get("steps", []) if isinstance(s, dict)][:4],
            "about": {"title": _text(about.get("title"), 80) or "About us",
                      "paragraphs": [_text(p, 600) for p in about.get("paragraphs", [])][:4],
                      "values": _cards(about.get("values", []), 6)},
            "faq": [{"q": _text(f.get("q"), 140), "a": _text(f.get("a"), 500)}
                    for f in raw.get("faq", []) if isinstance(f, dict) and _text(f.get("q")) and _text(f.get("a"))][:8],
            "contact": {"title": _text(contact.get("title"), 80) or "Contact us", "text": _text(contact.get("text"))},
        }
        if pages(raw.get("pages")):
            out["pages"] = pages(raw.get("pages"))
        if raw.get("look") in LOOKS:
            out["look"] = raw["look"]
        shape = raw.get("layout")
        if isinstance(shape, dict) and shape.get("hero") in HEROES and shape.get("cards") in CARDS:
            out["layout"] = {"n": int(shape.get("n") or 0), "hero": shape["hero"], "cards": shape["cards"]}
        needed = (out["brand"], out["hero"]["title"], out["services"], out["highlights"])
        return out if all(needed) else None
    except (AttributeError, ValueError, KeyError, TypeError):
        return None


def ready_made(goal):
    """Content used when the models cannot write any. It states no facts about the business."""
    title = _text(goal, 80) or "Our business"
    card = lambda icon, name, text: {"icon": icon, "title": name, "text": text}
    cards = [card("\u2b50", "Quality", "We take care with every request."),
             card("\u26a1", "Easy", "Everything starts from this website."),
             card("\U0001f91d", "Personal", "Tell us what you need and we will help.")]
    return {"brand": title[:40], "tagline": "Welcome", "theme": "indigo", "notice": "",
            "hero": {"title": title, "text": "See what we offer and get in touch with us.", "cta": "Get started"},
            "highlights": cards, "services": cards,
            "steps": [{"title": "Choose", "text": "Look at what we offer."},
                      {"title": "Send", "text": "Fill in the short form."},
                      {"title": "Confirm", "text": "We get back to you."}],
            "about": {"title": "About us", "paragraphs": ["Ask us anything about our work."], "values": cards},
            "faq": [{"q": "How do I contact you?", "a": "Use the form on this website."}],
            "contact": {"title": "Get in touch", "text": "We are happy to hear from you."}}


def files(content, config):
    """Every file of the React project. `config` tells the app where its APIs are and what it has."""
    out = {}
    for path in sorted(TEMPLATE.rglob("*")):
        if path.is_file():
            out[path.relative_to(TEMPLATE).as_posix()] = path.read_text(encoding="utf-8")
    out["index.html"] = out["index.html"].replace("APP_TITLE", html.escape(content["brand"]))
    out[CONTENT] = json.dumps(content, indent=2, ensure_ascii=False)
    out["src/config.json"] = json.dumps(config, indent=2)
    out[".gitignore"] = "node_modules\ndist\n"
    return out
