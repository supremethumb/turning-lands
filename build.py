"""Builds the site into dist/.

    pip install -r requirements.txt
    python3 build.py              the site, many pages
    python3 build.py --preview    the same pages in one file (for a private look before publishing)

Writing goes in content/ko and content/en. See AGENTS.md before you add anything.
"""
import hashlib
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
BACK = {"wood": "forest", "fire": "ash", "earth": "mire", "metal": "peaks", "water": "deep"}
BLOG = "https://supremethumb.github.io/00_lab/projects/turning-lands/"
FACES = {p.stem for p in (ROOT / "assets/face").glob("*.webp")}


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
        for f in sorted((ROOT / "content/ko").rglob("*.md")):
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
                for s in p.get("see", []):
                    if s not in self.pages["ko"]:
                        raise SystemExit(f"{pid}: see -> {s} does not exist")
                for g in p.get("games", []):
                    if g not in SITE["games"]:
                        raise SystemExit(f"{pid}: {g} is not one of the games in site.yml")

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

    def fig(self, art: str, poses: dict, shape: float, alt="") -> str:
        """An original picture in a box whose width is `shape` times its height. poses: {act: [picture, ...]}.
        Every pose keeps the same size and the same feet, and the box is wide enough for the widest one."""
        names = list(dict.fromkeys(n for ns in poses.values() for n in ns))
        m = {n: ART[f"{art}_{n}"] for n in names}
        left = max(w * x for _, _, w, _, x in m.values())
        right = max(w * (1 - x) for _, _, w, _, x in m.values())
        k = min(.94 / (left + right), .88 / shape / max(h for _, _, _, h, _ in m.values()))
        foot = .5 + (left - right) / 2 * k
        out = "".join(f'<img{" class=on" if i == 0 else ""} data-n="{n}" src="{self.asset(f"art/{art}_{n}.webp")}" alt="{esc(alt) if i == 0 else ""}" width="{iw}" height="{ih}" '
                      f'style="width:{w * k * 100:.1f}%;left:{(foot - w * x * k) * 100:.1f}%">' for i, (n, (iw, ih, w, _, x)) in enumerate(m.items()))
        under = m[names[0]][2] * k * 80
        return f'<span class="fig" style="--under:{under:.1f}%;--foot:{foot * 100 - under / 2:.1f}%" data-poses="{esc(json.dumps(poses))}">{out}</span>'

    def original(self, p: dict, t: dict, land: str, home: str) -> str:
        """The original picture in the frame, the game's own small moving one behind a button."""
        art = p["id"].split("/")[1]
        lead = p["sprite"].startswith("leader")
        poses = {"idle": ["0"], "attack": ["1"], "skill": ["2"]} if lead else {"idle": ["0"], "walk": ["1", "0", "2", "0"]}
        acts = ["idle", "attack", "skill", "guard"] if lead else ["idle", "walk", "attack"]
        out = self.stage("gate" if lead else "road", acts, t, s=p["sprite"], map=home)
        out = out.replace('<div class="screen">', f'<div class="screen"><span class="art"><img class="back" src="{self.asset(f"scene/{BACK[land]}.webp")}" alt="" width="1200" height="675">{self.fig(art, poses, 1.12, p["title"])}</span>', 1)
        for a in acts:
            if a not in poses:
                out = out.replace(f'data-act="{a}"', f'data-act="{a}" data-only="game"')
        swap = f'<button type="button" class="swap" data-swap data-on="{esc(t["as_art"])}" data-off="{esc(t["as_game"])}">{esc(t["as_game"])}</button>'
        return out.replace('class="stage ', 'class="stage drawn ', 1).replace("</div></figure>", swap + "</div></figure>")

    def tags(self, p: dict) -> list[str]:
        return p.get("games") or [SITE["default_game"]]

    def filters(self, rows: list[dict], lang: str) -> str:
        """Buttons that show one game's pages. They appear by themselves when a list holds more than one game."""
        games = [g for g in SITE["games"] if any(g in self.tags(p) for p in rows)]
        if len(games) < 2:
            return ""
        t = UI[lang]
        return ('<div class="band filter"><div class="acts">' + f'<button type="button" data-filter="" aria-pressed="true">{esc(t["all"])}</button>'
                + "".join(f'<button type="button" data-filter="{g}" aria-pressed="false">{esc(SITE["games"][g][lang])}, {esc(t["genres"][SITE["games"][g]["genre"]])}</button>' for g in games) + "</div></div>")

    def card(self, p: dict, lang: str) -> str:
        face = p.get("face")
        sprite = p.get("sprite")
        if face:
            pic = f'<img src="{self.asset(f"face/{face}.webp")}" alt="" width="180" height="180" loading="lazy">'
        elif sprite:
            pic = f'<span class="still" data-still="{sprite}"><canvas></canvas></span>'
        elif p.get("scene"):
            pic = f'<img src="{self.asset(f"scene/{p["scene"]}.webp")}" alt="" width="1200" height="675" loading="lazy">'
        else:
            pic = ""
        return (f'<a class="card land-{p.get("land", "none")}" data-games="{" ".join(self.tags(p))}" href="{self.url(p["id"], lang)}">{pic}'
                f'<span class="t"><b>{esc(p["title"])}</b><span>{esc(p["line"])}</span></span></a>')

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
        if e == "signs":
            out = []
            for i, s in enumerate(SIGNS["signs"]):
                b = SIGNS["signs"][s["bond"]][lang]
                c = SIGNS["signs"][s["clash"]][lang]
                out.append(f'<li class="sign land-{s["land"]}"><button type="button" class="tile" data-touch="attack" aria-label="{esc(s[lang])}">{self.fig(f"s{i:02d}", {"idle": ["1"], "attack": ["1b"]}, 1)}</button>'
                           f'<div><h3>{esc(s[lang])}</h3><p class="who">{esc(s["who_" + lang])}</p><p class="say">{esc(s["bark_" + lang])}</p>'
                           f'<p class="ties"><span>{esc(t["bond"])} <b>{esc(b)}</b></span> <span>{esc(t["clash"])} <b>{esc(c)}</b></span></p></div></li>')
            return f'<section><ol class="signs">{"".join(out)}</ol></section>'
        return ""

    # --- pages -----------------------------------------------------------------------------------
    def entry(self, p: dict, lang: str) -> str:
        t = UI[lang]
        sec = p["id"].split("/")[0]
        beast = sec == "beasts"
        land = p.get("land", "none")
        top = f'<div class="name"><h1>{esc(p["title"])}</h1><p>{esc(p.get("sub", ""))}</p></div>'
        if beast:
            head = (f'<header class="plate live">' + self.stage("road", ["walk", "attack", "hit", "death"], t, s=p["sprite"], map=p["map"]) + top + "</header>")
        elif p.get("extra") == "river":
            head = '<header class="plate live">' + self.stage("river", [], t, s="river_shape", map="marsh") + top + "</header>"
        else:
            over = '<canvas class="threads" data-stage="threads"></canvas>' if p.get("extra") == "threads" else ""
            head = (f'<header class="plate"><img src="{self.asset(f"scene/{p["scene"]}.webp")}" alt="" width="1200" height="675">{over}{top}</header>')
        side = ""
        if p.get("sprite") and not beast:
            home = {"wood": "thornwild", "fire": "ember_road", "earth": "marsh", "metal": "third_gate", "water": "twin_bridges"}[land]
            if p["sprite"].startswith("leader"):
                home = self.pages["ko"][p["see"][0]].get("map", "")
            side = self.original(p, t, land, home)
        elif sec == "world" and p.get("map"):
            side = f'<figure class="map"><img class="px" src="{self.asset(f"map/{p["map"]}.png")}" alt="{esc(t["map_alt"].format(p["title"]))}" width="480" height="270"></figure>'
        elif p.get("face"):
            name = p["id"].split("/")[1] + "_0"
            pic, w, h = (f"art/{name}.webp", *ART[name]) if name in ART else (f'face/{p["face"]}.webp', 180, 180)
            side = f'<figure class="face"><img src="{self.asset(pic)}" alt="" width="{w}" height="{h}"></figure>'
        quote = f'<blockquote class="pact">{esc(p["quote"])}</blockquote>' if p.get("quote") else ""
        ko_only = f'<p class="konly">{esc(t["ko_only"])}</p>' if p["real"] != lang else ""
        rows = self.of(sec, lang)
        i = [r["id"] for r in rows].index(p["id"])
        pn = "".join(f'<a class="{c}" href="{self.url(rows[j]["id"], lang)}"><span>{esc(t[c])}</span>{esc(rows[j]["title"])}</a>'
                     for c, j in (("prev", i - 1), ("next", i + 1)) if 0 <= j < len(rows))
        see = "".join(self.card(self.pages[lang][s], lang) for s in p.get("see", []) if s != "motion")
        go = f'<p class="more"><a class="btn" href="{self.url("motion", lang)}">{esc(t["home"]["motion_more"])}</a></p>' if "motion" in p.get("see", []) else ""
        cls = "book" + ("" if side or p.get("extra") == "signs" else " solo")
        prose = f'<div class="prose">{ko_only}<p class="lead">{esc(p["line"])}</p>{quote}{self.prose(p["body"])}</div>'
        if side:
            prose = f'<div class="two"><div class="side">{side}</div>{prose}</div>'
        return (f'<article class="entry land-{land}">{head}<div class="{cls}">{prose}'
                + self.extra(p, lang, t) + self.notes(p, t) + "</div>"
                + (f'<section class="band see"><h2>{esc(t["see"])}</h2><div class="cards">{see}</div>{go}</section>' if see else "")
                + f'<nav class="pn">{pn}</nav></article>')

    def listing(self, sec: str, lang: str) -> str:
        t = UI[lang]
        s = t["sections"][sec]
        rows = self.of(sec, lang)
        out = f'<header class="title"><h1>{esc(s["title"])}</h1><p>{esc(s["line"])}</p></header>' + self.filters(rows, lang)
        if SECTION[sec].get("groups"):
            for g in SECTION[sec]["groups"]:
                out += f'<section class="band"><h2>{esc(t["groups"][g])}</h2><div class="cards">' + "".join(
                    self.card(p, lang) for p in rows if p["group"] == g) + "</div></section>"
        else:
            if SECTION[sec].get("parade"):
                out += self.stage("parade", [], t, map="ember_road", go=json.dumps({p["sprite"]: self.url(p["id"], lang) for p in rows}))
            out += '<section class="band"><div class="cards">' + "".join(self.card(p, lang) for p in rows) + "</div></section>"
        return f'<div class="list list-{sec}">{out}</div>'

    def world_map(self, lang: str) -> str:
        spots = {"world/hushing-deep": (50, 14), "world/thornwild": (80, 44), "world/mirelands": (50, 50), "world/anvilspine": (18, 42), "world/cinderreach": (50, 85)}
        pins = "".join(f'<a class="pin land-{self.pages[lang][k]["land"]}" style="left:{x}%;top:{y}%" href="{self.url(k, lang)}">{esc(self.pages[lang][k]["title"])}</a>'
                       for k, (x, y) in spots.items())
        return f'<div class="atlas"><img class="px" src="{self.asset("map/world.png")}" alt="{esc(UI[lang]["world_alt"])}" width="480" height="270">{pins}</div>'

    def home(self, lang: str) -> str:
        t = UI[lang]
        h = t["home"]
        P = self.pages[lang]
        more = lambda pid, label: f'<p class="more"><a class="btn" href="{self.url(pid, lang)}">{esc(label)}</a></p>'
        barks = json.dumps([s["bark_" + lang] for s in SIGNS["signs"]], ensure_ascii=False)
        names = json.dumps([s[lang] for s in SIGNS["signs"]], ensure_ascii=False)
        lands = "".join(f'<li class="land-{p["land"]}"><a href="{self.url(p["id"], lang)}"><b>{esc(p["title"])}</b> <span>{esc(p["line"])}</span></a></li>'
                        for p in self.of("world", lang) if p.get("land"))
        faces = "".join(self.card(p, lang) for p in self.of("people", lang) if p["group"] != "signs")
        rum = "".join(f'<li><a href="{self.url(p["id"], lang)}"><b>{esc(p["title"])}</b><span>{esc(p["line"])}</span></a></li>' for p in self.of("rumors", lang))
        return f'''<div class="home">
<section class="hero"><img class="px sky" src="{self.asset("map/title.png")}" alt="" width="480" height="270">
<div class="words"><h1>{esc(h["title"])}</h1><p>{esc(h["sub"])}</p><p class="more"><a class="btn gold" href="{self.url("world/dawn", lang)}">{esc(h["open"])}</a></p></div>
<div class="shore" data-stage="shore" data-barks="{esc(barks)}" data-names="{esc(names)}"><p class="bark" aria-live="polite">{esc(h["tap"])}</p><canvas role="img" aria-label="{esc(P["people/starsigns"]["title"])}"></canvas></div></section>
<section class="band intro"><img src="{self.asset("scene/ledger.webp")}" alt="" width="1188" height="668" loading="lazy"><div class="paper"><h2>{esc(h["who_t"])}</h2>{self.prose(h["who"])}</div></section>
<section class="band"><h2>{esc(h["map_t"])}</h2><p class="under">{esc(h["map"])}</p><div class="mapwrap">{self.world_map(lang)}<ul class="lands">{lands}</ul></div></section>
<section class="band dim"><h2>{esc(t["sections"]["people"]["title"])}</h2><p class="under">{esc(t["sections"]["people"]["line"])}</p><div class="cards small">{faces}</div>{more("people/starsigns", P["people/starsigns"]["title"])}</section>
<section class="band"><h2>{esc(h["battle_t"])}</h2><p class="under">{esc(h["battle"])}</p>{self.battle(lang)}{more("motion", h["motion_more"])}</section>
<section class="beasts"><div class="band"><h2>{esc(t["sections"]["beasts"]["title"])}</h2><p class="under">{esc(h["parade"])}</p></div>{self.stage("parade", [], t, map="ember_road", go=json.dumps({p["sprite"]: self.url(p["id"], lang) for p in self.of("beasts", lang)}))}<div class="band">{more("beasts", h["beasts_more"])}</div></section>
<section class="rumor"><img src="{self.asset("scene/threads.webp")}" alt="" width="1200" height="675" loading="lazy"><canvas class="threads" data-stage="threads"></canvas><div class="band"><h2>{esc(t["sections"]["rumors"]["title"])}</h2><p class="under">{esc(t["sections"]["rumors"]["line"])}</p><ul>{rum}</ul></div></section>
<section class="band chapter"><img src="{self.asset("scene/warden.webp")}" alt="" width="1200" height="675" loading="lazy"><div><h2>{esc(h["story_t"])}</h2><p>{esc(P["story"]["line"])}</p>{more("story", h["story_more"])}</div></section>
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
<section class="beasts"><div class="band"><h2>{esc(m["parade_t"])}</h2><p class="under">{esc(m["parade"])}</p></div>{self.stage("parade", [], t, map="ember_road", go=json.dumps({q["sprite"]: self.url(q["id"], lang) for q in self.of("beasts", lang)}))}</section>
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
        self.fonts("".join(text))

    def shell(self, lang, title, desc, base, body, attr) -> str:
        # the address changes with the content, so a phone never pairs a new page with an old style sheet it kept
        v = "" if self.preview else "?v=" + hashlib.sha256(b"".join((DIST / "assets" / f).read_bytes() for f in ("style.css", "site.js", "data.js"))).hexdigest()[:8]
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
<link rel="icon" type="image/png" sizes="16x16" href="{base}assets/ui/tab-16.png">
<link rel="icon" type="image/png" sizes="32x32" href="{base}assets/ui/tab-32.png">
<link rel="apple-touch-icon" href="{base}assets/ui/tab-192.png">
<link rel="stylesheet" href="{base}assets/style.css{v}">
</head>
<body>
{body}
<script src="{base}assets/data.js{v}"></script>
<script src="{base}assets/site.js{v}"></script>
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
