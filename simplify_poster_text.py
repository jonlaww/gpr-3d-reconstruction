#!/usr/bin/env python3
"""Plain-language rewrite of the sections reviewers flagged as too technical.
Numbers are unchanged; each card keeps its own formatting.
Usage: python simplify_poster_text.py IN.pptx OUT.pptx [CARD=size ...]"""
import copy
import json
import sys
from pathlib import Path

import pandas as pd
from PIL import Image
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
SIZES = {k: float(v) for k, v in (a.split("=") for a in sys.argv[3:])}
A = Path("poster_assets")
S = json.loads((A / "run_summary.json").read_text())
F = pd.read_csv(A / "feature_schedule.csv")
SW = pd.read_csv(A / "velocity_angle_sweep.csv")
EMU = 914400
pipe = F[F.Truth_match == "Pipe"].iloc[0]
void = F[F.Truth_match == "Void"].iloc[0]
w45 = SW.loc[SW.angle_deg.idxmax()]
n = int(SW.n_seeds.iloc[0])

TEXT = {
    "METHODOLOGY SUMMARY": [
        f"Input: {S['n_lines']} simulated radar scans along parallel lines {S['dy_m'] * 100:.0f} cm apart "
        "(the software also reads real GSSI .DZT files)",
        "Soil radar speed: estimated from the curved echo of the pipe, allowing for the pipe's angle and size "
        f"(dielectric constant {S['eps_r']:.1f} found vs 9.0 true)",
        f"Sharpening: lines are closer than the {S['nyquist_m'] * 100:.1f} cm limit, so the image is focused in full 3D",
        "Outlining: each target is the bright region at least half as strong as its own peak",
    ],
    "EXPERIMENTAL SETUP": [
        "Computer-simulated 350 MHz radar survey over damp soil (dielectric constant 9), with random noise added",
        "Buried targets: a 32 cm plastic pipe, top 0.95 m deep, crossing at 10°; an air pocket "
        "48 x 100 x 28 cm, top 1.35 m deep",
        "Air-pocket echo built from many small reflectors, so its edges look realistic",
        f"Angle test: 9 lines 1 m apart, pipe angle 0 to 45°, each case repeated {n} times with new noise",
    ],
    "MAIN FINDING": (
        "The software found both buried objects without being told the soil's radar speed. "
        f"Pipe: {pipe.Depth_m:.2f} m deep (true 0.95), {pipe.Height_m:.2f} m tall (true 0.32). "
        f"Air pocket: {void.Depth_m:.2f} m deep (true 1.35), {void.Width_m:.2f} m wide (true 0.48), "
        f"{void.Height_m:.2f} m tall (true 0.28). Heights assume we know what fills each object. "
        "Without the focusing step the pipe was missed. Focusing line by line was as accurate as full 3D "
        "for depth and height."
    ),
    "ENGINEERING IMPLICATIONS": (
        "A depth reading is only as good as the soil-speed estimate. A pipe that crosses the survey path at a "
        f"slant makes the soil look faster, so the pipe looks too deep: at {w45.angle_deg:.0f}° the simple "
        f"method was {w45.depth_err_naive_pct:.0f}\u00A0% too deep, ours about {abs(w45.depth_err_corrected_pct):.0f}\u00A0% "
        f"off (±{w45.depth_err_corrected_sd:.0f}\u00A0%). Height depends on what fills the object (air, water or "
        "plastic), which must be assumed in the field. The width of a pipe's bright spot shows radar sharpness, "
        "not pipe size."
    ),
    "KEY CONTRIBUTIONS": [
        "Chooses full 3D or line-by-line focusing automatically, from how close the survey lines are",
        "Estimates the soil's radar speed from the data, correcting for pipe angle and size",
        "Outlines each target where its echo is at least half its peak strength; depth is read at the first strong echo",
        "Measures height from the time between the top and bottom echoes; marks it \"unresolved\" if they overlap",
        "Every accuracy number is checked against the known answer of the simulation",
    ],
}
HEADINGS = {"VELOCITY VS PIPE CROSSING ANGLE": "DEPTH ERROR FOR ANGLED PIPES"}


def heading(sh):
    return sh.text_frame.paragraphs[0].text.strip() if sh.has_text_frame and sh.text_frame.paragraphs else ""


def set_body(sh, body):
    tf = sh.text_frame
    paras = list(tf.paragraphs)
    tmpl = paras[1]._p
    bullets = isinstance(body, list)
    for p in paras[1:]:
        p._p.getparent().remove(p._p)
    for item in (body if bullets else [body]):
        np_ = copy.deepcopy(tmpl)
        runs = np_.findall(qn("a:r"))
        for r in runs[1:]:
            np_.remove(r)
        runs[0].find(qn("a:t")).text = (f"•  {item}" if bullets else item)
        tf._txBody.append(np_)


def main():
    prs = Presentation(str(SRC))
    sl = prs.slides[0]
    vel_card = None
    for sh in list(sl.shapes):
        hd = heading(sh)
        if hd in TEXT:
            set_body(sh, TEXT[hd])
        if hd in SIZES:
            for p in sh.text_frame.paragraphs[1:]:
                for r in p.runs:
                    r.font.size = Pt(SIZES[hd])
        if hd in HEADINGS:
            r0 = sh.text_frame.paragraphs[0].runs
            r0[0].text = HEADINGS[hd]
            for r in r0[1:]:
                r.text = ""
            vel_card = sh
    # swap the velocity chart for the plain-language version (same position)
    pic = next(p for p in sl.shapes if p.shape_type == 13 and abs(p.top / EMU - (vel_card.top / EMU + 0.95)) < 0.6
               and abs(p.left / EMU - vel_card.left / EMU) < 1.0)
    box = (pic.left, pic.top, pic.width, pic.height)
    pic._element.getparent().remove(pic._element)
    img = A / "v1_slots" / "velocity_slot.png"
    vl, vt, vw, vh = (v / EMU for v in (vel_card.left, vel_card.top, vel_card.width, vel_card.height))
    im = Image.open(img)
    ar = im.width / im.height
    w, h = vw - 0.4, vh - 1.1
    pw, ph = (w, w / ar) if w / ar <= h else (h * ar, h)
    sl.shapes.add_picture(str(img), Inches(vl + 0.2 + (w - pw) / 2), Inches(vt + 0.95 + (h - ph) / 2),
                          Inches(pw), Inches(ph))
    prs.save(str(OUT))
    print("[OK]", OUT)


if __name__ == "__main__":
    main()
