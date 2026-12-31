"""Automatic tests of a built project: before it goes live, and again on the live address."""
import json
import re
import time
import urllib.error
import urllib.request

LINK = re.compile(r"""(<(?:a|link)\b[^>]*\bhref=["'])([^"'#:?]+\.(?:html|css))""", re.I)


def before(files):
    """Test the files and repair broken links. Returns (number of tests passed, what was repaired or wrong)."""
    passed, found = 0, []
    if "package.json" in files:  # a React app: its files must be there and its data must be readable
        for needed in ("index.html", "src/main.jsx", "src/App.jsx", "src/content.json", "src/config.json"):
            passed += needed in files
            if needed not in files:
                found.append(f"{needed} is missing")
        for name in [n for n in files if n.endswith(".json")]:
            try:
                json.loads(files[name])
                passed += 1
            except ValueError:
                found.append(f"{name}: is not valid")
        return passed, found
    for name in [n for n in files if n.endswith(".html")]:
        def repair(m, name=name):
            if m.group(2).lstrip("./") in files:
                return m.group(0)
            found.append(f"{name}: fixed a broken link to {m.group(2)}")
            return m.group(1) + ("style.css" if m.group(2).endswith(".css") else "index.html")

        files[name] = LINK.sub(repair, files[name])
        page = files[name].lower()
        for ok, what in (("</html>" in page, "the page is cut off"), ("<title" in page, "it has no title"),
                         ("style.css" in page or "<style" in page, "it has no design")):
            passed += ok
            if not ok:
                found.append(f"{name}: {what}")
    for needed in ("index.html", "style.css"):
        passed += needed in files
        if needed not in files:
            found.append(f"{needed} is missing")
    return passed, found


def _status(url, body=None):
    try:
        request = urllib.request.Request(url, None if body is None else json.dumps(body).encode(),
                                         {"User-Agent": "agentic-office"})
        with urllib.request.urlopen(request, timeout=20) as reply:
            return reply.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, TimeoutError):
        return 0


def _page(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "agentic-office"}), timeout=20) as reply:
            return reply.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError):
        return ""


def apis(base, slug, design=None):
    """(address, data to send or None, status that is right) for the APIs of a project."""
    wrong = {"password": "not-the-password"}
    if design is None:  # a shop
        return [(f"{base}/products/{slug}", None, 200), (f"{base}/manage/{slug}", wrong, 401)]
    found = [(f"{base}/api/{slug}/schema", None, 200), (f"{base}/apimanage/{slug}", wrong, 401)]
    for c in design["collections"]:  # catalogs are public, what visitors send is not
        found.append((f"{base}/api/{slug}/{c['name']}", None, 200 if c["kind"] == "catalog" else 404))
    return found


def live(link, files, checks=()):
    """Open every page on the live address and call the APIs. Returns (tests passed, problems)."""
    react = "package.json" in files
    pages = ["index.html"] if react else [name for name in files if name.endswith((".html", ".css"))]
    wanted = [(f"{link}/{name}", None, 200) for name in pages] + list(checks)
    passed, found = 0, []
    # a new Vercel address can answer "not found" for some seconds after the deploy
    for _ in range(10):
        if not files or _status(f"{link}/index.html") == 200:
            break
        time.sleep(3)
    if react:  # the built script and style sheet must be there too
        assets = re.findall(r"""(?:src|href)=["'](/assets/[^"']+)""", _page(link))
        if not assets:
            found.append("the React app was not built")
        wanted += [(link + path, None, 200) for path in assets]
    for url, body, right in wanted:
        got = _status(url, body)
        if got != right:  # one more try before calling it a failure
            time.sleep(3)
            got = _status(url, body)
        if got == right:
            passed += 1
        else:
            found.append(f"{url.split('/', 3)[-1]} answered {got or 'nothing'}, expected {right}")
    return passed, found
