"""Builds the site into dist/.

    pip install -r requirements.txt
    python3 build.py              the site, many pages
    python3 build.py --preview    the same pages in one file (for a private look before publishing)

Writing goes in content/ko and content/en. See AGENTS.md before you add anything.
"""
import html
import json
import re
import shutil
import sys
from pathlib import Path

import markdown
import yaml
from fontTools import subset

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
SITE = yaml.safe_load((ROOT / "content/site.yml").read_text())
SECTION = {s["id"]: s for s in SITE["sections"]}
SECTIONS = list(SECTION)
ART = json.loads((ROOT / "assets/art/art.json").read_text())
SIGNS = json.loads((ROOT / "content/signs.json").read_text())
UI = yaml.safe_load((ROOT / "content/ui.yml").read_text())
BLOG = "https://supremethumb.github.io/00_lab/projects/turning-lands/"
BACK = {"wood": "forest", "fire": "ash", "earth": "mire", "metal": "peaks", "water": "deep"}
FIELD = {"wood": "thornwild", "fire": "ember_road", "earth": "marsh", "metal": "third_gate", "water": "twin_bridges"}


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def read(path: Path) -> tuple[dict, str]:
    """The lines between the two --- marks: "name: value", "name: [a, b]", or "name:" and then "  - " lines.
    Values are plain text, so quotes and colons inside them are safe."""
    _, head, body = path.read_text().split("---\n", 2)
    meta, key = {}, ""
    for n, line in enumerate(head.splitlines(), 2):
        if not line.strip():
            continue
        if line.startswith("  - "):
            meta[key].append(line[4:].strip())
            continue
        key, colon, value = line.partition(":")
        if not colon or " " in key:
            raise SystemExit(f"{path}:{n}: cannot read this line: {line}")
        value = value.strip()
        meta[key] = ([] if not value else [x.strip() for x in value[1:-1].split(",") if x.strip()] if value.startswith("[")
                     else int(value) if value.isdigit() else value)
    return meta, body.strip()


