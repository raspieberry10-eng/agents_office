"""Change a website that is already live, from one instruction of the Owner.

The files are read from the project's GitHub repo, the Developer agent rewrites the pages that need it, they are
checked, pushed and deployed again. Shop, app and admin pages and every script stay exactly as they are.
"""
import base64
import json
import os
import re
import secrets

from . import project, react_site

SLUG = re.compile(r"office-run-\d+-[0-9a-f]{6}")
EDITABLE = ["style.css", *project.PAGES]


def _repo(slug):
    """The tokens, the repo's API address and its editable files with their version ids."""
    github, vercel = os.getenv("GITHUB_TOKEN"), os.getenv("VERCEL_TOKEN")
    if not (github and vercel):
        raise RuntimeError("changing a website needs GITHUB_TOKEN and VERCEL_TOKEN")
    if not SLUG.fullmatch(slug):
        raise ValueError("this website has no repository, so it cannot be changed")
    owner = project._api("https://api.github.com/user", github)["login"]
    base = f"https://api.github.com/repos/{owner}/{slug}/contents"
    listed = [f for f in project._api(base, github) if f["type"] == "file"]
    if any(f["name"] == "package.json" for f in listed):  # a React app: every file is needed to build it again
        tree = project._api(f"{base.rsplit('/', 1)[0]}/git/trees/HEAD?recursive=1", github)["tree"]
        paths = [f["path"] for f in tree if f["type"] == "blob"]
    else:
        paths = [f["name"] for f in listed if f["name"].endswith((".html", ".css"))]
    files, shas = {}, {}
    for path in paths:
        got = project._api(f"{base}/{path}", github)
        files[path], shas[path] = base64.b64decode(got["content"]).decode(), got["sha"]
    return github, vercel, owner, base, files, shas


def _publish(slug, owner, base, github, vercel, files, shas, changed, message, say):
    say("Pushing to GitHub...")
    for name, text in changed.items():
        project._api(f"{base}/{name}", github, {"message": message, "sha": shas[name],
                     "content": base64.b64encode(text.encode()).decode()}, "PUT")
    say("Deploying to Vercel again...")
    link = project.deploy_to_vercel(slug, {**files, **changed}, vercel)
    return {"link": link, "repo": f"https://github.com/{owner}/{slug}", "changed": list(changed)}


def undo(slug, say=project.quiet):
    """Put back what the last not yet undone change replaced, using the history in GitHub."""
    say("Reading the history from GitHub...")
    github, vercel, owner, base, files, shas = _repo(slug)
    api = base.rsplit("/", 1)[0]
    commits = project._api(f"{api}/commits?per_page=100", github)
    marks = [(re.match(r"(Change|Undo) ([0-9a-f]{6})", c["commit"]["message"]), c) for c in commits]
    undone = {m.group(2) for m, _ in marks if m and m.group(1) == "Undo"}
    last = next((m.group(2) for m, _ in marks if m and m.group(1) == "Change" and m.group(2) not in undone), None)
    if last is None:
        raise ValueError("there is no change to undo")
    restored = {}
    for m, commit in marks:  # newest first, so the oldest version of each file is what stays
        if m and m.group(1) == "Change" and m.group(2) == last:
            before = commit["parents"][0]["sha"]
            for item in project._api(f"{api}/commits/{commit['sha']}", github)["files"]:
                got = project._api(f"{base}/{item['filename']}?ref={before}", github)
                restored[item["filename"]] = base64.b64decode(got["content"]).decode()
    say(f"Putting back: {', '.join(restored)}")
    return _publish(slug, owner, base, github, vercel, files, shas, restored, f"Undo {last}", say)


def _change_content(old, instruction, developer, reviewer, say):
    """A React app: the Developer agent rewrites the content the components show."""
    task = (f"The Owner asks: {instruction}\nHere is content.json of the website:\n{old}\nReply with the whole updated "
            f'JSON and nothing else, with the same shape. Change only what was asked. "theme" is one of '
            f'{", ".join(react_site.THEMES)}. "look" is the design, one of {", ".join(react_site.LOOKS)}. '
            'A banner line goes in "notice".')
    say("Developer agent is changing the content of the React app...")
    new = project.make_file(developer, reviewer, "content.json", task, react_site.clean, lambda content: [], say,
                            fallback={})
    for key in ("look", "layout", "pages"):  # a forgotten design or page stays as it was
        if new and key in json.loads(old):
            new.setdefault(key, json.loads(old)[key])
    if not new or new == json.loads(old):
        raise RuntimeError("nothing was changed, try saying it in another way")
    say("Done: content.json, checks passed", json.dumps(new, indent=2))
    return {react_site.CONTENT: json.dumps(new, indent=2, ensure_ascii=False)}


def change(slug, instruction, developer, reviewer, say=project.quiet):
    say("Reading the code from GitHub...")
    github, vercel, owner, base, files, shas = _repo(slug)
    message = f"Change {secrets.token_hex(3)}: {instruction[:60]}"
    if react_site.CONTENT in files:
        changed = _change_content(files[react_site.CONTENT], instruction, developer, reviewer, say)
        return _publish(slug, owner, base, github, vercel, files, shas, changed, message, say)
    editable = [n for n in EDITABLE if n in files]

    answer = developer.invoke({"task": f"The website has these files: {', '.join(editable)}. The Owner asks: "
                                       f"{instruction}\nReply with only the names of the files that must change."})
    targets = [n for n in editable if n in answer][:3] or ["index.html"]
    say(f"Developer agent will change: {', '.join(targets)}")

    changed = {}
    for name in targets:
        old = files[name]
        scripts = re.findall(r"<script\b.*?</script>", old, flags=re.S | re.I)
        bare = re.sub(r"<script\b.*?</script>", "", old, flags=re.S | re.I)
        task = (f"The Owner asks: {instruction}\nHere is the file {name}:\n{bare}\nReply with the whole updated file "
                "and nothing else. Change only what was asked; keep every link, class and form field as it is.")
        if name == "style.css":
            read, check = project._code, lambda t: [] if "{" in t and t.count("{") == t.count("}") else ["it is incomplete"]
        else:
            read = lambda a: project._code(a, "html")
            check = lambda t, name=name, form="<form" in old.lower(): project.page_problems(name, t, set(files), form)
        say(f"Developer agent is changing {name}...")
        new = project.make_file(developer, reviewer, name, task, read, check, say, fallback="")
        if not new:
            say(f"{name} could not be changed safely, so it stays as it was.")
            continue
        for script in scripts:  # the database connection is put back untouched
            new = new.replace("</body>", script + "\n</body>", 1) if "</body>" in new else new + script
        if new.strip() != old.strip():
            changed[name] = new
            say(f"Done: {name}, checks passed", new)
    if not changed:
        raise RuntimeError("nothing was changed, try saying it in another way")

    return _publish(slug, owner, base, github, vercel, files, shas, changed, message, say)
