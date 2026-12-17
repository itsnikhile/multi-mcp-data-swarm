"""README animation (self-contained: pip install cairocffi; needs ffmpeg).

Regenerate with:  python scripts/render_readme_gif.py docs/assets

README animation for multi-mcp-data-swarm."""

import math
import os
import subprocess
import sys
import tempfile

import cairocffi as cairo

W, H, FPS = 960, 540, 15

# GitHub-dark-ish palette
BG = (0x0D, 0x11, 0x17)
PANEL = (0x16, 0x1B, 0x22)
BORDER = (0x30, 0x36, 0x3D)
TEXT = (0xE6, 0xED, 0xF3)
MUTED = (0x8B, 0x94, 0x9E)
TEAL = (0x2D, 0xD4, 0xBF)
VIOLET = (0xA7, 0x8B, 0xFA)
AMBER = (0xFB, 0xBF, 0x24)
BLUE = (0x58, 0xA6, 0xFF)
GREEN = (0x3F, 0xB9, 0x50)

SANS, MONO = "Inter", "DejaVu Sans Mono"


def rgb(c, a=1.0):
    return (c[0] / 255, c[1] / 255, c[2] / 255, a)


def mix(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def ease(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def seg(t, a, b):
    """Progress 0..1 of t within [a, b]."""
    return clamp((t - a) / (b - a)) if b > a else float(t >= a)


def rrect(cx, x, y, w, h, r):
    cx.new_path()
    cx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cx.close_path()


def text(cx, s, x, y, size, color, weight="normal", align="center", font=SANS, alpha=1.0):
    cx.select_font_face(
        font, cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD if weight == "bold" else cairo.FONT_WEIGHT_NORMAL,
    )
    cx.set_font_size(size)
    xb, _, width, _, _, _ = cx.text_extents(s)
    if align == "center":
        x -= width / 2 + xb
    elif align == "right":
        x -= width + xb
    cx.set_source_rgba(*rgb(color, alpha))
    cx.move_to(x, y)
    cx.show_text(s)
    return width


def background(cx, title, subtitle):
    cx.set_source_rgba(*rgb(BG))
    cx.paint()
    text(cx, title, 32, 44, 22, TEXT, "bold", "left")
    text(cx, subtitle, 32, 68, 13.5, MUTED, align="left")


def node(cx, x, y, w, h, title, sub, act, accent, glow=0.0):
    """act: 0 idle → 1 active. glow: 0..1 pulse when a packet arrives."""
    if glow > 0:
        for i in range(4, 0, -1):
            rrect(cx, x - i * 3, y - i * 3, w + i * 6, h + i * 6, 12 + i * 3)
            cx.set_source_rgba(*rgb(accent, 0.05 * glow))
            cx.fill()
    rrect(cx, x, y, w, h, 10)
    cx.set_source_rgba(*rgb(mix(PANEL, accent, 0.10 * act)))
    cx.fill_preserve()
    cx.set_line_width(1.5 + 0.5 * act)
    cx.set_source_rgba(*rgb(mix(BORDER, accent, act)))
    cx.stroke()
    text(cx, title, x + w / 2, y + h / 2 - (3 if sub else -5), 14.5, mix(MUTED, TEXT, 0.4 + 0.6 * act), "bold")
    if sub:
        text(cx, sub, x + w / 2, y + h / 2 + 15, 11, mix(MUTED, accent, 0.6 * act), font=MONO)


def edge(cx, pts, prog, accent, dim_alpha=1.0):
    """Polyline; dim base always, bright overlay up to prog (0..1)."""
    cx.set_line_width(2)
    cx.set_line_cap(cairo.LINE_CAP_ROUND)
    cx.set_line_join(cairo.LINE_JOIN_ROUND)
    cx.set_source_rgba(*rgb(BORDER, dim_alpha))
    cx.move_to(*pts[0])
    for p in pts[1:]:
        cx.line_to(*p)
    cx.stroke()
    if prog <= 0:
        return
    lens = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    target = sum(lens) * clamp(prog)
    cx.set_source_rgba(*rgb(accent))
    cx.move_to(*pts[0])
    acc = 0
    for i, L in enumerate(lens):
        if acc + L >= target:
            f = (target - acc) / L if L else 1
            cx.line_to(pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f)
            break
        cx.line_to(*pts[i + 1])
        acc += L
    cx.stroke()
    # arrowhead at the end once complete
    if prog >= 1:
        (x0, y0), (x1, y1) = pts[-2], pts[-1]
        ang = math.atan2(y1 - y0, x1 - x0)
        cx.move_to(x1, y1)
        cx.line_to(x1 - 9 * math.cos(ang - 0.45), y1 - 9 * math.sin(ang - 0.45))
        cx.line_to(x1 - 9 * math.cos(ang + 0.45), y1 - 9 * math.sin(ang + 0.45))
        cx.close_path()
        cx.fill()


def point_on(pts, prog):
    lens = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    target = sum(lens) * clamp(prog)
    acc = 0
    for i, L in enumerate(lens):
        if acc + L >= target:
            f = (target - acc) / L if L else 1
            return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f)
        acc += L
    return pts[-1]


def packet(cx, p, accent, label=None):
    for r, a in ((11, 0.18), (7, 0.35)):
        cx.arc(p[0], p[1], r, 0, 2 * math.pi)
        cx.set_source_rgba(*rgb(accent, a))
        cx.fill()
    cx.arc(p[0], p[1], 4.5, 0, 2 * math.pi)
    cx.set_source_rgba(*rgb(accent))
    cx.fill()
    if label:
        text(cx, label, p[0], p[1] - 16, 10.5, accent, font=MONO)


def section_label(cx, x, y, num, label, accent, alpha):
    cx.arc(x + 11, y - 5, 11, 0, 2 * math.pi)
    cx.set_source_rgba(*rgb(accent, alpha))
    cx.fill()
    text(cx, num, x + 11, y, 12.5, BG, "bold", alpha=alpha)
    text(cx, label, x + 30, y, 13, accent, "bold", "left", alpha=alpha)


def encode(frames_dir, n, out_path, hold_last=0):
    pal = os.path.join(frames_dir, "pal.png")
    pattern = os.path.join(frames_dir, "f%04d.png")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", pattern,
         "-vf", "palettegen=max_colors=96:stats_mode=full:reserve_transparent=0", pal],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", pattern, "-i", pal,
         "-lavfi", "paletteuse=dither=none:diff_mode=rectangle", "-loop", "0", out_path],
        check=True,
    )


