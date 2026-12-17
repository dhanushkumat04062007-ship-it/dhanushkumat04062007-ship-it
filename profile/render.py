#!/usr/bin/env python3
"""Renders every animated SVG card of the GitHub profile README into profile/cards/.

Usage:  GITHUB_TOKEN=... python profile/render.py        (live data)
        STATIC=1 python profile/render.py                (final frame, no animation)

Cards use only inline CSS keyframes + SMIL, base64 WOFF subset fonts and path data,
so they work inside GitHub's <img> sandbox (no JavaScript, no external requests).
Everything you may want to edit lives in the CONFIG block below.
"""
import base64, colorsys, datetime as dt, io, json, math, os, random, re, sys, urllib.request
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools import subset as ftsubset

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cards"
FONT_DIR = ROOT / "fonts"
STATIC = os.environ.get("STATIC", "") not in ("", "0")
TOKEN = os.environ.get("GITHUB_TOKEN", "")

# --------------------------------------------------------------------- CONFIG
CONFIG = dict(
    username="dhanushkumat04062007-ship-it",
    name="Dhanush Kumar",
    roles=["Full-stack Developer", "Founder @ DS Tech Developers", "VP @ SAP Tech Club", "PR Head @ CINTEL"],
    location="Chennai, India",
    college="SRM Institute of Science and Technology",
    degree="B.Tech CSE (AI/ML) · 3rd year",
    learning="shipping the School Management App and adding auth to my web projects",
    status="open to internships",
    email="dhanushkumar.official.46@gmail.com",
    linkedin="https://www.linkedin.com/in/dhanush-kumar-93bb31324",
    projects=[
        dict(repo="admission-query-chat-bot-SRM-", desc="SRM Query.AI: admission helpdesk chatbot answering course, fee and hostel questions from live MySQL data with a local LLM.",
             lang="TypeScript", tech=["nextdotjs", "mysql", "ollama"]),
        dict(repo="Internlink", desc="Internship portal where students apply and track applications and companies post openings and review applicants.",
             lang="JavaScript", tech=["react", "express", "mysql"]),
        dict(repo="unify-ed", desc="University assistant dashboard: chat support, exam updates, timetable, question papers, complaints and faculty search.",
             lang="JavaScript", tech=["react", "vite", "tailwindcss"]),
        dict(repo="editorshub-telebot", desc="EditorsHub-AURA: Telegram bot marketplace for video editing with orders, skill tests, job assignment and an admin dashboard.",
             lang="Python", tech=["python", "telegram", "googlesheets"]),
        dict(repo="AgriAI", desc="AgriAI: ML crop recommender that picks crops from soil N, P, K, pH and climate, with Shapley-value explanations.",
             lang="Python", tech=["scikitlearn", "python", "streamlit"]),
    ],
)

C = dict(bg="#0F1012", border="#26292E", text="#F3EEE6", muted="#A29C94", tang="#FF8A3D", butter="#FFD45C",
         sage="#8FD694", blush="#FF9EB1", cell0="#1C1E22")
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]
W = 1280
HALF = 630

# 36 tools: (slug, label, brand colour, ring)
RINGS = [
    ("Languages & Web", C["tang"], [
        ("python", "Python", "#3776AB"), ("javascript", "JavaScript", "#F7DF1E"), ("typescript", "TypeScript", "#3178C6"),
        ("dart", "Dart", "#0175C2"), ("openjdk", "Java", "#ED8B00"), ("c", "C", "#A8B9CC"),
        ("html5", "HTML5", "#E34F26"), ("css3", "CSS3", "#1572B6"), ("react", "React", "#61DAFB"),
        ("nextdotjs", "Next.js", "#FFFFFF"), ("tailwindcss", "Tailwind", "#06B6D4"), ("vite", "Vite", "#646CFF")]),
    ("Backend, Mobile & AI", C["butter"], [
        ("nodedotjs", "Node.js", "#5FA04E"), ("express", "Express", "#FFFFFF"), ("supabase", "Supabase", "#3FCF8E"),
        ("flutter", "Flutter", "#02569B"), ("telegram", "Telegram Bots", "#26A5E4"), ("ollama", "Ollama", "#000000"),
        ("anthropic", "Anthropic", "#D97757"), ("openai", "OpenAI", "#412991"), ("pandas", "Pandas", "#150458"),
        ("numpy", "NumPy", "#013243"), ("scikitlearn", "scikit-learn", "#F7931E"), ("tensorflow", "TensorFlow", "#FF6F00")]),
    ("Data, Tools & Cloud", C["sage"], [
        ("mysql", "MySQL", "#4479A1"), ("postgresql", "PostgreSQL", "#4169E1"), ("firebase", "Firebase", "#FFCA28"),
        ("googlesheets", "Google Sheets", "#34A853"), ("git", "Git", "#F05032"), ("github", "GitHub", "#181717"),
        ("vercel", "Vercel", "#000000"), ("postman", "Postman", "#FF6C37"), ("figma", "Figma", "#F24E1E"),
        ("visualstudiocode", "VS Code", "#007ACC"), ("jupyter", "Jupyter", "#F37626"), ("linux", "Linux", "#FCC624")]),
]
ORBIT = ["python", "react", "typescript", "nodedotjs", "mysql", "flutter", "supabase", "git"]
BRAND = {s: c for _, _, items in RINGS for s, _, c in items}
BRAND.update(linkedin="#0A66C2", gmail="#EA4335", leetcode="#FFA116")
LABEL = {s: l for _, _, items in RINGS for s, l, _ in items}
LABEL.update(vite="Vite")

# ------------------------------------------------------------------- helpers
def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

def f1(v):
    return ("%.1f" % v).rstrip("0").rstrip(".") if abs(v) < 1e7 else str(v)

def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def rgb2hex(r):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(x)))) for x in r)

def mix(a, b, t):
    A, B = hex2rgb(a), hex2rgb(b)
    return rgb2hex([A[i] + (B[i] - A[i]) * t for i in range(3)])

def shade(h, k):
    return mix(h, "#000000", -k) if k < 0 else mix(h, "#FFFFFF", k)

