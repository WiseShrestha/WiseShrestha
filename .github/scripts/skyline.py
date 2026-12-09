#!/usr/bin/env python3
"""Render the last 12 months of GitHub contributions as a holographic 3D skyline SVG.

Usage:
  GH_TOKEN=... python3 skyline.py --user WiseShrestha --out assets/skyline.svg
  python3 skyline.py --from-json calendar.json --out skyline.svg   # offline rendering
  python3 skyline.py --placeholder --out assets/skyline.svg        # "first scan pending" panel

Only the Python standard library is used.
"""
import argparse
import datetime as dt
import json
import math
import os
import urllib.request

# --- palette (matches the rest of the profile) ------------------------------------------------
BG, CY, GOLD, INK, MUTE = "#04070c", "#6fe3ff", "#d8b46a", "#eaf7ff", "#8fb0c0"
MONO = "'SF Mono',Menlo,Consolas,'Liberation Mono','DejaVu Sans Mono',monospace"
SANS = "'Helvetica Neue',Helvetica,Arial,'Liberation Sans',sans-serif"

W, H = 1200, 470
# projection: one week step, one day step (screen px), and vertical scale
WX, WY = 19.0, 1.0      # weeks run right and slightly toward the viewer
DX, DY = -6.6, 5.4      # days run toward the viewer, down-left
OX, OY = 112.0, 268.0   # screen position of (week 0, day 0) on the floor
TILE = 0.78             # footprint of a building within its cell
MAX_H = 140.0