def render(name, dur, draw, out_dir="."):
    n = int(dur * FPS)
    with tempfile.TemporaryDirectory() as td:
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        for i in range(n):
            cx = cairo.Context(surf)
            cx.set_antialias(cairo.ANTIALIAS_BEST)
            draw(cx, i / FPS)
            surf.write_to_png(os.path.join(td, f"f{i:04d}.png"))
        out = os.path.join(out_dir, name)
        encode(td, n, out)
    print(f"{name}: {n} frames, {os.path.getsize(out) / 1024:.0f} KB")



import sys


CL = (32, 200, 200, 70)  # Claude agent x, y, w, h
SX, SW, SH = 470, 170, 62
SERVERS = {"data": 110, "code": 240, "docs": 370}
EX, EW, EH = 730, 200, 50
BUS = 380
CACHE = (32, 330, 300, 140)

ccx, ccy = CL[0] + CL[2], CL[1] + CL[3] / 2


def to_server(name):
    y = SERVERS[name] + SH / 2
    return [(ccx, ccy), (BUS, ccy), (BUS, y), (SX, y)]


def to_ext(name):
    y = SERVERS[name] + SH / 2
    return [(SX + SW, y), (EX, y)]


rev = lambda p: list(reversed(p))  # noqa: E731

# (call start, server name, call label, return label, ext label, cache row written)
STEPS = [
    (1.2, "data", "fetch_indicator(USA, CHN, IND)", "data_ref", "pages of JSON", "data-3f9a1c2b7e10.json"),
    (4.6, "code", "run_analysis(data_ref)", "analysis_ref + stats", "stats", "analysis-7b20e4d91a55.json"),
    (8.0, "docs", "generate_report(data_ref, analysis_ref)", "filepath", "write .md", None),
]
EXT = {
    "data": ("World Bank API", "api.worldbank.org/v2"),
    "code": ("analysis.py", "pandas · numpy"),
    "docs": ("reports/", "2026-…-co2-usa-vs-china.md"),
}
SERVER_SUB = {"data": "TypeScript", "code": "TypeScript + Python", "docs": "TypeScript"}
DUR = 13.0


def phases(t0):
    return {
        "call": (t0, t0 + 0.8),
        "ext_out": (t0 + 0.9, t0 + 1.35),
        "ext_back": (t0 + 1.45, t0 + 1.9),
        "cache": (t0 + 1.95, t0 + 2.2),
        "ret": (t0 + 2.25, t0 + 3.05),
    }


