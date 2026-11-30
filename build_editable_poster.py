#!/usr/bin/env python3
"""
build_editable_poster.py  (v2 - restructured, visual-first layout)

48" x 36" editable PowerPoint poster built from gpr_3d_pipeline.py outputs:
  poster_assets/run_summary.json, feature_schedule.csv, benchmark_vs_truth.csv,
  fig_xyz_model.png, fig_raw_bscan.png, fig1_transverse_green_infill.png,
  fig3_metrology_comparison.png, icons/ (from poster_icons.py).

Reading order (Z-pattern): title -> one-line takeaway -> 6-step pictograph ->
problem (left) -> 3D model (centre) -> results (right).
All text is native and editable; every number comes from the run outputs.
Fonts are set on runs (PowerPoint can ignore paragraph-level defaults).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageChops
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

from poster_icons import make_icons

# PVAMU-inspired palette: purple primary, gold accent, green = data/result
PURPLE = RGBColor(0x4F, 0x2D, 0x7F)
PURPLE_DK = RGBColor(0x2E, 0x17, 0x4D)
GOLD = RGBColor(0xF2, 0xA9, 0x00)
GOLD_LT = RGBColor(0xFF, 0xF4, 0xD6)
GREEN = RGBColor(0x00, 0x89, 0x4F)
GREEN_LT = RGBColor(0xE3, 0xF6, 0xEC)
INK = RGBColor(0x1F, 0x23, 0x29)
MUTED = RGBColor(0x55, 0x5B, 0x66)
PAGE = RGBColor(0xF6, 0xF4, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CODE_BG = RGBColor(0x1E, 0x1E, 0x1E)

FONT = "Calibri"
MONO = "Consolas"


# --------------------------------------------------------------------------- helpers
def _run(p, text, size, bold=False, italic=False, color=INK, font=FONT):
    r = p.add_run()
    r.text = text
    f = r.font
    f.name, f.size, f.bold, f.italic = font, Pt(size), bold, italic
    f.color.rgb = color
    return r


def _para(tf, text="", size=24, bold=False, italic=False, color=INK, align=None, first=False,
          space_after=6, line_spacing=1.08, font=FONT):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    if align is not None:
        p.alignment = align
    p.space_after = Pt(space_after)
    p.line_spacing = line_spacing
    if text:
        _run(p, text, size, bold, italic, color, font)
    return p


def _shape(slide, kind, l, t, w, h, fill=None, line=None, lw=0.0, radius=None):
    s = slide.shapes.add_shape(kind, Inches(l), Inches(t), Inches(w), Inches(h))
    if radius is not None:
        s.adjustments[0] = radius
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(lw)
    s.shadow.inherit = False
    return s


def _textbox(slide, l, t, w, h, anchor=MSO_ANCHOR.TOP, margin=0.0):
    tb = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    return tf


def card(slide, l, t, w, h, title, color=PURPLE, body_fill=WHITE, head_h=0.95, title_pt=34):
    """White card with a coloured header tab. Returns (x, y, w, h) of the free body area."""
    _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, l, t, w, h, fill=body_fill, line=color, lw=3, radius=0.025)
    hd = _shape(slide, MSO_SHAPE.ROUND_2_SAME_RECTANGLE, l, t, w, head_h, fill=color, radius=0.30)
    tf = hd.text_frame
    tf.margin_left = Inches(0.35)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    _para(tf, title.upper(), title_pt, bold=True, color=WHITE, first=True, space_after=0)
    return l + 0.35, t + head_h + 0.2, w - 0.7, h - head_h - 0.35


def bullets(tf, items, size=26, color=INK, first=True, space_after=10, marker="▸  "):
    for k, it in enumerate(items):
        p = _para(tf, first=(first and k == 0), space_after=space_after, line_spacing=1.05)
        _run(p, marker, size, bold=True, color=PURPLE)
        if isinstance(it, tuple):  # (bold lead, rest)
            _run(p, it[0], size, bold=True, color=color)
            _run(p, it[1], size, color=color)
        else:
            _run(p, it, size, color=color)


def trimmed(path: Path, pad=12) -> Path:
    """Crop uniform white margins so figures fill their slots."""
    im = Image.open(path).convert("RGB")
    bbox = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if bbox:
        l, t, r, b = bbox
        im = im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, b + pad)))
    out = path.with_name("_trim_" + path.name)
    im.save(out)
    return out


def picture_fit(slide, path: Path, l, t, w, h, align="center"):
    """Place a picture inside box (l, t, w, h) preserving aspect; returns placed (x, y, w, h)."""
    im = Image.open(path)
    ar = im.width / im.height
    pw, ph = (w, w / ar) if w / ar <= h else (h * ar, h)
    x = l + (w - pw) / 2 if align == "center" else l
    y = t + (h - ph) / 2
    slide.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(pw), height=Inches(ph))
    return x, y, pw, ph


# --------------------------------------------------------------------------- code panel
CODE = '''# 1) 3D only if lines are close enough (Nyquist)
v      = c0 / np.sqrt(eps_r)            # wave speed in soil
dy_max = v / (4 * 1.5 * fc)             # ~5 cm at 350 MHz
mode   = "3d" if dy <= dy_max else "2.5d"

# 2) Stolt f-k migration (exploding reflector)
F  = np.fft.rfftn(V, s=(ny, nx, nt2))    # V(y,x,t) -> F(ky,kx,w)
kz = 2*np.pi*np.fft.rfftfreq(nt2, d=v/2*dt)
for j in range(ny):
    k    = np.sqrt(kx[:, None]**2 + ky[j]**2 + kz**2)
    w    = (v / 2) * k                   # dispersion relation
    M[j] = interp(w, omega, F[j]) * kz / k
img = np.fft.irfftn(M, s=(ny, nx, nt2))  # focused depth image

# 3) Envelope -> -6 dB region -> measurements
env  = np.abs(hilbert(img, axis=-1))    # echo strength
mask = env >= 0.5 * env[peak]           # -6 dB of own peak
d    = z[iz_peak]                       # depth to top
H    = dz_echo * np.sqrt(eps_r / eps_fill)'''

C_COMMENT, C_KEY, C_STR, C_NUM, C_FN, C_TXT = (RGBColor(0x6A, 0x99, 0x55), RGBColor(0xC5, 0x86, 0xC0),
                                               RGBColor(0xCE, 0x91, 0x78), RGBColor(0xB5, 0xCE, 0xA8),
                                               RGBColor(0xDC, 0xDC, 0xAA), RGBColor(0xD4, 0xD4, 0xD4))
TOK = re.compile(r'(?P<str>"[^"]*")|(?P<key>\b(?:for|in|if|else|range)\b)|(?P<fn>\b(?:np|hilbert|interp)\b)'
                 r'|(?P<num>\b\d+(?:\.\d+)?\b)|(?P<txt>.)')


def code_panel(slide, l, t, w, h, size=19):
    _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, l, t, w, h, fill=CODE_BG, radius=0.03)
    tf = _textbox(slide, l + 0.3, t + 0.3, w - 0.6, h - 0.5)
    for i, line in enumerate(CODE.split("\n")):
        p = _para(tf, first=(i == 0), space_after=0, line_spacing=1.0)
        code, _, comment = line.partition("#")
        if line.lstrip().startswith("#"):
            code, comment = "", line.lstrip()[1:]
            code = line[: len(line) - len(line.lstrip())]
        buf, kind = "", None
        for m in TOK.finditer(code):
            k = m.lastgroup
            if k == "txt" and kind == "txt":
                buf += m.group()
                continue
            if buf:
                _run(p, buf, size, color=_code_color(kind), font=MONO)
            buf, kind = m.group(), k
        if buf:
            _run(p, buf, size, color=_code_color(kind), font=MONO)
        if comment or line.lstrip().startswith("#"):
            _run(p, "#" + comment, size, color=C_COMMENT, font=MONO, italic=True)
        if not line:
            _run(p, " ", size, color=C_TXT, font=MONO)


def _code_color(kind):
    return {"str": C_STR, "key": C_KEY, "fn": C_FN, "num": C_NUM}.get(kind, C_TXT)


# --------------------------------------------------------------------------- content
def load(assets: Path):
    s = json.loads((assets / "run_summary.json").read_text())
    feats = pd.read_csv(assets / "feature_schedule.csv")
    bp = assets / "benchmark_vs_truth.csv"
    bench = pd.read_csv(bp) if bp.exists() else None
    return s, feats, bench


def stat_values(s, feats, bench):
    if s["data_source"] == "synthetic" and bench is not None:
        e2e = [v for v in (s.get("e2e") or {}).values() if v]
        dmax = max(v["depth_err_cm"] for v in e2e) if e2e else float("nan")
        raw = bench[bench.Method.str.startswith("No migration") & (bench.Feature == "Pipe")]
        found = int(raw.Depth_err_cm.notna().sum())
        sw = pd.DataFrame(s.get("velocity_sweep") or [])
        tiles = [(f"{dmax:.1f} cm", "max depth error, end to end\n(velocity fitted, not given)", GREEN),
                 (f"{s['eps_r']:.2f}", "fitted \u03B5r from hyperbolas\n(true 9.0)", GREEN),
                 (f"{found} of 1", "pipes found with\nNO migration", PURPLE)]
        if not sw.empty:
            r = sw.loc[sw.angle_deg.idxmax()]
            tiles.append((f"{r.depth_err_naive_pct:.0f}\u2192{abs(r.depth_err_corrected_pct):.0f} %",
                          f"depth error at {r.angle_deg:.0f}\u00B0 crossing:\nnaive \u2192 corrected", GOLD))
        return tiles
    return [
        (f"{len(feats)}", "features detected", GREEN),
        (s["mode"].upper(), "migration mode\n(Nyquist test)", PURPLE),
        (f"{s['eps_r']:.1f}", "host \u03B5r used", GOLD),
        (f"{s['dy_m'] * 100:.0f} cm", f"line spacing vs\n{s['nyquist_m'] * 100:.1f} cm Nyquist", GOLD),
    ]


# --------------------------------------------------------------------------- build
def build_poster(assets: Path, out_pptx: Path):
    s, feats, bench = load(assets)
    synthetic = s["data_source"] == "synthetic"
    icons = make_icons(assets / "icons")

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(48), Inches(36)
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    _shape(sl, MSO_SHAPE.RECTANGLE, 0, 0, 48, 36, fill=PAGE)

    # ---- header band
    _shape(sl, MSO_SHAPE.RECTANGLE, 0, 0, 48, 4.5, fill=PURPLE)
    _shape(sl, MSO_SHAPE.RECTANGLE, 0, 4.5, 48, 0.18, fill=GOLD)
    for xl, lab in [(0.7, "[PVAMU seal]"), (43.3, "[Lab logo]")]:
        b = _shape(sl, MSO_SHAPE.ROUNDED_RECTANGLE, xl, 0.55, 4.0, 3.4, fill=WHITE, radius=0.12)
        b.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        _para(b.text_frame, lab, 22, bold=True, color=PURPLE, align=PP_ALIGN.CENTER, first=True)
    tf = _textbox(sl, 5.0, 0.35, 38.0, 3.9, anchor=MSO_ANCHOR.MIDDLE)
    _para(tf, "Seeing Underground in 3D", 88, bold=True, color=WHITE, align=PP_ALIGN.CENTER, first=True,
          space_after=0)
    _para(tf, "Automated GPR reconstruction and depth / width / height metrology from parallel B-scans",
          36, color=GOLD_LT, align=PP_ALIGN.CENTER, space_after=6)
    p = _para(tf, align=PP_ALIGN.CENTER, space_after=0)
    _run(p, "Jon [Last Name]   ·   Advisor: [Name]   ·   ", 28, bold=True, color=GOLD)
    _run(p, "Electrical and Computer Engineering, Prairie View A&M University", 28, color=WHITE)

    # ---- takeaway banner
    tk = _shape(sl, MSO_SHAPE.ROUNDED_RECTANGLE, 0.6, 5.0, 46.8, 1.45, fill=WHITE, line=GOLD, lw=4, radius=0.3)
    tk.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = _para(tk.text_frame, align=PP_ALIGN.CENTER, first=True, space_after=0)
    if synthetic and bench is not None:
        e2e = [v for v in (s.get("e2e") or {}).values() if v]
        dmax = max(v["depth_err_cm"] for v in e2e) if e2e else float("nan")
        _run(p, "One antenna, parallel lines  \u2192  a 3D map of buried targets, ", 38, bold=True, color=PURPLE)
        _run(p, f"depth within {dmax:.0f} cm", 38, bold=True, color=GREEN)
        _run(p, ", soil velocity found from the data (synthetic test).", 38, bold=True, color=PURPLE)
    else:
        _run(p, f"One antenna, parallel lines  →  3D map with {len(feats)} measured targets "
                f"({s['data_source']}).", 38, bold=True, color=PURPLE)

    # ---- pictograph: scan pipeline
    bx, by, bw, bh = card(sl, 0.6, 6.75, 46.8, 5.6, "How it works: the scan pipeline", color=PURPLE_DK)
    steps = [("1  SCAN", "350 MHz antenna\non parallel lines"),
             ("2  RECORD", "one B-scan per line:\ntargets = hyperbolas"),
             ("3  CLEAN", "time-zero, dewow,\nremove flat layers"),
             ("4  FOCUS", "Stolt migration:\nhyperbola → point"),
             ("5  SEGMENT", "keep echo within\n-6 dB of its peak"),
             ("6  MEASURE", "depth · width · height\nper target")]
    n = len(steps)
    slot = bw / n
    for i, ((ttl, sub), ic) in enumerate(zip(steps, icons)):
        x0 = bx + i * slot
        sl.shapes.add_picture(str(ic), Inches(x0 + 0.15), Inches(by + 0.05), width=Inches(2.75), height=Inches(2.75))
        tfs = _textbox(sl, x0 + 2.95, by + 0.25, slot - 3.5, 2.6, anchor=MSO_ANCHOR.MIDDLE)
        _para(tfs, ttl, 30, bold=True, color=PURPLE if i < 3 else GREEN, first=True, space_after=4)
        _para(tfs, sub, 22, color=INK, space_after=0, line_spacing=1.0)
        if i < n - 1:
            _shape(sl, MSO_SHAPE.CHEVRON, x0 + slot - 0.55, by + 1.05, 0.45, 0.85, fill=GOLD)
        # step tint bar under each step: purple = signal processing in time, green = result space
    _shape(sl, MSO_SHAPE.RECTANGLE, bx, by + bh - 0.22, slot * 3 - 0.2, 0.12, fill=PURPLE)
    _shape(sl, MSO_SHAPE.RECTANGLE, bx + slot * 3, by + bh - 0.22, slot * 3 - 0.1, 0.12, fill=GREEN)

    top, bot = 12.65, 35.0

    # ---- LEFT column
    L, LW = 0.6, 11.7
    x, y, w, h = card(sl, L, top, LW, 8.5, "The problem")
    tf = _textbox(sl, x, y, w, 1.9)
    bullets(tf, [("Pipes look like hyperbolas, ", "not circles, on a raw B-scan."),
                 ("Reading depth and size ", "takes an expert. Mistakes cause utility strikes.")], size=25)
    fx, fy, fw, fh = picture_fit(sl, assets / "fig_raw_bscan.png", x, y + 1.95, w, h - 2.5)
    cap = _textbox(sl, x, fy + fh + 0.02, w, 0.5)
    cap_txt = ("F-1 pipe, F-2 void" if synthetic else "labels = detected features")
    _para(cap, f"Raw line at y = {s.get('slice_y_m', 0):.2f} m: {cap_txt}", 19, italic=True,
          color=MUTED, align=PP_ALIGN.CENTER, first=True)

    qa_t, qa_h = top + 8.8, 4.4
    x, y, w, h = card(sl, L, qa_t, LW, qa_h, "Question  \u2192  answer", color=GOLD, body_fill=GOLD_LT)
    tf = _textbox(sl, x, y - 0.05, w, h)
    _para(tf, "Can one cheap single-channel GPR on parallel lines give a 3D map with depth, width and "
              "height that a non-specialist can read?", 23, bold=True, italic=True, color=PURPLE_DK,
          first=True, space_after=10, line_spacing=1.02)
    if synthetic:
        qa = [("Yes, after migration: ", "without it the pipe was missed."),
              ("Velocity sets depth: ", "correct for crossing angle and pipe radius."),
              ("3D needs \u2264 5 cm line spacing; ", "wider spacing \u2192 2.5D."),
              ("Diameter = echo spacing, ", "not the green width.")]
    else:
        vf = s.get("velocity_fit") or {}
        qa = [("2.5D only: ", f"{s['dy_m']:.2f} m lines vs {s['nyquist_m'] * 100:.1f} cm Nyquist."),
              ("Velocity from hyperbolas: ", f"\u03B5r {s['eps_r']:.1f}, crossing {vf.get('crossing_deg', 0):.0f}\u00B0."),
              ("Assumed fill \u03B5 ", f"{s['fill_eps_assumed']:g}: height and velocity depend on it."),
              ("No ground truth: ", "confirm one depth before quoting depths.")]
    bullets(tf, qa, size=22, first=False, space_after=7)

    ct = qa_t + qa_h + 0.3
    x, y, w, h = card(sl, L, ct, LW, bot - ct, "Core of the code (Python)", color=RGBColor(0x26, 0x32, 0x38))
    code_panel(sl, x - 0.15, y - 0.08, w + 0.3, h - 0.45, size=18)
    cap = _textbox(sl, x, y + h - 0.42, w, 0.45)
    _para(cap, "Full pipeline: gpr_3d_pipeline.py (NumPy, SciPy, scikit-image, readgssi)", 18, italic=True,
          color=MUTED, first=True)

    # ---- CENTRE column
    C, CW = 12.6, 22.8
    hero_h = 13.6
    x, y, w, h = card(sl, C, top, CW, hero_h, "3D model of the subsurface  (x, y, z)", color=GREEN)
    side_w = 5.4
    picture_fit(sl, trimmed(assets / "fig_xyz_model.png"), x - 0.1, y - 0.05, w - side_w, h + 0.1)
    sx = x + w - side_w + 0.25
    _shape(sl, MSO_SHAPE.ROUNDED_RECTANGLE, sx, y + 0.1, side_w - 0.25, h - 0.2, fill=GREEN_LT, radius=0.05)
    tf = _textbox(sl, sx + 0.25, y + 0.35, side_w - 0.75, h - 0.6)
    _para(tf, "HOW TO READ IT", 26, bold=True, color=GREEN, first=True, space_after=10)
    bullets(tf, [("Green solid: ", "where the radar echo is within 6 dB of its peak (measured)."),
                 ("Gold dashed: ", "the target shape built from d, W, H (interpreted)."),
                 ("Brown lines: ", "antenna tracks on the ground."),
                 ("Z points down ", "from the surface (z = 0)."),
                 ("d ", "= depth to top, W = width, H = height.")], size=24, first=False, space_after=16)

    by2 = top + hero_h + 0.3
    bh2 = bot - by2
    fw1 = 13.2
    x, y, w, h = card(sl, C, by2, fw1, bh2, "After focusing: one slice", color=GREEN)
    picture_fit(sl, assets / "fig1_transverse_green_infill.png", x, y - 0.05, w, h + 0.05)
    x, y, w, h = card(sl, C + fw1 + 0.3, by2, CW - fw1 - 0.3, bh2, "The physics in 4 lines", color=GOLD)
    tf = _textbox(sl, x, y, w, h)
    eqs = [("Depth from time", "z = (v/2)·t ,  v = c / √εr"),
           ("Focusing (Stolt)", "ω = (v/2)·√(kx² + ky² + kz²)"),
           ("No aliasing if", "Δy ≤ v / (4 f_max)  ≈ 5 cm"),
           ("Height in target", "H = Δz·√(εhost / εfill)")]
    for i, (lab, eq) in enumerate(eqs):
        _para(tf, lab, 22, bold=True, color=MUTED, first=(i == 0), space_after=0)
        _para(tf, eq, 30, bold=True, color=INK, space_after=14)
    _para(tf, "Assumes one antenna position per trace, constant v, straight rays.", 19, italic=True, color=MUTED)

    # ---- RIGHT column
    R, RW = 35.7, 11.7
    x, y, w, h = card(sl, R, top, RW, 6.4, "Results at a glance", color=GREEN)
    tiles = stat_values(s, feats, bench)
    tw, th = (w - 0.3) / 2, (h - 0.2) / 2
    for i, (big, lab, col) in enumerate(tiles):
        tx, ty = x + (i % 2) * (tw + 0.3), y + (i // 2) * (th + 0.2)
        _shape(sl, MSO_SHAPE.ROUNDED_RECTANGLE, tx, ty, tw, th, fill=WHITE, line=col, lw=3, radius=0.08)
        _shape(sl, MSO_SHAPE.RECTANGLE, tx, ty + 0.15, 0.14, th - 0.3, fill=col)
        tft = _textbox(sl, tx + 0.3, ty + 0.03, tw - 0.4, th - 0.06, anchor=MSO_ANCHOR.MIDDLE)
        _para(tft, big, 48, bold=True, color=col, first=True, space_after=0, line_spacing=0.92)
        _para(tft, lab, 18, color=INK, space_after=0, line_spacing=1.0)

    cy, ch = top + 6.7, 7.75
    fig3, fig4 = assets / "fig3_metrology_comparison.png", assets / "fig4_velocity_sweep.png"
    if fig3.exists():
        x, y, w, h = card(sl, R, cy, RW, ch, "Accuracy 1: imaging (known velocity)", color=GREEN)
        picture_fit(sl, fig3, x - 0.15, y - 0.12, w + 0.3, h + 0.1)
    elif s.get("velocity_fit"):
        vf = s["velocity_fit"]
        x, y, w, h = card(sl, R, cy, RW, ch, "Velocity sensitivity", color=GOLD)
        tf = _textbox(sl, x, y - 0.05, w, 1.3)
        _para(tf, "No ground-truth depth, so depth depends on the assumed fill. Depth \u221D 1/\u221A\u03B5r.",
              20, first=True)
        d_used = float(feats.Depth_m.iloc[0]) if len(feats) else float("nan")
        rows = [("Naive (point, no angle)", vf["eps_naive"]), ("Point, angle corrected", vf["eps_point"]),
                ("Air-filled pipe", vf["eps_air_fill"][0]), ("PVC / dry fill (\u03B5 4)", vf["eps_pvc_fill"][0]),
                ("Water-filled pipe", vf["eps_water_fill"][0])]
        tbl = sl.shapes.add_table(len(rows) + 1, 3, Inches(x), Inches(y + 1.35), Inches(w),
                                  Inches(0.6 * (len(rows) + 1))).table
        tbl.columns[0].width, tbl.columns[1].width, tbl.columns[2].width = Inches(w - 4.4), Inches(1.9), Inches(2.5)
        for c, hd in enumerate(["Assumption", "\u03B5r", "F-1 depth"]):
            cell = tbl.cell(0, c)
            cell.fill.solid(); cell.fill.fore_color.rgb = PURPLE
            cell.text_frame.paragraphs[0].text = ""
            _run(cell.text_frame.paragraphs[0], hd, 20, bold=True, color=WHITE)
        for r_, (lab, e) in enumerate(rows, 1):
            d_k = d_used * np.sqrt(s["eps_r"] / e) if e > 0 else float("nan")
            used = abs(e - s["eps_r"]) < 1e-6
            for c, val in enumerate([lab, f"{e:.2f}", f"{d_k:.2f} m"]):
                cell = tbl.cell(r_, c)
                cell.fill.solid(); cell.fill.fore_color.rgb = GOLD_LT if used else WHITE
                cell.text_frame.paragraphs[0].text = ""
                _run(cell.text_frame.paragraphs[0], val, 19, bold=used, color=INK)

    vy = cy + ch + 0.3
    if fig4.exists():
        x, y, w, h = card(sl, R, vy, RW, bot - vy, "Accuracy 2: velocity vs crossing angle", color=GOLD)
        picture_fit(sl, fig4, x - 0.1, y - 0.1, w + 0.2, h - 0.75)
        tf = _textbox(sl, x, y + h - 0.72, w, 0.75)
        _para(tf, "9 lines, 1 m apart, PVC pipe at 0.95 m. Naive = point target, no angle term.", 18,
              italic=True, color=MUTED, first=True)
    else:
        x, y, w, h = card(sl, R, vy, RW, bot - vy, "Run details", color=PURPLE)
        bullets(_textbox(sl, x, y, w, h), [s["data_source"], s["eps_note"]], size=19)

    # ---- footer
    _shape(sl, MSO_SHAPE.RECTANGLE, 0, 35.25, 48, 0.75, fill=PURPLE_DK)
    tf = _textbox(sl, 0.7, 35.25, 46.6, 0.75, anchor=MSO_ANCHOR.MIDDLE)
    src = ("All results from a synthetic 3D model with known geometry (ray-based, 350 MHz, \u03B5r = 9, "
           "PVC pipe + air void). No field data used.   " if synthetic else f"Data: {s['data_source']}.   ")
    _para(tf, src + "[Grant / support acknowledgment]", 18, color=WHITE, first=True, align=PP_ALIGN.CENTER)

    prs.save(str(out_pptx))
    print(f"[OK] Saved editable 48x36 poster: {out_pptx.resolve()}")


if __name__ == "__main__":
    build_poster(Path("./poster_assets"), Path("./GPR_3D_Engineering_Poster.pptx"))
