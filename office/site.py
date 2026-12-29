"""What happens to a page the Developer agent wrote: check it, connect its forms, publish it, test it."""
import json
import re
import secrets
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from . import cloud

# Added to every published page: form entries go to the database. Password and card fields are never sent.
SAVE_FORMS = """<script>
window.addEventListener("submit", async function (event) {
  event.preventDefault();
  event.stopImmediatePropagation();
  var form = event.target, data = {};
  Array.prototype.forEach.call(form.elements, function (el, i) {
    var key = el.name || el.id || el.placeholder || "field" + i;
    if (/^(submit|button|reset|password|file|fieldset|output)$/.test(el.type) || /card|cvv|cvc|password/i.test(key)) return;
    if ((el.type === "checkbox" || el.type === "radio") && !el.checked) return;
    data[key.slice(0, 60)] = String(el.value).slice(0, 500);
  });
  var note = form.querySelector("[data-office-note]") || form.appendChild(document.createElement("p"));
  note.setAttribute("data-office-note", "");
  note.textContent = "Sending...";
  try {
    var slug = location.pathname.split("/").pop();
    var reply = await fetch("/submit/" + slug, { method: "POST", body: JSON.stringify(data) });
    if (!reply.ok) throw new Error(reply.status);
    note.textContent = "Thank you, we received it.";
    form.reset();
  } catch (error) {
    note.textContent = "Sorry, it could not be sent. Please try again.";
  }
}, true);
</script>"""


def problems(page):
    """Automatic checks. Returns what the Developer agent has to fix (empty list = passed)."""
    found = []
    if "<form" not in page.lower():
        found.append("there is no <form> for orders or contact")
    elif not re.search(r"<button|type=[\"']submit", page, re.I):
        found.append("the form has no submit button")
    if re.search(r"<(script|img|iframe)\b[^>]*\bsrc=[\"']https?:|<link\b[^>]*\bhref=[\"']https?:", page, re.I):
        found.append("it loads external files; everything must be inside the page")
    node = shutil.which("node")  # not available on Vercel, so scripts are only checked on a laptop
    if node:
        for attrs, code in re.findall(r"<script\b([^>]*)>(.*?)</script>", page, re.S | re.I):
            if "src=" in attrs or "json" in attrs or "module" in attrs or not code.strip():
                continue
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "page.js"
                path.write_text(code, encoding="utf-8")
                result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=30)
            if result.returncode:
                error = next((ln for ln in result.stderr.splitlines() if "Error" in ln), "syntax error")
                found.append(f"JavaScript does not run: {error}")
    return found


def add_to_body(page, extra):
    at = page.lower().rfind("</body>")
    return page + extra if at < 0 else page[:at] + extra + page[at:]


def _status(url, data=None):
    body = None if data is None else json.dumps(data).encode()
    with urllib.request.urlopen(urllib.request.Request(url, body), timeout=20) as reply:
        return reply.status


def publish(goal, page, run_id):
    """Put the page online and test the live link. Returns (link, slug, passed checks)."""
    slug = f"run-{int(run_id)}-{secrets.token_hex(3)}"
    cloud._call("mutation", "sites:publish", {"slug": slug, "goal": goal[:300], "html": add_to_body(page, SAVE_FORMS)})
    base = cloud._settings()[0].replace(".convex.cloud", ".convex.site")
    link = f"{base}/site/{slug}"
    if _status(link) != 200:
        raise RuntimeError("the published page did not open")
    _status(f"{base}/submit/{slug}", {"_office_test": "yes"})
    if not cloud._call("mutation", "sites:removeTests", {"slug": slug}):
        raise RuntimeError("the form's test entry did not reach the database")
    return link, slug, ["the live page opens", "a test form entry was saved in the database"]


def sites():
    if not cloud.enabled():
        return []
    base = cloud._settings()[0].replace(".convex.cloud", ".convex.site")
    return [{**row, "link": f"{base}/site/{row['slug']}"} for row in cloud._call("query", "sites:list", {})]


def submissions(slug):
    if not cloud.enabled():
        return []
    rows = cloud._call("query", "sites:submissions", {"slug": slug})
    return [{"created": row["created"], "data": json.loads(row["data"])} for row in rows]