def frame(cx, t):
    background(
        cx,
        "How multi-mcp-data-swarm works",
        "One prompt → Claude calls three MCP servers in turn → a markdown report",
    )

    # prompt bubble
    pa = ease(seg(t, 0.2, 0.6))
    prompt = '"CO2 per capita: USA, China, India"'
    shown = prompt[: int(len(prompt) * seg(t, 0.3, 1.1))]
    rrect(cx, 32, 92, 330, 40, 10)
    cx.set_source_rgba(*rgb(PANEL, pa))
    cx.fill_preserve()
    cx.set_source_rgba(*rgb(VIOLET, 0.6 * pa))
    cx.set_line_width(1.5)
    cx.stroke()
    text(cx, "you ›", 46, 117, 12, VIOLET, "bold", "left", alpha=pa)
    text(cx, shown, 92, 117, 12, TEXT, align="left", font=MONO, alpha=pa)

    # dim wiring + lit progress
    for t0, name, *_ in STEPS:
        ph = phases(t0)
        edge(cx, to_server(name), ease(seg(t, *ph["call"])), VIOLET)
        edge(cx, to_ext(name), ease(seg(t, *ph["ext_out"])), TEAL)

    # Claude node
    claude_act = max(ease(seg(t, 0.9, 1.2)), 0.0)
    node(cx, *CL, "Claude agent", "orchestrator/main.py", claude_act, VIOLET)

    # servers + externals
    for t0, name, *_ in STEPS:
        ph = phases(t0)
        arrive = ph["call"][1]
        act = ease(seg(t, arrive - 0.15, arrive + 0.15))
        glow = max(0.0, 1 - abs(t - arrive) / 0.45)
        node(cx, SX, SERVERS[name], SW, SH, f"{name}-mcp", SERVER_SUB[name], act, VIOLET, glow)
        ext_arrive = ph["ext_out"][1]
        ea = ease(seg(t, ext_arrive - 0.1, ext_arrive + 0.2))
        eglow = max(0.0, 1 - abs(t - ext_arrive) / 0.4)
        title, sub = EXT[name]
        node(cx, EX, SERVERS[name] + 6, EW, EH, title, sub, ea, TEAL, eglow)

    # cache box
    x, y, w, h = CACHE
    rrect(cx, x, y, w, h, 10)
    cx.set_source_rgba(*rgb(PANEL))
    cx.fill_preserve()
    cx.set_source_rgba(*rgb(AMBER, 0.55))
    cx.set_line_width(1.5)
    cx.set_dash([5, 4])
    cx.stroke()
    cx.set_dash([])
    text(cx, ".swarm-cache/", x + 14, y + 24, 13, AMBER, "bold", "left", font=MONO)
    text(cx, "shared by all three servers", x + w - 12, y + 24, 10.5, MUTED, align="right")
    rows = [s for s in STEPS if s[5]]
    for i, (t0, name, *_rest) in enumerate(rows):
        fname = _rest[3]
        ph = phases(t0)
        a = ease(seg(t, *ph["cache"]))
        if a <= 0:
            continue
        ry = y + 52 + i * 34
        # glow when written, and again when a later step reads it
        reads = [phases(s[0])["call"][1] for s in STEPS if s[0] > t0]
        g = max([max(0.0, 1 - abs(t - ph["cache"][0]) / 0.5)] + [max(0.0, 1 - abs(t - r) / 0.5) for r in reads])
        rrect(cx, x + 12, ry - 17, w - 24, 26, 6)
        cx.set_source_rgba(*rgb(mix(PANEL, AMBER, 0.08 + 0.25 * g), a))
        cx.fill()
        text(cx, fname, x + 22, ry, 11.5, mix(TEXT, AMBER, 0.6 * g), align="left", font=MONO, alpha=a)

    # moving packets + labels
    for t0, name, call_lbl, ret_lbl, ext_lbl, _ in STEPS:
        ph = phases(t0)
        if ph["call"][0] <= t < ph["call"][1]:
            p = point_on(to_server(name), ease(seg(t, *ph["call"])))
            packet(cx, p, VIOLET)
        if ph["call"][0] <= t < ph["ret"][1]:
            la = ease(seg(t, ph["call"][0], ph["call"][0] + 0.3)) * (1 - seg(t, ph["ret"][1] - 0.3, ph["ret"][1]))
            text(cx, call_lbl, BUS + 6, SERVERS[name] - 8, 11, VIOLET, align="left", font=MONO, alpha=la)
        if ph["ext_out"][0] <= t < ph["ext_out"][1]:
            packet(cx, point_on(to_ext(name), ease(seg(t, *ph["ext_out"]))), TEAL)
        if ph["ext_back"][0] <= t < ph["ext_back"][1]:
            packet(cx, point_on(rev(to_ext(name)), ease(seg(t, *ph["ext_back"]))), TEAL, ext_lbl)
        if ph["ret"][0] <= t < ph["ret"][1]:
            p = point_on(rev(to_server(name)), ease(seg(t, *ph["ret"])))
            packet(cx, p, AMBER, ret_lbl)

    # result line under Claude
    ra = ease(seg(t, 11.0, 11.4))
    text(cx, "✓ report saved to reports/", CL[0], CL[1] + CL[3] + 22, 12, GREEN, "bold", "left", font=MONO, alpha=ra)

    fa = ease(seg(t, 11.3, 11.8))
    text(
        cx,
        "Claude passes references, never raw data — the report's numbers are exactly the fetched numbers.",
        W / 2, H - 22, 12.5, MUTED, alpha=fa,
    )

    fo = seg(t, DUR - 0.6, DUR)
    if fo > 0:
        cx.set_source_rgba(*rgb(BG, ease(fo)))
        cx.paint()


if __name__ == "__main__":
    render("how-it-works.gif", DUR, frame, sys.argv[1] if len(sys.argv) > 1 else ".")