def lum(h):
    r, g, b = [x / 255 for x in hex2rgb(h)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def readable(h):
    """darken very light brand colours so they read on a cream ball; lift pure black ones."""
    if lum(h) > 0.55:
        h = mix(h, "#000000", 0.45)
    if lum(h) < 0.06:
        h = mix(h, "#FFFFFF", 0.22)
    return h

def fetch(url, headers=None, data=None, timeout=25):
    req = urllib.request.Request(url, data=data, headers=headers or {"User-Agent": "profile-cards"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def log(*a):
    print(*a, file=sys.stderr)

# ------------------------------------------------------------------ fonts
FONT_SPECS = {
    "b5": ("bricolage-grotesque", "bricolage-grotesque-latin-500-normal.woff", "Bricolage Grotesque", 500),
    "b7": ("bricolage-grotesque", "bricolage-grotesque-latin-700-normal.woff", "Bricolage Grotesque", 700),
    "b8": ("bricolage-grotesque", "bricolage-grotesque-latin-800-normal.woff", "Bricolage Grotesque", 800),
    "m": ("fragment-mono", "fragment-mono-latin-400-normal.woff", "Fragment Mono", 400),
}
FALLBACK = {  # only used when @fontsource files cannot be downloaded (offline previews)
    "b5": "/usr/share/fonts/opentype/inter/Inter-Medium.otf", "b7": "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "b8": "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf", "m": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"}
FAMILY = {k: f"'{v[2]}'" for k, v in FONT_SPECS.items()}
STACK = {"b5": "sans-serif", "b7": "sans-serif", "b8": "sans-serif", "m": "monospace"}
USED_FALLBACK = set()

class Font:
    def __init__(self, key):
        pkg, fn, fam, wt = FONT_SPECS[key]
        FONT_DIR.mkdir(exist_ok=True)
        p = FONT_DIR / fn
        if not p.exists():
            try:
                p.write_bytes(fetch(f"https://cdn.jsdelivr.net/npm/@fontsource/{pkg}/files/{fn}"))
            except Exception as e:
                log(f"[fonts] could not download {fn} ({e}); using local fallback for preview")
                p = Path(FALLBACK[key]); USED_FALLBACK.add(key)
        self.path, self.key = p, key
        self.tt = TTFont(str(p))
        self.upm = self.tt["head"].unitsPerEm
        self.cmap = self.tt.getBestCmap()
        self.hmtx = self.tt["hmtx"]

    def adv(self, ch):
        g = self.cmap.get(ord(ch))
        return self.hmtx[g][0] if g in self.hmtx.metrics else self.upm * 0.6

    def width(self, s, size, ls=0):
        return sum(self.adv(c) for c in s) * size / self.upm + ls * len(s)

    def subset_b64(self, chars):
        opts = ftsubset.Options(); opts.flavor = "woff"; opts.layout_features = ["kern", "liga"]
        opts.name_IDs = []; opts.notdef_outline = True; opts.hinting = False
        f = TTFont(str(self.path))
        s = ftsubset.Subsetter(opts); s.populate(text="".join(sorted(chars)) or " "); s.subset(f)
        buf = io.BytesIO(); f.flavor = "woff"; f.save(buf)
        return base64.b64encode(buf.getvalue()).decode()

FONTS = {}
def font(k):
    if k not in FONTS:
        FONTS[k] = Font(k)
    return FONTS[k]

def wrap(text, key, size, maxw):
    f, lines, cur = font(key), [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if f.width(t, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = word
    if cur:
        lines.append(cur)
    return lines

# ------------------------------------------------------------------ icons
ICONS_PATH = ROOT / "icons.json"
ICONS = json.loads(ICONS_PATH.read_text()) if ICONS_PATH.exists() else {}
_missing = set()

def icon_path(slug):
    if slug in ICONS:
        return ICONS[slug]
    if slug in _missing:
        return None
    for ver in ("13", "latest"):  # older majors still ship brands that were later removed
        try:
            svg = fetch(f"https://cdn.jsdelivr.net/npm/simple-icons@{ver}/icons/{slug}.svg").decode()
            d = re.search(r' d="([^"]+)"', svg).group(1)
            ICONS[slug] = d
            ICONS_PATH.write_text(json.dumps(ICONS, indent=0, sort_keys=True))
            return d
        except Exception:
            continue
    _missing.add(slug)
    return None

def logo(slug, size, fill, x=0, y=0):
    """simple-icons glyph (24x24 box) at (x,y) top-left; monogram fallback when path data is unavailable."""
    d = icon_path(slug)
    if d:
        return f'<path transform="translate({f1(x)} {f1(y)}) scale({size / 24:.4f})" d="{d}" fill="{fill}"/>'
    ch = (LABEL.get(slug) or slug)[0].upper()
    r = size / 2
    return (f'<g transform="translate({f1(x)} {f1(y)})"><rect width="{f1(size)}" height="{f1(size)}" rx="{f1(size * .22)}" fill="{fill}"/>'
            f'<text x="{f1(r)}" y="{f1(r + size * .17)}" text-anchor="middle" font-family="sans-serif" font-weight="800" '
            f'font-size="{f1(size * .6)}" fill="#F3EEE6">{ch}</text></g>')

# ------------------------------------------------------------------ card builder
class Card:
    def __init__(self, name, w, h):
        self.name, self.w, self.h = name, w, h
        self.chars = {k: set() for k in FONT_SPECS}
        self.css, self.defs, self.body = [], [], []
        self.dual = False  # True when the body uses SMIL: ship an animated and a static copy

    def text(self, x, y, s, key="b7", size=16, fill=None, anchor="start", cls="", extra="", ls=0):
        s = str(s)
        self.chars[key].update(s)
        ls_attr = f' letter-spacing="{ls}"' if ls else ""
        c = f' class="{cls}"' if cls else ""
        return (f'<text x="{f1(x)}" y="{f1(y)}" font-family="{FAMILY[key]},{STACK[key]}" font-weight="{FONT_SPECS[key][3]}" '
                f'font-size="{f1(size)}" fill="{fill or C["text"]}" text-anchor="{anchor}"{ls_attr}{c} {extra}>{esc(s)}</text>')

    def w_(self, s, key, size, ls=0):
        return font(key).width(s, size, ls)

    def anim(self, css):
        if not STATIC:
            self.css.append(css)

    def fontfaces(self):
        out = []
        for k, chs in self.chars.items():
            if not chs:
                continue
            pkg, fn, fam, wt = FONT_SPECS[k]
            out.append(f"@font-face{{font-family:'{fam}';font-weight:{wt};src:url(data:font/woff;base64,{font(k).subset_b64(chs)}) format('woff')}}")
        return "".join(out)

    def render(self, body=None, static_body=None):
        """body: markup. When self.dual, static_body is the SMIL-free copy shown under prefers-reduced-motion."""
        body = body if body is not None else "".join(self.body)
        css = "".join(self.css)
        rm = "@media (prefers-reduced-motion:reduce){*{animation:none!important}"
        if self.dual and not STATIC and static_body is not None:
            rm += ".mo{display:none}.st{display:inline!important}"
            inner = f'<g class="mo">{body}</g><g class="st" style="display:none">{static_body}</g>'
        else:
            inner = static_body if (self.dual and STATIC and static_body is not None) else body
        rm += "}"
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{self.w}" height="{self.h}" '
               f'viewBox="0 0 {self.w} {self.h}" text-rendering="geometricPrecision" role="img" aria-label="{esc(self.name)}"><style>{self.fontfaces()}'
               f'{css}{rm}</style>'
               f'<defs>{"".join(self.defs)}</defs>'
               f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="18" fill="{C["bg"]}" stroke="{C["border"]}"/>'
               f'{inner}</svg>')
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{self.name}.svg").write_bytes(svg.encode("utf-8"))
        log(f"[card] {self.name}.svg  {len(svg) // 1024} KB")
        return svg

def chip(card, x, y, label, fill, tcol, key="m", size=13, padx=10, h=24):
    w = card.w_(label, key, size) + padx * 2
    return (f'<rect x="{f1(x)}" y="{f1(y)}" width="{f1(w)}" height="{h}" rx="{h // 2}" fill="{fill}"/>'
            + card.text(x + padx, y + h / 2 + size * .35, label, key, size, tcol)), w

# ------------------------------------------------------------------ data
GQL = """query($l:String!){user(login:$l){createdAt followers{totalCount}
 repositories(ownerAffiliations:OWNER,isFork:false,first:100,privacy:PUBLIC){totalCount nodes{stargazerCount
  languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
 pullRequests{totalCount} issues{totalCount}
 repositoriesContributedTo(first:1,contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){totalCount}
 contributionsCollection{totalCommitContributions contributionCalendar{totalContributions
  weeks{contributionDays{date contributionCount}}}}}}"""

LANG_COLORS = {"JavaScript": "#FFD45C", "TypeScript": "#FF8A3D", "Python": "#8FD694", "HTML": "#FF9EB1",
               "CSS": "#D9C7A3", "Java": "#C97B5A", "C++": "#E8B86B", "C": "#B7AD9E", "Jupyter Notebook": "#F2A65A"}
EXTRA = ["#D9C7A3", "#C97B5A", "#E8B86B", "#B7AD9E"]

def levels(weeks):
    nz = sorted(d["count"] for w in weeks for d in w if d["count"] > 0)
    cuts = [nz[int(len(nz) * q)] for q in (0.0, .25, .5, .75, .9)] if nz else [1] * 5
    for w in weeks:
        for d in w:
            c = d["count"]
            d["level"] = 0 if c == 0 else 1 + sum(1 for t in cuts[1:] if c >= t)

def sample_weeks():
    rnd = random.Random(7)
    today = dt.date.today()
    start = today - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)  # back to Sunday
    days, d = [], start
    while d <= today:
        wk = (d - start).days // 7
        base = 0.55 + 0.35 * math.sin(wk / 5.0)
        c = 0 if rnd.random() > base else rnd.choice([1, 1, 2, 3, 4, 6, 9, 12])
        days.append(dict(date=d.isoformat(), count=c)); d += dt.timedelta(days=1)
    return [days[i:i + 7] for i in range(0, len(days), 7)]

def load_avatar(user):
    from PIL import Image, ImageDraw
    try:
        raw = fetch(f"https://avatars.githubusercontent.com/{user}?s=240")
        return Image.open(io.BytesIO(raw)).convert("RGB").resize((240, 240)), False
    except Exception as e:
        log(f"[data] avatar unavailable ({e}); drawing placeholder")
        im = Image.new("RGB", (240, 240)); px = im.load()
        a, b = hex2rgb(C["tang"]), hex2rgb(C["sage"])
        for y in range(240):
            for x in range(240):
                t = (x + y) / 478
                px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
        dr = ImageDraw.Draw(im)
        dr.ellipse((80, 50, 160, 130), fill=(15, 16, 18)); dr.ellipse((40, 140, 200, 300), fill=(15, 16, 18))
        return im, True

def jpeg_b64(im, size):
    buf = io.BytesIO(); im.resize((size, size)).save(buf, "JPEG", quality=80, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()

def scrape_achievements(user):
    """returns list of (name, tier) or None when github.com is unreachable."""
    try:
        html = fetch(f"https://github.com/{user}?tab=achievements").decode("utf-8", "ignore")
    except Exception as e:
        log(f"[data] achievements unavailable ({e})")
        return None
    out = []
    for m in re.finditer(r'<a[^>]*href="[^"]*achievement=([a-z0-9-]+)[^"]*"[^>]*>(.*?)</a>', html, re.S):
        slug, inner = m.group(1), m.group(2)
        name = slug.replace("-", " ").title()
        t = re.search(r">\s*x(\d+)\s*<", inner)
        if all(n != name for n, _ in out):
            out.append((name, int(t.group(1)) if t else 1))
    return out

def load_data():
    u = CONFIG["username"]
    D = dict(sample=True, user=u)
    try:
        if not TOKEN:
            raise RuntimeError("no GITHUB_TOKEN")
        res = json.loads(fetch("https://api.github.com/graphql", {"Authorization": f"bearer {TOKEN}", "User-Agent": "profile-cards",
                         "Content-Type": "application/json"}, json.dumps({"query": GQL, "variables": {"l": u}}).encode()))
        if "errors" in res and not res.get("data"):
            raise RuntimeError(res["errors"][0]["message"])
        us = res["data"]["user"]
        cc = us["contributionsCollection"]
        weeks = [[dict(date=d["date"], count=d["contributionCount"]) for d in w["contributionDays"]]
                 for w in cc["contributionCalendar"]["weeks"]]
        langs = {}
        for r in us["repositories"]["nodes"]:
            for e in r["languages"]["edges"]:
                langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
        created = dt.datetime.fromisoformat(us["createdAt"].replace("Z", "+00:00"))
        D.update(sample=False, followers=us["followers"]["totalCount"], repos=us["repositories"]["totalCount"],
                 stars=sum(r["stargazerCount"] for r in us["repositories"]["nodes"]), prs=us["pullRequests"]["totalCount"],
                 issues=us["issues"]["totalCount"], contributed=us["repositoriesContributedTo"]["totalCount"],
                 commits=cc["totalCommitContributions"], total=cc["contributionCalendar"]["totalContributions"],
                 years=max(0.1, (dt.datetime.now(dt.timezone.utc) - created).days / 365.25), weeks=weeks, langs=langs)
    except Exception as e:
        log(f"[data] live GitHub data unavailable ({e}); using clearly labelled SAMPLE DATA")
        weeks = sample_weeks()
        D.update(followers=3, repos=3, stars=2, prs=4, issues=1, contributed=2, commits=142,
                 total=sum(d["count"] for w in weeks for d in w), years=1.2, weeks=weeks,
                 langs={"JavaScript": 61000, "TypeScript": 24000, "Python": 14000, "CSS": 9000, "HTML": 6000})
    levels(D["weeks"])
    D["days"] = [d for w in D["weeks"] for d in w]
    D["avatar"], D["avatar_fallback"] = load_avatar(u)
    ach = scrape_achievements(u)
    D["ach_sample"] = ach is None
    D["ach"] = ach if ach is not None else [("Pull Shark", 2), ("Quickdraw", 1), ("YOLO", 1), ("Starstruck", 1), ("Galaxy Brain", 1)]
    # derived
    ds = D["days"]
    cur = best = run = 0
    best_rng = cur_rng = None
    start = None
    for i, d in enumerate(ds):
        if d["count"] > 0:
            if run == 0: start = i
            run += 1
            if run > best: best, best_rng = run, (ds[start]["date"], d["date"])
        else:
            run = 0
    # current streak counts back from today (today may still be empty)
    i = len(ds) - 1
    if i >= 0 and ds[i]["count"] == 0: i -= 1
    e = i
    while i >= 0 and ds[i]["count"] > 0: i -= 1
    cur = e - i
    cur_rng = (ds[i + 1]["date"], ds[e]["date"]) if cur else None
    D.update(cur=cur, best=best, cur_rng=cur_rng, best_rng=best_rng)
    # rank
    def sc(v, k): return min(1.0, math.log1p(v) / math.log1p(k))
    score = 100 * (0.30 * sc(D["commits"], 1500) + 0.20 * sc(D["prs"], 100) + 0.10 * sc(D["issues"], 50)
                   + 0.20 * sc(D["stars"], 200) + 0.20 * sc(D["followers"], 200))
    D["score"] = score
    D["rank"] = next(g for g, t in [("S", 85), ("A+", 70), ("A", 55), ("A-", 40), ("B+", 25), ("B", 0)] if score >= t)
    return D

def fmtd(iso):
    d = dt.date.fromisoformat(iso)
    return d.strftime("%b %-d, %Y")

def short(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)

def sample_tag(card, D, x=None, y=None):
    if not D["sample"]:
        return ""
    x = card.w - 24 if x is None else x
    y = 28 if y is None else y
    return card.text(x, y, "SAMPLE DATA", "m", 11, C["blush"], "end", ls=1)

# ------------------------------------------------------------------ 1. header
def icon_pin(x, y, col):
    return f'<g transform="translate({x} {y})" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 19s6-5.3 6-10a6 6 0 1 0-12 0c0 4.7 6 10 6 10z"/><circle cx="10" cy="9" r="2.2"/></g>'
def icon_cap(x, y, col):
    return f'<g transform="translate({x} {y})" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M1 8l9-5 9 5-9 5z"/><path d="M5 10.5V15c0 1.5 2.5 3 5 3s5-1.5 5-3v-4.5"/><path d="M19 8v6"/></g>'
def icon_book(x, y, col):
    return f'<g transform="translate({x} {y})" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 3.5h5.5A2.5 2.5 0 0 1 10 6v11a2 2 0 0 0-2-2H2z"/><path d="M18 3.5h-5.5A2.5 2.5 0 0 0 10 6v11a2 2 0 0 1 2-2h6z"/></g>'

def card_header(D):
    H = 540
    c = Card("header", W, H)
    cx, cy, R = 270, 270, 112
    # --- avatar tiles
    N = 24; cell = 2 * R / N
    small = D["avatar"].resize((N, N)); px = small.load()
    rnd = random.Random(3)
    tiles = []
    for j in range(N):
        for i in range(N):
            x = -R + (i + .5) * cell; y = -R + (j + .5) * cell
            if math.hypot(x, y) <= R:
                tiles.append((x, y, rgb2hex(px[i, j])))
    c.defs.append(f'<clipPath id="avc"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>')
    c.defs.append(f'<clipPath id="avc0"><circle cx="0" cy="0" r="{R}"/></clipPath>')
    c.defs.append(f'<linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{C["tang"]}"/><stop offset=".5" stop-color="{C["butter"]}"/><stop offset="1" stop-color="{C["sage"]}"/></linearGradient>')
    c.defs.append('<linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.defs.append(f'<radialGradient id="glow" cx=".5" cy=".5" r=".5"><stop offset=".6" stop-color="{C["tang"]}" stop-opacity=".16"/><stop offset="1" stop-color="{C["tang"]}" stop-opacity="0"/></radialGradient>')
    b = [f'<circle cx="{cx}" cy="{cy}" r="250" fill="url(#glow)"/>']
    # halo of 52 weekly bars
    weeks = D["weeks"][-52:]
    wt = [sum(d["count"] for d in w) for w in weeks]
    mx = max(wt) or 1
    srt = sorted(wt)
    def wcol(v):
        if v == 0: return HEAT[1]
        k = sum(1 for t in srt if t < v) / max(1, len(srt))
        return HEAT[min(5, 1 + int(k * 5))]
    halo = []
    for i, v in enumerate(wt):
        L = 7 + 34 * (v / mx)
        a = i * 360 / len(wt)
        halo.append(f'<line x1="0" y1="-139" x2="0" y2="{f1(-139 - L)}" stroke="{wcol(v)}" stroke-width="4.6" stroke-linecap="round" transform="rotate({f1(a)})"/>')
    c.anim("@keyframes spin{to{transform:rotate(360deg)}}@keyframes spinr{to{transform:rotate(-360deg)}}"
           f".halo{{transform-origin:{cx}px {cy}px;animation:spin 90s linear infinite}}.ring{{transform-origin:{cx}px {cy}px;animation:spin 12s linear infinite}}"
           f".orb{{transform-origin:{cx}px {cy}px;animation:spin 44s linear infinite}}.orbi{{animation:spinr 44s linear infinite}}")
    b.append(f'<g class="halo"><g transform="translate({cx} {cy})">{"".join(halo)}</g></g>')
    b.append(f'<circle cx="{cx}" cy="{cy}" r="208" fill="none" stroke="{C["muted"]}" stroke-opacity=".4" stroke-width="1.5" stroke-dasharray="2 9" stroke-linecap="round"/>')
    b.append(f'<g class="ring"><circle cx="{cx}" cy="{cy}" r="125" fill="none" stroke="url(#ring)" stroke-width="7" stroke-dasharray="560 226" stroke-linecap="round"/></g>')
    b.append(f'<circle cx="{cx}" cy="{cy}" r="125" fill="none" stroke="{C["border"]}" stroke-width="1.5"/>')
    # tiles + photo
    if not STATIC:
        t = []
        for (x, y, col) in tiles:
            ang = rnd.uniform(0, 6.283); dist = rnd.uniform(160, 330)
            dx, dy = math.cos(ang) * dist, math.sin(ang) * dist
            t.append(f'<rect x="{f1(x - cell / 2 - .2)}" y="{f1(y - cell / 2 - .2)}" width="{f1(cell + .4)}" height="{f1(cell + .4)}" fill="{col}" opacity="0" class="tl" '
                     f'style="--dx:{dx:.0f}px;--dy:{dy:.0f}px;--r:{rnd.randint(-300, 300)}deg;animation-delay:{rnd.uniform(0, 1.4):.2f}s"/>')
        c.anim(".tl{transform-box:fill-box;transform-origin:center;animation:tl 14s ease-in-out infinite}"
               "@keyframes tl{0%{transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0}6%{opacity:1}24%{transform:none;opacity:1}"
               "30%{opacity:1}36%{transform:none;opacity:0}62%{transform:none;opacity:0}66%{transform:none;opacity:1}"
               "74%{transform:none;opacity:1}90%{transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0}100%{transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0}}"
               "@keyframes ph{0%,24%{opacity:0}34%,58%{opacity:1}66%,100%{opacity:0}}.ph{animation:ph 14s ease-in-out infinite}"
               "@keyframes sw{0%,35%{transform:translateX(-170px);opacity:0}37%{opacity:1}52%{transform:translateX(170px);opacity:1}53%,100%{transform:translateX(170px);opacity:0}}.sw{animation:sw 14s ease-in-out infinite}")
        b.append(f'<g transform="translate({cx} {cy})">{"".join(t)}</g>')
        ph_cls = ' class="ph" opacity="0"'
    else:
        ph_cls = ""
    b.append(f'<image href="data:image/jpeg;base64,{jpeg_b64(D["avatar"], 240)}" x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}" clip-path="url(#avc)"{ph_cls}/>')
    if not STATIC:
        b.append(f'<g clip-path="url(#avc)"><g transform="translate({cx} {cy}) rotate(18)"><rect class="sw" x="-34" y="-190" width="68" height="380" fill="url(#sweep)" opacity="0"/></g></g>')
    # orbiting logos
    orb = []
    for i, slug in enumerate(ORBIT):
        a = i * 2 * math.pi / len(ORBIT)
        x, y = cx + 208 * math.cos(a), cy + 208 * math.sin(a)
        orb.append(f'<g transform="translate({f1(x)} {f1(y)})"><g class="orbi"><circle r="19" fill="#F3EEE6" stroke="{C["border"]}" stroke-width="2"/>'
                   f'{logo(slug, 22, readable(BRAND[slug]), -11, -11)}</g></g>')
    b.append(f'<g class="orb">{"".join(orb)}</g>')
    # status bubble
    st = CONFIG["status"]
    sw = c.w_(st, "m", 13) + 44
    c.anim("@keyframes fl{50%{transform:translateY(-5px)}}.fl{animation:fl 4s ease-in-out infinite}@keyframes pd{50%{opacity:.35}}.pd{animation:pd 2s ease-in-out infinite}")
    b.append(f'<g class="fl"><rect x="348" y="346" width="{f1(sw)}" height="32" rx="16" fill="#16181B" stroke="{C["sage"]}" stroke-opacity=".6"/>'
             f'<circle class="pd" cx="366" cy="362" r="5" fill="{C["sage"]}"/>{c.text(380, 367, st, "m", 13, C["text"])}</g>')
    # right column
    x0 = 580
    b.append(c.text(x0, 92, "~/github $ whoami", "m", 19, C["muted"]).replace(">~/github", ">~/github"))
    b.append(c.text(x0, 176, CONFIG["name"], "b8", 76, C["text"]))
    # typewriter
    roles = CONFIG["roles"]; rs = 28; ry = 232
    kf, cur_kf = [], []
    for i, r in enumerate(roles):
        wi = c.w_(r, "m", rs); n = len(r)
        a = 25 * i
        text = c.text(x0, ry, r, "m", rs, C["tang"])
        if STATIC:
            if i == 0:
                b.append(text + f'<rect x="{f1(x0 + wi + 4)}" y="{ry - 24}" width="14" height="30" fill="{C["tang"]}"/>')
            continue
        steps = []
        pts = [(0, 0, None)] if a else []
        pts += [(a, 0, f"steps({n},end)"), (a + 10, wi, None), (a + 20, wi, f"steps({n},end)"), (a + 24, 0, None), (100, 0, None)]
        if not a: pts[0] = (0, 0, f"steps({n},end)")
        k = "".join(f"{p}%{{transform:translateX({f1(v)}px);{'animation-timing-function:'+t+';' if t else ''}}}" for p, v, t in pts)
        ck = f"0%{{opacity:0}}{max(a - .01, 0)}%{{opacity:0}}{a}%{{opacity:1}}{a + 24}%{{opacity:1}}{a + 24.1}%,100%{{opacity:0}}"
        if a == 0: ck = f"0%{{opacity:1}}24%{{opacity:1}}24.1%,100%{{opacity:0}}"
        c.anim(f"@keyframes ty{i}{{{k}}}@keyframes cu{i}{{{ck}}}.ty{i}{{animation:ty{i} 16s linear infinite}}.cu{i}{{animation:cu{i} 16s linear infinite}}")
        b.append(f'<g class="cu{i}" opacity="0">{text}<g class="ty{i}"><rect x="{x0}" y="{ry - 26}" width="{f1(wi + 6)}" height="36" fill="{C["bg"]}"/>'
                 f'<rect x="{x0}" y="{ry - 24}" width="14" height="30" fill="{C["tang"]}"/></g></g>')
    # fix: cover must hide text outside the window, so text itself sits under a per-role group (see below)
    # info lines
    info = []
    y = 292
    for ic, txt, lab in [(icon_pin, CONFIG["location"], None), (icon_cap, f'{CONFIG["college"]} · {CONFIG["degree"]}', None),
                         (icon_book, "Now: " + CONFIG["learning"], None)]:
        lines = wrap(txt, "b5", 18, 650)
        info.append(ic(x0, y - 16, C["butter"]))
        for ln in lines:
            info.append(c.text(x0 + 34, y, ln, "b5", 18, C["text"])); y += 25
        y += 9
    b += info
    # stats
    sx, sy = x0, 438
    stats = [("followers", D["followers"], C["tang"]), ("stars", D["stars"], C["butter"]), ("repos", D["repos"], C["sage"]),
             ("contributions / yr", D["total"], C["blush"])]
    for i, (lab, v, col) in enumerate(stats):
        w = 140 if i < 3 else 190
        b.append(f'<rect x="{sx}" y="{sy}" width="{w}" height="78" rx="14" fill="#16181B" stroke="{C["border"]}"/>'
                 f'<rect x="{sx}" y="{sy + 16}" width="3" height="46" rx="1.5" fill="{col}"/>'
                 + c.text(sx + 20, sy + 42, short(v), "b8", 34, col) + c.text(sx + 20, sy + 64, lab, "m", 12, C["muted"]))
        sx += w + 14
    b.append(sample_tag(c, D, 1256, 30))
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 2. about
def card_about(D):
    c = Card("about", W, 100)
    qa = [("Who are you?", f"I'm {CONFIG['name']}, a full-stack developer and 3rd-year B.Tech CSE (AI/ML) student at {CONFIG['college']} in {CONFIG['location'].split(',')[0]}."),
          ("What do you build?", "Web apps for education: student portals, admission tools and campus utilities, plus a Flutter and Supabase school management app and Telegram bots."),
          ("What else keeps you busy?", "I run DS Tech Developers, serve as Vice President of the SAP Tech Club and am PR Domain Head of the CINTEL Student Association."),
          ("What are you working on now?", "Testing the School Management App ahead of its Play Store launch and adding authentication and live demos to my web projects.")]
    flat = [t for pair in qa for t in pair]
    maxw = 640; pad_x, pad_y, lh, gap = 22, 15, 26, 18
    y = 112; items = []
    for k, txt in enumerate(flat):
        lines = wrap(txt, "b5", 18, maxw - 2 * pad_x)
        w = max(c.w_(l, "b5", 18) for l in lines) + 2 * pad_x
        h = len(lines) * lh + 2 * pad_y - 2
        left = k % 2 == 0
        x = 40 if left else W - 40 - w
        items.append((k, x, y, w, h, lines, left)); y += h + gap
    H = y + 14
    c.h = H
    avatar = jpeg_b64(D["avatar"], 96)
    c.defs.append('<clipPath id="mav"><circle cx="72" cy="48" r="26"/></clipPath>')
    b = [f'<rect x="1" y="1" width="{W - 2}" height="92" rx="17" fill="#16181B"/><rect x="1" y="60" width="{W - 2}" height="33" fill="#16181B"/>'
         f'<line x1="1" y1="93" x2="{W - 1}" y2="93" stroke="{C["border"]}"/>'
         f'<image href="data:image/jpeg;base64,{avatar}" x="46" y="22" width="52" height="52" clip-path="url(#mav)"/>'
         f'<circle cx="72" cy="48" r="26" fill="none" stroke="{C["tang"]}" stroke-width="2"/>'
         f'<circle cx="92" cy="68" r="7" fill="{C["sage"]}" stroke="#16181B" stroke-width="3"/>'
         + c.text(116, 44, CONFIG["name"], "b7", 22) + c.text(116, 68, "online · usually replies in a commit", "m", 14, C["sage"])]
    step = 11.5
    css = ["@keyframes dot{0%,100%{transform:translateY(0);opacity:.45}40%{transform:translateY(-5px);opacity:1}}.dd{animation:dot .9s ease-in-out infinite}"]
    for k, x, yy, w, h, lines, left in items:
        fill = "#202328" if left else C["tang"]
        tcol = C["text"] if left else "#1A1205"
        r = 18
        shape = (f'<rect x="{f1(x)}" y="{f1(yy)}" width="{f1(w)}" height="{f1(h)}" rx="{r}" fill="{fill}"'
                 + (f' stroke="{C["border"]}"' if left else "") + "/>")
        tx = ""
        for li, ln in enumerate(lines):
            tx += c.text(x + pad_x, yy + pad_y + 18 + li * lh - 2, ln, "b5", 18, tcol)
        g = f'<g class="bb{k}">{shape}{tx}</g>'
        t0 = 2 + k * step; t1 = t0 + 4.2
        typ = ""
        if not STATIC:
            css.append(f"@keyframes bb{k}{{0%,{t1 - .01:.2f}%{{opacity:0;transform:translateY(10px)}}{t1 + 1.2:.2f}%,95%{{opacity:1;transform:none}}98%,100%{{opacity:0}}}}.bb{k}{{animation:bb{k} 22s ease-out infinite;opacity:0}}"
                       f"@keyframes ty{k}{{0%,{t0:.2f}%{{opacity:0}}{t0 + .3:.2f}%,{t1:.2f}%{{opacity:1}}{t1 + .3:.2f}%,100%{{opacity:0}}}}.tp{k}{{animation:ty{k} 22s linear infinite;opacity:0}}")
            tw = 74; th = 40
            tx0 = x if left else W - 40 - tw
            dots = "".join(f'<circle class="dd" style="animation-delay:{i * .15}s" cx="{f1(tx0 + 22 + i * 15)}" cy="{f1(yy + th / 2)}" r="4.2" fill="{C["muted"] if left else "#1A1205"}"/>' for i in range(3))
            typ = f'<g class="tp{k}"><rect x="{f1(tx0)}" y="{f1(yy)}" width="{tw}" height="{th}" rx="20" fill="{fill}"' + (f' stroke="{C["border"]}"' if left else "") + f'/>{dots}</g>'
        b.append(typ + g)
    for s in css: c.anim(s)
    if STATIC: c.css = []
    b.append(sample_tag(c, D, W - 24, 30) if False else "")
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 3. tech stack
def ball_defs(c):
    c.defs.append('<radialGradient id="ballg" cx=".36" cy=".3" r=".85"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".5" stop-color="#EDE4D5"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>')
    c.defs.append('<radialGradient id="spec" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>')
    c.defs.append('<filter id="blur3" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3.2"/></filter>')
    for ring in RINGS:
        for slug, label, col in ring[2]:
            c.defs.append(f'<g id="ball-{slug}"><title>{esc(label)}</title><ellipse cx="3" cy="34" rx="25" ry="7" fill="#000" opacity=".5" filter="url(#blur3)"/>'
                          f'<circle r="34" fill="url(#ballg)"/><circle r="33.4" fill="none" stroke="#8A7F6F" stroke-opacity=".55" stroke-width="1.2"/>'
                          f'<path d="M-28 12a30 30 0 0 0 54 -8" fill="none" stroke="#7C7262" stroke-opacity=".35" stroke-width="5" stroke-linecap="round"/>'
                          f'{logo(slug, 30, readable(col), -15, -15)}'
                          f'<ellipse cx="-12" cy="-16" rx="13" ry="8" fill="url(#spec)" transform="rotate(-30 -12 -16)"/></g>')

def card_tech(D):
    cx, R, ry = 640, 470, 62
    ys = [215, 450, 685]
    H = 800
    c = Card("tech-stack", W, H)
    c.dual = True
    ball_defs(c)
    N = 48
    for k in range(3):
        c.defs.append(f'<clipPath id="bk{k}"><rect x="0" y="{ys[k] - 200}" width="{W}" height="200"/></clipPath><clipPath id="fr{k}"><rect x="0" y="{ys[k]}" width="{W}" height="200"/></clipPath>')
    def pos(th, cy):
        d = (math.sin(th) + 1) / 2
        return cx + R * math.cos(th), cy + ry * math.sin(th), 0.7 + 0.52 * d, 0.5 + 0.5 * d
    def layer(k, which, animated):
        cy = ys[k]; items = RINGS[k][2]; dr = 1 if k % 2 == 0 else -1; T = (40, 50, 40)[k]
        out = []
        for j, (slug, label, col) in enumerate(items):
            ph = 2 * math.pi * j / len(items)
            if animated:
                tr, sc, op = [], [], []
                for s in range(N + 1):
                    x, y, scl, o = pos(ph + dr * 2 * math.pi * s / N, cy)
                    tr.append(f"{x:.1f} {y:.1f}"); sc.append(f"{scl:.3f}"); op.append(f"{o:.2f}")
                kt = ";".join(f"{s / N:.4f}" for s in range(N + 1))
                out.append(f'<g><animateTransform attributeName="transform" type="translate" values="{";".join(tr)}" keyTimes="{kt}" dur="{T}s" repeatCount="indefinite"/>'
                           f'<animate attributeName="opacity" values="{";".join(op)}" keyTimes="{kt}" dur="{T}s" repeatCount="indefinite"/>'
                           f'<g><animateTransform attributeName="transform" type="scale" values="{";".join(sc)}" keyTimes="{kt}" dur="{T}s" repeatCount="indefinite"/>'
                           f'<use href="#ball-{slug}"/></g></g>')
            else:
                x, y, scl, o = pos(ph, cy)
                out.append(f'<g transform="translate({x:.1f} {y:.1f}) scale({scl:.3f})" opacity="{o:.2f}"><use href="#ball-{slug}"/></g>')
        tilt = (-3.5, 3.5, -3.5)[k]
        clip = f"bk{k}" if which == "back" else f"fr{k}"
        return f'<g transform="rotate({tilt} {cx} {cy})"><g clip-path="url(#{clip})">{"".join(out)}</g></g>'
    def build(animated):
        b = [c.text(48, 62, "Tech Stack", "b8", 32), c.text(48 + c.w_("Tech Stack", "b8", 32) + 16, 62, "36 tools I build with", "m", 16, C["muted"])]
        for k in range(3):
            cy = ys[k]; tilt = (-3.5, 3.5, -3.5)[k]; col = RINGS[k][1]
            b.append(f'<g transform="rotate({tilt} {cx} {cy})"><ellipse cx="{cx}" cy="{cy}" rx="{R}" ry="{ry}" fill="none" stroke="{col}" stroke-opacity=".55" stroke-width="2" stroke-dasharray="3 7" stroke-linecap="round"/>'
                     f'<ellipse cx="{cx}" cy="{cy + 8}" rx="{R + 16}" ry="{ry + 8}" fill="none" stroke="{col}" stroke-opacity=".12" stroke-width="10"/></g>')
            b.append(c.text(cx, cy - ry - 54, f"{RINGS[k][0].upper()}  ·  12", "m", 15, col, "middle", ls=2))
            b.append(layer(k, "back", animated))
        for k in range(3):
            b.append(layer(k, "front", animated))
        return "".join(b)
    return c.render(build(True), build(False))

# ------------------------------------------------------------------ 4a. stats
def card_stats(D):
    c = Card("stats", HALF, 520)
    b = [c.text(28, 46, "GitHub Stats", "b8", 26), sample_tag(c, D, HALF - 24, 30)]
    metrics = [("Commits", D["commits"], C["tang"]), ("PRs", D["prs"], C["butter"]), ("Issues", D["issues"], C["sage"]),
               ("Stars", D["stars"], C["blush"]), ("Repos", D["repos"], C["tang"]), ("Followers", D["followers"], C["butter"])]
    vmax = max(10, max(m[1] for m in metrics))
    a = 25; X0, Y0, sp = 60, 270, 46
    # floor
    fl = []
    for i in range(-1, 8):
        p = lambda u, v: (X0 + (u - v) * .866 * sp * 1.0, Y0 + 14 + (u + v) * .5 * sp)
        a1, a2 = p(i, -1), p(i, 6.6)
        fl.append(f'<line x1="{a1[0]:.1f}" y1="{a1[1]:.1f}" x2="{a2[0]:.1f}" y2="{a2[1]:.1f}" stroke="{C["border"]}" stroke-width="1"/>')
    for j in range(-1, 8, 1):
        p = lambda u, v: (X0 + (u - v) * .866 * sp, Y0 + 14 + (u + v) * .5 * sp)
        a1, a2 = p(-1, j), p(7.6, j)
        fl.append(f'<line x1="{a1[0]:.1f}" y1="{a1[1]:.1f}" x2="{a2[0]:.1f}" y2="{a2[1]:.1f}" stroke="{C["border"]}" stroke-width="1"/>')
    # use simple floor diamond instead of heavy grid
    corners = [(X0 - 40, Y0 - 4), (X0 + 6 * .866 * sp + 40, Y0 + 6 * .5 * sp + 0), (X0 + 6 * .866 * sp - 0, Y0 + 6 * .5 * sp + 40), (X0 - 40, Y0 + 40)]
    b.append(f'<g opacity=".0">{"".join(fl)}</g>')
    # floor plate
    fx = [(X0, Y0 - 34), (X0 + 6 * .866 * sp + 36, Y0 + 3 * sp * .5 * 2 - 34 + 0), (X0 + 36 - 36 + 0, Y0 + 40)]
    plate = [(X0 - 30, Y0 + 2), (X0 + 5 * .866 * sp + 36, Y0 + 5 * .5 * sp - 30 + 30), (X0 + 5 * .866 * sp + 6, Y0 + 5 * .5 * sp + 30), (X0 - 56, Y0 + 30)]
    c.anim("@keyframes grow{0%{transform:scaleY(0)}14%{transform:scaleY(1)}90%{transform:scaleY(1)}100%{transform:scaleY(0)}}"
           "@keyframes pop{0%,12%{opacity:0;transform:translateY(10px)}18%{opacity:1;transform:translateY(-5px)}22%,90%{opacity:1;transform:none}100%{opacity:0}}"
           "@keyframes flip{0%{transform:scaleX(1)}7%{transform:scaleX(.02)}14%,100%{transform:scaleX(1)}}"
           "@keyframes flt{50%{transform:translateY(-6px)}}")
    base = []
    for i, (lab, v, col) in enumerate(metrics):
        X = X0 + i * .866 * sp; Y = Y0 + i * .5 * sp
        h = 16 + 150 * math.log1p(v) / math.log1p(vmax)
        dx, dy = .866 * a, .5 * a
        top = f'{X:.1f},{Y - h - dy:.1f} {X + dx:.1f},{Y - h:.1f} {X:.1f},{Y - h + dy:.1f} {X - dx:.1f},{Y - h:.1f}'
        left = f'{X - dx:.1f},{Y - h:.1f} {X:.1f},{Y - h + dy:.1f} {X:.1f},{Y + dy:.1f} {X - dx:.1f},{Y:.1f}'
        right = f'{X + dx:.1f},{Y - h:.1f} {X:.1f},{Y - h + dy:.1f} {X:.1f},{Y + dy:.1f} {X + dx:.1f},{Y:.1f}'
        shadow = f'<polygon points="{X:.1f},{Y - dy + 6:.1f} {X + dx * 1.5:.1f},{Y + 4:.1f} {X + dx * .5:.1f},{Y + dy + 12:.1f} {X - dx:.1f},{Y + 4:.1f}" fill="#000" opacity=".3"/>'
        gr = f' class="gr" style="transform-box:view-box;transform-origin:{X:.1f}px {Y + dy:.1f}px;animation:grow 9s cubic-bezier(.2,.8,.2,1) infinite;animation-delay:{i * .14:.2f}s"' if not STATIC else ""
        pp = f' style="animation:pop 9s ease-out infinite;animation-delay:{i * .14:.2f}s;opacity:0"' if not STATIC else ""
        base.append(shadow + f'<g{gr}><polygon points="{left}" fill="{shade(col, -.25)}"/><polygon points="{right}" fill="{shade(col, -.45)}"/>'
                    f'<polygon points="{top}" fill="{shade(col, .35)}"/></g>'
                    f'<g{pp}>{c.text(X, Y - h - dy - 10, short(v), "b8", 15, C["text"], "middle")}</g>')
        # legend
        lx = 28 + (i % 2) * 200; ly = 428 + (i // 2) * 28
        base.append(f'<rect x="{lx}" y="{ly - 11}" width="12" height="12" rx="3" fill="{col}"/>' + c.text(lx + 20, ly, lab, "m", 14, C["muted"])
                    + c.text(lx + 180, ly, short(v), "b7", 15, C["text"], "end"))
    b += base
    # rank coin
    ccx, ccy, r = 482, 206, 62
    c.defs.append('<radialGradient id="gold" cx=".35" cy=".3" r=".9"><stop offset="0" stop-color="#FFF3C2"/><stop offset=".45" stop-color="#FFD45C"/><stop offset="1" stop-color="#B98714"/></radialGradient>'
                  '<linearGradient id="goldedge" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8F6410"/><stop offset=".5" stop-color="#E6B93A"/><stop offset="1" stop-color="#8F6410"/></linearGradient>')
    fl_style = f' style="transform-box:view-box;transform-origin:{ccx}px {ccy}px;animation:flip 6s ease-in-out infinite"' if not STATIC else ""
    ft = f' style="animation:flt 5s ease-in-out infinite"' if not STATIC else ""
    coin = (f'<g{ft}><ellipse cx="{ccx}" cy="{ccy + r + 26}" rx="{r * .8}" ry="9" fill="#000" opacity=".35"/><g{fl_style}>'
            f'<circle cx="{ccx}" cy="{ccy + 9}" r="{r}" fill="url(#goldedge)"/><circle cx="{ccx}" cy="{ccy}" r="{r}" fill="url(#gold)"/>'
            f'<circle cx="{ccx}" cy="{ccy}" r="{r - 9}" fill="none" stroke="#9A6F10" stroke-opacity=".7" stroke-width="2"/>'
            f'<circle cx="{ccx}" cy="{ccy}" r="{r - 14}" fill="none" stroke="#FFF3C2" stroke-opacity=".6" stroke-width="1"/>'
            + c.text(ccx, ccy + 18, D["rank"], "b8", 52 if len(D["rank"]) < 2 else 46, "#6B4A06", "middle")
            + f'<path d="M{ccx - 40} {ccy - 28}a48 48 0 0 1 36 -26" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="5" stroke-linecap="round"/></g></g>')
    b.append(coin)
    b.append(c.text(ccx, ccy + r + 58, "GITHUB RANK", "m", 13, C["muted"], "middle", ls=2))
    b.append(c.text(ccx, ccy + r + 80, f"score {D['score']:.0f} / 100", "m", 13, C["butter"], "middle"))
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 4b. languages
def card_langs(D):
    c = Card("languages", HALF, 520)
    b = [c.text(28, 46, "Most Used Languages", "b8", 26)]
    items = sorted(D["langs"].items(), key=lambda kv: -kv[1])
    tot = sum(v for _, v in items) or 1
    top = items[:5]
    rest = sum(v for _, v in items[5:])
    if rest: top.append(("Other", rest))
    cols = []
    ex = iter(EXTRA)
    for n, _ in top:
        cols.append(LANG_COLORS.get(n) if n in LANG_COLORS and LANG_COLORS[n] not in cols else next(ex, "#B7AD9E"))
    cx, cy, rx, ry, k, depth = 196, 222, 150, 78, .52, 30
    a0 = -math.pi / 2
    def pt(a, rr, yy=0, ki=1.0): return (cx + rr * rx * ki * math.cos(a), cy + rr * ry * ki * math.sin(a) + yy)
    def arc(a1, a2, rr, yy, step=.04):
        n = max(2, int(abs(a2 - a1) / step) + 1)
        return [pt(a1 + (a2 - a1) * i / (n - 1), rr, yy) for i in range(n)]
    def poly(ps): return " ".join(f"{x:.1f},{y:.1f}" for x, y in ps)
    c.anim("@keyframes dr{0%{transform:translateY(-80px);opacity:0}9%{opacity:1}15%{transform:translateY(7px)}19%,88%{transform:none;opacity:1}96%,100%{transform:translateY(-30px);opacity:0}}"
           "@keyframes lift{0%,30%{transform:none}38%,62%{transform:translateY(-14px)}70%,100%{transform:none}}")
    ang = a0
    slices = []
    for i, (n, v) in enumerate(top):
        span = 2 * math.pi * v / tot
        a1, a2 = ang, ang + span - (0.012 if len(top) > 1 else 0)
        ang += span
        col = cols[i]
        g = []
        # inner wall (visible on back half, sin<0)
        lo, hi = max(a1, math.pi), min(a2, 2 * math.pi)
        # normalise to [0, 2pi)
        def seg(lo_, hi_, test):
            res = []
            aa = a1
            return res
        # angles in [-pi/2, 3pi/2); front half = (0, pi); back half = (pi,2pi) -> map by sin sign
        samples = max(2, int((a2 - a1) / .04) + 1)
        angs = [a1 + (a2 - a1) * j / (samples - 1) for j in range(samples)]
        front = [a for a in angs if math.sin(a) > 0]
        back = [a for a in angs if math.sin(a) <= 0]
        if back:
            inner = [pt(a, k, 0) for a in back]; inner2 = [pt(a, k, depth) for a in back]
            g.append(f'<polygon points="{poly(inner + inner2[::-1])}" fill="{shade(col, -.55)}"/>')
        if front:
            outer = [pt(a, 1, 0) for a in front]; outer2 = [pt(a, 1, depth) for a in front]
            g.append(f'<polygon points="{poly(outer + outer2[::-1])}" fill="{shade(col, -.38)}"/>')
        topf = [pt(a, 1, 0) for a in angs] + [pt(a, k, 0) for a in angs[::-1]]
        g.append(f'<polygon points="{poly(topf)}" fill="{col}" stroke="{shade(col, .25)}" stroke-opacity=".5" stroke-width="1"/>')
        inner_g = "".join(g)
        if i == 0 and not STATIC:
            inner_g = f'<g style="animation:lift 12s ease-in-out infinite;animation-delay:{.15 * i + 1:.2f}s">{inner_g}</g>'
        anim = f' style="animation:dr 12s cubic-bezier(.3,.8,.3,1) infinite;animation-delay:{i * .15:.2f}s;opacity:0"' if not STATIC else ""
        slices.append(f'<g{anim}>{inner_g}</g>')
    b.append(f'<ellipse cx="{cx}" cy="{cy + depth + 20}" rx="{rx + 20}" ry="{ry + 8}" fill="#000" opacity=".25"/>')
    # draw back-most slices first (those whose mid-angle has smaller sin) so fronts overlap correctly
    order = sorted(range(len(top)), key=lambda i: 0)
    b += slices
    # legend
    ly = 140
    for i, (n, v) in enumerate(top):
        pct = 100 * v / tot
        y = 362 + (i % 3) * 38 if False else None
    ly = 376
    for i, (n, v) in enumerate(top):
        pct = 100 * v / tot
        col_x = 28 + (i // 3) * 300; y = ly + (i % 3) * 38
        b.append(f'<rect x="{col_x}" y="{y - 13}" width="14" height="14" rx="4" fill="{cols[i]}"/>' + c.text(col_x + 24, y, n, "b7", 17, C["text"])
                 + c.text(col_x + 262, y, f"{pct:.1f}%", "m", 16, C["muted"], "end"))
    b.append(sample_tag(c, D, HALF - 24, 30))
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 5. streak
def card_streak(D):
    c = Card("streak", W, 300)
    c.defs.append(f'<linearGradient id="sg" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="{C["tang"]}"/><stop offset="1" stop-color="{C["butter"]}"/></linearGradient>')
    ds = D["days"]
    rng_total = f"{fmtd(ds[0]['date'])} – {fmtd(ds[-1]['date'])}"
    cols = [213, 640, 1067]
    b = [f'<line x1="426" y1="48" x2="426" y2="252" stroke="{C["border"]}"/><line x1="853" y1="48" x2="853" y2="252" stroke="{C["border"]}"/>', sample_tag(c, D, W - 24, 30)]
    # total
    b.append(c.text(cols[0], 140, short(D["total"]) if D["total"] >= 100000 else f'{D["total"]:,}', "b8", 78, C["tang"], "middle"))
    b.append(c.text(cols[0], 188, "Total Contributions", "b7", 20, C["text"], "middle"))
    b.append(c.text(cols[0], 216, rng_total, "m", 14, C["muted"], "middle"))
    # current streak
    r = 86; circ = 2 * math.pi * r
    prog = min(1.0, D["cur"] / max(D["best"], 1)) if D["cur"] else 0
    off = circ * (1 - prog)
    c.anim(f"@keyframes pr{{0%{{stroke-dashoffset:{circ:.1f}}}25%,88%{{stroke-dashoffset:{off:.1f}}}100%{{stroke-dashoffset:{circ:.1f}}}}}"
           "@keyframes fk{0%,100%{transform:scale(1,1) skewX(0)}25%{transform:scale(.94,1.07) skewX(-3deg)}50%{transform:scale(1.05,.95) skewX(2deg)}75%{transform:scale(.96,1.05) skewX(-2deg)}}"
           "@keyframes fk2{0%,100%{transform:scale(1)}50%{transform:scale(.85,1.1)}}")
    ring_style = f' style="animation:pr 8s ease-in-out infinite;transform:rotate(-90deg);transform-origin:{cols[1]}px 140px"' if not STATIC else f' style="transform:rotate(-90deg);transform-origin:{cols[1]}px 140px"'
    b.append(f'<circle cx="{cols[1]}" cy="140" r="{r}" fill="none" stroke="{C["border"]}" stroke-width="12"/>'
             f'<circle cx="{cols[1]}" cy="140" r="{r}" fill="none" stroke="url(#sg)" stroke-width="12" stroke-linecap="round" stroke-dasharray="{circ:.1f}" stroke-dashoffset="{off:.1f}"{ring_style}/>')
    fx, fy = cols[1] - 22, 62
    fa = ' style="transform-box:fill-box;transform-origin:50% 100%;animation:fk 1.6s ease-in-out infinite"' if not STATIC else ""
    fb = ' style="transform-box:fill-box;transform-origin:50% 100%;animation:fk2 .9s ease-in-out infinite"' if not STATIC else ""
    b.append(f'<g transform="translate({fx} {fy})"><g{fa}><path d="M22 0C25 14 42 20 42 38A20 20 0 0 1 2 38C2 27 9 22 13 13C15 20 18 22 20 22C17 13 19 6 22 0Z" fill="{C["tang"]}"/>'
             f'<g{fb}><path d="M22 20C23 27 32 30 32 40A10 10 0 0 1 12 40C12 34 17 32 19 27C20 30 21 31 22 31C21 27 21 24 22 20Z" fill="{C["butter"]}"/></g></g></g>')
    b.append(c.text(cols[1], 176, str(D["cur"]), "b8", 52, C["text"], "middle"))
    b.append(c.text(cols[1], 262, "Current Streak", "b7", 20, C["butter"], "middle"))
    b.append(c.text(cols[1], 286, f"{fmtd(D['cur_rng'][0])} – {fmtd(D['cur_rng'][1])}" if D["cur_rng"] else "no active streak, ship something today", "m", 14, C["muted"], "middle"))
    # longest
    b.append(c.text(cols[2], 140, str(D["best"]), "b8", 78, C["sage"], "middle") + c.text(cols[2] + c.w_(str(D["best"]), "b8", 78) / 2 + 8, 140, "days", "b7", 20, C["muted"]))
    b.append(c.text(cols[2], 188, "Longest Streak", "b7", 20, C["text"], "middle"))
    b.append(c.text(cols[2], 216, f"{fmtd(D['best_rng'][0])} – {fmtd(D['best_rng'][1])}" if D["best_rng"] else "–", "m", 14, C["muted"], "middle"))
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 6. tetris
def card_tetris(D):
    weeks = D["weeks"]; nc = len(weeks)
    left, right = 70, 40
    pitch = min(22.0, (W - left - right) / nc); cell = pitch - 4
    y0 = 188; gh = 7 * pitch
    H = int(y0 + gh + 84)
    c = Card("tetris", W, H)
    b = [c.text(28, 46, "Contribution Tetris", "b8", 26), c.text(28 + c.w_("Contribution Tetris", "b8", 26) + 14, 46, f"{D['total']:,} contributions in the last year", "m", 14, C["muted"]), sample_tag(c, D, W - 24, 30)]
    wave = 5.6; dur = 16.0
    wp = wave / dur * 100
    d_col = wave / nc
    c.anim(".ce{transform-box:fill-box;transform-origin:center;opacity:0;animation:cd 16s linear infinite}"
           "@keyframes cd{0%{transform:translateY(-58px);opacity:0}1%{opacity:1}2.9%{transform:translateY(0)}3.7%{transform:translateY(-7px)}4.5%{transform:none}"
           "82%{transform:none;opacity:1}86%{transform:scale(1.35);opacity:1}90%{transform:scale(0);opacity:0}100%{transform:scale(0);opacity:0}}"
           f"@keyframes tr{{0%{{transform:translateX(0);animation-timing-function:steps({nc - 1},end)}}{wp:.2f}%{{transform:translateX({(nc - 1) * pitch:.1f}px)}}{wp + 5:.2f}%{{transform:translateX(0)}}100%{{transform:translateX(0)}}}}"
           "@keyframes sw2{0%,40%{transform:translateX(-120px);opacity:0}42%{opacity:.5}70%{transform:translateX(1280px);opacity:.5}71%,100%{opacity:0}}"
           "@keyframes tip{0%,38%{opacity:0;transform:translateY(6px)}44%,80%{opacity:1;transform:none}86%,100%{opacity:0}}"
           "@keyframes pl{0%,40%{opacity:0}50%{opacity:1;transform:scale(1)}75%{opacity:.1;transform:scale(1.9)}100%{opacity:0;transform:scale(1.9)}}"
           "@keyframes cb{50%{transform:translateY(4px)}}")
    # gantry
    rail_y = 84
    b.append(f'<rect x="{left - 18}" y="{rail_y}" width="{W - left - right + 36}" height="9" rx="4" fill="{C["butter"]}"/>'
             f'<rect x="{left - 18}" y="{rail_y + 9}" width="{W - left - right + 36}" height="2" fill="#B8913A" opacity=".6"/>'
             f'<line x1="{left - 10}" y1="{rail_y + 10}" x2="{left - 10}" y2="{y0 + gh}" stroke="{C["border"]}" stroke-width="5" stroke-linecap="round"/>'
             f'<line x1="{W - right + 10}" y1="{rail_y + 10}" x2="{W - right + 10}" y2="{y0 + gh}" stroke="{C["border"]}" stroke-width="5" stroke-linecap="round"/>')
    tx = left + cell / 2 if not STATIC else left + (nc - 1) * pitch + cell / 2
    tr_style = f' style="animation:tr 16s linear infinite"' if not STATIC else ""
    claw = (f'<g transform="translate({f1(tx)} 0)"><g{tr_style}>'
            f'<rect x="-20" y="{rail_y - 5}" width="40" height="18" rx="4" fill="#F2B83B" stroke="#8A6A1C"/>'
            f'<circle cx="-11" cy="{rail_y + 13}" r="3.5" fill="#26292E"/><circle cx="11" cy="{rail_y + 13}" r="3.5" fill="#26292E"/>'
            f'<line x1="0" y1="{rail_y + 13}" x2="0" y2="124" stroke="{C["muted"]}" stroke-width="2"/>'
            f'<path d="M-{cell / 2 + 3:.1f} 128V122H{cell / 2 + 3:.1f}V128" fill="none" stroke="{C["muted"]}" stroke-width="3" stroke-linejoin="round"/>'
            f'<rect x="-{cell / 2:.1f}" y="130" width="{cell:.1f}" height="{cell:.1f}" rx="3" fill="{C["tang"]}"/></g></g>')
    # cells
    cells, static_cells = [], []
    busy = max(D["days"], key=lambda d: d["count"])
    bx = by = None
    for ci, w in enumerate(weeks):
        for ri, d in enumerate(w):
            x = left + ci * pitch; y = y0 + ri * pitch
            col = HEAT[d["level"]]
            st = f' style="animation-delay:{ci * d_col + ri * .012:.3f}s"' if not STATIC else ""
            cls = ' class="ce"' if not STATIC else ""
            cells.append(f'<rect{cls} x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="3.5" fill="{col}"{st}><title>{d["date"]}: {d["count"]}</title></rect>')
            static_cells.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="3.5" fill="#fff"/>')
            if d is busy: bx, by = x + cell / 2, y
    c.defs.append(f'<g id="gs">{"".join(static_cells)}</g><mask id="gm" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}"><use href="#gs"/></mask>'
                  '<linearGradient id="sw2g" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".8"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    b.append("".join(cells))
    if not STATIC:
        b.append(f'<g mask="url(#gm)"><rect x="0" y="{y0 - 4}" width="110" height="{gh + 8}" fill="url(#sw2g)" opacity="0" style="animation:sw2 16s linear infinite" transform="skewX(-20)"/></g>')
    b.append(claw)
    # today pulse
    lw = weeks[-1]; tdx = (nc - 1) * pitch + left; tdy = y0 + (len(lw) - 1) * pitch
    ps = f' style="transform-box:fill-box;transform-origin:center;animation:pl 16s ease-out infinite;opacity:0"' if not STATIC else ""
    b.append(f'<rect x="{tdx - 2:.1f}" y="{tdy - 2:.1f}" width="{cell + 4:.1f}" height="{cell + 4:.1f}" rx="5" fill="none" stroke="{C["butter"]}" stroke-width="2"{ps}/>')
    # tooltip
    if busy["count"] > 0:
        label = f"{fmtd(busy['date'])} · {busy['count']} contributions"
        tw = c.w_(label, "m", 13) + 24
        tipx = min(max(bx - tw / 2, left), W - right - tw)
        ts = ' style="animation:tip 16s ease-out infinite;opacity:0"' if not STATIC else ""
        ty = y0 - 46
        b.append(f'<g{ts}><line x1="{bx:.1f}" y1="{ty + 26:.1f}" x2="{bx:.1f}" y2="{by - 2:.1f}" stroke="#F3EEE6" stroke-width="1.5" stroke-dasharray="3 3"/>'
                 f'<rect x="{tipx:.1f}" y="{ty:.1f}" width="{tw:.1f}" height="26" rx="8" fill="#F3EEE6"/>' + c.text(tipx + 12, ty + 18, label, "m", 13, "#1A1205") + "</g>")
    # labels
    for ri, nm in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        b.append(c.text(left - 12, y0 + ri * pitch + cell * .75, nm, "m", 12, C["muted"], "end"))
    last = -9
    for ci, w in enumerate(weeks):
        dd = dt.date.fromisoformat(w[0]["date"])
        if dd.day <= 7 and ci - last >= 3:
            b.append(c.text(left + ci * pitch, y0 + gh + 24, dd.strftime("%b"), "m", 12, C["muted"])); last = ci
    lx = W - right - (5 * 18 + 2 * 50 + 12)
    b.append(c.text(lx, y0 + gh + 25, "Less", "m", 12, C["muted"], "end") if False else "")
    lgx = W - right - 190
    b.append(c.text(lgx, y0 + gh + 55, "Less", "m", 12, C["muted"]))
    for i in range(6):
        b.append(f'<rect x="{lgx + 44 + i * 18}" y="{y0 + gh + 42}" width="14" height="14" rx="3.5" fill="{HEAT[i]}"/>')
    b.append(c.text(lgx + 44 + 6 * 18 + 4, y0 + gh + 55, "More", "m", 12, C["muted"]))
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 7. activity ribbon
def card_activity(D):
    days = D["days"][-60:]
    H = 470
    c = Card("activity", W, H)
    c.dual = True
    vals = [d["count"] for d in days]; n = len(vals)
    vmax = max(5, max(vals))
    DX, DY = 36, 16
    X0, X1, Yf = 70, 1190 - DX, 396
    step = (X1 - X0) / (n - 1); sc = 200 / vmax
    P = lambda i, v, z: (X0 + i * step + z * DX, Yf - v * sc - z * DY)
    c.defs.append(f'<linearGradient id="rf" gradientUnits="userSpaceOnUse" x1="0" y1="{Yf - 200}" x2="0" y2="{Yf}"><stop offset="0" stop-color="{C["tang"]}"/><stop offset="1" stop-color="#5A3216"/></linearGradient>')
    pk = max(range(n), key=lambda i: vals[i])
    def build(animated):
        b = [c.text(28, 46, "Contribution Activity", "b8", 26), c.text(28 + c.w_("Contribution Activity", "b8", 26) + 14, 46, "last 60 days", "m", 14, C["muted"]), sample_tag(c, D, W - 24, 30)]
        # floor
        fl = [f'<polygon points="{P(0, 0, 0)[0]:.1f},{Yf} {P(n - 1, 0, 0)[0]:.1f},{Yf} {P(n - 1, 0, 1)[0]:.1f},{Yf - DY} {P(0, 0, 1)[0]:.1f},{Yf - DY}" fill="#14161A" stroke="{C["border"]}"/>']
        for i in range(0, n, 6):
            a, bb = P(i, 0, 0), P(i, 0, 1)
            fl.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{bb[0]:.1f}" y2="{bb[1]:.1f}" stroke="{C["border"]}"/>')
        for z in (.33, .66):
            a, bb = P(0, 0, z), P(n - 1, 0, z)
            fl.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{bb[0]:.1f}" y2="{bb[1]:.1f}" stroke="{C["border"]}"/>')
        b.append("".join(fl))
        rise = []
        for i in range(n - 1):
            a, bb, cc, dd = P(i, vals[i], 0), P(i + 1, vals[i + 1], 0), P(i + 1, vals[i + 1], 1), P(i, vals[i], 1)
            t = ((vals[i] + vals[i + 1]) / 2) / vmax
            col = mix(C["butter"], C["tang"], min(1, t * 1.15))
            rise.append(f'<polygon points="{a[0]:.1f},{a[1]:.1f} {bb[0]:.1f},{bb[1]:.1f} {cc[0]:.1f},{cc[1]:.1f} {dd[0]:.1f},{dd[1]:.1f}" fill="{col}" stroke="{shade(col, -.25)}" stroke-width=".6" stroke-opacity=".6"/>')
        front = [P(i, vals[i], 0) for i in range(n)]
        rise.append(f'<polygon points="{P(0, 0, 0)[0]:.1f},{Yf} ' + " ".join(f"{x:.1f},{y:.1f}" for x, y in front) + f' {P(n - 1, 0, 0)[0]:.1f},{Yf}" fill="url(#rf)"/>')
        rise.append(f'<polyline points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in front) + f'" fill="none" stroke="{C["butter"]}" stroke-width="2.4" stroke-linejoin="round"/>')
        end = [P(n - 1, 0, 0), P(n - 1, vals[-1], 0), P(n - 1, vals[-1], 1), P(n - 1, 0, 1)]
        rise.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in end)}" fill="#7A3E17"/>')
        if not STATIC:
            c.css.append("@keyframes rs{0%{transform:scaleY(.01)}22%{transform:scaleY(1)}88%{transform:scaleY(1)}96%,100%{transform:scaleY(.01)}}"
                         f".rs{{transform-box:view-box;transform-origin:0 {Yf}px;animation:rs 10s cubic-bezier(.2,.8,.2,1) infinite}}"
                         "@keyframes pk{0%,22%{opacity:0;transform:translateY(8px)}30%,88%{opacity:1;transform:none}96%,100%{opacity:0}}.pk{animation:pk 10s ease-out infinite;opacity:0}")
        b.append(f'<g class="rs">{"".join(rise)}</g>' if not STATIC else "".join(rise))
        # rider dot
        path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in front)
        if animated and not STATIC:
            b.append(f'<circle r="11" fill="{C["butter"]}" opacity=".25"><animateMotion dur="9s" begin="2s" repeatCount="indefinite" path="{path}"/></circle>'
                     f'<circle r="5.5" fill="#fff" stroke="{C["butter"]}" stroke-width="3"><animateMotion dur="9s" begin="2s" repeatCount="indefinite" path="{path}"/></circle>')
        else:
            px, py = front[pk]
            b.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="11" fill="{C["butter"]}" opacity=".25"/><circle cx="{px:.1f}" cy="{py:.1f}" r="5.5" fill="#fff" stroke="{C["butter"]}" stroke-width="3"/>')
        # peak tag
        px, py = front[pk]
        label = f"peak: {vals[pk]} on {fmtd(days[pk]['date'])[:-6]}"
        tw = c.w_(label, "m", 13) + 24
        tx = min(max(px - tw / 2, 20), W - tw - 20)
        pcls = ' class="pk"' if (not STATIC) else ""
        b.append(f'<g{pcls}><line x1="{px:.1f}" y1="{py - 8:.1f}" x2="{px:.1f}" y2="{py - 30:.1f}" stroke="{C["butter"]}" stroke-dasharray="3 3"/>'
                 f'<rect x="{tx:.1f}" y="{py - 56:.1f}" width="{tw:.1f}" height="26" rx="8" fill="{C["butter"]}"/>' + c.text(tx + 12, py - 38, label, "m", 13, "#1A1205") + "</g>")
        # axis
        for i in range(0, n, 10):
            x = P(i, 0, 0)[0]
            b.append(c.text(x, Yf + 24, dt.date.fromisoformat(days[i]["date"]).strftime("%b %-d"), "m", 12, C["muted"], "middle"))
        b.append(c.text(P(n - 1, 0, 0)[0], Yf + 24, "today", "m", 12, C["butter"], "middle"))
        return "".join(b)
    return c.render(build(True), build(False))

# ------------------------------------------------------------------ 8. trophies
METALS = {"gold": ("#8F6410", "#FFE08A", "#C99A22"), "silver": ("#6F747B", "#F4F6F9", "#A9AFB6"),
          "bronze": ("#6B3A1E", "#E8AB78", "#A8642F"), "rookie": ("#3A3D43", "#8A8F98", "#555961")}
TH = {"Commits": (10, 200, 1000), "Stars": (1, 10, 50), "Pull Requests": (1, 10, 50), "Repositories": (1, 5, 20),
      "Followers": (1, 10, 50), "Issues": (1, 10, 50), "Years": (0.5, 2, 4)}

def tier_of(v, th):
    b, s, g = th
    if v >= g: return "gold", None
    if v >= s: return "silver", g
    if v >= b: return "bronze", s
    return "rookie", b

def card_trophies(D):
    H = 500
    c = Card("trophies", W, H)
    b = [c.text(28, 46, "Trophy Cabinet", "b8", 26), c.text(28 + c.w_("Trophy Cabinet", "b8", 26) + 14, 46, "auto-ranked from live stats", "m", 14, C["muted"]), sample_tag(c, D, W - 24, 30)]
    vals = [("Commits", D["commits"]), ("Stars", D["stars"]), ("Pull Requests", D["prs"]), ("Repositories", D["repos"]),
            ("Followers", D["followers"]), ("Issues", D["issues"]), ("Years", round(D["years"], 1))]
    cup = "M-34 -60H34C34 -12 18 8 6 14V34H24V46H-24V34H-6V14C-18 8 -34 -12 -34 -60Z"
    c.defs.append(f'<clipPath id="cupc"><path d="{cup}"/></clipPath>')
    for name, (a, m, z) in METALS.items():
        c.defs.append(f'<linearGradient id="m-{name}" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{a}"/><stop offset=".35" stop-color="{m}"/><stop offset=".7" stop-color="{z}"/><stop offset="1" stop-color="{a}"/></linearGradient>')
    c.defs.append('<linearGradient id="spot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFF3D0" stop-opacity=".30"/><stop offset="1" stop-color="#FFF3D0" stop-opacity="0"/></linearGradient>'
                  '<linearGradient id="band" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.anim("@keyframes slide{0%{transform:translateX(-46px)}100%{transform:translateX(46px)}}@keyframes tfl{50%{transform:translateY(-6px)}}@keyframes sp{50%{opacity:.55}}")
    slot = (W - 56) / 7
    for i, (name, v) in enumerate(vals):
        th = TH[name]
        tier, nxt = tier_of(v, th)
        a, m, z = METALS[tier]
        x = 28 + slot * i + slot / 2
        yp = 300
        b.append(f'<rect x="{x - slot / 2 + 6:.1f}" y="70" width="{slot - 12:.1f}" height="396" rx="14" fill="#131518" stroke="{C["border"]}"/>')
        sp_style = f' style="animation:sp 3.4s ease-in-out infinite;animation-delay:{i * .3:.1f}s"' if not STATIC else ""
        b.append(f'<polygon points="{x - 6:.1f},74 {x + 6:.1f},74 {x + 66:.1f},{yp} {x - 66:.1f},{yp}" fill="url(#spot)"{sp_style}/>')
        # pedestal
        px, py = x, yp
        b.append(f'<polygon points="{px - 60:.1f},{py} {px:.1f},{py + 15} {px:.1f},{py + 62} {px - 60:.1f},{py + 47}" fill="#24272C"/>'
                 f'<polygon points="{px + 60:.1f},{py} {px:.1f},{py + 15} {px:.1f},{py + 62} {px + 60:.1f},{py + 47}" fill="#191B1F"/>'
                 f'<polygon points="{px:.1f},{py - 15} {px + 60:.1f},{py} {px:.1f},{py + 15} {px - 60:.1f},{py}" fill="#34373D"/>')
        b.append(f'<line x1="{px - 56:.1f}" y1="{py + 20}" x2="{px - 4:.1f}" y2="{py + 33}" stroke="{m}" stroke-opacity=".6" stroke-width="2"/>')
        # trophy
        fl = f' style="animation:tfl 4s ease-in-out infinite;animation-delay:{i * .35:.2f}s"' if not STATIC else ""
        bd = f' style="animation:slide 3.6s ease-in-out infinite alternate;animation-delay:{i * .4:.1f}s"' if not STATIC else ""
        eng = {"gold": "G", "silver": "S", "bronze": "B", "rookie": "R"}[tier]
        b.append(f'<g transform="translate({px:.1f} {py - 52})"><g{fl}>'
                 f'<ellipse cx="0" cy="58" rx="30" ry="6" fill="#000" opacity=".4"/>'
                 f'<path d="M-33 -50C-60 -50 -60 -12 -28 -6" fill="none" stroke="url(#m-{tier})" stroke-width="7" stroke-linecap="round"/>'
                 f'<path d="M33 -50C60 -50 60 -12 28 -6" fill="none" stroke="url(#m-{tier})" stroke-width="7" stroke-linecap="round"/>'
                 f'<path d="{cup}" fill="url(#m-{tier})"/><g clip-path="url(#cupc)"><rect x="-11" y="-64" width="22" height="116" fill="url(#band)"{bd}/></g>'
                 f'<path d="{cup}" fill="none" stroke="{shade(a, -.2)}" stroke-width="1.2"/>'
                 + c.text(0, -22, eng, "b8", 34, shade(a, -.3), "middle", extra='opacity=".7"') + '</g></g>')
        # labels
        vt = f"{v:g}" if name == "Years" else f"{v:,}"
        b.append(c.text(x, 392, name, "b7", 17, C["text"], "middle") + c.text(x, 416, f"{vt}  ·  {tier}", "m", 13, m if tier != "rookie" else C["muted"], "middle"))
        bw = slot - 56
        prev = {"gold": th[2], "silver": th[1], "bronze": th[0], "rookie": 0}[tier]
        prog = 1.0 if nxt is None else max(0.04, min(1, (v - prev) / (nxt - prev)))
        b.append(f'<rect x="{x - bw / 2:.1f}" y="430" width="{bw:.1f}" height="6" rx="3" fill="{C["border"]}"/><rect x="{x - bw / 2:.1f}" y="430" width="{bw * prog:.1f}" height="6" rx="3" fill="{m}"/>')
        b.append(c.text(x, 454, "max tier" if nxt is None else f"next at {nxt:g}", "m", 11, C["muted"], "middle"))
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 9. achievements
def glyph(name, col):
    n = name.lower()
    s = f'fill="none" stroke="{col}" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"'
    if "shark" in n or "merge" in n:
        return f'<g {s}><circle cx="-11" cy="-13" r="5"/><circle cx="-11" cy="13" r="5"/><circle cx="12" cy="1" r="5"/><path d="M-11 -8V8M-11 -2C-11 3 12 -7 12 -4"/></g>'
    if "quick" in n:
        return f'<path d="M5 -22L-12 3H-1L-5 22L13 -5H2Z" fill="{col}"/>'
    if "yolo" in n:
        return f'<g {s}><circle r="17"/><path d="M0 -8V4"/></g><circle cy="10" r="2.2" fill="{col}"/>'
    if "star" in n:
        pts = " ".join(f"{(22 if k % 2 == 0 else 9) * math.cos(-math.pi / 2 + k * math.pi / 5):.1f},{(22 if k % 2 == 0 else 9) * math.sin(-math.pi / 2 + k * math.pi / 5):.1f}" for k in range(10))
        return f'<polygon points="{pts}" fill="{col}"/>'
    if "pair" in n:
        return f'<g {s}><circle cx="-8" r="13"/><circle cx="8" r="13"/></g>'
    if "arctic" in n or "vault" in n:
        return f'<g {s}><path d="M0 -20V20M-17 -10L17 10M-17 10L17 -10"/></g>'
    if "heart" in n or "sponsor" in n:
        return f'<path d="M0 18C-24 2 -18 -16 -7 -14C-3 -13 0 -9 0 -9C0 -9 3 -13 7 -14C18 -16 24 2 0 18Z" fill="{col}"/>'
    return f'<path d="M0 -22Q2 -3 22 0Q2 3 0 22Q-2 3 -22 0Q-2 -3 0 -22Z" fill="{col}"/>'

def card_achievements(D):
    ach = D["ach"]
    H = 330
    c = Card("achievements", W, H)
    b = [c.text(28, 46, "GitHub Achievements", "b8", 26), sample_tag(c, D, W - 24, 30) if D["ach_sample"] else ""]
    if not ach:
        b.append(c.text(W / 2, 180, "No achievements yet", "b8", 30, C["text"], "middle"))
        b.append(c.text(W / 2, 216, "merge a pull request or ship something to earn the first badge", "m", 15, C["muted"], "middle"))
        c.body = b
        return c.render()
    cols = [C["tang"], C["butter"], C["sage"], C["blush"]]
    ach = ach[:9]
    pitch = min(150, (W - 80) / len(ach))
    x0 = W / 2 - pitch * (len(ach) - 1) / 2
    c.anim("@keyframes bi{0%{transform:rotate(-200deg) scale(0,0);opacity:0}7%{transform:rotate(0) scale(1.12,1.12);opacity:1}10%{transform:rotate(0) scale(1,1)}"
           "56%{transform:rotate(0) scale(1,1)}60%{transform:rotate(0) scale(.02,1)}64%,92%{transform:rotate(0) scale(1,1);opacity:1}97%,100%{transform:rotate(0) scale(1,1);opacity:0}}"
           ".bi{transform-box:fill-box;transform-origin:center;animation:bi 14s ease-in-out infinite;opacity:0}")
    hexpts = lambda r: " ".join(f"{r * math.cos(math.pi / 6 + k * math.pi / 3):.1f},{r * math.sin(math.pi / 6 + k * math.pi / 3):.1f}" for k in range(6))
    for i, (name, tier) in enumerate(ach):
        col = cols[i % 4]; x = x0 + i * pitch; y = 150
        st = f' class="bi" style="animation-delay:{i * .3:.1f}s"' if not STATIC else ""
        g = (f'<g{st}><polygon points="{hexpts(66)}" fill="{shade(col, -.55)}"/><polygon points="{hexpts(60)}" fill="#171A1E" stroke="{col}" stroke-width="3"/>'
             f'<polygon points="{hexpts(50)}" fill="none" stroke="{col}" stroke-opacity=".28" stroke-width="1.5"/>{glyph(name, col)}')
        if tier > 1:
            g += f'<rect x="24" y="-62" width="38" height="24" rx="12" fill="{col}"/>' + c.text(43, -45, f"x{tier}", "b8", 14, "#1A1205", "middle")
        g += "</g>"
        b.append(f'<g transform="translate({x:.1f} {y})">{g}</g>')
        lines = wrap(name, "b7", 15, pitch - 14)
        for li, ln in enumerate(lines[:2]):
            b.append(c.text(x, 252 + li * 20, ln, "b7", 15, C["text"], "middle"))
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 11. projects
def card_project(D, idx, p, col):
    c = Card(f"project-{idx + 1}", HALF, 250)
    dark = "#1A1205"
    c.defs.append(f'<clipPath id="pc"><rect x="0" y="0" width="{HALF}" height="250" rx="18"/></clipPath>'
                  '<linearGradient id="shine" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".38"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.anim("@keyframes shn{0%,55%{transform:translateX(-160px)}85%,100%{transform:translateX(820px)}}@keyframes pfl{50%{transform:translateY(-4px)}}")
    b = [f'<rect x="0" y="0" width="{HALF}" height="250" rx="18" fill="{col}"/>']
    b.append(f'<g opacity=".13" transform="translate(410 40)">{logo(p["tech"][0], 190, dark)}</g>')
    fl = f' style="animation:pfl 5s ease-in-out infinite;animation-delay:{idx * .6:.1f}s"' if not STATIC else ""
    g = []
    size = 26
    while c.w_(p["repo"], "b8", size) > 410 and size > 15: size -= 1
    g.append(f'<g fill="none" stroke="{dark}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" transform="translate(30 31)"><path d="M0 3.5A2.5 2.5 0 0 1 2.5 1H15v14H2.5A2.5 2.5 0 0 0 0 17.5z"/><path d="M0 17.5V3.5M15 15v3H2.5"/></g>')
    g.append(c.text(62, 52, p["repo"], "b8", size, dark))
    chp, cw = chip(c, HALF - 30 - (c.w_("Public", "m", 13) + 20), 32, "Public", "none", dark)
    g.append(f'<rect x="{HALF - 30 - (c.w_("Public", "m", 13) + 20):.1f}" y="32" width="{c.w_("Public", "m", 13) + 20:.1f}" height="24" rx="12" fill="none" stroke="{dark}" stroke-opacity=".7" stroke-width="1.5"/>'
             + c.text(HALF - 30 - (c.w_("Public", "m", 13) + 20) + 10, 49, "Public", "m", 13, dark))
    lines = wrap(p["desc"], "b5", 17, HALF - 60)
    if len(lines) > 2:
        lines = lines[:2]; lines[1] = lines[1].rstrip(".,") + "…"
    for i, ln in enumerate(lines):
        g.append(c.text(30, 98 + i * 25, ln, "b5", 17, dark))
    # language pill
    lw = c.w_(p["lang"], "m", 13) + 40
    g.append(f'<rect x="30" y="158" width="{lw:.1f}" height="28" rx="14" fill="{dark}"/><circle cx="46" cy="172" r="5" fill="{col}"/>' + c.text(58, 177, p["lang"], "m", 13, "#F3EEE6"))
    x = 30
    for slug in p["tech"]:
        g.append(f'<rect x="{x}" y="204" width="44" height="30" rx="10" fill="{dark}" fill-opacity=".14"/>' + logo(slug, 18, dark, x + 13, 210))
        x += 52
    b.append(f'<g{fl}>{"".join(g)}</g>')
    if not STATIC:
        b.append(f'<g clip-path="url(#pc)"><g transform="skewX(-18)"><rect x="0" y="-10" width="90" height="280" fill="url(#shine)" style="animation:shn 6s ease-in-out infinite;animation-delay:{idx * .8:.1f}s"/></g></g>')
    c.body = b
    return c.render()

# ------------------------------------------------------------------ 12. links + footer
def card_button(D, name, slug, label):
    w, h = 190, 76
    c = Card(f"link-{name}", w, h)
    c.defs.append(f'<linearGradient id="ul" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{C["tang"]}"/><stop offset="1" stop-color="{C["butter"]}"/></linearGradient>'
                  '<filter id="gl" x="-30%" y="-300%" width="160%" height="700%"><feGaussianBlur stdDeviation="4"/></filter>')
    c.anim("@keyframes gp{50%{opacity:.35}}@keyframes gw{0%,100%{transform:scaleX(.55)}50%{transform:scaleX(1)}}")
    ga = ' style="animation:gp 2.6s ease-in-out infinite"' if not STATIC else ""
    gw = f' style="transform-box:fill-box;transform-origin:center;animation:gw 2.6s ease-in-out infinite"' if not STATIC else ""
    tw = c.w_(label, "b7", 17)
    gx = (w - (28 + 12 + tw)) / 2
    b = [f'<g{ga}><rect x="40" y="58" width="{w - 80}" height="4" rx="2" fill="url(#ul)" filter="url(#gl)"/></g>',
         f'<rect x="38" y="58" width="{w - 76}" height="3" rx="1.5" fill="url(#ul)"{gw}/>',
         logo(slug, 28, BRAND.get(slug, C["text"]) if lum(BRAND.get(slug, "#FFFFFF")) > 0.12 else C["text"], gx, 16),
         c.text(gx + 40, 37, label, "b7", 17)]
    c.body = b
    return c.render()

def card_footer(D):
    msg = "Thanks for stopping by — let's build something that scales."
    c = Card("footer", W, 96)
    fs = 22; pre = "$ echo "
    full = pre + '"' + msg + '"'
    wt = c.w_(full, "m", fs); x0 = (W - wt) / 2
    wp = c.w_(pre, "m", fs); wm = c.w_(msg, "m", fs)
    n = len(msg) + 2
    c.anim(f"@keyframes ft{{0%{{transform:translateX(0);animation-timing-function:steps({n},end)}}55%{{transform:translateX({wm + c.w_(chr(34) * 2, 'm', fs):.1f}px)}}92%{{transform:translateX({wm + c.w_(chr(34) * 2, 'm', fs):.1f}px)}}100%{{transform:translateX(0)}}}}"
           "@keyframes bl{50%{opacity:0}}")
    b = [c.text(x0, 58, pre, "m", fs, C["tang"]) + c.text(x0 + wp, 58, '"' + msg + '"', "m", fs, C["text"])]
    cover_x = x0 + wp
    if not STATIC:
        b.append(f'<g style="animation:ft 9s linear infinite"><rect x="{cover_x:.1f}" y="30" width="{wm + 40:.1f}" height="40" fill="{C["bg"]}"/>'
                 f'<rect x="{cover_x:.1f}" y="34" width="13" height="30" fill="{C["tang"]}" style="animation:bl .9s steps(1) infinite"/></g>')
    else:
        b.append(f'<rect x="{x0 + wt + 4:.1f}" y="34" width="13" height="30" fill="{C["tang"]}"/>')
    c.body = b
    return c.render()

# ------------------------------------------------------------------ main
def write_readme():
    u = CONFIG["username"]
    P = "profile/cards/"
    def img(n, w="100%", alt=""): return f'<img src="{P}{n}.svg" width="{w}" alt="{alt or n}"/>'
    links = [("email", f"mailto:{CONFIG['email']}", "Email"), ("linkedin", CONFIG["linkedin"], "LinkedIn"), ("github", f"https://github.com/{u}", "GitHub")]
    repo = lambda r: f"https://github.com/{u}/{r}"
    s = ['<div align="center">', "", img("header", alt=f"{CONFIG['name']} - GitHub profile"), "",
         f'<img src="https://komarev.com/ghpvc/?username={u}&color=FF8A3D&style=for-the-badge&label=PROFILE+VIEWS" alt="Profile views"/>', "",
         img("about", alt="About me"), "", img("tech-stack", alt="Tech stack"), "",
         img("stats", "49%", "GitHub stats") + img("languages", "49%", "Most used languages"), "",
         img("streak", alt="Contribution streak"), "", img("tetris", alt="Contribution Tetris"), "", img("activity", alt="Contribution activity"), "",
         img("trophies", alt="Trophy cabinet"), "", img("achievements", alt="GitHub achievements"), ""]
    pr = CONFIG["projects"]
    for i in range(0, len(pr), 2):
        row = "".join(f'<a href="{repo(pr[j]["repo"])}">{img(f"project-{j + 1}", "49%", pr[j]["repo"])}</a>' for j in range(i, min(i + 2, len(pr))))
        s += [row, ""]
    s.append("".join(f'<a href="{h}"><img src="{P}link-{n}.svg" width="13.4%" alt="{l}"/></a>' for n, h, l in links))
    s += ["", img("footer", alt="Thanks for stopping by"), "", "</div>", ""]
    extra = ROOT / "readme-details.md"
    if extra.exists():  # the written sections of the original README, kept below the cards
        s += ["---", "", extra.read_text(encoding="utf-8").strip(), ""]
    (ROOT.parent / "README.md").write_text("\n".join(s), encoding="utf-8")

def main():
    D = load_data()
    card_header(D); card_about(D); card_tech(D); card_stats(D); card_langs(D)
    card_streak(D); card_tetris(D); card_activity(D); card_trophies(D); card_achievements(D)
    palette = [C["tang"], C["blush"], C["sage"], C["butter"], "#9FC9FF"]
    for i, p in enumerate(CONFIG["projects"]):
        card_project(D, i, p, palette[i % len(palette)])
    card_button(D, "email", "gmail", "Email"); card_button(D, "linkedin", "linkedin", "LinkedIn"); card_button(D, "github", "github", "GitHub")
    card_footer(D)
    write_readme()
    if D["sample"]: log("NOTE: rendered with SAMPLE DATA (no GITHUB_TOKEN / API unreachable)")
    if USED_FALLBACK: log("NOTE: fallback preview fonts were used; the GitHub Action downloads the real @fontsource files")

if __name__ == "__main__":
    main()
