#!/usr/bin/env python3
"""
build_assets.py :: regenerates every animated SVG on the profile.
Theme: midnight navy · black · hints of violet · soft blue aurora · code rain.

  python3 scripts/build_assets.py                    # live: reads repos + contribution calendar from GitHub
  python3 scripts/build_assets.py --offline f.json   # repo list from a file, sample contribution data

Runs from .github/workflows/assets.yml every 6 hours, so new repos get a card,
stars stay current, and the streak + snake grid track your real contributions.
Customize the cards in .github/projects.json. Standard library only.
"""
import datetime as dt, json, os, random, re, sys, textwrap, urllib.request
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS, CARDS = ROOT / "assets", ROOT / "assets" / "projects"
CONFIG, README = ROOT / ".github" / "projects.json", ROOT / "README.md"
OWNER = os.environ.get("OWNER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "hecker-go-brrr"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

# ── palette: mostly navy + black, blue light, violet as an accent ────────────
BLACK, NAVY0, NAVY1, NAVY2 = "#010208", "#02050f", "#040b22", "#071436"
DEEP, BLUE, AZURE, ICE = "#1e3a8a", "#2563eb", "#60a5fa", "#bfdbfe"
INDIGO, VIOLET, LAV = "#4f46e5", "#7c3aed", "#a78bfa"
TEXT, MUTED, DIM, EDGE = "#dbeafe", "#94a3b8", "#334155", "#1e293b"
MONO = "'JetBrains Mono','Fira Code','SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace"
LANG_COLORS = {"Python": "#3572A5", "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "C++": "#f34b7d", "C": "#555555",
               "Rust": "#dea584", "Go": "#00ADD8", "Assembly": "#6E4C13", "Java": "#b07219", "Shell": "#89e051",
               "HTML": "#e34c26", "CSS": "#663399", "Jupyter Notebook": "#DA5B0B", "Zig": "#ec915c", "Makefile": "#427819"}

# Card tiling: the cards sit 2-per-row in the README and share ONE aurora,
# each card drawing its own slice of it, so the light flows across all of them.
CW, CH, GAP_X, GAP_Y = 490, 180, 0, 5


# ── building blocks ──────────────────────────────────────────────────────────
def base_defs(w, h):
    return f'''
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{BLACK}"/><stop offset=".55" stop-color="{NAVY0}"/><stop offset="1" stop-color="{NAVY1}"/>
    </linearGradient>
    <linearGradient id="tail" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="{AZURE}" stop-opacity="0"/><stop offset=".8" stop-color="{ICE}" stop-opacity=".6"/><stop offset="1" stop-color="#fff"/>
    </linearGradient>
    <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="{AZURE}" stroke-opacity=".045"/></pattern>
    <filter id="b22" filterUnits="userSpaceOnUse" x="-1500" y="-1500" width="5000" height="5000"><feGaussianBlur stdDeviation="22"/></filter>
    <filter id="b10" filterUnits="userSpaceOnUse" x="-1500" y="-1500" width="5000" height="5000"><feGaussianBlur stdDeviation="10"/></filter>
    <filter id="b4" filterUnits="userSpaceOnUse" x="-1500" y="-1500" width="5000" height="5000"><feGaussianBlur stdDeviation="4"/></filter>
    <filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="1.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'''


def base_css():
    return f'''
    text{{font-family:{MONO}}}
    .tw{{animation:tw ease-in-out infinite}} @keyframes tw{{0%,100%{{opacity:.2}}50%{{opacity:.9}}}}
    .ss{{opacity:0;animation:ss linear infinite}}
    @keyframes ss{{0%{{transform:translateX(-260px);opacity:0}}2%{{opacity:1}}9%{{transform:translateX(480px);opacity:0}}100%{{transform:translateX(480px);opacity:0}}}}
    .rib{{mix-blend-mode:screen}}
    .rain{{animation:fall linear infinite}}'''


def svg_open(w, h, defs="", css=""):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <defs>{base_defs(w, h)}{defs}
  </defs>
  <style>{base_css()}{css}
  </style>'''


def stars(w, h, n, seed, ymax=None, x0=0, y0=0):
    rnd = random.Random(seed); ymax = ymax or h; out = []
    for _ in range(n):
        x, y = x0 + rnd.uniform(0, w), y0 + rnd.uniform(0, 1) ** 1.4 * ymax
        r = rnd.choice([.4, .5, .6, .7, .8, 1, 1.2])
        col = rnd.choice(["#ffffff", "#dbeafe", "#bfdbfe", "#c7d2fe", "#ddd6fe"])
        out.append(f'<circle class="tw" cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{col}" style="animation-duration:{rnd.uniform(3, 8):.1f}s;animation-delay:-{rnd.uniform(0, 8):.1f}s"/>')
    for _ in range(max(1, n // 50)):
        x, y = x0 + rnd.uniform(20, w - 20), y0 + rnd.uniform(10, ymax * .6)
        out.append(f'<g class="tw" style="animation-duration:{rnd.uniform(4, 7):.1f}s" transform="translate({x:.0f} {y:.0f})" filter="url(#glow)">'
                   f'<path d="M0 -5 L.8 -.8 5 0 .8 .8 0 5 -.8 .8 -5 0 -.8 -.8Z" fill="#e0e7ff"/></g>')
    return "".join(out)


def shooting(w, h, n, seed, period=(8, 14)):
    rnd = random.Random(seed); out = []
    for i in range(n):
        x, y = rnd.uniform(w * .05, w * .7), rnd.uniform(-10, h * .4)
        dur = rnd.uniform(*period); L = rnd.uniform(90, 150)
        out.append(f'<g transform="translate({x:.0f} {y:.0f}) rotate({rnd.uniform(16, 32):.0f})"><g class="ss" style="animation-duration:{dur:.1f}s;animation-delay:{i * dur / n + rnd.uniform(0, 2):.1f}s">'
                   f'<rect x="{-L:.0f}" y="-.8" width="{L:.0f}" height="1.6" rx=".8" fill="url(#tail)"/><circle r="1.8" fill="#fff" filter="url(#glow)"/></g></g>')
    return "".join(out)


GLYPHS = "0123456789ABCDEF"
def rain(w, h, seed, spacing=22, density=.55, size=12, opacity=.5, x0=0):
    """Code rain: falling hex columns, bright head, fading navy tail."""
    rnd = random.Random(seed); cols = []
    for x in range(int(x0) + 8, int(x0 + w), spacing):
        if rnd.random() > density: continue
        n = rnd.randint(6, 14); lh = size + 3
        spans = []
        for j in range(n):
            t = j / (n - 1)
            col = "#e0e7ff" if j == n - 1 else (AZURE if j >= n - 3 else (INDIGO if rnd.random() < .25 else DEEP))
            op = .95 if j == n - 1 else .15 + .7 * t
            spans.append(f'<tspan x="{x}" dy="{lh}" fill="{col}" fill-opacity="{op:.2f}">{rnd.choice(GLYPHS)}{rnd.choice(GLYPHS) if size < 13 else ""}</tspan>')
        dur = rnd.uniform(7, 16)
        cols.append(f'<text class="rain" font-size="{size}" y="{-n * lh}" style="animation-duration:{dur:.1f}s;animation-delay:-{rnd.uniform(0, dur):.1f}s">{"".join(spans)}</text>')
    return (f'<g opacity="{opacity}"><style>@keyframes fall{{from{{transform:translateY(0)}}to{{transform:translateY({h + 260}px)}}}}</style>'
            + "".join(cols) + "</g>")


_rid = [0]
def ribbon(path_variants, width, color, core, dur, op, gy0, gy1, begin=0):
    """Soft aurora ribbon in the style of a long-exposure photo: wide haze, glowing body, thin bright core.
    No stripes. path_variants are 3 shapes it slowly morphs between."""
    _rid[0] += 1; g = f"rg{_rid[0]}"
    a, b, c = path_variants
    anim = (f'<animate attributeName="d" values="{a};{b};{c};{a}" dur="{dur}s" begin="{begin}s" repeatCount="indefinite" '
            f'calcMode="spline" keySplines=".45 0 .55 1;.45 0 .55 1;.45 0 .55 1"/>')
    return (f'<linearGradient id="{g}" gradientUnits="userSpaceOnUse" x1="0" y1="{gy0:.0f}" x2="0" y2="{gy1:.0f}">'
            f'<stop offset="0" stop-color="{color}" stop-opacity="0"/><stop offset=".3" stop-color="{color}" stop-opacity=".9"/>'
            f'<stop offset=".7" stop-color="{color}"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient>'
            f'<g class="rib" opacity="{op}">'
            f'<path d="{a}" fill="none" stroke="url(#{g})" stroke-width="{width:.0f}" stroke-linecap="round" filter="url(#b22)" opacity=".55">{anim}</path>'
            f'<path d="{a}" fill="none" stroke="url(#{g})" stroke-width="{width * .42:.0f}" stroke-linecap="round" filter="url(#b10)" opacity=".7">{anim}</path>'
            f'<path d="{a}" fill="none" stroke="{core}" stroke-width="{max(3, width * .1):.0f}" stroke-linecap="round" filter="url(#b4)" opacity=".45">{anim}</path>'
            f'</g>')


def curve(x0, y0, x3, y3, bend, wob):
    """Cubic S-curve between two points; 'wob' shifts the control points to make morph variants."""
    x1, y1 = x0 + bend + wob, y0 + (y3 - y0) * .33
    x2, y2 = x3 - bend - wob * .6, y0 + (y3 - y0) * .66
    return f"M{x0:.0f} {y0:.0f} C{x1:.0f} {y1:.0f} {x2:.0f} {y2:.0f} {x3:.0f} {y3:.0f}"


# ── header ───────────────────────────────────────────────────────────────────
def header():
    W, H = 1000, 260
    rnd = random.Random(3); trees = []
    for x in range(0, W + 10, 9):
        if rnd.random() < .7:
            ht = rnd.uniform(10, 30) * (1.4 if x < 120 or x > 860 else 1); base = 262
            w2 = ht * .3
            trees.append(f"M{x} {base} L{x - w2:.1f} {base} L{x - w2 * .55:.1f} {base - ht * .45:.1f} L{x - w2 * .8:.1f} {base - ht * .45:.1f} "
                         f"L{x - w2 * .35:.1f} {base - ht * .75:.1f} L{x - w2 * .55:.1f} {base - ht * .75:.1f} L{x} {base - ht:.1f} "
                         f"L{x + w2 * .55:.1f} {base - ht * .75:.1f} L{x + w2 * .35:.1f} {base - ht * .75:.1f} L{x + w2 * .8:.1f} {base - ht * .45:.1f} "
                         f"L{x + w2 * .55:.1f} {base - ht * .45:.1f} L{x + w2:.1f} {base}Z")
    ribs = [
        ribbon([curve(560, -60, 700, 330, 60, k) for k in (0, 50, -40)], 150, BLUE, ICE, 19, .75, -60, 330),
        ribbon([curve(720, -60, 640, 320, -50, k) for k in (0, -40, 30)], 90, AZURE, ICE, 23, .45, -60, 320, -5),
        ribbon([curve(880, -60, 980, 300, 40, k) for k in (0, 30, -30)], 120, INDIGO, LAV, 27, .5, -60, 300, -9),
        ribbon([curve(260, -80, 420, 300, 70, k) for k in (0, -50, 40)], 130, DEEP, AZURE, 25, .4, -80, 300, -3),
    ]
    traces = ["M840 128 H900 V78 H955", "M840 128 H890 V172 H965", "M760 128 H720 V88 H672", "M800 88 V52 H850", "M760 150 H700 V186 H650"]
    nodes = [(955, 78), (965, 172), (672, 88), (850, 52), (650, 186)]
    defs = f'''
    <linearGradient id="title" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="{ICE}"><animate attributeName="stop-color" values="{ICE};{AZURE};{ICE}" dur="8s" repeatCount="indefinite"/></stop>
      <stop offset=".55" stop-color="{AZURE}"/>
      <stop offset="1" stop-color="{LAV}"><animate attributeName="stop-color" values="{LAV};{AZURE};{LAV}" dur="8s" repeatCount="indefinite"/></stop>
    </linearGradient>
    <radialGradient id="vig" cx=".28" cy=".52" r=".5"><stop offset="0" stop-color="{BLACK}" stop-opacity=".8"/><stop offset="1" stop-color="{BLACK}" stop-opacity="0"/></radialGradient>
    <linearGradient id="horizon" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BLUE}" stop-opacity="0"/><stop offset="1" stop-color="{BLUE}" stop-opacity=".22"/></linearGradient>
    <filter id="tglow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="8" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <clipPath id="clip"><rect width="{W}" height="{H}" rx="18"/></clipPath>
    <clipPath id="typeclip"><rect x="0" y="150" width="0" height="34"><animate attributeName="width" from="0" to="640" begin="0.6s" dur="3.2s" fill="freeze"/></rect></clipPath>'''
    css = f'''
    .t{{font-size:58px;font-weight:800;letter-spacing:-1px}}
    .sub{{font-size:17px;fill:#a5b4fc}} .prompt{{font-size:15px;fill:{MUTED}}}
    .cursor{{fill:{LAV};animation:blink 1s steps(1) infinite}} @keyframes blink{{50%{{opacity:0}}}}
    .g1{{fill:#22d3ee;opacity:0;animation:g1 6s steps(1) infinite}} .g2{{fill:#e879f9;opacity:0;animation:g2 6s steps(1) infinite}}
    @keyframes g1{{0%,92%,100%{{opacity:0;transform:none}}93%{{opacity:.6;transform:translate(-3px,1px)}}95%{{opacity:0}}}}
    @keyframes g2{{0%,92%,100%{{opacity:0;transform:none}}93%{{opacity:.6;transform:translate(3px,-1px)}}95%{{opacity:0}}}}
    .trace{{fill:none;stroke:{INDIGO};stroke-width:1.6;stroke-dasharray:5 9;stroke-opacity:.7;animation:flow 1.8s linear infinite}}
    @keyframes flow{{to{{stroke-dashoffset:-28}}}}
    .chip{{animation:chipglow 3.5s ease-in-out infinite}}
    @keyframes chipglow{{0%,100%{{filter:drop-shadow(0 0 3px {INDIGO})}}50%{{filter:drop-shadow(0 0 14px {BLUE})}}}}
    .tag{{font-size:12px;fill:#c7d2fe}}'''
    tags, tx, tg = [("C / C++", 108), ("x86-64 asm", 120), ("Rust", 88), ("Linux", 98), ("quantum ⚛", 120)], 0, []
    for i, (t, w) in enumerate(tags):
        stroke = [BLUE, INDIGO, VIOLET, BLUE, VIOLET][i]
        tg.append(f'<rect x="{tx}" y="198" width="{w}" height="26" rx="13" fill="{NAVY0}" fill-opacity=".85" stroke="{stroke}" stroke-opacity=".7"/>'
                  f'<text x="{tx + w / 2:.0f}" y="215" text-anchor="middle">{escape(t)}</text>')
        tx += w + 10
    return svg_open(W, H, defs, css) + f'''
  <g clip-path="url(#clip)">
    <rect width="{W}" height="{H}" fill="url(#sky)"/>
    <rect width="{W}" height="{H}" fill="url(#grid)"/>
    {stars(W, H, 150, 11, 240)}
    {"".join(ribs)}
    {rain(W, H, 4, spacing=26, density=.5, size=12, opacity=.26)}
    <rect width="{W}" height="{H}" fill="url(#vig)"/>
    {shooting(W, H, 3, 5)}
    {"".join(f'<path class="trace" d="{d}" style="animation-delay:{i * .4:.1f}s"/>' for i, d in enumerate(traces))}
    {"".join(f'<circle class="tw" cx="{x}" cy="{y}" r="3" fill="{LAV}" style="animation-duration:{2.5 + i}s"/>' for i, (x, y) in enumerate(nodes))}
    <g class="chip" transform="translate(760 88)">
      <rect width="80" height="80" rx="10" fill="{NAVY0}" stroke="{INDIGO}" stroke-width="2"/>
      <rect x="14" y="14" width="52" height="52" rx="5" fill="{NAVY1}" stroke="{AZURE}" stroke-opacity=".6"/>
      <text x="40" y="45" text-anchor="middle" font-size="13" font-weight="700" fill="{ICE}">0xBRR</text>
      <path stroke="{INDIGO}" stroke-width="2" d="M18 0V-8M32 0V-8M48 0V-8M62 0V-8M18 80V88M32 80V88M48 80V88M62 80V88M0 18H-8M0 32H-8M0 48H-8M0 62H-8M80 18H88M80 32H88M80 48H88M80 62H88"/>
    </g>
    <rect y="200" width="{W}" height="60" fill="url(#horizon)"/>
    <path d="{" ".join(trees)}" fill="{BLACK}"/>
    <g transform="translate(48 0)">
      <text class="prompt" x="0" y="62">root@brrr:~# whoami</text>
      <text class="t g1" x="0" y="128">hecker-go-brrr</text>
      <text class="t g2" x="0" y="128">hecker-go-brrr</text>
      <text class="t" x="0" y="128" fill="url(#title)" filter="url(#tglow)">hecker-go-brrr</text>
      <text class="sub" x="0" y="170" clip-path="url(#typeclip)">// low-level systems · kernels · compilers · bare metal</text>
      <rect class="cursor" x="2" y="154" width="10" height="22"><animateTransform attributeName="transform" type="translate" from="0 0" to="566 0" begin="0.6s" dur="3.2s" fill="freeze"/></rect>
      <g class="tag">{"".join(tg)}</g>
    </g>
    <rect width="{W}" height="{H}" rx="18" fill="none" stroke="{INDIGO}" stroke-opacity=".35" stroke-width="2"/>
  </g>
</svg>'''


# ── neofetch terminal ────────────────────────────────────────────────────────
def terminal(repos):
    n = len(repos); total_stars = sum(r.get("stargazers_count", 0) for r in repos)
    langs = {}
    for r in repos:
        if r.get("language"): langs[r["language"]] = langs.get(r["language"], 0) + 1
    top = " · ".join(l for l, _ in sorted(langs.items(), key=lambda kv: -kv[1])[:3]) or "C++ · Python · JavaScript"
    IW = 22; inner = ["", "  >_ HECKER-GO-BRRR", "", "   [ ring 0 / x86 ]", "    0xDEADBEEF", ""]
    art = ["        |  |  |  |  |  |  |  |  |", "      .-+--+--+--+--+--+--+--+--+-.", "   ---|  ." + "-" * IW + ".  |---"]
    art += ["   ---|  |" + t.ljust(IW) + "|  |---" for t in inner]
    art += ["   ---|  '" + "-" * IW + "'  |---", "      '-+--+--+--+--+--+--+--+--+-'", "        |  |  |  |  |  |  |  |  |"]
    info = [("hdr", ""), ("sep", "-" * 34),
            ("Role", "systems-curious dev · student"), ("Kernel", "curiosity-6.9.0-brrr"),
            ("Focus", "OS dev · memory · compilers · net"), ("Shell", "my own, WIP in C++ (./CLI)"),
            ("Languages", top), ("Learning", "C · Rust · x86-64 asm · Linux"),
            ("Repos", f"{n} public · ★ {total_stars}"),
            ("Stack", "Qiskit · OpenCV · Node · Postgres"), ("Motto", "no segfault, no glory"),
            ("blank", ""), ("colors", "")]
    Y0, LH = 110, 24; H = Y0 + len(info) * LH + 70
    rows = [f'<text class="art" x="40" y="{130 + i * LH}" xml:space="preserve" style="animation-delay:{1.4 + i * .06:.2f}s">{escape(l)}</text>' for i, l in enumerate(art)]
    for i, (k, v) in enumerate(info):
        y, d, IX = Y0 + i * LH, 1.6 + i * .14, 480
        if k == "hdr":
            rows.append(f'<text class="ln" x="{IX}" y="{y}" style="animation-delay:{d:.2f}s"><tspan class="u">hecker</tspan><tspan class="dim">@</tspan><tspan class="h">brrr</tspan></text>')
        elif k == "sep":
            rows.append(f'<text class="ln dim" x="{IX}" y="{y}" style="animation-delay:{d:.2f}s">{v}</text>')
        elif k == "colors":
            cols = [BLACK, NAVY2, DEEP, BLUE, AZURE, ICE, INDIGO, VIOLET, LAV]
            rows.append(f'<g class="ln" style="animation-delay:{d:.2f}s">' + "".join(
                f'<rect x="{IX + j * 34}" y="{y - 16}" width="30" height="18" rx="3" fill="{c}" stroke="{EDGE}"/>' for j, c in enumerate(cols)) + "</g>")
        elif k != "blank":
            rows.append(f'<text class="ln" x="{IX}" y="{y}" xml:space="preserve" style="animation-delay:{d:.2f}s"><tspan class="k">{escape(k)}</tspan>'
                        f'<tspan class="dim"> {"." * (11 - len(k))} </tspan><tspan class="v">{escape(v)}</tspan></text>')
    last = 1.6 + len(info) * .14 + .3
    css = f'''
    .art,.ln,.last{{font-size:15px}}
    .art{{fill:url(#art);opacity:0;animation:in .25s ease-out forwards;font-weight:700}}
    .ln{{opacity:0;animation:in .35s ease-out forwards}}
    @keyframes in{{from{{opacity:0;transform:translateX(-6px)}}to{{opacity:1;transform:none}}}}
    .u{{fill:{LAV};font-weight:800}} .h{{fill:{AZURE};font-weight:800}} .k{{fill:{AZURE};font-weight:700}} .v{{fill:{TEXT}}} .dim{{fill:{DIM}}}
    .p1{{fill:{LAV}}} .p2{{fill:{AZURE}}} .p3{{fill:#e2e8f0}}
    .blink{{fill:{LAV};animation:blink 1s steps(1) infinite}} @keyframes blink{{50%{{opacity:0}}}}
    .last{{opacity:0;animation:in .3s ease-out {last:.2f}s forwards}}'''
    defs = f'''
    <linearGradient id="art" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ICE}"/><stop offset=".5" stop-color="{AZURE}"/><stop offset="1" stop-color="{LAV}"/></linearGradient>
    <linearGradient id="bar" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{NAVY1}"/><stop offset="1" stop-color="#0b0a2a"/></linearGradient>
    <clipPath id="clip"><rect width="1000" height="{H}" rx="14"/></clipPath>
    <clipPath id="cmd"><rect x="186" y="56" width="0" height="30"><animate attributeName="width" begin="0.3s" dur="0.8s" fill="freeze" calcMode="discrete" values="0;9;18;27;36;45;54;63;72;81;90" keyTimes="0;.1;.2;.3;.4;.5;.6;.7;.8;.9;1"/></rect></clipPath>'''
    ribs = [ribbon([curve(860, -40, 760, H + 40, 60, k) for k in (0, 40, -30)], 130, BLUE, ICE, 21, .4, -40, H + 40),
            ribbon([curve(980, -40, 930, H + 40, -40, k) for k in (0, -30, 30)], 90, INDIGO, LAV, 26, .35, -40, H + 40, -6)]
    return svg_open(1000, H, defs, css) + f'''
  <g clip-path="url(#clip)">
    <rect width="1000" height="{H}" fill="url(#sky)"/>
    <rect width="1000" height="{H}" fill="url(#grid)"/>
    {stars(1000, H, 50, 21)}
    {"".join(ribs)}
    {rain(1000, H, 8, spacing=30, density=.35, size=11, opacity=.16)}
    {shooting(1000, H, 2, 9, (10, 16))}
    <rect width="1000" height="36" fill="url(#bar)"/>
  </g>
  <circle cx="24" cy="18" r="6" fill="#f87171"/><circle cx="44" cy="18" r="6" fill="#fbbf24"/><circle cx="64" cy="18" r="6" fill="#34d399"/>
  <text x="500" y="23" text-anchor="middle" fill="{MUTED}" font-size="13">hecker@brrr: ~ — zsh — 120×32</text>
  <text x="40" y="76" font-size="15"><tspan class="p1">hecker</tspan><tspan class="p2">@brrr</tspan><tspan class="p3"> ~ ❯ </tspan></text>
  <text x="186" y="76" font-size="15" fill="#e2e8f0" clip-path="url(#cmd)">neofetch</text>
  {"".join(rows)}
  <g class="last"><text x="40" y="{H - 26}"><tspan class="p1">hecker</tspan><tspan class="p2">@brrr</tspan><tspan class="p3"> ~ ❯ </tspan></text><rect class="blink" x="180" y="{H - 40}" width="9" height="18"/></g>
  <rect x="1" y="1" width="998" height="{H - 2}" rx="14" fill="none" stroke="{INDIGO}" stroke-opacity=".4" stroke-width="1.5"/>
</svg>'''


# ── boot log ─────────────────────────────────────────────────────────────────
def boot(repos):
    names = ", ".join(r["name"] for r in repos[:4]) + (", …" if len(repos) > 4 else "")
    log = [("t", "Booting hecker-go-brrr kernel v6.9.0-brrr (x86_64)"),
           ("t", "BIOS-e820: [mem 0x0000000000000000-0x000000000009ffff] usable"),
           ("t", "CPU0: curiosity @ 4.20GHz, caffeine-bound"),
           ("ok", f"Mounted /dev/projects ({names})"),
           ("ok", "Loaded modules: cpp.ko python.ko javascript.ko"),
           ("ld", "Loading modules: c.ko rust.ko x86_64_asm.ko ..."),
           ("ok", "Started quantum-teleportation.service (QTVP)"),
           ("ok", "Reached target: low-level-systems.target"),
           ("w", "segfault in userspace: expected, continuing"),
           ("t", "Welcome. Scroll down. ▼")]
    times = ["0.000000", "0.000420", "0.013370", "0.214748", "0.364700", "0.512000", "1.024000", "2.048000", "2.718281", "3.141592"]
    W, LH, Y0 = 1000, 24, 36; H = Y0 + (len(log) - 1) * LH + 22
    total = .25 + len(log) * .32 + 4
    tag = {"ok": '<tspan class="b">[  </tspan><tspan class="ok">OK</tspan><tspan class="b">  ]</tspan> ',
           "ld": '<tspan class="b">[ </tspan><tspan class="ld">BUSY</tspan><tspan class="b"> ]</tspan> ',
           "w": '<tspan class="b">[ </tspan><tspan class="wn">WARN</tspan><tspan class="b"> ]</tspan> ', "t": ""}
    rows, kf = [], []
    for i, (k, msg) in enumerate(log):
        p = (.25 + i * .32) / total * 100
        kf.append(f".r{i}{{animation-name:s{i}}}@keyframes s{i}{{0%,{p:.2f}%{{opacity:0}}{p + .01:.2f}%,96%{{opacity:1}}100%{{opacity:0}}}}")
        rows.append(f'<text class="r r{i}" x="28" y="{Y0 + i * LH}" xml:space="preserve"><tspan class="ts">[{times[i]:>12}]</tspan> {tag[k]}<tspan class="m">{escape(msg)}</tspan></text>')
    css = f'''
    .r{{font-size:14px;opacity:0;animation-duration:{total:.1f}s;animation-timing-function:steps(1);animation-iteration-count:infinite}}
    .ts{{fill:{BLUE}}} .b{{fill:#475569}} .ok{{fill:{AZURE};font-weight:700}} .ld{{fill:{LAV};font-weight:700}} .wn{{fill:#f0abfc;font-weight:700}} .m{{fill:#cbd5e1}}
    {"".join(kf)}'''
    return svg_open(W, H, f'<clipPath id="clip"><rect width="{W}" height="{H}" rx="12"/></clipPath>', css) + f'''
  <g clip-path="url(#clip)">
    <rect width="{W}" height="{H}" fill="url(#sky)"/>
    <rect width="{W}" height="{H}" fill="url(#grid)"/>
    {stars(W, H, 40, 31)}
    {ribbon([curve(900, -40, 820, H + 40, 50, k) for k in (0, 40, -30)], 120, DEEP, AZURE, 22, .45, -40, H + 40)}
    {rain(W, H, 12, spacing=34, density=.3, size=11, opacity=.12)}
  </g>
  {"".join(rows)}
  <rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="12" fill="none" stroke="{INDIGO}" stroke-opacity=".35"/>
</svg>'''


# ── divider ──────────────────────────────────────────────────────────────────
def divider():
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="14" viewBox="0 0 1000 14">
  <defs>
    <linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="{DEEP}" stop-opacity="0"/><stop offset=".35" stop-color="{BLUE}"/><stop offset=".65" stop-color="{INDIGO}"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></linearGradient>
    <linearGradient id="s" x1="0" x2="1"><stop offset="0" stop-color="{ICE}" stop-opacity="0"/><stop offset="1" stop-color="#fff"/></linearGradient>
    <filter id="f" x="-20%" y="-200%" width="140%" height="500%"><feGaussianBlur stdDeviation="1.6"/></filter>
  </defs>
  <rect y="6.5" width="1000" height="1" fill="url(#g)"/>
  <rect y="4" width="1000" height="6" fill="url(#g)" opacity=".25" filter="url(#f)"/>
  <g><animateTransform attributeName="transform" type="translate" from="-200 0" to="1200 0" dur="5s" repeatCount="indefinite"/>
    <rect x="0" y="6.5" width="140" height="1" fill="url(#s)"/><circle cx="140" cy="7" r="2.4" fill="#fff" filter="url(#f)"/><circle cx="140" cy="7" r="1.1" fill="#fff"/></g>
</svg>'''


# ── project cards: one shared aurora, sliced per card ────────────────────────
def scene_ribbons(rows):
    """Aurora curtains in whole-grid coordinates (2 columns × rows)."""
    SW, SH = 2 * CW + GAP_X, rows * (CH + GAP_Y)
    rnd = random.Random(77); out = []
    count = 3 + rows
    for k in range(count):
        xt = SW * (k + .5) / count + rnd.uniform(-60, 60)
        xb = xt + rnd.uniform(-180, 180)
        width = rnd.uniform(90, 170)
        color = rnd.choice([BLUE, BLUE, AZURE, DEEP, INDIGO, VIOLET])
        core = LAV if color in (INDIGO, VIOLET) else ICE
        bend = rnd.uniform(-90, 90)
        variants = [curve(xt, -80, xb, SH + 80, bend, w) for w in (0, rnd.uniform(40, 80), -rnd.uniform(40, 80))]
        out.append(ribbon(variants, width, color, core, rnd.uniform(18, 30), rnd.uniform(.35, .6), -80, SH + 80, -rnd.uniform(0, 10)))
    return "".join(out), SW, SH


def card(i, r, ov, scene, sw, sh):
    name = r["name"]; col, row = i % 2, i // 2
    ox, oy = col * (CW + GAP_X), row * (CH + GAP_Y)
    raw = ov.get("description") or r.get("description") or "No description yet."
    icon = ov.get("icon")
    if isinstance(raw, str):
        m = re.match(r"^\s*([^\w\s\(\[\"'`.,:;!?-]{1,3})\s+", raw)
        if m: icon = icon or m.group(1); raw = raw[m.end():]
        lines = textwrap.wrap(raw, 50)
        if len(lines) > 2: lines = [lines[0], textwrap.shorten(" ".join(lines[1:]), 50, placeholder="…")]
    else:
        lines = raw
    lines = (lines + ["", ""])[:2]; icon = icon or "◆"
    tags = ov.get("tags") or r.get("topics", [])[:4]
    lang = ov.get("language") or r.get("language") or "Code"; lc = LANG_COLORS.get(lang, LAV)
    status = ov.get("status")
    if not status:
        tl = [t.lower() for t in r.get("topics", [])]
        status = "WIP" if "wip" in tl else "RESEARCH" if "research" in tl else "ARCHIVED" if r.get("archived") else None
    nstars = r.get("stargazers_count", 0)
    W, H = CW, CH
    sc = {"SHIPPED": (AZURE, "#0a1a46"), "RESEARCH": (LAV, "#1b1145"), "WIP": ("#c084fc", "#211040"), "ARCHIVED": (MUTED, "#111827")}
    x, pills = 20, []
    for t in tags:
        w = len(t) * 7.4 + 20
        if x + w > W - 20: break
        pills.append(f'<rect x="{x}" y="118" width="{w:.0f}" height="22" rx="4" fill="{NAVY0}" fill-opacity=".9" stroke="{DEEP}"/>'
                     f'<text x="{x + w / 2:.0f}" y="133" text-anchor="middle" class="pill">{escape(t)}</text>')
        x += w + 8
    badge = ""
    if status:
        c1, c2 = sc.get(status, sc["SHIPPED"]); bw = len(status) * 7.6 + 22
        badge = (f'<rect x="{W - 20 - bw:.0f}" y="24" width="{bw:.0f}" height="22" rx="4" fill="{c2}" stroke="{c1}" stroke-opacity=".7"/>'
                 f'<circle cx="{W - 20 - bw + 10:.0f}" cy="35" r="2.5" fill="{c1}"><animate attributeName="opacity" values="1;.2;1" dur="1.6s" repeatCount="indefinite"/></circle>'
                 f'<text x="{W - 20 - bw / 2 + 4:.0f}" y="39" text-anchor="middle" class="st" fill="{c1}">{status}</text>')
    nm = 22 if len(name) <= 18 else max(14, int(22 * 18 / len(name)))
    addr = f"0x7f{0xA000 + i * 0x40:04x}"
    lang_w = len(lang) * 7.3 + 46
    defs = f'''
    <linearGradient id="bd" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{DEEP}"><animate attributeName="stop-color" values="{DEEP};{BLUE};{INDIGO};{DEEP}" dur="8s" begin="-{i * .9:.1f}s" repeatCount="indefinite"/></stop>
      <stop offset="1" stop-color="{INDIGO}"><animate attributeName="stop-color" values="{INDIGO};{VIOLET};{DEEP};{INDIGO}" dur="8s" begin="-{i * .9:.1f}s" repeatCount="indefinite"/></stop>
    </linearGradient>
    <linearGradient id="nm" x1="0" x2="1"><stop offset="0" stop-color="{ICE}"/><stop offset="1" stop-color="#c4b5fd"/></linearGradient>
    <linearGradient id="shade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BLACK}" stop-opacity=".25"/><stop offset=".55" stop-color="{BLACK}" stop-opacity=".55"/><stop offset="1" stop-color="{BLACK}" stop-opacity=".85"/></linearGradient>
    <clipPath id="c"><rect width="{W}" height="{H}" rx="12"/></clipPath>'''
    css = f'''
    .nm{{font-size:{nm}px;font-weight:800}} .ds{{font-size:13px;fill:#cbd5e1}} .pill{{font-size:11.5px;fill:#a5b4fc}}
    .lang{{font-size:12px;fill:{MUTED}}} .addr{{font-size:11px;fill:#3b4a6b}} .st{{font-size:10.5px;font-weight:800;letter-spacing:1px}}
    .ic{{font-size:20px;fill:{ICE}}} .brk{{fill:none;stroke:{AZURE};stroke-width:1.5;stroke-opacity:.55}}'''
    return svg_open(W, H, defs, css) + f'''
  <g clip-path="url(#c)">
    <rect width="{W}" height="{H}" fill="{NAVY0}"/>
    <g transform="translate({-ox} {-oy})">
      <rect width="{sw}" height="{sh}" fill="url(#sky)"/>
      {scene}
    </g>
    {stars(W, H, 22, 100 + i, 120)}
    <rect width="{W}" height="{H}" fill="url(#grid)"/>
    <rect width="{W}" height="{H}" fill="url(#shade)"/>
    {rain(W, H, 200 + i, spacing=38, density=.3, size=10, opacity=.18)}
    {shooting(W, H, 1, 50 + i, (10 + i % 5, 16))}
    <path d="M0 {H - 34} H{W}" stroke="{EDGE}"/>
  </g>
  <rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="12" fill="none" stroke="url(#bd)" stroke-width="1.5"/>
  <path class="brk" d="M8 22 V8 H22 M{W - 22} 8 H{W - 8} V22 M8 {H - 22} V{H - 8} H22 M{W - 22} {H - 8} H{W - 8} V{H - 22}"/>
  <rect x="20" y="18" width="40" height="40" rx="8" fill="{NAVY0}" fill-opacity=".9" stroke="{INDIGO}" stroke-opacity=".8"/>
  <text x="40" y="45" text-anchor="middle" class="ic">{escape(icon)}</text>
  <text x="74" y="46" class="nm" fill="url(#nm)">{escape(name)}</text>
  {badge}
  <text x="20" y="82" class="ds">{escape(lines[0])}</text>
  <text x="20" y="101" class="ds">{escape(lines[1])}</text>
  {"".join(pills)}
  <circle cx="26" cy="{H - 16}" r="4.5" fill="{lc}"/>
  <text x="38" y="{H - 12}" class="lang">{escape(lang)}</text>
  <text x="{20 + lang_w:.0f}" y="{H - 12}" class="lang">★ {nstars}</text>
  <text x="{W - 20}" y="{H - 12}" text-anchor="end" class="lang"><tspan class="addr">{addr}  </tspan>open ↗</text>
</svg>'''


# ── streak card + snake game on the contribution grid ────────────────────────
def gql(query, variables):
    req = urllib.request.Request("https://api.github.com/graphql", data=json.dumps({"query": query, "variables": variables}).encode(),
                                 headers={"Authorization": f"Bearer {TOKEN}", "User-Agent": "brrr-assets", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def sample_calendar(seed=42):
    rnd = random.Random(seed); today = dt.date.today()
    start = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
    weeks, d = [], start
    while d <= today:
        week = []
        for _ in range(7):
            if d > today: break
            busy = .55 + .3 * (d.month in (6, 7, 10, 11, 12))
            week.append((d.isoformat(), rnd.choice([1, 2, 3, 5, 8, 12]) if rnd.random() < busy else 0))
            d += dt.timedelta(days=1)
        weeks.append(week)
    return weeks


def streaks(weeks):
    days = [(dt.date.fromisoformat(d), c) for w in weeks for d, c in w]
    total = sum(c for _, c in days)
    longest = cur = 0; lstart = lend = None; run_start = None
    for d, c in days:
        if c > 0:
            run_start = run_start or d; cur += 1
            if cur > longest: longest, lstart, lend = cur, run_start, d
        else:
            cur, run_start = 0, None
    # current streak: today may still be empty without breaking it
    i = len(days) - 1
    if i >= 0 and days[i][1] == 0: i -= 1
    current, cend = 0, days[i][0] if i >= 0 else None
    while i >= 0 and days[i][1] > 0: current += 1; i -= 1
    cstart = days[i + 1][0] if current else None
    first = days[0][0] if days else None
    return dict(total=total, longest=longest, lstart=lstart, lend=lend, current=current, cstart=cstart, cend=cend, first=first, last=days[-1][0] if days else None)


def fmt(d):
    return d.strftime("%b %-d") if d else "–"


def streak_card(weeks, placeholder=False):
    if placeholder:
        weeks = [[(d, 0) for d, _ in w] for w in weeks]
    W = 1000; CELL, STEP = 12, 15
    ncols = len(weeks); gx = (W - ncols * STEP) / 2 + 1.5; gy = 196
    H = gy + 7 * STEP + 52
    st = streaks(weeks)
    counts = sorted(c for w in weeks for _, c in w if c > 0)
    def level(c):
        if c == 0: return 0
        if not counts: return 1
        q = [counts[int(len(counts) * f)] for f in (.25, .5, .75)]
        return 1 + sum(c > t for t in q)
    shades = [NAVY2, "#172a6b", DEEP, BLUE, AZURE]
    cells, food = [], {}
    for x, w in enumerate(weeks):
        for y, (d, c) in enumerate(w):
            cells.append((x, y, level(c)))
            if c > 0: food[(x, y)] = level(c)

    # snake route: greedy "go eat the nearest square" with grid moves, like a player would
    pos, route, todo = (-1, 3), [(-1, 3)], set(food)
    while todo:
        tgt = min(todo, key=lambda p: (abs(p[0] - pos[0]) + abs(p[1] - pos[1]), p))
        while pos != tgt:
            if pos[1] != tgt[1] and (pos[0] == tgt[0] or random.Random(pos[0] * 7 + pos[1]).random() < .5):
                pos = (pos[0], pos[1] + (1 if tgt[1] > pos[1] else -1))
            else:
                pos = (pos[0] + (1 if tgt[0] > pos[0] else -1), pos[1])
            route.append(pos); todo.discard(pos)
    route += [(route[-1][0] + k, route[-1][1]) for k in range(1, 12)]   # slither off the edge
    steps = len(route) - 1
    dt_step = min(.11, max(.03, 50 / max(steps, 1)))
    run = steps * dt_step; D = run + 2.5                                # pause, then restart
    px = lambda p: (gx + p[0] * STEP + CELL / 2, gy + p[1] * STEP + CELL / 2)
    path = "M" + " L".join(f"{px(p)[0]:.1f} {px(p)[1]:.1f}" for p in route)
    kt = ";".join(f"{min(1, i * dt_step / D):.4f}" for i in range(steps + 1)) + ";1"
    kp = ";".join(f"{i / steps:.4f}" for i in range(steps + 1)) + ";1"

    eat_time, seen = {}, set()
    for i, p in enumerate(route):
        if p in food and p not in seen: seen.add(p); eat_time[p] = i * dt_step
    eats = sorted(eat_time.values())

    grid = []
    for x, y, lv in cells:
        cx, cy = gx + x * STEP, gy + y * STEP
        grid.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{CELL}" height="{CELL}" rx="2.5" fill="{shades[0]}"/>')
        if lv:
            t = eat_time.get((x, y), D) / D
            grid.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{CELL}" height="{CELL}" rx="2.5" fill="{shades[lv]}">'
                        f'<animate attributeName="opacity" values="1;0;1" keyTimes="0;{t:.4f};1" calcMode="discrete" dur="{D:.2f}s" repeatCount="indefinite"/></rect>')

    # snake: head + body; body grows as it eats (up to 26 segments)
    seg, base_len, max_len = [], 4, 26
    for k in range(max_len):
        lag = k * dt_step
        size = CELL - min(k, 12) * .2
        col = LAV if k == 0 else (["#c4b5fd", "#a78bfa", "#8b5cf6", "#7c3aed", "#6d28d9", "#5b21b6"][min(k // 4, 5)])
        appear = 0 if k < base_len else (eats[k - base_len] if k - base_len < len(eats) else None)
        if appear is None: break
        vis = (f'<animate attributeName="opacity" values="0;1;0" keyTimes="0;{max(appear, lag) / D:.4f};{min(1, (run + lag) / D):.4f}" calcMode="discrete" dur="{D:.2f}s" repeatCount="indefinite"/>')
        seg.append(f'<rect x="{-size / 2:.1f}" y="{-size / 2:.1f}" width="{size:.1f}" height="{size:.1f}" rx="{3 if k else 4}" fill="{col}" opacity="0"'
                   f'{" filter=" + chr(34) + "url(#glow)" + chr(34) if k == 0 else ""}>{vis}'
                   f'<animateMotion path="{path}" keyPoints="{kp}" keyTimes="{kt}" calcMode="linear" dur="{D:.2f}s" begin="{lag:.2f}s" repeatCount="indefinite" '
                   f'additive="sum"/></rect>')
    snake = "".join(reversed(seg))

    months, last_m = [], None
    for x, w in enumerate(weeks):
        m = dt.date.fromisoformat(w[0][0]).strftime("%b")
        if m != last_m and w[0][0][8:] <= "07":
            months.append(f'<text x="{gx + x * STEP:.1f}" y="{gy - 8}" class="mo">{m}</text>'); last_m = m
    month_str = "".join(months)
    days = "".join(f'<text x="{gx - 8:.1f}" y="{gy + r * STEP + 10}" class="mo" text-anchor="end">{t}</text>' for r, t in ((1, "Mon"), (3, "Wed"), (5, "Fri")))

    if placeholder:
        nums = [("—", "Total Contributions", "syncing with GitHub…"), ("—", "Current Streak", ""), ("—", "Longest Streak", "")]
    else:
        nums = [(f'{st["total"]:,}', "Total Contributions", "last 12 months"),
                (str(st["current"]), "Current Streak", f'{fmt(st["cstart"])} – {fmt(st["cend"])}' if st["current"] else "start one today"),
                (str(st["longest"]), "Longest Streak", f'{fmt(st["lstart"])} – {fmt(st["lend"])}' if st["longest"] else "–")]
    cx = [W / 6, W / 2, W * 5 / 6]
    stats = []
    for j, (num, label, sub) in enumerate(nums):
        if j == 1:
            stats.append(f'''<g transform="translate({cx[j]:.0f} 70)">
        <circle r="40" fill="none" stroke="{NAVY2}" stroke-width="5"/>
        <circle r="40" fill="none" stroke="url(#ring)" stroke-width="5" stroke-linecap="round" stroke-dasharray="64 188">
          <animateTransform attributeName="transform" type="rotate" from="-90" to="270" dur="6s" repeatCount="indefinite"/></circle>
        <g transform="translate(0 -40)"><path class="flame" d="M0 -14 C5 -8 8 -4 5 2 C8 0 9 -4 8 -7 C12 -2 11 6 5 9 C1 11 -6 10 -8 5 C-10 -1 -5 -5 0 -14Z" fill="{LAV}" filter="url(#glow)"/></g>
        <text y="12" text-anchor="middle" class="big">{num}</text>
        <text y="66" text-anchor="middle" class="lbl">{label}</text>
        <text y="84" text-anchor="middle" class="sub">{sub}</text></g>''')
        else:
            stats.append(f'''<g transform="translate({cx[j]:.0f} 70)">
        <text y="10" text-anchor="middle" class="big">{num}</text>
        <text y="44" text-anchor="middle" class="lbl">{label}</text>
        <text y="64" text-anchor="middle" class="sub">{sub}</text></g>''')
    css = f'''
    .big{{font-size:34px;font-weight:800;fill:{TEXT}}} .lbl{{font-size:13px;font-weight:700;fill:{AZURE}}} .sub{{font-size:11px;fill:{MUTED}}}
    .mo{{font-size:10px;fill:#475569}} .hint{{font-size:11px;fill:#475569}}
    .flame{{animation:fl 1.2s ease-in-out infinite;transform-box:fill-box;transform-origin:50% 100%}} @keyframes fl{{0%,100%{{transform:scale(1)}}50%{{transform:scale(1.12,.92)}}}}'''
    defs = f'''
    <linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BLUE}"/><stop offset="1" stop-color="{LAV}"/></linearGradient>
    <clipPath id="clip"><rect width="{W}" height="{H}" rx="14"/></clipPath>'''
    sep = f'<path d="M{W / 3:.0f} 30 V150 M{2 * W / 3:.0f} 30 V150" stroke="{EDGE}"/>'
    return svg_open(W, H, defs, css) + f'''
  <g clip-path="url(#clip)">
    <rect width="{W}" height="{H}" fill="url(#sky)"/>
    <rect width="{W}" height="{H}" fill="url(#grid)"/>
    {stars(W, H, 40, 61, 150)}
    {ribbon([curve(80, -40, 180, H + 40, 40, k) for k in (0, 40, -30)], 110, DEEP, AZURE, 24, .35, -40, H + 40)}
    {ribbon([curve(940, -40, 860, H + 40, -40, k) for k in (0, -30, 30)], 100, INDIGO, LAV, 28, .3, -40, H + 40, -7)}
  </g>
  {sep}
  {"".join(stats)}
  {month_str}{days}
  {"".join(grid)}
  {snake}
  <text x="{W - 24}" y="{H - 16}" text-anchor="end" class="hint">snake.exe · eating {len(food)} days of commits · {OWNER}</text>
  <rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="14" fill="none" stroke="{INDIGO}" stroke-opacity=".35"/>
</svg>'''


# ── self-hosted stat cards (no third-party servers) ──────────────────────────
PROFILE_Q = """query($login:String!){ user(login:$login){
  followers{ totalCount }
  pullRequests{ totalCount }
  issues{ totalCount }
  repositoriesContributedTo(first:1, contributionTypes:[COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]){ totalCount }
  repositories(first:100, ownerAffiliations:OWNER, isFork:false, orderBy:{field:PUSHED_AT, direction:DESC}){
    totalCount
    nodes{ name stargazerCount languages(first:10, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name } } } } }
  contributionsCollection{
    totalCommitContributions restrictedContributionsCount totalPullRequestContributions totalIssueContributions
    contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }"""


def fetch_profile():
    if not TOKEN: raise RuntimeError("no GITHUB_TOKEN")
    res = gql(PROFILE_Q, {"login": OWNER})
    if res.get("errors") and not (res.get("data") or {}).get("user"):
        raise RuntimeError(res["errors"][0].get("message"))
    u = res["data"]["user"]; cc = u["contributionsCollection"]
    langs = {}
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    weeks = [[(d["date"], d["contributionCount"]) for d in w["contributionDays"]] for w in cc["contributionCalendar"]["weeks"]]
    tc = lambda k: (u.get(k) or {}).get("totalCount") or 0
    return dict(
        stars=sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        repos=tc("repositories"), followers=tc("followers"), prs=tc("pullRequests"), issues=tc("issues"),
        contributed=tc("repositoriesContributedTo"),
        commits=cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        year_total=cc["contributionCalendar"]["totalContributions"],
        langs=sorted(langs.items(), key=lambda kv: -kv[1]), weeks=weeks)


def sample_profile():
    weeks = sample_calendar()
    return dict(stars=4, repos=7, followers=12, prs=20, issues=6, contributed=3, commits=870,
                year_total=sum(c for w in weeks for _, c in w),
                langs=[("Python", 52000), ("JavaScript", 31000), ("C++", 9000), ("HTML", 6000), ("CSS", 4000), ("Jupyter Notebook", 2000)],
                weeks=weeks)


def panel(W, H, title, seed, body, extra_defs="", extra_css="", rib=True):
    ribs = ribbon([curve(W * .85, -40, W * .7, H + 40, 40, k) for k in (0, 40, -30)], 110, DEEP, AZURE, 23, .4, -40, H + 40) if rib else ""
    return svg_open(W, H, f'<clipPath id="clip"><rect width="{W}" height="{H}" rx="14"/></clipPath>{extra_defs}',
                    f'''
    .ttl{{font-size:15px;font-weight:800;fill:{ICE}}} .ttl2{{font-size:15px;font-weight:800;fill:{LAV}}}
    .lb{{font-size:13px;fill:#cbd5e1}} .val{{font-size:13px;font-weight:800;fill:{TEXT}}} .dm{{font-size:11px;fill:#475569}}
    .fade{{opacity:0;animation:fin .5s ease-out forwards}} @keyframes fin{{from{{opacity:0;transform:translateX(-8px)}}to{{opacity:1;transform:none}}}}{extra_css}''') + f'''
  <g clip-path="url(#clip)">
    <rect width="{W}" height="{H}" fill="url(#sky)"/>
    <rect width="{W}" height="{H}" fill="url(#grid)"/>
    {stars(W, H, int(W * H / 4000), seed)}
    {ribs}
  </g>
  <text x="24" y="34"><tspan class="ttl2">$ </tspan><tspan class="ttl">{escape(title)}</tspan></text>
  {body}
  <rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="14" fill="none" stroke="{INDIGO}" stroke-opacity=".35"/>
</svg>'''


def syncing(W, H, title, seed):
    return panel(W, H, title, seed, f'<text x="{W / 2}" y="{H / 2 + 14}" text-anchor="middle" class="dm">syncing with GitHub… (first workflow run)</text>')


ICONS = {  # tiny 16px line icons
    "star": "M8 1.5l2 4.2 4.6.6-3.4 3.2.9 4.6L8 11.9 3.9 14.1l.9-4.6L1.4 6.3 6 5.7z",
    "commit": "M1 8h4M11 8h4M8 5a3 3 0 1 1 0 6a3 3 0 1 1 0-6z",
    "pr": "M4 2v12M4 2a1.6 1.6 0 1 1 0 .1M12 14V6c0-1.5-1-2.5-2.5-2.5H7M8.5 2L7 3.5 8.5 5M12 14a1.6 1.6 0 1 1 0 .1",
    "issue": "M8 1.5a6.5 6.5 0 1 1 0 13a6.5 6.5 0 1 1 0-13zM8 5v3.5M8 11v.2",
    "repo": "M3 2h9v10H4.5A1.5 1.5 0 0 0 3 13.5zM3 13.5A1.5 1.5 0 0 0 4.5 15H12v-3",
    "people": "M5.5 7a2.5 2.5 0 1 0 0-5a2.5 2.5 0 1 0 0 5zM1 14c0-2.5 2-4.5 4.5-4.5S10 11.5 10 14M11 2.5a2.3 2.3 0 0 1 0 4.5M12.5 9.7c1.5.6 2.5 2.2 2.5 4.3",
    "fire": "M8 1c2 2.5 4 4.3 4 7.5A4 4 0 0 1 4 8.5c0-1.5.6-2.6 1.5-3.5.2 1.3.8 2 1.6 2.3C7 5 7.2 3 8 1z",
}

def icon(name, x, y, color=AZURE):
    return f'<path transform="translate({x} {y})" d="{ICONS[name]}" fill="none" stroke="{color}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>'


def stats_card(p):
    W, H = 495, 200
    rows = [("star", "Total stars", p["stars"]), ("commit", "Commits (last year)", p["commits"]), ("pr", "Pull requests", p["prs"]),
            ("issue", "Issues", p["issues"]), ("repo", "Contributed to", p["contributed"]), ("people", "Followers", p["followers"])]
    score = p["commits"] + 3 * p["prs"] + 2 * p["issues"] + 5 * p["stars"] + 2 * p["followers"] + 4 * p["contributed"]
    lvl = max(1, int(score ** .5 / 2))
    nxt = (2 * (lvl + 1)) ** 2; prev = (2 * lvl) ** 2
    frac = max(.05, min(1, (score - prev) / max(1, nxt - prev)))
    circ = 2 * 3.14159 * 40
    body = []
    for i, (ic, lab, val) in enumerate(rows):
        y = 64 + i * 22
        body.append(f'<g class="fade" style="animation-delay:{.15 * i:.2f}s">{icon(ic, 24, y - 12)}'
                    f'<text x="48" y="{y}" class="lb">{lab}:</text><text x="250" y="{y}" class="val">{val:,}</text></g>')
    body.append(f'''<g transform="translate(395 108)">
    <circle r="40" fill="{NAVY0}" fill-opacity=".7" stroke="{NAVY2}" stroke-width="6"/>
    <circle r="40" fill="none" stroke="url(#rg)" stroke-width="6" stroke-linecap="round" transform="rotate(-90)"
      stroke-dasharray="{circ:.1f}" stroke-dashoffset="{circ:.1f}">
      <animate attributeName="stroke-dashoffset" from="{circ:.1f}" to="{circ * (1 - frac):.1f}" dur="1.6s" begin=".3s" fill="freeze" calcMode="spline" keySplines=".3 0 .2 1"/></circle>
    <text y="-6" text-anchor="middle" class="dm">LVL</text>
    <text y="18" text-anchor="middle" style="font-size:26px;font-weight:800;fill:{TEXT}">{lvl}</text>
    <text y="62" text-anchor="middle" class="dm">{score:,} xp</text></g>''')
    return panel(W, H, "perf stat --user", 301, "".join(body),
                 f'<linearGradient id="rg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BLUE}"/><stop offset="1" stop-color="{LAV}"/></linearGradient>')


LANG_SHADES = [AZURE, BLUE, LAV, INDIGO, "#93c5fd", VIOLET, DEEP, "#c4b5fd"]

def langs_card(p):
    W, H = 495, 200
    langs = p["langs"][:8]; total = sum(s for _, s in langs) or 1
    x, bar = 24, []
    for i, (n, s) in enumerate(langs):
        w = (W - 48) * s / total
        bar.append(f'<rect x="{x:.1f}" y="52" width="0" height="10" fill="{LANG_SHADES[i]}"><animate attributeName="width" from="0" to="{max(w - 1.5, 0):.1f}" dur=".9s" begin="{.1 * i:.1f}s" fill="freeze"/></rect>')
        x += w
    items = []
    for i, (n, s) in enumerate(langs):
        cx, cy = 24 + (i % 2) * 230, 96 + (i // 2) * 27
        items.append(f'<g class="fade" style="animation-delay:{.3 + .08 * i:.2f}s"><rect x="{cx}" y="{cy - 9}" width="10" height="10" rx="2" fill="{LANG_SHADES[i]}"/>'
                     f'<text x="{cx + 18}" y="{cy}" class="lb">{escape(n)}</text><text x="{cx + 200}" y="{cy}" text-anchor="end" class="dm">{100 * s / total:.1f}%</text></g>')
    clip = f'<clipPath id="bar"><rect x="24" y="52" width="{W - 48}" height="10" rx="5"/></clipPath>'
    return panel(W, H, "lsmem --languages", 302,
                 f'<rect x="24" y="52" width="{W - 48}" height="10" rx="5" fill="{NAVY2}"/><g clip-path="url(#bar)">{"".join(bar)}</g>' + "".join(items), clip)


def activity_card(p):
    W, H = 1000, 270
    days = [(d, c) for w in p["weeks"] for d, c in w][-31:]
    L, R, T, B = 56, 24, 56, 44
    mx = max([c for _, c in days] + [4])
    step = (W - L - R) / max(1, len(days) - 1)
    pts = [(L + i * step, H - B - (H - T - B) * c / mx) for i, (_, c) in enumerate(days)]
    def smooth(ps):
        d = f"M{ps[0][0]:.1f} {ps[0][1]:.1f}"
        for (x0, y0), (x1, y1) in zip(ps, ps[1:]):
            cx = (x0 + x1) / 2; d += f" C{cx:.1f} {y0:.1f} {cx:.1f} {y1:.1f} {x1:.1f} {y1:.1f}"
        return d
    line = smooth(pts); area = line + f" L{pts[-1][0]:.1f} {H - B} L{pts[0][0]:.1f} {H - B}Z"
    grid = "".join(f'<path d="M{L} {H - B - (H - T - B) * k / 4:.1f} H{W - R}" stroke="{EDGE}" stroke-dasharray="3 5"/>'
                   f'<text x="{L - 10}" y="{H - B - (H - T - B) * k / 4 + 4:.1f}" text-anchor="end" class="dm">{round(mx * k / 4)}</text>' for k in range(5))
    xl = "".join(f'<text x="{L + i * step:.1f}" y="{H - B + 20}" text-anchor="middle" class="dm">{dt.date.fromisoformat(d).day}</text>'
                 for i, (d, _) in enumerate(days) if i % 2 == 0)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{NAVY0}" stroke="{LAV}" stroke-width="1.6" class="fade" style="animation-delay:{1 + i * .03:.2f}s"/>'
                   for i, (x, y) in enumerate(pts))
    body = f'''{grid}{xl}
  <path d="{area}" fill="url(#ar)" class="fade" style="animation-delay:.9s"/>
  <path d="{line}" fill="none" stroke="url(#ln)" stroke-width="2.4" stroke-dasharray="3000" stroke-dashoffset="3000" filter="url(#glow)">
    <animate attributeName="stroke-dashoffset" from="3000" to="0" dur="2.2s" fill="freeze" calcMode="spline" keySplines=".4 0 .2 1"/></path>
  {dots}
  <rect x="{L}" y="{T - 6}" width="2" height="{H - T - B + 6}" fill="{AZURE}" opacity=".35">
    <animate attributeName="x" from="{L}" to="{W - R}" dur="5s" begin="2.2s" repeatCount="indefinite"/></rect>
  <text x="{W - 24}" y="34" text-anchor="end" class="dm">last 31 days · daily contributions</text>'''
    defs = (f'<linearGradient id="ar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BLUE}" stop-opacity=".45"/><stop offset="1" stop-color="{BLUE}" stop-opacity="0"/></linearGradient>'
            f'<linearGradient id="ln" x1="0" x2="1"><stop offset="0" stop-color="{AZURE}"/><stop offset="1" stop-color="{LAV}"/></linearGradient>')
    return panel(W, H, "commit-oscilloscope --days 31", 303, body, defs)


TIERS = [("SSS", 2.0), ("SS", 1.5), ("S", 1.0), ("A", .6), ("B", .3), ("C", .1)]

def trophies_card(p, longest):
    items = [("commit", "Commits", p["commits"], 1000), ("star", "Stars", p["stars"], 100), ("pr", "Pull Requests", p["prs"], 100),
             ("issue", "Issues", p["issues"], 50), ("people", "Followers", p["followers"], 100), ("repo", "Repositories", p["repos"], 30),
             ("fire", "Longest Streak", longest, 100)]
    W, H = 1000, 186; cw = (W - 48) / len(items); out = []
    for i, (ic, name, val, goal) in enumerate(items):
        r = val / goal; tier = next((t for t, f in TIERS if r >= f), "?")
        col = {"SSS": "#f0abfc", "SS": LAV, "S": "#c4b5fd", "A": AZURE, "B": BLUE, "C": "#6b7bb0", "?": "#334155"}[tier]
        cx = 24 + cw * i + cw / 2
        out.append(f'''<g transform="translate({cx:.0f} 100)"><g class="fade" style="animation-delay:{.1 * i:.1f}s">
    <path d="M0 -44 L38 -22 V22 L0 44 L-38 22 V-22Z" fill="{NAVY0}" fill-opacity=".85" stroke="{col}" stroke-opacity=".8" stroke-width="1.6"/>
    <path d="M0 -44 L38 -22 V22 L0 44 L-38 22 V-22Z" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width="1.6" stroke-dasharray="20 300">
      <animate attributeName="stroke-dashoffset" from="0" to="-320" dur="4s" begin="{i * .5:.1f}s" repeatCount="indefinite"/></path>
    <g transform="scale(1.4) translate(-8 -22)">{icon(ic, 0, 0, col)}</g>
    <text y="10" text-anchor="middle" style="font-size:22px;font-weight:800;fill:{col}">{tier}</text>
    <text y="28" text-anchor="middle" class="dm">{val:,}</text>
    <text y="62" text-anchor="middle" style="font-size:11.5px;fill:{MUTED}">{name}</text></g></g>''')
    return panel(W, H, "dmesg | grep trophy", 304, "".join(out), rib=False)


def typing_svg():
    lines = ["mov rax, 0xDEADBEEF ; hi there", "writing code that talks to the metal", "kernels • allocators • compilers • shells",
             "teleporting qubits through a VPN (yes, really)", "if it doesn't segfault, it isn't trying"]
    W, H, per = 760, 46, 4.0; D = per * len(lines); out = []
    for i, t in enumerate(lines):
        w = len(t) * 12.6 + 4; a, b = i * per / D, (i + 1) * per / D
        kt = f"0;{a:.4f};{a + 1.6 / D:.4f};{b - .6 / D:.4f};{b - .2 / D:.4f};1"
        out.append(f'''<g opacity="0"><animate attributeName="opacity" values="0;1;1;1;0;0" keyTimes="{kt}" dur="{D}s" repeatCount="indefinite" calcMode="discrete"/>
    <clipPath id="c{i}"><rect x="{(W - w) / 2:.0f}" y="0" height="{H}" width="0"><animate attributeName="width" values="0;0;{w:.0f};{w:.0f};{w:.0f};0" keyTimes="{kt}" dur="{D}s" repeatCount="indefinite"/></rect></clipPath>
    <text x="{W / 2}" y="30" text-anchor="middle" clip-path="url(#c{i})">{escape(t)}</text>
    <rect y="12" width="11" height="22" fill="{LAV}"><animate attributeName="x" values="{(W - w) / 2:.0f};{(W - w) / 2:.0f};{(W + w) / 2:.0f};{(W + w) / 2:.0f};{(W + w) / 2:.0f};{(W - w) / 2:.0f}" keyTimes="{kt}" dur="{D}s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="1;0;1" dur="1s" repeatCount="indefinite" calcMode="discrete"/></rect></g>''')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <style>text{{font-family:{MONO};font-size:21px;font-weight:600;fill:#93c5fd}}</style>
  {"".join(out)}
</svg>'''


def footer_svg():
    W, H = 1000, 150
    def wave(amp, ph, base):
        pts = [(x, base + amp * __import__("math").sin(x / 160 + ph)) for x in range(0, W + 41, 40)]
        return f"M0 {H} L" + " L".join(f"{x} {y:.1f}" for x, y in pts) + f" L{W} {H}Z"
    layers = []
    for i, (col, op, base, amp, dur) in enumerate([(NAVY2, .9, 70, 14, 9), ("#1e1b4b", .8, 88, 12, 12), (NAVY1, 1, 104, 10, 7)]):
        vs = [wave(amp, k, base) for k in (0, 1.6, 3.2)]
        layers.append(f'<path d="{vs[0]}" fill="{col}" opacity="{op}"><animate attributeName="d" values="{vs[0]};{vs[1]};{vs[2]};{vs[0]}" dur="{dur}s" repeatCount="indefinite"/></path>')
    return svg_open(W, H, "", f'.ex{{font-size:30px;font-weight:800;fill:{ICE}}} .ds{{font-size:13px;fill:{MUTED}}}') + f'''
  <rect width="{W}" height="{H}" fill="url(#sky)" opacity=".0"/>
  {stars(W, 70, 50, 404)}
  {shooting(W, 70, 2, 405)}
  {"".join(layers)}
  <text x="{W / 2}" y="112" text-anchor="middle" class="ex" filter="url(#glow)">exit(0)</text>
  <text x="{W / 2}" y="136" text-anchor="middle" class="ds">thanks for scrolling to the bottom of the stack</text>
</svg>'''


# ── data + main ──────────────────────────────────────────────────────────────
def fetch_repos():
    repos, page = [], 1
    while True:
        req = urllib.request.Request(f"https://api.github.com/users/{OWNER}/repos?per_page=100&type=owner&sort=pushed&page={page}",
                                     headers={"Accept": "application/vnd.github+json", "User-Agent": "brrr-assets",
                                              **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})})
        batch = json.load(urllib.request.urlopen(req, timeout=30)); repos += batch
        if len(batch) < 100: return repos
        page += 1


def select(repos, cfg):
    ex = {e.lower() for e in cfg.get("exclude", [])} | {OWNER.lower()}
    pool = [r for r in repos if r["name"].lower() not in ex and not r.get("private")
            and (cfg.get("include_forks") or not r.get("fork")) and (cfg.get("include_archived", True) or not r.get("archived"))]
    order = [o.lower() for o in cfg.get("order", [])]
    pinned = sorted([r for r in pool if r["name"].lower() in order], key=lambda r: order.index(r["name"].lower()))
    rest = [r for r in pool if r["name"].lower() not in order]
    rest.sort(key=lambda r: (r.get("stargazers_count", 0), r.get("pushed_at") or ""), reverse=True)
    return (pinned + rest)[: cfg.get("max", 10)]


def projects_md(shown):
    # Inline images (not a table) so the cards sit edge to edge and the aurora flows across them.
    links = [f'<a href="https://github.com/{OWNER}/{r["name"]}"><img src="./assets/projects/{r["name"].lower()}.svg" width="50%" alt="{escape(r["name"])}: open repo"/></a>'
             for r in shown]
    # pairs are glued together (no whitespace) so each row is exactly 100% wide
    return '<p align="center">\n' + "\n".join("".join(links[i:i + 2]) for i in range(0, len(links), 2)) + "\n</p>"


def main():
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    offline = "--offline" in sys.argv
    repos = json.loads(Path(sys.argv[sys.argv.index("--offline") + 1]).read_text()) if offline else fetch_repos()
    shown = select(repos, cfg)
    public = [r for r in repos if not r.get("fork") and not r.get("private") and r["name"].lower() != OWNER.lower()]
    CARDS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "header.svg").write_text(header())
    (ASSETS / "terminal.svg").write_text(terminal(public))
    (ASSETS / "boot.svg").write_text(boot(shown))
    (ASSETS / "divider.svg").write_text(divider())

    rows = (len(shown) + 1) // 2
    scene, sw, sh = scene_ribbons(rows)
    keep = set()
    for i, r in enumerate(shown):
        f = CARDS / f'{r["name"].lower()}.svg'; keep.add(f.name)
        f.write_text(card(i, r, cfg.get("overrides", {}).get(r["name"], {}), scene, sw, sh))
    for f in CARDS.glob("*.svg"):
        if f.name not in keep: f.unlink()

    (ASSETS / "typing.svg").write_text(typing_svg())
    (ASSETS / "footer.svg").write_text(footer_svg())

    # live data: contribution calendar + stats (one GraphQL call)
    prof = None
    if offline:
        prof = sample_profile() if "--sample" in sys.argv else None
    else:
        try:
            prof = fetch_profile()
        except Exception as e:
            print(f"::warning::GitHub GraphQL fetch failed: {e}")
    stat_files = {"streak.svg": None, "stats.svg": None, "langs.svg": None, "activity.svg": None, "trophies.svg": None}
    if prof:
        st = streaks(prof["weeks"])
        stat_files = {"streak.svg": streak_card(prof["weeks"]), "stats.svg": stats_card(prof), "langs.svg": langs_card(prof),
                      "activity.svg": activity_card(prof), "trophies.svg": trophies_card(prof, st["longest"])}
    for name, svg in stat_files.items():
        f = ASSETS / name
        if svg: f.write_text(svg)
        elif not f.exists():          # first run without data: placeholder, real card replaces it later
            dims = {"streak.svg": None, "stats.svg": (495, 200, "perf stat --user"), "langs.svg": (495, 200, "lsmem --languages"),
                    "activity.svg": (1000, 270, "commit-oscilloscope --days 31"), "trophies.svg": (1000, 186, "dmesg | grep trophy")}[name]
            f.write_text(streak_card(sample_calendar(), placeholder=True) if dims is None else syncing(dims[0], dims[1], dims[2], 9))

    if README.exists():
        md = README.read_text()
        README.write_text(re.sub(r"(<!-- PROJECTS:START -->\n).*?(\n<!-- PROJECTS:END -->)",
                                 lambda m: m.group(1) + projects_md(shown) + m.group(2), md, flags=re.S))
    print(f"built {len(shown)} cards: " + ", ".join(r["name"] for r in shown))


if __name__ == "__main__":
    main()
