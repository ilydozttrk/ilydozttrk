#!/usr/bin/env python3
"""Builds the animated profile assets and refreshes the dynamic parts of README.md.

Runs daily from .github/workflows/refresh-profile.yml. Standard library only.

Live data (when the network allows it):
  * GitHub REST API  -> repos, languages, last push
  * GitHub GraphQL   -> this year's contributions (total and commits per repo)
  * Medium RSS feed  -> latest posts
Anything that cannot be fetched falls back to the static data below, so the
build never fails just because an API is down.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
USER = os.environ.get("GH_USER", "ilydozttrk")
MEDIUM_USER = os.environ.get("MEDIUM_USER", "ilydoztrk6")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
NOW = datetime.now(timezone.utc)

# --------------------------------------------------------------------------- #
# Curated content: edit this block to change what the profile says.
# --------------------------------------------------------------------------- #
NAME = "İlayda Öztürk"
ROLES = [
    "Computer Engineer",
    "Cybersecurity",
    "Artificial Intelligence",
    "Data Science",
]
FOCUS = "Cybersecurity · Artificial Intelligence · Data Science"

FEATURED = [
    {
        "repo": "Local-RAG-Foundry",
        "title": "Local RAG Foundry",
        "kicker": "LOCAL AI / RAG",
        "glyph": "◈",
        "desc": "Ask questions across your own documents, locally and privately, "
                "with sources. Full-stack RAG on Microsoft Foundry Local.",
        "tags": ["RAG", "Embeddings", "Foundry Local", "PDF parsing"],
        "accent": "cyan",
    },
    {
        "repo": "taintlens-python-sast",
        "title": "TaintLens",
        "kicker": "APPSEC / SAST",
        "glyph": "◎",
        "desc": "Explainable Python SAST: AST rules plus source-to-sink taint "
                "tracing. v1.0.0, 558 tests passing, 94.7% coverage.",
        "tags": ["Python AST", "Taint analysis", "CI", "Security"],
        "accent": "pink",
    },
    {
        "repo": "fog-visibility-estimation",
        "title": "Fog Visibility Estimation",
        "kicker": "TÜBİTAK 2209-A / CV",
        "glyph": "◐",
        "desc": "Estimating visibility distance from foggy images with transfer "
                "learning. VGG16 vs ResNet50, CBAM & SE attention, Flask demo.",
        "tags": ["CNN", "Transfer learning", "Attention", "Flask"],
        "accent": "violet",
    },
    {
        "repo": "PhishGuard-ML",
        "title": "PhishGuard ML",
        "kicker": "THREAT INTEL / ML",
        "glyph": "◇",
        "desc": "AI-powered phishing threat intelligence platform with real-time "
                "URL analysis, built on FastAPI and React.",
        "tags": ["FastAPI", "React", "ML", "Phishing"],
        "accent": "mint",
    },
]

MARQUEE = [
    "Python", "JavaScript", "Local LLMs", "RAG", "Embeddings", "Computer Vision",
    "Transfer Learning", "CNNs", "FastAPI", "Flask", "React", "SAST",
    "Taint Analysis", "Threat Detection", "Web Workers", "Data Processing",
    "Pandas", "Git & GitHub",
]

# Used only when the GitHub API is unreachable (e.g. local preview builds).
FALLBACK_REPOS = [
    ("Python-and-AI-Training", "2026-12-19T15:03:15Z", "AI/LLM training notebooks: Jupyter basics and a Titanic EDA."),
    ("fog-visibility-estimation", "2026-12-14T16:46:59Z", "Visibility estimation from foggy images with transfer learning."),
    ("Local-RAG-Foundry", "2026-10-31T11:29:52Z", "Local, private document Q&A with sources."),
    ("taintlens-python-sast", "2026-08-28T18:44:11Z", "Explainable Python SAST with taint tracing."),
    ("kutuphane-masa-takip-sistemi", "2026-06-06T16:49:16Z", "Library desk tracking system."),
    ("Web-Workers-Big-Data-Isleme", "2026-05-26T19:19:32Z", "Analyze 100k+ row CSVs in the browser with Web Workers."),
    ("akilli-etkinlik-katilim-sistemi", "2026-05-14T09:07:17Z", ""),
    ("MakineOgrenmesiProjesi", "2026-05-14T08:59:16Z", ""),
    ("Karakter_Tanima_Projesi", "2026-05-14T08:58:31Z", ""),
    ("Sosyal_Yardim_Programi", "2026-05-14T08:57:54Z", ""),
    ("KafeYonetim", "2026-05-14T08:57:06Z", ""),
    ("MusteriSegmentasyonu-", "2026-05-14T08:56:08Z", ""),
    ("PhishGuard-ML", "2026-05-14T08:54:39Z", "AI-powered phishing threat intelligence platform."),
    ("ilydo", "2025-12-14T17:36:55Z", ""),
    ("DecisionTree", "2025-10-19T11:27:58Z", ""),
    ("IrisDataSet", "2025-10-04T12:59:52Z", ""),
]

THEMES = {
    "dark": {
        "bg0": "#07060F", "bg1": "#100C24", "panel": "#0E0B1E", "panel_op": ".78",
        "stroke": "#FFFFFF", "stroke_op": ".09",
        "text": "#F5F3FF", "muted": "#9C96B8", "faint": "#5B5577",
        "cyan": "#22D3EE", "violet": "#A78BFA", "pink": "#F472B6", "mint": "#34D399",
        "amber": "#FBBF24", "pill": "#1A1533", "term": "#0A0817", "ring": "#8B5CF6",
        "shadow": ".55",
    },
    "light": {
        "bg0": "#FBFAFF", "bg1": "#F1EDFF", "panel": "#FFFFFF", "panel_op": ".86",
        "stroke": "#2E1065", "stroke_op": ".10",
        "text": "#1E1B3A", "muted": "#5F5A7D", "faint": "#A19CBB",
        "cyan": "#0891B2", "violet": "#7C3AED", "pink": "#DB2777", "mint": "#059669",
        "amber": "#D97706", "pill": "#F3F0FF", "term": "#1B1631", "ring": "#7C3AED",
        "shadow": ".16",
    },
}
# The terminal stays dark in both themes, so its text uses fixed colours.
TERM_TEXT = {"text": "#EDE9FE", "muted": "#8E88AD", "cyan": "#22D3EE",
             "violet": "#C4B5FD", "pink": "#F9A8D4", "mint": "#6EE7B7"}

SANS = "Inter, ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Consolas, 'Liberation Mono', 'DejaVu Sans Mono', monospace"


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
def fetch(url: str, accept: str = "application/vnd.github+json") -> bytes | None:
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "profile-readme-builder"})
    if TOKEN and "api.github.com" in url:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read()
    except Exception as exc:  # noqa: BLE001 - any failure means "use fallback"
        print(f"warn: {url}: {exc}", file=sys.stderr)
        return None


def load_github() -> dict:
    raw = fetch(f"https://api.github.com/users/{USER}/repos?per_page=100&sort=pushed&type=owner")
    repos = json.loads(raw) if raw else None
    if not isinstance(repos, list):
        repos = [{"name": n, "pushed_at": p, "description": d, "stargazers_count": 0,
                  "language": None, "fork": False, "html_url": f"https://github.com/{USER}/{n}"}
                 for n, p, d in FALLBACK_REPOS]
        live = False
    else:
        live = True
    repos = [r for r in repos if not r.get("fork") and r["name"].lower() != USER.lower()]
    repos.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    raw_user = fetch(f"https://api.github.com/users/{USER}") if live else None
    user = json.loads(raw_user) if raw_user else {}
    contrib = load_contributions()
    if contrib:
        for r in repos:
            r["_year_commits"] = contrib["by_repo"].get(r["name"], 0)
    return {"repos": repos, "user": user, "live": live, "commits": count_commits(), "contrib": contrib}


def load_contributions() -> dict | None:
    """This year's numbers, as on the profile's "N contributions in YEAR" calendar.

    Uses the GraphQL contributionsCollection: the calendar total plus commit
    contributions per repository. Needs a token (the Actions GITHUB_TOKEN works).
    """
    if not TOKEN:
        return None
    start = datetime(NOW.year, 1, 1, tzinfo=timezone.utc)
    query = """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
      contributionsCollection(from:$from,to:$to){
        contributionCalendar{totalContributions}
        commitContributionsByRepository(maxRepositories:100){
          repository{name owner{login}} contributions{totalCount}}}}}"""
    body = json.dumps({"query": query, "variables": {
        "login": USER, "from": start.isoformat(), "to": NOW.isoformat()}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body, headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json",
        "User-Agent": "profile-readme-builder"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            cc = json.loads(r.read())["data"]["user"]["contributionsCollection"]
    except Exception as exc:  # noqa: BLE001
        print(f"warn: graphql contributions: {exc}", file=sys.stderr)
        return None
    by_repo = {}
    for item in cc["commitContributionsByRepository"]:
        repo = item["repository"]
        if repo["owner"]["login"].lower() == USER.lower():
            by_repo[repo["name"]] = item["contributions"]["totalCount"]
    return {"total": cc["contributionCalendar"]["totalContributions"], "by_repo": by_repo,
            "year": NOW.year}


def count_commits() -> int | None:
    """Public commits authored by USER, via the commit search API."""
    raw = fetch(f"https://api.github.com/search/commits?q=author:{USER}&per_page=1")
    try:
        return int(json.loads(raw)["total_count"]) if raw else None
    except (ValueError, KeyError, TypeError):
        return None


def load_medium(limit: int = 3) -> list[dict]:
    raw = fetch(f"https://medium.com/feed/@{MEDIUM_USER}", accept="application/rss+xml")
    if not raw:
        return []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return []
    posts = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").split("?")[0]
        date = item.findtext("pubDate") or ""
        try:
            d = datetime.strptime(date, "%a, %d %b %Y %H:%M:%S %Z").strftime("%b %Y")
        except ValueError:
            d = ""
        if title and link:
            posts.append({"title": title, "link": link, "date": d})
    return posts[:limit]


def day(iso: str | None) -> str:
    """Absolute date, so the table never goes stale between refreshes."""
    if not iso:
        return "—"
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%d %b %Y")


def ago(iso: str | None) -> str:
    if not iso:
        return "—"
    t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    s = (NOW - t).total_seconds()
    for unit, size in (("y", 31536000), ("mo", 2592000), ("w", 604800), ("d", 86400), ("h", 3600)):
        if s >= size:
            return f"{int(s // size)}{unit} ago"
    return "just now"


# --------------------------------------------------------------------------- #
# SVG helpers
# --------------------------------------------------------------------------- #
def esc(s: str) -> str:
    return html.escape(s, quote=True)


def wrap(text: str, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        if len(cur) + len(word) + (1 if cur else 0) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        lines.append(cur)
    return lines


def svg_open(w: int, h: int, title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title>')


def write(name: str, content: str) -> None:
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / name).write_text(content, encoding="utf-8")


def typed(x: float, y: float, text: str, begin: float, cps: float, cls: str, uid: str,
          char_w: float = 8.6, fill: str | None = None) -> tuple[str, str, float]:
    """A line that types itself out. Returns (clip def, text element, end time)."""
    n = max(len(text), 1)
    dur = n / cps
    steps = ";".join(f"{round(i * char_w, 1)}" for i in range(n + 1))
    clip = (f'<clipPath id="{uid}"><rect x="{x - 2}" y="{y - 16}" width="0" height="22">'
            f'<animate attributeName="width" values="{steps}" begin="{begin:.2f}s" dur="{dur:.2f}s" '
            f'calcMode="discrete" fill="freeze"/></rect></clipPath>')
    fill_attr = f' fill="{fill}"' if fill else ""
    el = f'<text x="{x}" y="{y}" class="{cls}"{fill_attr} clip-path="url(#{uid})">{esc(text)}</text>'
    return clip, el, begin + dur


def fade_in(begin: float, dur: float = .35) -> str:
    return (f'<animate attributeName="opacity" from="0" to="1" begin="{begin:.2f}s" dur="{dur}s" '
            f'fill="freeze"/>')


# --------------------------------------------------------------------------- #
# Hero
# --------------------------------------------------------------------------- #
def build_hero(theme: str, gh: dict) -> str:
    c = THEMES[theme]
    W, H = 1200, 540
    raven = json.loads((ROOT / "scripts" / "raven.json").read_text(encoding="utf-8"))
    repos = gh["repos"]
    latest = repos[0] if repos else {"name": "—", "pushed_at": None}
    user = gh["user"]
    n_repos = user.get("public_repos") or len(repos) + 1

    o = [svg_open(W, H, f"{NAME}: animated profile header")]
    o.append(f"""<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c['bg0']}"/><stop offset="1" stop-color="{c['bg1']}"/></linearGradient>
