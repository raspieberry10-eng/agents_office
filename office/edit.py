"""Change a website that is already live, from one instruction of the Owner.

The files are read from the project's GitHub repo, the Developer agent rewrites the pages that need it, they are
checked, pushed and deployed again. Shop, app and admin pages and every script stay exactly as they are.
"""
import base64
import os
import re

from . import project

SLUG = re.compile(r"office-run-\d+-[0-9a-f]{6}")
EDITABLE = ["style.css", *project.PAGES]


def change(slug, instruction, developer, reviewer, say=project.quiet):
    github, vercel = os.getenv("GITHUB_TOKEN"), os.getenv("VERCEL_TOKEN")
    if not (github and vercel):
        raise RuntimeError("changing a website needs GITHUB_TOKEN and VERCEL_TOKEN")
    if not SLUG.fullmatch(slug):
        raise ValueError("this website has no repository, so it cannot be changed")
    say("Reading the code from GitHub...")
    owner = project._api("https://api.github.com/user", github)["login"]
    base = f"https://api.github.com/repos/{owner}/{slug}/contents"
    listed = [f for f in project._api(base, github) if f["type"] == "file" and f["name"].endswith((".html", ".css"))]
    files, shas = {}, {}
    for item in listed:
        got = project._api(f"{base}/{item['name']}", github)
        files[item["name"]], shas[item["name"]] = base64.b64decode(got["content"]).decode(), got["sha"]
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

    say("Pushing the change to GitHub...")
    for name, text in changed.items():
        project._api(f"{base}/{name}", github, {"message": f"Change: {instruction[:60]}", "sha": shas[name],
                     "content": base64.b64encode(text.encode()).decode()}, "PUT")
    say("Deploying to Vercel again...")
    link = project.deploy_to_vercel(slug, {**files, **changed}, vercel)
    return {"link": link, "repo": f"https://github.com/{owner}/{slug}", "changed": list(changed)}
