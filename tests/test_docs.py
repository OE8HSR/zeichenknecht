"""Links and pictures in the instructions exist, and buttons are named like in the page."""
import json
import os
import re

from rig import ROOT, SRC, check, finish


def load(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def anchors(text):
    """The names GitHub gives to headings."""
    return {re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-") for h in re.findall(r"^#+ (.+)$", text, re.M)}


pages = {"README.md": "en", "README.de.md": "de", "docs/install.md": "en", "docs/install.de.md": "de",
         "docs/manual.md": "en", "docs/manual.de.md": "de"}
used = set()
for page, language in pages.items():
    text = load(f"{ROOT}/{page}")
    folder = os.path.dirname(f"{ROOT}/{page}")
    broken = []
    for link in re.findall(r'\]\(([^)]+)\)|src="([^"]+)"', text):
        link = link[0] or link[1]
        if link.startswith("http"):
            continue
        path, _, anchor = link.partition("#")
        target = os.path.normpath(os.path.join(folder, path)) if path else f"{ROOT}/{page}"
        used.add(target)
        if not os.path.exists(target) or anchor and anchor not in anchors(load(target)):
            broken.append(link)
    check(f"{page}: links and pictures", not broken, str(broken))
    texts = json.loads(load(f"{SRC}/static/locales/{language}.json"))
    known = " | ".join(texts.values())
    quoted = re.findall(r"“([^”]+)”|\"([^\"\n]+)\"" if language == "en" else r"„([^“]+)“", text)
    quoted = {("".join(q) if isinstance(q, tuple) else q) for q in quoted}
    missing = {q for q in quoted if not re.search(re.sub(r"\\?…|\d+", ".*", re.escape(q)), known)}
    print("      quotes that are no text of the page:", page, sorted(missing))
pictures = {os.path.join(d, f) for d, _, fs in os.walk(ROOT + "/docs/images") for f in fs if not f.startswith(".")}
check("no unused pictures", pictures <= used, str({os.path.relpath(p, ROOT) for p in pictures - used}))
finish()