<linearGradient id="acc" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{c['violet']}"/><stop offset=".5" stop-color="{c['cyan']}"/><stop offset="1" stop-color="{c['pink']}"/>
<animate attributeName="x1" values="-1;0;-1" dur="9s" repeatCount="indefinite"/><animate attributeName="x2" values="1;2;1" dur="9s" repeatCount="indefinite"/></linearGradient>
<linearGradient id="raven" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c['cyan']}"/><stop offset=".5" stop-color="{c['violet']}"/><stop offset="1" stop-color="{c['pink']}"/>
<animate attributeName="y1" values="-.6;.6;-.6" dur="8s" repeatCount="indefinite"/></linearGradient>
<radialGradient id="glowV"><stop offset="0" stop-color="{c['violet']}" stop-opacity=".28"/><stop offset="1" stop-color="{c['violet']}" stop-opacity="0"/></radialGradient>
<radialGradient id="glowC"><stop offset="0" stop-color="{c['cyan']}" stop-opacity=".18"/><stop offset="1" stop-color="{c['cyan']}" stop-opacity="0"/></radialGradient>
<radialGradient id="hole" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="{c['bg0']}" stop-opacity="1"/><stop offset=".55" stop-color="{c['bg0']}" stop-opacity=".2"/><stop offset="1" stop-color="{c['bg0']}" stop-opacity="0"/></radialGradient>
<filter id="sh" x="-10%" y="-10%" width="120%" height="130%"><feDropShadow dx="0" dy="14" stdDeviation="18" flood-color="#000" flood-opacity="{c['shadow']}"/></filter>
<filter id="gl" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<clipPath id="frame"><rect x="0" y="0" width="{W}" height="{H}" rx="28"/></clipPath>
<clipPath id="left"><rect x="24" y="24" width="420" height="{H - 48}" rx="22"/></clipPath>
<style>
.sans{{font-family:{SANS}}} .mono{{font-family:{MONO}}}
.rv{{font:700 9.6px {MONO};white-space:pre;fill:url(#raven)}}
.t{{font:500 14px {MONO};white-space:pre}}
.p{{fill:{TERM_TEXT['pink']}}} .cm{{fill:{TERM_TEXT['text']}}} .o{{fill:{TERM_TEXT['muted']}}} .k{{fill:{TERM_TEXT['cyan']}}} .g{{fill:{TERM_TEXT['mint']}}} .v{{fill:{TERM_TEXT['violet']}}}
.lbl{{font:600 10px {MONO};letter-spacing:1.6px;fill:{c['faint']}}}
.num{{font:700 20px {SANS};fill:{c['text']}}}
</style>
</defs>
<g clip-path="url(#frame)">
<rect width="{W}" height="{H}" fill="url(#bg)"/>
<ellipse cx="230" cy="250" rx="340" ry="300" fill="url(#glowV)"><animateTransform attributeName="transform" type="translate" values="0 0;24 18;0 0" dur="13s" repeatCount="indefinite"/></ellipse>
<ellipse cx="1040" cy="470" rx="360" ry="260" fill="url(#glowC)"><animateTransform attributeName="transform" type="translate" values="0 0;-30 -20;0 0" dur="15s" repeatCount="indefinite"/></ellipse>""")

    # Starfield / falling particles
    import random
    rnd = random.Random(7)
    for i in range(46):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        r = rnd.choice([.6, .8, 1, 1.3])
        d = rnd.uniform(5, 11)
        col = rnd.choice([c["violet"], c["cyan"], c["pink"], c["muted"]])
        o.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="{col}" opacity=".5">'
                 f'<animate attributeName="opacity" values=".1;.75;.1" dur="{d:.1f}s" begin="-{rnd.uniform(0, d):.1f}s" repeatCount="indefinite"/></circle>')

    # ---- Left panel: the rabbit hole + raven
    o.append(f'<g filter="url(#sh)"><rect x="24" y="24" width="420" height="{H - 48}" rx="22" fill="{c["panel"]}" fill-opacity="{c["panel_op"]}" stroke="{c["stroke"]}" stroke-opacity="{c["stroke_op"]}"/></g>')
    o.append('<g clip-path="url(#left)">')
    cx, cy = 234, 262
    # Concentric rings that shrink toward the centre forever: the "rabbit hole".
    for i in range(9):
        o.append(f'<ellipse cx="{cx}" cy="{cy}" rx="230" ry="190" fill="none" stroke="{c["ring"]}" stroke-width="1.2" opacity="0">'
                 f'<animate attributeName="rx" values="260;6" dur="9s" begin="{-i:.0f}s" repeatCount="indefinite"/>'
                 f'<animate attributeName="ry" values="215;5" dur="9s" begin="{-i:.0f}s" repeatCount="indefinite"/>'
                 f'<animate attributeName="opacity" values="0;.55;.25;0" keyTimes="0;.15;.7;1" dur="9s" begin="{-i:.0f}s" repeatCount="indefinite"/>'
                 f'</ellipse>')
    o.append(f'<ellipse cx="{cx}" cy="{cy}" rx="150" ry="125" fill="url(#hole)"/>')

    # Raven: lines reveal top-down, then the bird bobs gently.
    o.append('<g><animateTransform attributeName="transform" type="translate" values="0 3;0 -5;0 3" dur="6s" repeatCount="indefinite"/>')
    x0, y0, lh = 92, 112, 9.4
    for i, line in enumerate(raven):
        if not line.strip():
            continue
        o.append(f'<text x="{x0}" y="{y0 + i * lh:.1f}" class="rv" opacity="0">{esc(line)}'
                 f'{fade_in(.15 + i * .045, .25)}</text>')
    o.append('</g>')
    o.append('</g>')

    # Left panel header + footer stats
    o.append(f'<g class="mono"><circle cx="50" cy="52" r="4.5" fill="#FB7185"/><circle cx="66" cy="52" r="4.5" fill="#FBBF24"/><circle cx="82" cy="52" r="4.5" fill="#34D399"/>'
             f'<text x="100" y="56" font-size="10.5" letter-spacing="1.4" fill="{c["muted"]}">RABBIT_HOLE.ASCII</text></g>')
    o.append(f'<text x="420" y="56" text-anchor="end" class="mono" font-size="10" fill="{c["faint"]}">depth: ∞</text>')
    commits = gh.get("commits")
    contrib = gh.get("contrib")
    if contrib:
        third = ("CONTRIBUTIONS", f'{contrib["total"]:,}<tspan font-size="11" font-weight="600" fill="{c["faint"]}"> in {contrib["year"]}</tspan>')
    else:
        third = ("COMMITS", f"{commits:,}" if commits is not None else "—")
    stats = [("REPOS", str(n_repos)), ("LAST PUSH", ago(latest.get("pushed_at"))), third]
    sx = 50
    for i, (k, v) in enumerate(stats):
        x = sx + i * 130
        o.append(f'<text x="{x}" y="{H - 66}" class="lbl">{k}</text>'
                 f'<text x="{x}" y="{H - 42}" class="num">{v if "<tspan" in v else esc(v)}</text>')
    o.append(f'<line x1="50" y1="{H - 92}" x2="418" y2="{H - 92}" stroke="{c["stroke"]}" stroke-opacity="{c["stroke_op"]}"/>')

    # ---- Right column: greeting + rotating role
    RX = 476
    o.append(f'<text x="{RX}" y="78" class="mono" font-size="12" letter-spacing="3" fill="{c["muted"]}" opacity="0">HI, I\'M{fade_in(.2)}</text>')
    o.append(f'<text x="{RX - 2}" y="134" class="sans" font-size="50" font-weight="800" letter-spacing="-1.5" fill="{c["text"]}" opacity="0">{esc(NAME)}{fade_in(.45, .6)}'
             f'<animateTransform attributeName="transform" type="translate" values="0 10;0 0" dur=".6s" begin=".45s" fill="freeze"/></text>')
    o.append(f'<rect x="{RX}" y="150" width="0" height="3" rx="1.5" fill="url(#acc)"><animate attributeName="width" values="0;300" dur=".9s" begin=".9s" fill="freeze"/></rect>')

    n = len(ROLES)
    slot = 2.6
    total = slot * n
    for i, role in enumerate(ROLES):
        a, b = i / n, (i + 1) / n
        ka = f"0;{max(a, 0):.3f};{a + .02:.3f};{b - .02:.3f};{b:.3f};1"
        vals = "0;0;1;1;0;0"
        o.append(f'<text x="{RX}" y="186" class="mono" font-size="16" font-weight="600" fill="{c["cyan"]}" opacity="0">'
                 f'<tspan fill="{c["pink"]}">›</tspan> {esc(role)}'
                 f'<animate attributeName="opacity" values="{vals}" keyTimes="{ka}" dur="{total}s" begin="1.2s" repeatCount="indefinite"/></text>')

    # ---- Terminal
    TX, TY, TW, TH = RX, 210, W - RX - 24, H - 210 - 24
    o.append(f'<g filter="url(#sh)"><rect x="{TX}" y="{TY}" width="{TW}" height="{TH}" rx="18" fill="{c["term"]}" stroke="{c["stroke"]}" stroke-opacity="{c["stroke_op"]}"/></g>')
    o.append(f'<path d="M{TX + 20} {TY} H{TX + TW - 20}" stroke="url(#acc)" stroke-width="1.6" stroke-linecap="round"><animate attributeName="stroke-dasharray" values="0 700;220 480;0 700" dur="6s" repeatCount="indefinite"/></path>')
    o.append(f'<g class="mono"><circle cx="{TX + 24}" cy="{TY + 24}" r="4.5" fill="#FB7185"/><circle cx="{TX + 40}" cy="{TY + 24}" r="4.5" fill="#FBBF24"/><circle cx="{TX + 56}" cy="{TY + 24}" r="4.5" fill="#34D399"/>'
             f'<text x="{TX + TW / 2}" y="{TY + 28}" text-anchor="middle" font-size="11" fill="{TERM_TEXT["muted"]}">ilayda@rabbit-hole: ~</text>'
             f'<circle cx="{TX + TW - 62}" cy="{TY + 24}" r="3.5" fill="#34D399"><animate attributeName="opacity" values="1;.25;1" dur="1.8s" repeatCount="indefinite"/></circle>'
             f'<text x="{TX + TW - 52}" y="{TY + 28}" font-size="10" font-weight="700" fill="#34D399">LIVE</text></g>')

    latest_desc = (latest.get("description") or "").strip()
    latest_line = f"{latest['name']}  ·  {ago(latest.get('pushed_at'))}"
    script = [
        ("whoami", [(f"{NAME} · Computer Engineering · Türkiye", "cm")]),
        ("cat focus.txt", [(FOCUS, "v")]),
        ("git log -1 --format=%r", [(f"⎇ {latest_line}", "g")] +
         ([(f"  {latest_desc[:62] + ('…' if len(latest_desc) > 62 else '')}", "o")] if latest_desc else [])),
        ("./follow --white-rabbit", None),
    ]
    clips, els = [], []
    t, y, lx = 1.6, TY + 66, TX + 24
    for j, (cmd, outs) in enumerate(script):
        els.append(f'<text x="{lx}" y="{y}" class="t p" opacity="0">❯{fade_in(t, .05)}</text>')
        clip, el, t = typed(lx + 20, y, cmd, t + .15, 22, "t k", f"c{j}")
        clips.append(clip)
        els.append(el)
        t += .25
        y += 24
        if outs is None:
            break
        for txt, cls in outs:
            els.append(f'<text x="{lx}" y="{y}" class="t {cls}" opacity="0">{esc(txt)}{fade_in(t, .2)}</text>')
            y += 21
            t += .12
        y += 8
        t += .35
    # Last command: an animated "still falling" progress bar + blinking cursor
    bar_y = y
    els.append(f'<text x="{lx}" y="{bar_y}" class="t o" opacity="0">falling… {fade_in(t, .2)}</text>')
    bx, bw = lx + 96, 260
    els.append(f'<g opacity="0">{fade_in(t, .2)}<rect x="{bx}" y="{bar_y - 11}" width="{bw}" height="12" rx="6" fill="#FFFFFF" fill-opacity=".07"/>'
               f'<rect x="{bx}" y="{bar_y - 11}" width="40" height="12" rx="6" fill="url(#acc)">'
               f'<animate attributeName="width" values="20;{bw};20" dur="5s" begin="{t:.2f}s" repeatCount="indefinite"/></rect></g>')
    els.append(f'<text x="{bx + bw + 14}" y="{bar_y}" class="t g" opacity="0">still building{fade_in(t + .2, .2)}</text>')
    cur_x = bx + bw + 14 + len("still building") * 8.6 + 6
    els.append(f'<rect x="{cur_x:.0f}" y="{bar_y - 13}" width="9" height="17" fill="{TERM_TEXT["cyan"]}" opacity="0">'
               f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.01;.5;.51;1" dur="1.05s" begin="{t + .5:.2f}s" repeatCount="indefinite"/></rect>')

    o.append("<defs>" + "".join(clips) + "</defs>")
    o.extend(els)
    o.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="28" fill="none" stroke="{c["stroke"]}" stroke-opacity="{c["stroke_op"]}"/>')
    o.append("</g></svg>")
    return "\n".join(o)


# --------------------------------------------------------------------------- #
# Project cards
# --------------------------------------------------------------------------- #
LANG_COLORS = {"Python": "#3572A5", "JavaScript": "#F1E05A", "TypeScript": "#3178C6",
               "Jupyter Notebook": "#DA5B0B", "C#": "#178600", "HTML": "#E34C26", "Java": "#B07219"}


def build_card(theme: str, p: dict, repo: dict | None, idx: int) -> str:
    c = THEMES[theme]
    W, H = 590, 236
    acc = c[p["accent"]]
    o = [svg_open(W, H, f"{p['title']}: {p['desc']}")]
    o.append(f"""<defs>
<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c['panel']}"/><stop offset="1" stop-color="{c['bg1']}"/></linearGradient>
<radialGradient id="r" cx="1" cy="0" r="1"><stop offset="0" stop-color="{acc}" stop-opacity=".22"/><stop offset=".6" stop-color="{acc}" stop-opacity="0"/></radialGradient>
<linearGradient id="line" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{acc}" stop-opacity="0"/><stop offset=".5" stop-color="{acc}"/><stop offset="1" stop-color="{acc}" stop-opacity="0"/></linearGradient>
<clipPath id="f"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="20"/></clipPath>
<style>.s{{font-family:{SANS}}} .m{{font-family:{MONO}}}</style>
</defs>
<g clip-path="url(#f)">
<rect width="{W}" height="{H}" fill="url(#g)"/>
<rect width="{W}" height="{H}" fill="url(#r)"><animate attributeName="opacity" values=".6;1;.6" dur="{6 + idx}s" repeatCount="indefinite"/></rect>
<rect x="-200" y="0" width="200" height="2" fill="url(#line)"><animate attributeName="x" values="-200;{W}" dur="4.5s" begin="{idx * .9}s" repeatCount="indefinite"/></rect>""")
    # glyph orbit
    o.append(f'<g transform="translate({W - 62} 58)"><circle r="26" fill="none" stroke="{acc}" stroke-opacity=".35" stroke-dasharray="3 5">'
             f'<animateTransform attributeName="transform" type="rotate" values="0;360" dur="{14 + idx * 2}s" repeatCount="indefinite"/></circle>'
             f'<circle r="3" fill="{acc}" transform="translate(26 0)"><animateTransform attributeName="transform" type="rotate" values="0;360" dur="{5 + idx}s" repeatCount="indefinite" additive="sum"/></circle>'
             f'<text y="9" text-anchor="middle" class="s" font-size="26" fill="{acc}">{p["glyph"]}</text></g>')
    o.append(f'<text x="28" y="44" class="m" font-size="10.5" font-weight="700" letter-spacing="1.8" fill="{acc}">{esc(p["kicker"])}</text>')
    o.append(f'<text x="28" y="78" class="s" font-size="25" font-weight="800" letter-spacing="-.5" fill="{c["text"]}">{esc(p["title"])}</text>')
    for i, line in enumerate(wrap(p["desc"], 64)[:3]):
        o.append(f'<text x="28" y="{108 + i * 20}" class="s" font-size="13.5" fill="{c["muted"]}">{esc(line)}</text>')
    x = 28
    for tag in p["tags"]:
        w = len(tag) * 6.7 + 22
        o.append(f'<rect x="{x}" y="166" width="{w:.0f}" height="24" rx="12" fill="{c["pill"]}" stroke="{acc}" stroke-opacity=".35"/>'
                 f'<text x="{x + w / 2:.0f}" y="182" text-anchor="middle" class="s" font-size="11.5" font-weight="600" fill="{c["text"]}">{esc(tag)}</text>')
        x += w + 8
    # footer: language · commits this year · updated
    lang = (repo or {}).get("language")
    year_commits = (repo or {}).get("_year_commits")
    pushed = ago((repo or {}).get("pushed_at"))
    fx = 28
    foot = []
    if lang:
        foot.append(f'<circle cx="{fx + 5}" cy="{H - 24}" r="5" fill="{LANG_COLORS.get(lang, acc)}"/><text x="{fx + 16}" y="{H - 20}" class="s" font-size="12" fill="{c["muted"]}">{esc(lang)}</text>')
        fx += 30 + len(lang) * 7
    if year_commits is not None:
        label = f"⎇ {year_commits} commit{'' if year_commits == 1 else 's'} in {NOW.year}"
        foot.append(f'<text x="{fx}" y="{H - 20}" class="s" font-size="12" fill="{c["muted"]}">{label}</text>')
        fx += len(label) * 6.6 + 18
    foot.append(f'<text x="{fx}" y="{H - 20}" class="s" font-size="12" fill="{c["muted"]}">updated {pushed}</text>')
    o.extend(foot)
    o.append(f'<text x="{W - 28}" y="{H - 20}" text-anchor="end" class="m" font-size="11.5" font-weight="700" fill="{acc}">view repo →</text>')
    o.append(f'</g><rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="20" fill="none" stroke="{c["stroke"]}" stroke-opacity="{c["stroke_op"]}"/>')
    o.append("</svg>")
    return "\n".join(o)


# --------------------------------------------------------------------------- #
# Marquee strip
# --------------------------------------------------------------------------- #
def build_marquee(theme: str) -> str:
    c = THEMES[theme]
    W, H = 1200, 64
    accents = [c["cyan"], c["violet"], c["pink"], c["mint"]]
    items, x = [], 0.0
    for i, t in enumerate(MARQUEE):
        w = len(t) * 7.6 + 40
        col = accents[i % 4]
        items.append(f'<rect x="{x:.0f}" y="16" width="{w:.0f}" height="32" rx="16" fill="{c["pill"]}" stroke="{col}" stroke-opacity=".45"/>'
                     f'<circle cx="{x + 16:.0f}" cy="32" r="3.5" fill="{col}"/>'
                     f'<text x="{x + 27:.0f}" y="37" font-family="{SANS}" font-size="13" font-weight="600" fill="{c["text"]}">{esc(t)}</text>')
        x += w + 12
    span = x
    row = "".join(items)
    o = [svg_open(W, H, "Toolkit: " + ", ".join(MARQUEE))]
    o.append(f'<defs><linearGradient id="fade" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".08" stop-color="#fff"/>'
             f'<stop offset=".92" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
             f'<mask id="m"><rect width="{W}" height="{H}" fill="url(#fade)"/></mask></defs>')
    o.append(f'<g mask="url(#m)"><g><animateTransform attributeName="transform" type="translate" values="0 0;{-span:.0f} 0" dur="{span / 38:.0f}s" repeatCount="indefinite"/>'
             f'<g>{row}</g><g transform="translate({span:.0f} 0)">{row}</g></g></g></svg>')
    return "\n".join(o)



# --------------------------------------------------------------------------- #
# Link buttons (LinkedIn / Medium / Repos)
# --------------------------------------------------------------------------- #
def _icon(kind: str, c: dict, acc: str) -> str:
    if kind == "linkedin":
        return (f'<rect x="-13" y="-13" width="26" height="26" rx="6" fill="{acc}"/>'
                f'<text y="6" text-anchor="middle" font-family="{SANS}" font-size="15" font-weight="800" fill="#FFFFFF">in</text>')
    if kind == "medium":
        return (f'<ellipse cx="-6" cy="0" rx="7.5" ry="8" fill="{acc}"/><ellipse cx="6" cy="0" rx="3.6" ry="7.5" fill="{acc}"/>'
                f'<ellipse cx="11.5" cy="0" rx="1.4" ry="6.8" fill="{acc}"/>')
    return (f'<path d="M-6 -7 L-13 0 L-6 7 M6 -7 L13 0 L6 7 M2.5 -10 L-2.5 10" fill="none" stroke="{acc}" '
            f'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')


def build_button(theme: str, kind: str, kicker: str, value: str, accent: str, idx: int) -> str:
    c = THEMES[theme]
    acc = c[accent]
    W, H = 300, 64
    o = [svg_open(W, H, f"{kicker}: {value}")]
    o.append(f'''<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c['panel']}"/><stop offset="1" stop-color="{c['bg1']}"/></linearGradient>
<linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="{acc}" stop-opacity="0"/><stop offset=".5" stop-color="{acc}" stop-opacity=".22"/><stop offset="1" stop-color="{acc}" stop-opacity="0"/></linearGradient>
<clipPath id="f"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="16"/></clipPath></defs>
<g clip-path="url(#f)"><rect width="{W}" height="{H}" fill="url(#g)"/>
<rect x="-120" y="0" width="120" height="{H}" fill="url(#sh)" transform="skewX(-20)"><animate attributeName="x" values="-160;{W + 60}" dur="5s" begin="{idx * 1.2}s" repeatCount="indefinite"/></rect>
<circle cx="34" cy="32" r="22" fill="{acc}" fill-opacity=".12"/>
<g transform="translate(34 32)">{_icon(kind, c, acc)}</g>
<text x="68" y="27" font-family="{MONO}" font-size="10" font-weight="700" letter-spacing="1.6" fill="{acc}">{esc(kicker)}</text>
<text x="68" y="47" font-family="{SANS}" font-size="15.5" font-weight="700" fill="{c['text']}">{esc(value)}</text>
<text x="{W - 22}" y="38" text-anchor="end" font-family="{SANS}" font-size="16" font-weight="700" fill="{acc}">↗<animate attributeName="opacity" values=".45;1;.45" dur="2.4s" repeatCount="indefinite"/></text>
</g><rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="16" fill="none" stroke="{acc}" stroke-opacity=".45"/></svg>''')
    return "\n".join(o)

# --------------------------------------------------------------------------- #
# README dynamic sections
# --------------------------------------------------------------------------- #
def replace_block(text: str, key: str, body: str) -> str:
    pat = re.compile(rf"(<!-- {key}:START -->).*?(<!-- {key}:END -->)", re.S)
    return pat.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(2)}", text)


def update_readme(gh: dict, posts: list[dict]) -> None:
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    rows = []
    for r in gh["repos"][:6]:
        desc = (r.get("description") or "").strip() or "—"
        if len(desc) > 70:
            desc = desc[:70].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
        url = r.get("html_url") or f"https://github.com/{USER}/{r['name']}"
        rows.append(f"| [`{r['name']}`]({url}) | {desc} | {day(r.get('pushed_at'))} |")
    table = "| Repo | What it is | Last push |\n|:--|:--|--:|\n" + "\n".join(rows)
    text = replace_block(text, "RECENT", table)
    if posts:
        writing = "\n".join(f"- [{p['title']}]({p['link']}) <sub>{p['date']}</sub>" for p in posts)
    else:
        writing = f"- Latest posts: [medium.com/@{MEDIUM_USER}](https://medium.com/@{MEDIUM_USER})"
    text = replace_block(text, "MEDIUM", writing)
    stamp = NOW.strftime("%d %b %Y, %H:%M UTC")
    text = replace_block(text, "UPDATED", f"<sub>auto-refreshed {stamp}</sub>")
    path.write_text(text, encoding="utf-8")


def main() -> None:
    gh = load_github()
    posts = load_medium()
    by_name = {r["name"]: r for r in gh["repos"]}
    for theme in THEMES:
        write(f"hero-{theme}.svg", build_hero(theme, gh))
        write(f"toolkit-{theme}.svg", build_marquee(theme))
        n_repos = gh["user"].get("public_repos") or len(gh["repos"]) + 1
        write(f"btn-linkedin-{theme}.svg", build_button(theme, "linkedin", "LINKEDIN", NAME, "cyan", 0))
        write(f"btn-medium-{theme}.svg", build_button(theme, "medium", "MEDIUM", f"@{MEDIUM_USER}", "violet", 1))
        write(f"btn-repos-{theme}.svg", build_button(theme, "repos", "GITHUB", f"{n_repos} repositories", "pink", 2))
        for i, p in enumerate(FEATURED):
            write(f"card-{p['repo'].lower()}-{theme}.svg", build_card(theme, p, by_name.get(p["repo"]), i))
    update_readme(gh, posts)
    print(f"built (github live={gh['live']}, medium posts={len(posts)})")


if __name__ == "__main__":
    main()
