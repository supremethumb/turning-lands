"""Looks over dist/ before anything goes out.

    python3 build.py && python3 tools/check.py
    python3 tools/check.py --words /path/to/private-words.txt

The word list is private and never belongs in this repository: this file only says how it is used.
One word or phrase a line, "#" for notes. A hit anywhere in the pages, the writing or the file names stops the check.
"""
import html
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")
HANJA = re.compile("[\u3400-\u4DBF\u4E00-\u9FFF]")
OUTSIDE = {"supremethumb.github.io"}
bad = []


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.ids, self.alt = [], set(), 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        for k in ("href", "src"):
            if a.get(k):
                self.found.append(a[k])
        if tag == "img" and "alt" not in a:
            self.alt += 1


pages = sorted(DIST.rglob("*.html"))
for f in pages:
    raw = f.read_text()
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    name = f.relative_to(DIST)
    for label, rx in (("emoji", EMOJI), ("hanja", HANJA)):
        if m := rx.search(text):
            bad.append(f"{name}: {label} {m.group()!r} in ...{text[max(0, m.start() - 20):m.end() + 20].strip()}...")
    p = Links()
    p.feed(raw)
    if p.alt:
        bad.append(f"{name}: {p.alt} pictures without alt")
    for u in p.found:
        if re.match(r"https?:", u):
            if u.split("/")[2] not in OUTSIDE:
                bad.append(f"{name}: leads outside: {u}")
        elif u.startswith("#"):
            if f"v-{u[1:]}" not in p.ids:
                bad.append(f"{name}: no page for {u}")
        elif not (f.parent / unquote(re.split("[?#]", u)[0])).exists():
            bad.append(f"{name}: missing {u}")

if "--words" in sys.argv:
    words = [w.split("#")[0].strip() for w in Path(sys.argv[sys.argv.index("--words") + 1]).read_text().splitlines()]
    words = [w for w in words if w]
    own = [q for q in ROOT.rglob("*") if q.is_file() and ".git/" not in q.as_posix() and q.suffix in {".md", ".yml", ".json", ".py", ".js", ".css", ".html", ".txt"}
           and "OFL" not in q.name]
    names = " ".join(q.relative_to(ROOT).as_posix() for q in ROOT.rglob("*") if ".git/" not in q.as_posix())
    for w in words:
        rx = re.compile(re.escape(w) if re.search("[가-힣]", w) else rf"(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])", re.I)
        for q in own:
            if m := rx.search(q.read_text()):
                bad.append(f"private word [{w}] in {q.relative_to(ROOT)}: line {q.read_text()[:m.start()].count(chr(10)) + 1}")
        if rx.search(names):
            bad.append(f"private word [{w}] in a file name")
    print(f"{len(words)} private words checked in {len(own)} files")

print(f"{len(pages)} pages, {len(bad)} problems")
print("\n".join(bad[:60]))
sys.exit(bool(bad))
