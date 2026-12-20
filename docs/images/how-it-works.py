#!/usr/bin/env python3
"""Draw the README "How it works" diagram (#181): docs/images/how-it-works.svg.

Every part of the system and the data that flows between them, with numbered steps.
The layout is placed by hand (coordinates below), so arrows run in clean lanes.
The SVG follows the viewer's light or dark theme (CSS prefers-color-scheme).
Jesse chose the design in 5 A/B rounds on Dec 19, 2026: see issue #181.

Two files, same drawing:
  how-it-works.svg         fixed size (1280x960), shown inline in the README
  how-it-works-large.svg   sized to the browser window: fills the screen, never scrolls (README link)

Usage:
  python3 docs/images/how-it-works.py           write both SVGs
  python3 docs/images/how-it-works.py --check   exit 1 if either SVG differs from this script (CI)
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
FILES = {"how-it-works.svg": False, "how-it-works-large.svg": True}  # name: fit to window
W, H = 1280, 960
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"

# name: (light, dark). GitHub's own grays; one hue per kind of flow.
PALETTE = {
    "bg": ("#ffffff", "#0d1117"), "node": ("#ffffff", "#161b22"), "line": ("#d0d7de", "#30363d"),
    "text": ("#1f2328", "#e6edf3"), "muted": ("#57606a", "#9198a1"), "neutral": ("#8c959f", "#6e7681"),
    "t-ship": ("#f5f8ff", "#0f1a2e"), "t-pc": ("#f2fbf9", "#0c1f1c"), "t-gray": ("#f6f8fa", "#11161d"),
    "t-people": ("#fdf4f8", "#221019"), "t-dns": ("#f7f4fe", "#18132b"), "t-nas": ("#fff7f1", "#23160c"),
    "ship": ("#2563eb", "#58a6ff"), "data": ("#0d9488", "#2dd4bf"), "alert": ("#ea580c", "#fb8c3c"),
    "dns": ("#7c3aed", "#a78bfa"), "people": ("#db2777", "#f472b6"),
}
KINDS = ("ship", "data", "alert", "dns", "people")

# Line icons on a 24-unit grid, drawn for this diagram (no logos).
ICON = {
    "pr": '<circle cx="6" cy="5" r="2.5"/><circle cx="6" cy="19" r="2.5"/><circle cx="18" cy="8" r="2.5"/><path d="M6 7.5v9M18 10.5c0 4-4 4-10 7"/>',
    "cube": '<path d="M12 2 21 7v10l-9 5-9-5V7z"/><path d="M3 7l9 5 9-5M12 12v10"/>',
    "db": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "download": '<path d="M12 3v12M7 10l5 5 5-5M4 19h16"/>',
    "eye": '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "gauge": '<path d="M3 17a9 9 0 1 1 18 0"/><path d="M12 17l4-6"/><circle cx="12" cy="17" r="1.5"/>',
    "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "shield": '<path d="M12 2 20 5v7c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V5z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "cloud": '<path d="M7 18h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 9.5 4.3 4.3 0 0 0 7 18z"/>',
    "cal": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "tablet": '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M8 6h8M8 10h8M8 14h5"/>',
    "term": '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M6 9l3 3-3 3M12 15h5"/>',
    "coins": '<ellipse cx="9" cy="7" rx="6" ry="3"/><path d="M3 7v4c0 1.7 2.7 3 6 3s6-1.3 6-3V7"/><path d="M9 17c0 1.7 2.7 3 6 3s6-1.3 6-3v-4c0-1.7-2.7-3-6-3"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 9"/>',
    "chat": '<path d="M4 4h16v12H9l-5 4z"/><path d="M8 9h8M8 12h5"/>',
    "chart": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "router": '<rect x="2" y="13" width="20" height="7" rx="2"/><path d="M6 13l-2-6M18 13l2-6M6 16.5h.01M10 16.5h.01"/>',
    "funnel": '<path d="M3 4h18l-7 9v6l-4 2v-8z"/>',
    "check": '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 12l3 3 5-6"/>',
    "bell": '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/>',
    "phone": '<rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M11 18h2"/>',
}

STEPS = [
    ("ship", "A merged PR builds a signed image. Each PC installs it at night."),
    ("ship", "Ansible on homelab sets up each PC over SSH."),
    ("data", "ActivityWatch tells the credit engine what the kid does."),
    ("data", "The engine counts FUN and PC TIME and warns. Timekpr-nExT enforces."),
    ("data", "Homelab pushes parent awards and school days to every PC."),
    ("dns", "AdGuard filters each kid's DNS. UniFi blocks other DNS servers."),
    ("people", "A kid ticks a chore in TidyQuest. A parent taps Approve. FUN goes up."),
    ("alert", "Alerts and the weekly report reach parent phones through ntfy."),
    ("people", "The Kindle on the wall shows meters, weather and the calendar."),
]

out = []


def v(name):
    return f"var(--{name})"


def card(x, y, w, h, title, tint):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" style="fill:{v(tint)};stroke:{v("line")}"/>')
    out.append(f'<text x="{x + 16}" y="{y + 24}" class="ct">{title}</text>')


def node(x, y, w, title, sub, accent, icon, h=50):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" style="fill:{v("node")};stroke:{v("line")}"/>')
    out.append(f'<rect x="{x}" y="{y + 8}" width="4" height="{h - 16}" rx="2" style="fill:{v(accent)}"/>')
    out.append(f'<g transform="translate({x + 14},{y + h / 2 - 11}) scale(0.92)" fill="none" stroke-width="1.8" '
               f'stroke-linecap="round" stroke-linejoin="round" style="stroke:{v(accent)}">{ICON[icon]}</g>')
    ty = y + h / 2 - 3
    out.append(f'<text x="{x + 46}" y="{ty}" class="nt">{title}</text>')
    out.append(f'<text x="{x + 46}" y="{ty + 16}" class="ns">{sub}</text>')


def edge(pts, kind, label=None, lx=None, ly=None, both=False):
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    start = f' marker-start="url(#s-{kind})"' if both else ""
    out.append(f'<path d="{d}" fill="none" stroke-width="2" style="stroke:{v(kind)}"{start} marker-end="url(#a-{kind})"/>')
    if label:
        tw = 11 * 0.58 * len(label) + 12
        out.append(f'<rect x="{lx - tw / 2:.1f}" y="{ly - 11}" width="{tw:.1f}" height="17" rx="8.5" '
                   f'stroke-opacity=".35" style="fill:{v("node")};stroke:{v(kind)}"/>')
        out.append(f'<text x="{lx}" y="{ly + 1}" class="el" text-anchor="middle" style="fill:{v(kind)}">{label}</text>')


def badge(x, y, n, kind):
    out.append(f'<circle cx="{x}" cy="{y}" r="11" stroke-width="2" style="fill:{v(kind)};stroke:{v("bg")}"/>')
    out.append(f'<text x="{x}" y="{y + 4}" class="bn" text-anchor="middle">{n}</text>')


def build(fit=False):
    out.clear()
    size = 'width="100%" height="100%"' if fit else f'width="{W}" height="{H}"'
    light = ";".join(f"--{k}:{a}" for k, (a, _) in PALETTE.items())
    dark = ";".join(f"--{k}:{b}" for k, (_, b) in PALETTE.items())
    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" {size} viewBox="0 0 {W} {H}" role="img" '
               'aria-labelledby="t d">')
    out.append('<title id="t">How hawkins-kids-bazzite works</title>')
    out.append('<desc id="d">' + " ".join(f"{i}. {t}" for i, (_, t) in enumerate(STEPS, 1)) + "</desc>")
    out.append("<style>"
               f"svg{{{light};background:{v('bg')}}} @media (prefers-color-scheme: dark){{svg{{{dark}}}}} "
               f"text{{font-family:{FONT}}} "
               f".ct{{font-size:13px;font-weight:700;fill:{v('muted')};letter-spacing:.06em;text-transform:uppercase}} "
               f".nt{{font-size:14px;font-weight:600;fill:{v('text')}}} .ns{{font-size:11.5px;fill:{v('muted')}}} "
               ".el{font-size:11px;font-weight:600} .bn{font-size:12px;font-weight:700;fill:#ffffff} "
               f".st{{font-size:13.5px;fill:{v('text')}}}</style>")
    out.append("<defs>")
    for k in KINDS:
        out.append(f'<marker id="a-{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                   f'orient="auto"><path d="M0,0 L10,5 L0,10 z" style="fill:{v(k)}"/></marker>')
        out.append(f'<marker id="s-{k}" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" '
                   f'orient="auto"><path d="M10,0 L0,5 L10,10 z" style="fill:{v(k)}"/></marker>')
    out.append("</defs>")
    out.append(f'<rect width="{W}" height="{H}" style="fill:{v("bg")}"/>')

    # Zones
    card(20, 20, 620, 130, "GitHub · build", "t-ship")
    card(680, 20, 300, 530, "Kid PC ×3 · Bazzite KDE", "t-pc")
    card(20, 166, 220, 194, "Internet", "t-gray")
    card(20, 400, 220, 120, "Living room", "t-people")
    card(280, 166, 360, 394, "Homelab · Fedora", "t-gray")
    card(280, 600, 360, 130, "Network", "t-dns")
    card(680, 600, 300, 130, "NAS", "t-nas")
    card(1020, 20, 240, 710, "People", "t-people")

    # GitHub
    node(40, 60, 180, "Pull request", "CI checks", "ship", "pr")
    node(240, 60, 180, "BlueBuild", "signed with cosign", "ship", "cube")
    node(440, 60, 180, "ghcr.io", "OS image", "ship", "db")
    edge([(220, 85), (238, 85)], "ship")
    edge([(420, 85), (438, 85)], "ship")
    # Kid PC
    node(700, 60, 260, "uupd", "stage 22:00, reboot 22:50", "ship", "download")
    node(700, 200, 260, "ActivityWatch", "apps, idle, Firefox tabs", "data", "eye")
    node(700, 270, 260, "Credit engine", "FUN + PC TIME, every 30 s", "data", "gauge")
    node(700, 340, 260, "Timekpr-nExT", "locks PC, closes games", "data", "lock")
    node(700, 410, 260, "Guard", "Firefox policy, watchers", "alert", "shield")
    node(700, 480, 260, "Steam, Firefox, 49 apps", "kid start menu", "neutral", "grid")
    edge([(620, 85), (698, 85)], "ship", "nightly", 659, 78)
    edge([(830, 250), (830, 268)], "data")
    edge([(830, 320), (830, 338)], "data")
    # Internet and the wall
    node(40, 220, 180, "Open-Meteo", "weather", "neutral", "cloud")
    node(40, 290, 180, "Family calendar", "private iCal feed", "neutral", "cal")
    node(40, 440, 180, "Kindle wall", "TRMNL client, e-ink", "people", "tablet")
    # Homelab
    node(300, 200, 320, "Ansible", "11 idempotent playbooks", "ship", "term")
    node(300, 270, 320, "Credits + schedule", "awards, school days, every 5 min", "data", "coins")
    node(300, 340, 320, "Wall renderer", "e-ink picture, every 5 min", "people", "image")
    node(300, 410, 320, "Phone commands + chores", "kidpc-ctl, TidyQuest bridge", "alert", "chat")
    node(300, 480, 320, "DNS rules, usage, reports", "web games, blocked sites, weekly", "dns", "chart")
    edge([(620, 225), (698, 225)], "ship", "SSH", 659, 218)
    edge([(620, 295), (698, 295)], "data", "inputs", 659, 288)
    edge([(700, 310), (668, 310), (668, 365), (622, 365)], "data", "meters", 645, 350)
    edge([(220, 245), (260, 245), (260, 360), (298, 360)], "people")
    edge([(220, 315), (260, 315)], "people")
    edge([(300, 375), (250, 375), (250, 465), (222, 465)], "people", "PNG", 250, 420)
    # Network
    node(300, 640, 140, "UniFi", "DNS lock", "dns", "router")
    node(470, 640, 150, "AdGuard ×2", "filter per kid", "dns", "funnel")
    edge([(440, 665), (468, 665)], "dns")
    edge([(580, 530), (580, 638)], "dns", "rules", 580, 585)
    edge([(500, 638), (500, 532)], "dns", "query log", 500, 585)
    edge([(620, 655), (674, 655), (674, 575), (720, 575), (720, 552)], "dns", "DNS", 700, 575)
    # NAS
    node(695, 640, 130, "TidyQuest", "chores", "people", "check")
    node(835, 640, 130, "ntfy", "phone push", "alert", "bell")
    edge([(940, 550), (940, 590), (900, 590), (900, 638)], "alert", "alerts", 930, 590)
    edge([(642, 428), (662, 428), (662, 772), (900, 772), (900, 692)], "alert",
         "reports, commands, approvals", 790, 772, both=True)
    edge([(760, 692), (760, 752), (648, 752), (648, 448), (622, 448)], "people", "chore ticks", 712, 752)
    # People
    node(1040, 340, 200, "Kid", "warnings, lock screen", "people", "user")
    node(1040, 640, 200, "Parent phones", "ntfy app", "people", "phone")
    edge([(960, 365), (1038, 365)], "data", "warnings", 999, 358)
    edge([(967, 665), (1038, 665)], "alert", both=True)
    edge([(1140, 392), (1140, 610), (1000, 610), (1000, 625), (760, 625), (760, 638)], "people",
         "ticks chores", 1140, 520)

    # Step numbers on the arrows
    for x, y, n, kind in [(659, 54, 1, "ship"), (659, 192, 2, "ship"), (852, 259, 3, "data"),
                          (852, 329, 4, "data"), (659, 262, 5, "data"), (674, 618, 6, "dns"),
                          (1140, 470, 7, "people"), (1002, 650, 8, "alert"), (250, 445, 9, "people")]:
        badge(x, y, n, kind)

    # Walk-through
    out.append(f'<line x1="20" y1="{H - 170}" x2="{W - 20}" y2="{H - 170}" style="stroke:{v("line")}"/>')
    for i, (kind, text) in enumerate(STEPS):
        x, y = 40 + (i // 5) * 620, H - 140 + (i % 5) * 28
        badge(x, y - 4, i + 1, kind)
        out.append(f'<text x="{x + 20}" y="{y}" class="st">{text}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    stale = []
    for name, fit in FILES.items():
        path, svg = HERE / name, build(fit)
        if "--check" in sys.argv:
            if not path.exists() or path.read_text(encoding="utf-8") != svg:
                stale.append(name)
            else:
                print(f"{name}: up to date")
        else:
            path.write_text(svg, encoding="utf-8")
            print(f"wrote {path}")
    if stale:
        sys.exit(f"out of date: {', '.join(stale)}. Run python3 docs/images/how-it-works.py and commit the result")