class Site:
    def __init__(self, preview: bool):
        self.preview = preview
        self.pages = {"ko": {}, "en": {}}
        self.intro = {lang: {f.parent.name: read(f) for f in (ROOT / f"content/{lang}").glob("*/_intro.md")} for lang in self.pages}
        for f in sorted((ROOT / "content/ko").rglob("*.md")):
            if f.name.startswith("_"):
                continue
            pid = f.relative_to(ROOT / "content/ko").with_suffix("").as_posix()
            meta, body = read(f)
            self.pages["ko"][pid] = {**meta, "id": pid, "body": body, "real": "ko"}
            en = ROOT / f"content/en/{pid}.md"
            if en.exists():
                m2, b2 = read(en)
                self.pages["en"][pid] = {**meta, **m2, "id": pid, "body": b2, "real": "en"}
            else:
                self.pages["en"][pid] = {**self.pages["ko"][pid]}
        for lang in self.pages:
            for pid, p in self.pages[lang].items():
                for s in [*p.get("see", []), *p.get("cast", []), *(f"games/{g}" for g in p.get("games", []))]:
                    if s not in self.pages["ko"] and s not in SECTION:
                        raise SystemExit(f"{pid}: {s} does not exist")
                if p.get("art") and not self.poses(p["art"]):
                    raise SystemExit(f"{pid}: no picture called {p['art']} in assets/art")

    # --- addresses -------------------------------------------------------------------------------
    def url(self, pid: str, lang: str) -> str:
        if self.preview:
            return "#" + ("en-" if lang == "en" else "") + pid.replace("/", "-")
        path = "index.html" if pid == "home" else f"{pid}.html" if pid not in SECTIONS else f"{pid}/index.html"
        return self.base + ("en/" if lang == "en" else "") + path

    def asset(self, path: str) -> str:
        return ("" if self.preview else self.base) + "assets/" + path

    def of(self, section: str, lang: str) -> list[dict]:
        return sorted((p for k, p in self.pages[lang].items() if k.startswith(section + "/")), key=lambda p: p["order"])

    # --- pieces ----------------------------------------------------------------------------------
    def prose(self, text: str) -> str:
        out = markdown.markdown(text, extensions=["sane_lists"])
        out = out.replace("____", '<span class="blank"></span>')
        return re.sub(r'<a href="(https?://[^"]+)"', r'<a rel="noopener" href="\1"', out)

    def acts(self, names, t) -> str:
        return '<div class="acts">' + "".join(
            f'<button type="button" data-act="{n}">{esc(t["acts"][n])}</button>' for n in names) + "</div>"

    def stage(self, kind: str, acts, t, **data) -> str:
        d = "".join(f' data-{k}="{esc(v)}"' for k, v in data.items())
        label = esc(t["stage_label"])
        return (f'<figure class="stage stage-{kind}" data-stage="{kind}"{d}><div class="screen"><canvas role="img" aria-label="{label}"></canvas></div>'
                + (self.acts(acts, t) if acts else "") + "</figure>")

    def poses(self, art: str) -> list[str]:
        """The first is how someone stands, the last is what they do when you touch them."""
        order = ["1", "1b"] if f"{art}_1b" in ART else ["0", "1", "2"]
        return [n for n in order if f"{art}_{n}" in ART]

    def fig(self, art: str, shape: float, poses=None, fit=(.94, .88), alt="", cls="", lazy=True) -> str:
        """Someone standing in a box whose width is `shape` times its height. Every pose keeps the same size and the same feet."""
        poses = poses or self.poses(art)
        load = ' loading="lazy"' if lazy else ""
        first = ART[f"{art}_{poses[0]}"]
        if len(first) == 2:
            return f'<span class="fig full {cls}"><img src="{self.asset(f"art/{art}_{poses[0]}.webp")}" alt="{esc(alt)}" width="{first[0]}" height="{first[1]}"{load}></span>'
        w, h, x = first[2:]
        s = min(fit[0] / w, fit[1] / shape / h)
        left0 = .5 - (x + .5) / 2 * w * s
        out = []
        for i, n in enumerate(poses):
            iw, ih, w1, h1, x1 = ART[f"{art}_{n}"]
            left = left0 + (x * w - x1 * w1) * s
            mark = ("on" if i == 0 else "") + (" hot" if i == len(poses) - 1 and i else "")
            out.append(f'<img class="{mark}" src="{self.asset(f"art/{art}_{n}.webp")}" alt="{esc(alt) if i == 0 else ""}" width="{iw}" height="{ih}" style="width:{w1 * s * 100:.1f}%;left:{left * 100:.1f}%"{load}>')
        return f'<span class="fig {cls}">{"".join(out)}</span>'

    def tags(self, p: dict) -> list[str]:
        return p.get("games") or [SITE["default_game"]]

    def poster(self, p: dict, lang: str, shape=.75, line=True) -> str:
        words = f'<b>{esc(p["title"])}</b>' + (f'<span>{esc(p["line"])}</span>' if line else "")
        return (f'<a class="poster land-{p.get("land", "none")}" href="{self.url(p["id"], lang)}" data-tags="{" ".join(self.tags(p))}">'
                f'<span class="pic" style="aspect-ratio:{shape}">{self.fig(p["art"], shape)}</span><span class="t">{words}</span></a>')

    def card(self, p: dict, lang: str) -> str:
        """A wide painting with words under it."""
        img = f'<img src="{self.asset(f"scene/{p["scene"]}.webp")}" alt="" width="1200" height="675" loading="lazy">' if p.get("scene") else ""
        return (f'<a class="card land-{p.get("land", "none")}" href="{self.url(p["id"], lang)}" data-tags="{" ".join([*self.tags(p), p.get("genre", "")]).strip()}">{img}'
                f'<span class="t"><b>{esc(p["title"])}</b><span>{esc(p["line"])}</span></span></a>')

    def tile(self, pid: str, lang: str) -> str:
        """Whatever the page is, its best small picture. Also takes a whole section."""
        if pid in SECTION:
            s = UI[lang]["sections"][pid]
            return self.card({"id": pid, "title": s["title"], "line": s["line"], "scene": SECTION[pid].get("cover", "threads")}, lang)
        p = self.pages[lang][pid]
        return self.poster(p, lang, 1.2) if p.get("art") else self.card(p, lang)

    def gallery(self, rows: list[dict], lang: str, sec: str, small=False) -> str:
        s = SECTION[sec]
        if s["look"] != "poster":
            return '<div class="cards">' + "".join(self.card(p, lang) for p in rows) + "</div>"
        return f'<div class="posters{" small" if small else ""}">' + "".join(self.poster(p, lang, s["shape"], not small) for p in rows) + "</div>"

    def sift(self, lang: str, names: list[tuple[str, str]]) -> str:
        """Buttons that narrow a list. They only show once there is something to choose between."""
        if len(names) < 2:
            return ""
        return ('<div class="sift picker"><button type="button" data-sift="" aria-pressed="true">' + esc(UI[lang]["all"]) + "</button>"
                + "".join(f'<button type="button" data-sift="{esc(k)}" aria-pressed="false">{esc(v)}</button>' for k, v in names) + "</div>")

    def by_game(self, rows: list[dict], lang: str) -> str:
        used = {g for p in rows for g in self.tags(p)}
        return self.sift(lang, [(g["id"].split("/")[1], g["title"]) for g in self.of("games", lang) if g["id"].split("/")[1] in used])

    def notes(self, p: dict, t: dict) -> str:
        if not p.get("seen") and not p.get("heard"):
            return ""
        col = lambda k: f'<div><h2>{esc(t[k])}</h2><ul>' + "".join(f"<li>{esc(x)}</li>" for x in p.get(k, [])) + "</ul></div>"
        return f'<section class="notes">{col("seen")}{col("heard")}</section>'

    def extra(self, p: dict, lang: str, t: dict) -> str:
        e = p.get("extra")
        if e == "suns":
            items = "".join(f'<li class="land-{l}"><i></i>{esc(n[lang])}</li>' for l, n in SIGNS["suns"])
            return f'<section class="suns"><h2>{esc(t["suns"])}</h2><ol>{items}</ol></section>'
        return ""

    def forms(self, art: str, lang: str) -> str:
        """The four looks of a Starsign. The last two leave the game as black shapes only."""
        t = UI[lang]["forms"]
        looks = [["0", "0b"], ["1", "1b"], ["2"], ["3"]]
        items = "".join(f'<li{" class=dark" if i > 1 else ""}><span class="pic" style="aspect-ratio:.8">{self.fig(art, .8, p)}</span><b>{esc(t["names"][i])}</b></li>' for i, p in enumerate(looks))
        return f'<section class="band forms"><h2>{esc(t["title"])}</h2><p class="under">{esc(t["line"])}</p><ol>{items}</ol></section>'

    def pair(self, i: int, kind: str, lang: str) -> str:
        """Two Starsigns face to face, saying what they say to each other in the game."""
        S = SIGNS["signs"]
        me, you = S[i], S[S[i][kind]]
        t = UI[lang]
        side = lambda s, cls: (f'<{"a" if cls else "div"} class="one land-{s["land"]}"' + (f' href="{self.url("signs/" + s["id"], lang)}"' if cls else "") + ">"
                               + (f'<q>{esc(s[f"{kind}_{lang}"])}</q>' if s.get(f"{kind}_{lang}") else "")
                               + f'<span class="pic" style="aspect-ratio:.72">{self.fig(f"s{S.index(s):02d}", .72, ["1b" if kind == "clash" else "1"], fit=(1.7, .66))}</span><b>{esc(s[lang])}</b></{"a" if cls else "div"}>')
        return f'<div class="pair {kind}"><h2>{esc(t[kind])}</h2><div class="two">{side(me, "")}{side(you, "go")}</div></div>'

    # --- pages -----------------------------------------------------------------------------------
    def entry(self, p: dict, lang: str) -> str:
        t = UI[lang]
        sec = p["id"].split("/")[0]
        land = p.get("land", "none")
        if sec == "games":
            return self.game(p, lang)
        big = bool(p.get("art")) and not p.get("scene")
        top = f'<div class="name"><h1>{esc(p["title"])}</h1><p>{esc(p.get("sub", ""))}</p></div>'
        if big:
            shape = SECTION[sec].get("shape", 1)
            walk = " data-walk" if f'{p["art"]}_2' in ART and f'{p["art"]}_1b' not in ART else ""
            head = (f'<header class="big"><img class="back" src="{self.asset(f"scene/{BACK.get(land, "threads")}.webp")}" alt="" width="1200" height="675">'
                    f'<div class="in"><div class="name"><p>{esc(p.get("sub", ""))}</p><h1>{esc(p["title"])}</h1><p class="say">{esc(p["line"])}</p></div>'
                    f'<button type="button" class="show" aria-label="{esc(t["poke"].format(p["title"]))}" style="--shape:{max(shape, .9)}"{walk}>{self.fig(p["art"], max(shape, .9), fit=(1, .9), alt=p["title"], lazy=False)}</button></div></header>')
        elif p.get("extra") == "river":
            head = '<header class="plate live">' + self.stage("river", [], t, s="river_shape", map="marsh") + top + "</header>"
        else:
            over = '<canvas class="threads" data-stage="threads"></canvas>' if p.get("extra") == "threads" else ""
            head = (f'<header class="plate"><img src="{self.asset(f"scene/{p["scene"]}.webp")}" alt="" width="1200" height="675">{over}{top}</header>')
        side = ""
        if big:
            pass
        elif p.get("art") and p.get("sprite"):
            walk = " data-walk" if p["sprite"].startswith("w_") else ""
            shape = 1.15 if p["sprite"].startswith("leader") else .85
            side = f'<button type="button" class="show portrait" aria-label="{esc(t["poke"].format(p["title"]))}" style="--shape:{shape}"{walk}>{self.fig(p["art"], shape, alt=p["title"])}</button>'
            if p["sprite"].startswith("leader"):
                side += self.stage("gate", ["idle", "attack", "skill", "guard"], t, s=p["sprite"], map=self.pages["ko"][p["see"][0]].get("map", ""))
            else:
                side += self.stage("road", ["idle", "walk", "attack"], t, s=p["sprite"], map=FIELD[land])
        elif sec == "world" and p.get("map"):
            side = f'<figure class="map"><img class="px" src="{self.asset(f"map/{p["map"]}.png")}" alt="{esc(t["map_alt"].format(p["title"]))}" width="480" height="270"></figure>'
        elif p.get("art"):
            side = f'<figure class="face">{self.fig(p["art"], .75, alt=p["title"])}</figure>'
        quote = f'<blockquote class="pact">{esc(p["quote"])}</blockquote>' if p.get("quote") else ""
        ko_only = f'<p class="konly">{esc(t["ko_only"])}</p>' if p["real"] != lang else ""
        rows = self.of(sec, lang)
        i = [r["id"] for r in rows].index(p["id"])
        pn = "".join(f'<a class="{c}" href="{self.url(rows[j]["id"], lang)}"><span>{esc(t[c])}</span>{esc(rows[j]["title"])}</a>'
                     for c, j in (("prev", i - 1), ("next", i + 1)) if 0 <= j < len(rows))
        here = {q["id"] for q in self.locals(land, lang)} if sec == "world" else set()
        see = "".join(self.tile(s, lang) for s in p.get("see", []) if s != "motion" and s not in here)
        go = f'<p class="more"><a class="btn" href="{self.url("motion", lang)}">{esc(t["home"]["motion_more"])}</a></p>' if "motion" in p.get("see", []) else ""
        cls = "book" + ("" if side else " solo")
        lead = "" if big else f'<p class="lead">{esc(p["line"])}</p>'
        prose = f'<div class="prose">{ko_only}{lead}{quote}{self.prose(p["body"])}</div>'
        after = ""
        if big and p.get("sprite"):
            after = f'<section class="band moves"><h2>{esc(t["ingame"])}</h2></section>' + self.stage("road", ["walk", "attack", "hit", "death"], t, s=p["sprite"], map=p["map"])
        if sec == "signs":
            n = int(p["art"][1:])
            after = (f'<section class="band ties">{self.pair(n, "bond", lang)}{self.pair(n, "clash", lang)}</section>' + self.forms(p["art"], lang)
                     + f'<section class="band moves"><h2>{esc(t["ingame"])}</h2>{self.stage("signs", ["idle", "attack", "skill", "stall"], t, s=f"b{n:02d}")}</section>')
        if sec == "world" and p.get("land"):
            after = self.lives(self.locals(land, lang), t["lives"], lang)
        games = [self.pages[lang][f"games/{g}"] for g in self.tags(p)]
        if len(self.of("games", lang)) > 1:
            after += f'<p class="band from">{esc(t["from"])} ' + " ".join(f'<a href="{self.url(g["id"], lang)}">{esc(g["title"])}</a>' for g in games) + "</p>"
        if side:
            prose = f'<div class="two"><div class="side">{side}</div>{prose}</div>'
        return (f'<article class="entry land-{land}">{head}<div class="{cls}">{prose}'
                + self.extra(p, lang, t) + self.notes(p, t) + "</div>" + after
                + (f'<section class="band see"><h2>{esc(t["see"])}</h2><div class="mix">{see}</div>{go}</section>' if see else "")
                + f'<nav class="pn">{pn}</nav></article>')

    def locals(self, land: str, lang: str) -> list[dict]:
        """Everyone with a figure who belongs to a land. A page with no land has none."""
        return [q for s in SECTIONS if SECTION[s]["look"] == "poster" for q in self.of(s, lang) if land != "none" and q.get("land") == land]

    def lives(self, rows: list[dict], title: str, lang: str) -> str:
        if not rows:
            return ""
        return f'<section class="band"><h2>{esc(title)}</h2><div class="posters small">' + "".join(self.poster(q, lang, .8, False) for q in rows) + "</div></section>"

    def listing(self, sec: str, lang: str) -> str:
        t = UI[lang]
        s = t["sections"][sec]
        look = SECTION[sec]
        rows = self.of(sec, lang)
        intro = self.intro[lang].get(sec) or self.intro["ko"].get(sec)
        out = f'<header class="title"><h1>{esc(s["title"])}</h1><p>{esc(s["line"])}</p></header>'
        if look["look"] == "shelf":
            kinds = list(dict.fromkeys(p["genre"] for p in rows))
            out += f'<div class="band">{self.sift(lang, [(k, t["genres"][k]) for k in kinds])}{self.shelf(lang)}</div>'
            return f'<div class="list list-{sec}">{out}</div>'
        if sift := self.by_game(rows, lang):
            out += f'<div class="band tight">{sift}</div>'
        if look.get("groups"):
            for g in look["groups"]:
                out += f'<section class="band"><h2>{esc(t["groups"][g])}</h2>{self.gallery([p for p in rows if p["group"] == g], lang, sec)}</section>'
        else:
            out += f'<section class="band">{self.gallery(rows, lang, sec)}</section>'
        if intro:
            meta, body = intro
            out += f'<div class="book solo loose"><div class="prose"><p class="lead">{esc(meta["line"])}</p>{self.prose(body)}</div>{self.notes(meta, t)}</div>'
        if sec == "beasts":
            out += f'<section class="beasts"><div class="band"><h2>{esc(t["motion"]["parade_t"])}</h2><p class="under">{esc(t["home"]["parade"])}</p></div>{self.parade(lang)}</section>'
        return f'<div class="list list-{sec}">{out}</div>'

    def parade(self, lang: str) -> str:
        return self.stage("parade", [], UI[lang], map="ember_road", go=json.dumps({p["sprite"]: self.url(p["id"], lang) for p in self.of("beasts", lang) if p.get("sprite")}))

    # --- games -----------------------------------------------------------------------------------
    def facts(self, p: dict, t: dict) -> str:
        rows = [(t["facts"]["genre"], t["genres"][p["genre"]])] + [(t["facts"][k], p[k]) for k in ("status", "platform") if p.get(k)]
        return '<dl class="facts">' + "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in rows) + "</dl>"

    def shelf(self, lang: str) -> str:
        t = UI[lang]
        out = []
        for p in self.of("games", lang):
            cast = "".join(self.fig(self.pages["ko"][c]["art"], .6, fit=(1.2, .95)) for c in p.get("cast", [])[:4] if len(ART[self.pages["ko"][c]["art"] + "_" + self.poses(self.pages["ko"][c]["art"])[0]]) > 2)
            out.append(f'<a class="box land-{p.get("land", "none")}" href="{self.url(p["id"], lang)}" data-tags="{esc(p["genre"])}"><img src="{self.asset(f"scene/{p["scene"]}.webp")}" alt="" width="1200" height="675" loading="lazy">'
                       f'<span class="crew">{cast}</span><span class="t"><i>{esc(t["genres"][p["genre"]])}</i><b>{esc(p["title"])}</b><span>{esc(p["line"])}</span></span></a>')
        return f'<div class="shelf">{"".join(out)}</div>'

    def game(self, p: dict, lang: str) -> str:
        """A game gathers its own page: whatever names it shows up here by itself."""
        t = UI[lang]
        slug = p["id"].split("/")[1]
        ko_only = f'<p class="konly">{esc(t["ko_only"])}</p>' if p["real"] != lang else ""
        links = "".join(f'<a class="btn{" gold" if k == "page" else ""}" rel="noopener" href="{esc(p[k])}">{esc(t[v])}</a>' for k, v in (("page", "game"), ("making", "making")) if p.get(k))
        cast = "".join(f'<section class="band"><h2><a href="{self.url(s, lang)}">{esc(t["sections"][s]["title"])}</a></h2>{self.gallery(rows, lang, s, small=True)}</section>'
                       for s in SECTIONS if SECTION[s]["look"] in ("poster", "scene") and (rows := [q for q in self.of(s, lang) if slug in self.tags(q)]))
        return (f'<article class="entry land-{p.get("land", "none")}"><header class="plate"><img src="{self.asset(f"scene/{p["scene"]}.webp")}" alt="" width="1200" height="675">'
                f'<div class="name"><h1>{esc(p["title"])}</h1><p>{esc(p.get("sub", ""))}</p></div></header>'
                f'<div class="book solo"><div class="prose">{ko_only}<p class="lead">{esc(p["line"])}</p>{self.prose(p["body"])}</div>{self.facts(p, t)}<p class="links">{links}</p></div>{cast}</article>')

    def world_map(self, lang: str) -> str:
        spots = {"world/hushing-deep": (50, 14), "world/thornwild": (80, 44), "world/mirelands": (50, 50), "world/anvilspine": (18, 42), "world/cinderreach": (50, 85)}
        pins = "".join(f'<a class="pin land-{self.pages[lang][k]["land"]}" style="left:{x}%;top:{y}%" href="{self.url(k, lang)}">{esc(self.pages[lang][k]["title"])}</a>'
                       for k, (x, y) in spots.items())
        return f'<div class="atlas"><img class="px" src="{self.asset("map/world.png")}" alt="{esc(UI[lang]["world_alt"])}" width="480" height="270">{pins}</div>'

    def lineup(self, lang: str) -> str:
        out = []
        for i, s in enumerate(SIGNS["signs"]):
            out.append(f'<button type="button" class="land-{s["land"]}" data-name="{esc(s[lang])}" data-bark="{esc(s["bark_" + lang])}" aria-label="{esc(s[lang])}">{self.fig(f"s{i:02d}", .5, fit=(9, .97), lazy=False)}</button>')
        return f'<div class="lineup">{"".join(out)}</div>'

    def select(self, lang: str) -> str:
        """Everyone in one place: a small picture each, and whoever you press stands up big."""
        t = UI[lang]
        rows, panels = [], []
        for name, people in [(t["sections"]["signs"]["title"], self.of("signs", lang))] + [(t["groups"][g], [p for p in self.of("people", lang) if p["group"] == g]) for g in SECTION["people"]["groups"]] + [(t["sections"]["beasts"]["title"], self.of("beasts", lang))]:
            tiles = []
            for p in people:
                first = p["id"] == SITE.get("first", people[0]["id"])
                pic = (f'<img src="{self.asset(f"face/{p["face"]}.webp")}" alt="" width="180" height="180" loading="lazy">' if p.get("face")
                       else self.fig(p["art"], 1, ["0"], fit=(.94, .94)))
                tiles.append(f'<button type="button" class="land-{p.get("land", "none")}" data-who="{p["id"]}" aria-pressed="{str(first).lower()}" aria-label="{esc(p["title"])}">{pic}</button>')
                panels.append(f'<div class="panel land-{p.get("land", "none")}" data-panel="{p["id"]}"{"" if first else " hidden"}><span class="pic" style="aspect-ratio:1">{self.fig(p["art"], 1, fit=(1.05, .92))}</span>'
                              f'<div class="w"><p class="sub">{esc(p.get("sub", ""))}</p><h3>{esc(p["title"])}</h3><p>{esc(p["line"])}</p><a class="btn gold" href="{self.url(p["id"], lang)}">{esc(t["home"]["read"])}</a></div></div>')
            rows.append(f'<div class="row"><h3>{esc(name)}</h3><div class="tiles">{"".join(tiles)}</div></div>')
        return f'<div class="select"><div class="panels" aria-live="polite">{"".join(panels)}</div><div class="roster">{"".join(rows)}</div></div>'

    def home(self, lang: str) -> str:
        t = UI[lang]
        h = t["home"]
        P = self.pages[lang]
        more = lambda pid, label: f'<p class="more"><a class="btn" href="{self.url(pid, lang)}">{esc(label)}</a></p>'
        lands = "".join(f'<li class="land-{p["land"]}"><a href="{self.url(p["id"], lang)}"><b>{esc(p["title"])}</b> <span>{esc(p["line"])}</span></a></li>'
                        for p in self.of("world", lang) if p.get("land"))
        rum = "".join(f'<li><a href="{self.url(p["id"], lang)}"><b>{esc(p["title"])}</b><span>{esc(p["line"])}</span></a></li>' for p in self.of("rumors", lang))
        return f'''<div class="home">
<section class="hero"><img class="px sky" src="{self.asset("map/title.png")}" alt="" width="480" height="270">
<div class="words"><h1>{esc(h["title"])}</h1><p>{esc(h["sub"])}</p></div>
<p class="bark" aria-live="polite">{esc(h["tap"])}</p>{self.lineup(lang)}</section>
<section class="band who"><h2>{esc(h["pick_t"])}</h2><p class="under">{esc(h["pick"])}</p>{self.select(lang)}</section>
<section class="band intro"><img src="{self.asset("scene/ledger.webp")}" alt="" width="1188" height="668" loading="lazy"><div class="paper"><h2>{esc(h["who_t"])}</h2>{self.prose(h["who"])}</div></section>
<section class="beasts"><div class="band"><h2>{esc(t["sections"]["beasts"]["title"])}</h2><p class="under">{esc(h["parade"])}</p></div>{self.parade(lang)}<div class="band">{more("beasts", h["beasts_more"])}</div></section>
<section class="band"><h2>{esc(h["battle_t"])}</h2><p class="under">{esc(h["battle"])}</p>{self.battle(lang)}{more("motion", h["motion_more"])}</section>
<section class="dim"><div class="band"><h2>{esc(h["map_t"])}</h2><p class="under">{esc(h["map"])}</p><div class="mapwrap">{self.world_map(lang)}<ul class="lands">{lands}</ul></div></div></section>
<section class="rumor"><img src="{self.asset("scene/threads.webp")}" alt="" width="1200" height="675" loading="lazy"><canvas class="threads" data-stage="threads"></canvas><div class="band"><h2>{esc(t["sections"]["rumors"]["title"])}</h2><p class="under">{esc(t["sections"]["rumors"]["line"])}</p><ul>{rum}</ul></div></section>
<section class="band"><h2>{esc(t["sections"]["games"]["title"])}</h2><p class="under">{esc(t["sections"]["games"]["line"])}</p>{self.shelf(lang)}{more("story", h["story_more"])}</section>
</div>'''

    def battle(self, lang: str) -> str:
        t = UI[lang]["battle"]
        return (f'<figure class="stage stage-battle" data-stage="battle" data-map="thornwild" data-full="{esc(t["full"])}"><div class="screen"><canvas role="img" aria-label="{esc(t["label"])}"></canvas></div>'
                f'<figcaption><span>{esc(t["held"])} <b data-n="held">0</b></span><span>{esc(t["passed"])} <b data-n="passed">0</b></span><span>{esc(t["burst"])} <b data-n="burst">0</b></span>'
                f'<button type="button" data-act="pause" data-on="{esc(t["go"])}" data-off="{esc(t["pause"])}">{esc(t["pause"])}</button></figcaption></figure>')

    def motion(self, lang: str) -> str:
        t = UI[lang]
        m = t["motion"]
        p = self.pages[lang]["motion"]
        pick = "".join(f'<button type="button" data-pick="{i}">{esc(s[lang])}</button>' for i, s in enumerate(SIGNS["signs"]))
        anc = [q for q in self.of("people", lang) if q["group"] == "ancients"]
        pick2 = "".join(f'<button type="button" data-pick="{q["sprite"]}|{self.pages["ko"][q["see"][0]].get("map")}">{esc(q["title"])}</button>' for q in anc)
        return f'''<div class="motion"><header class="title"><h1>{esc(p["title"])}</h1>{self.prose(p["body"])}</header>
<section class="band"><h2>{esc(m["signs_t"])}</h2><p class="under">{esc(m["signs"])}</p><div class="picker" data-for="signs-{lang}">{pick}</div>{self.stage("signs", ["idle", "attack", "skill", "stall"], t, id=f"signs-{lang}", s="b02")}</section>
<section class="band"><h2>{esc(m["anc_t"])}</h2><p class="under">{esc(m["anc"])}</p><div class="picker" data-for="gate-{lang}">{pick2}</div>{self.stage("gate", ["idle", "attack", "skill", "guard"], t, id=f"gate-{lang}", s="leader_tiger", map="thornwild")}</section>
<section class="beasts"><div class="band"><h2>{esc(m["parade_t"])}</h2><p class="under">{esc(m["parade"])}</p></div>{self.parade(lang)}</section>
<section class="band"><h2>{esc(t["home"]["battle_t"])}</h2><p class="under">{esc(t["home"]["battle"])}</p>{self.battle(lang)}</section></div>'''

    def story(self, lang: str) -> str:
        t = UI[lang]
        s = t["story"]
        p = self.pages[lang]["story"]
        body = p["body"].split("\n", 2)
        pics = ["forest", "peaks", "deep", "mire", "ash", "sky", "kingdoms", "dawn", "threads"]
        sealed = "".join(f'<li><img src="{self.asset(f"scene/{pics[i]}.webp")}" alt="" width="1200" height="675" loading="lazy"><div><b>{esc(s["nth"][i])}</b><p>{esc(x)}</p></div></li>'
                         for i, x in enumerate(s["sayings"]))
        return f'''<div class="story"><article class="first"><header class="plate tall"><img src="{self.asset("scene/warden.webp")}" alt="" width="1200" height="675"><div class="name"><p>{esc(body[0].lstrip("# "))}</p><h1>{esc(body[1])}</h1></div></header>
<div class="book"><div class="prose">{self.prose(body[2])}</div>
<ul class="strip"><li><img src="{self.asset("scene/turned.webp")}" alt="{esc(s["pic1"])}" width="1200" height="675"><span>{esc(s["pic1"])}</span></li><li><img src="{self.asset("scene/sky.webp")}" alt="{esc(s["pic2"])}" width="1200" height="675"><span>{esc(s["pic2"])}</span></li></ul>
<p class="play">{esc(s["play"])} <a rel="noopener" href="{BLOG}game-intro">{esc(s["play_a"])}</a></p></div></article>
<section class="band"><h2>{esc(s["sealed_t"])}</h2><p class="under">{esc(s["sealed"])}</p><ol class="sealed">{sealed}</ol></section></div>'''

    def about(self, lang: str) -> str:
        p = self.pages[lang]["about"]
        return f'<article class="about"><header class="title"><h1>{esc(p["title"])}</h1><p>{esc(p["sub"])}</p></header><div class="book solo"><div class="prose">{self.prose(p["body"])}</div></div></article>'

    def body(self, pid: str, lang: str) -> str:
        if pid == "home":
            return self.home(lang)
        if pid in SECTIONS:
            return self.listing(pid, lang)
        if pid in ("motion", "story", "about"):
            return getattr(self, pid)(lang)
        return self.entry(self.pages[lang][pid], lang)

    def head_title(self, pid: str, lang: str) -> str:
        t = UI[lang]
        if pid == "home":
            return t["site"]
        name = t["sections"][pid]["title"] if pid in SECTIONS else self.pages[lang][pid]["title"]
        return f'{name} | {t["short"]}'

    def desc(self, pid: str, lang: str) -> str:
        if pid == "home" or pid in SECTIONS or not self.pages[lang][pid].get("line"):
            return UI[lang]["desc"]
        return self.pages[lang][pid]["line"]

    def top(self, pid: str, lang: str) -> str:
        t = UI[lang]
        links = "".join(f'<a href="{self.url(k, lang)}"{" aria-current=page" if pid.split("/")[0] == k else ""}>{esc(t["nav"][k])}</a>' for k in SITE["nav"])
        other = "en" if lang == "ko" else "ko"
        return (f'<header class="bar"><a class="mark" href="{self.url("home", lang)}">{esc(t["short"])}</a><nav aria-label="{esc(t["menu"])}">{links}</nav>'
                f'<a class="lang" lang="{other}" href="{self.url(pid, other)}">{esc(UI[other]["me"])}</a></header>')

    def foot(self, lang: str) -> str:
        t = UI[lang]
        return (f'<footer><p><b>{esc(t["site"])}</b></p><p><a href="{self.url("about", lang)}">{esc(t["about"])}</a> <a rel="noopener" href="{BLOG}game-intro">{esc(t["game"])}</a> <a rel="noopener" href="{BLOG}">{esc(t["making"])}</a></p>'
                f'<p>{esc(t["status"])}</p><p>Copyright by supreme thumb</p></footer>')

    def ids(self) -> list[str]:
        return ["home", *SECTIONS, *self.pages["ko"]]

    def write(self) -> None:
        shutil.rmtree(DIST, ignore_errors=True)
        shutil.copytree(ROOT / "assets", DIST / "assets", ignore=shutil.ignore_patterns("*.json"))
        data = {k: json.loads((ROOT / f"assets/{f}").read_text()) for k, f in (("anim", "anim/anim.json"), ("roads", "map/roads.json"))}
        (DIST / "assets/data.js").write_text("window.TL=" + json.dumps(data, separators=(",", ":")) + ";\n")
        for f in ("style.css", "site.js"):
            shutil.copy(ROOT / "static" / f, DIST / "assets" / f)
        text = []
        if self.preview:
            mains = []
            for lang in ("ko", "en"):
                for pid in self.ids():
                    hid = self.url(pid, lang)[1:]
                    mains.append(f'<div class="view" id="v-{hid}" lang="{lang}" data-title="{esc(self.head_title(pid, lang))}" hidden>{self.top(pid, lang)}<main>{self.body(pid, lang)}</main>{self.foot(lang)}</div>')
            out = self.shell("ko", UI["ko"]["site"], UI["ko"]["desc"], "", "".join(mains), ' data-preview="1"')
            (DIST / "index.html").write_text(out)
            text.append(out)
        else:
            for lang in ("ko", "en"):
                for pid in self.ids():
                    self.base = ""
                    rel = self.url(pid, lang)
                    self.base = "../" * rel.count("/")
                    out = self.shell(lang, self.head_title(pid, lang), self.desc(pid, lang), self.base,
                                     self.top(pid, lang) + f"<main>{self.body(pid, lang)}</main>" + self.foot(lang), "")
                    f = DIST / rel
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(out)
                    text.append(out)
                for old, new in SITE.get("moved", {}).items():
                    self.base = ""
                    f = DIST / self.url(old, lang)
                    self.base = "../" * self.url(old, lang).count("/")
                    f.write_text(f'<!DOCTYPE html><html lang="{lang}"><meta charset="utf-8"><title>{esc(UI[lang]["short"])}</title><meta http-equiv="refresh" content="0;url={self.url(new, lang)}"><a href="{self.url(new, lang)}">{esc(UI[lang]["short"])}</a></html>')
        self.fonts("".join(text))

    def shell(self, lang, title, desc, base, body, attr) -> str:
        search = f'<meta name="claude:search" content="{esc(UI["en"]["search"])}">' if self.preview else ""
        return f'''<!DOCTYPE html>
<html lang="{lang}" data-base="{base}"{attr}>
<head>
<meta charset="utf-8">
<title>{esc(title)}</title>{search}
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<link rel="icon" type="image/png" href="{base}assets/ui/el2.png">
<link rel="stylesheet" href="{base}assets/style.css">
</head>
<body>
{body}
<script src="{base}assets/data.js"></script>
<script src="{base}assets/site.js"></script>
</body>
</html>
'''

    def fonts(self, text: str) -> None:
        """Only the letters the pages use, so a phone does not download eleven thousand syllables."""
        (DIST / "assets/fonts").mkdir()
        text += (ROOT / "static/site.js").read_text() + "".join(map(chr, range(32, 127))) + "\u201c\u201d"
        for f in sorted((ROOT / "fonts").glob("*.ttf")):
            opt = subset.Options(flavor="woff2", layout_features=["*"], notdef_outline=True)
            font = subset.load_font(str(f), opt)
            s = subset.Subsetter(opt)
            s.populate(text=text)
            s.subset(font)
            subset.save_font(font, str(DIST / f"assets/fonts/{f.stem}.woff2"), opt)
        for f in (ROOT / "fonts").glob("*.txt"):
            shutil.copy(f, DIST / "assets/fonts" / f.name)


if __name__ == "__main__":
    s = Site("--preview" in sys.argv)
    s.base = ""
    s.write()
    n = sum(1 for _ in DIST.rglob("*") if _.is_file())
    print(f"dist: {n} files, {sum(f.stat().st_size for f in DIST.rglob('*') if f.is_file()) / 1e6:.1f} MB")