QUERY = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
  totalContributions weeks{contributionDays{date contributionCount}}}}}}"""


def fetch(user, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-skyline"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if "errors" in payload:
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def P(w, d, z=0.0):
    return (OX + w * WX + d * DX, OY + w * WY + d * DY - z)


def poly(pts):
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z"


def stats(days):
    total = sum(c for _, c in days)
    best_date, best = max(days, key=lambda t: t[1]) if days else (None, 0)
    longest = cur = 0
    for _, c in days:
        cur = cur + 1 if c else 0
        longest = max(longest, cur)
    current = 0
    for i, (_, c) in enumerate(reversed(days)):
        if c:
            current += 1
        elif i == 0:  # today may simply not have activity yet
            continue
        else:
            break
    active = sum(1 for _, c in days if c)
    return total, best_date, best, longest, current, active


STYLE = f"""<style>
.m{{font-family:{MONO}}} .s{{font-family:{SANS}}}
.b{{transform-box:fill-box;transform-origin:50% 100%;animation:rise 1.4s cubic-bezier(.2,.8,.2,1) both}}
.pulse{{animation:pulse 3.2s ease-in-out infinite}}
.blink{{animation:blink 1.1s steps(1) infinite}}
@keyframes rise{{from{{transform:scaleY(0);opacity:0}}to{{transform:scaleY(1);opacity:1}}}}
@keyframes pulse{{0%,100%{{opacity:.45}}50%{{opacity:1}}}}
@keyframes blink{{50%{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>"""

DEFS = f"""<defs>
<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<filter id="bloom" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>
<pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="{CY}" stroke-opacity=".05"/></pattern>
<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="#000" fill-opacity=".3"/></pattern>
<radialGradient id="vig" cx=".5" cy=".62" r=".7"><stop offset="0" stop-color="#0c2230"/><stop offset=".6" stop-color="#060c14"/><stop offset="1" stop-color="#020306"/></radialGradient>
<linearGradient id="sideC" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{CY}" stop-opacity=".08"/><stop offset="1" stop-color="{CY}" stop-opacity=".42"/></linearGradient>
<linearGradient id="sideG" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{GOLD}" stop-opacity=".1"/><stop offset="1" stop-color="{GOLD}" stop-opacity=".55"/></linearGradient>
</defs>"""


def cut(w, h, c=18, i=1):
    return f"M{i+c} {i}H{w-i-c}L{w-i} {i+c}V{h-i-c}L{w-i-c} {h-i}H{i+c}L{i} {h-i-c}V{i+c}Z"


def frame(inner, title_right):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">
<title id="t">Contribution skyline</title>
<desc id="d">{title_right}</desc>
{STYLE}
{DEFS}
<path d="{cut(W, H)}" fill="{BG}"/>
<path d="{cut(W, H)}" fill="url(#vig)"/>
<path d="{cut(W, H)}" fill="url(#grid)"/>
<path d="{cut(W, H)}" fill="none" stroke="{CY}" stroke-opacity=".25"/>
{inner}
<path d="{cut(W, H)}" fill="url(#scan)"/>
</svg>
"""


def render(cal, today):
    weeks = cal["weeks"]
    days = [(d["date"], d["contributionCount"]) for wk in weeks for d in wk["contributionDays"]]
    total, best_date, best, longest, current, active = stats(days)
    peak = max(best, 1)

    # floor
    nW = len(weeks)
    floor = poly([P(-0.4, -0.4), P(nW - 0.6, -0.4), P(nW - 0.6, 7.4), P(-0.4, 7.4)])
    floor_lines = []
    for d in range(0, 8):
        a, b = P(-0.4, d - 0.1), P(nW - 0.6, d - 0.1)
        floor_lines.append(f"M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}")

    # month labels along the front edge
    labels, seen = [], None
    for wi, wk in enumerate(weeks):
        first = wk["contributionDays"][0]["date"]
        m = first[:7]
        if m != seen and wi < nW - 1:
            if seen is not None:
                x, y = P(wi, 7.9)
                name = dt.date.fromisoformat(first).strftime("%b").upper()
                labels.append(f'<text class="m" x="{x:.1f}" y="{y + 14:.1f}" font-size="11" letter-spacing="2" fill="{CY}" fill-opacity=".5">{name}</text>')
                a, b = P(wi - 0.5, 7.45), P(wi - 0.5, 7.85)
                labels.append(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="{CY}" stroke-opacity=".35"/>')
            seen = m

    # buildings, painted back to front
    cells = []
    for wi, wk in enumerate(weeks):
        for dd in wk["contributionDays"]:
            dow = (dt.date.fromisoformat(dd["date"]).weekday() + 1) % 7  # Sunday = 0
            cells.append((wi + dow, wi, dow, dd["contributionCount"], dd["date"]))
    cells.sort()
    pad = (1 - TILE) / 2
    blds = []
    for _, wi, dow, c, date in cells:
        w0, w1, d0, d1 = wi + pad, wi + 1 - pad, dow + pad, dow + 1 - pad
        if c == 0:
            blds.append(f'<path d="{poly([P(w0, d0), P(w1, d0), P(w1, d1), P(w0, d1)])}" fill="{CY}" fill-opacity=".05" stroke="{CY}" stroke-opacity=".16" stroke-width=".6"/>')
            continue
        z = 6 + (MAX_H - 6) * math.sqrt(c / peak)
        gold = c >= max(2, 0.75 * peak)
        col, side = (GOLD, "sideG") if gold else (CY, "sideC")
        top = poly([P(w0, d0, z), P(w1, d0, z), P(w1, d1, z), P(w0, d1, z)])
        front = poly([P(w0, d1), P(w1, d1), P(w1, d1, z), P(w0, d1, z)])   # +day face
        right = poly([P(w1, d0), P(w1, d1), P(w1, d1, z), P(w1, d0, z)])   # +week face
        delay = 0.15 + wi * 0.018 + dow * 0.01
        blds.append(
            f'<g class="b" style="animation-delay:{delay:.2f}s"><title>{date}: {c} contribution{"s" if c != 1 else ""}</title>'
            f'<path d="{right}" fill="url(#{side})" stroke="{col}" stroke-opacity=".35" stroke-width=".6"/>'
            f'<path d="{front}" fill="url(#{side})" stroke="{col}" stroke-opacity=".55" stroke-width=".6"/>'
            f'<path d="{top}" fill="{col}" fill-opacity="{.55 if gold else .45}" stroke="{col}" stroke-width=".8"/></g>'
        )

    best_txt = dt.date.fromisoformat(best_date).strftime("%b %d").upper() if best else "—"
    readouts = [("TOTAL", f"{total:,}"), ("ACTIVE DAYS", f"{active}"), ("BEST DAY", f"{best} · {best_txt}"),
                ("LONGEST STREAK", f"{longest}d"), ("CURRENT STREAK", f"{current}d")]
    ro = []
    x = 40
    for k, v in readouts:
        ro.append(f'<text class="m" x="{x}" y="{H - 52}" font-size="12" letter-spacing="3" fill="{GOLD}">{k}</text>'
                  f'<text class="m" x="{x}" y="{H - 30}" font-size="16" letter-spacing="1.5" fill="{CY}">{v}</text>')
        x += 228
    start = dt.date.fromisoformat(days[0][0]).strftime("%b %Y").upper()
    end = dt.date.fromisoformat(days[-1][0]).strftime("%b %Y").upper()

    inner = f"""
<ellipse cx="{W/2}" cy="250" rx="420" ry="90" fill="{CY}" opacity=".08" filter="url(#bloom)"/>
<text class="m" x="40" y="48" font-size="13" letter-spacing="4" fill="{GOLD}">CONTRIBUTION SKYLINE</text>
<text class="s" x="40" y="84" font-size="30" font-weight="200" letter-spacing="2" fill="{INK}" filter="url(#glow)">{total:,} contributions</text>
<text class="m" x="40" y="108" font-size="12" letter-spacing="3" fill="{CY}" fill-opacity=".6">{start} — {end}  ·  LAST 12 MONTHS</text>
<text class="m" x="{W-40}" y="48" font-size="12" letter-spacing="3" fill="{CY}" fill-opacity=".55" text-anchor="end">// git log --since="1 year ago"</text>
<g class="m" font-size="11" letter-spacing="2">
  <rect x="{W-170}" y="70" width="10" height="10" fill="{CY}" fill-opacity=".45" stroke="{CY}"/><text x="{W-152}" y="79" fill="{CY}" fill-opacity=".75">ACTIVE DAY</text>
  <rect x="{W-170}" y="90" width="10" height="10" fill="{GOLD}" fill-opacity=".55" stroke="{GOLD}"/><text x="{W-152}" y="99" fill="{GOLD}">PEAK DAY</text>
</g>
<path d="{floor}" fill="{CY}" fill-opacity=".03" stroke="{CY}" stroke-opacity=".3"/>
<path d="{' '.join(floor_lines)}" stroke="{CY}" stroke-opacity=".07"/>
{''.join(labels)}
<g filter="url(#glow)">{''.join(blds)}</g>
<path d="M40 {H-80}H{W-40}" stroke="{CY}" stroke-opacity=".15"/>
{''.join(ro)}
<text class="m" x="{W-40}" y="{H-14}" font-size="10" letter-spacing="3" fill="{CY}" fill-opacity=".35" text-anchor="end">SCANNED {today} UTC<tspan class="blink"> ▌</tspan></text>
"""
    return frame(inner, f"{total} contributions in the last 12 months; longest streak {longest} days.")


def placeholder(today):
    inner = f"""
<text class="m" x="40" y="48" font-size="13" letter-spacing="4" fill="{GOLD}">CONTRIBUTION SKYLINE</text>
<text class="s" x="{W/2}" y="{H/2}" font-size="26" font-weight="200" letter-spacing="6" fill="{INK}" text-anchor="middle">CALIBRATING SENSORS</text>
<text class="m pulse" x="{W/2}" y="{H/2 + 34}" font-size="12" letter-spacing="3" fill="{CY}" text-anchor="middle">FIRST SCAN PENDING<tspan class="blink"> ▌</tspan></text>
"""
    return frame(inner, "Contribution skyline: first scan pending.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default=os.environ.get("GITHUB_REPOSITORY_OWNER"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--from-json")
    ap.add_argument("--placeholder", action="store_true")
    a = ap.parse_args()
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    if a.placeholder:
        svg = placeholder(today)
    else:
        if a.from_json:
            cal = json.load(open(a.from_json))
        else:
            token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
            if not token or not a.user:
                raise SystemExit("need --user and GH_TOKEN")
            cal = fetch(a.user, token)
        svg = render(cal, today)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as f:
        f.write(svg)
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
