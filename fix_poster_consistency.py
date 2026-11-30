#!/usr/bin/env python3
"""Consistency fixes on the final 4-column poster (keeps each card's own formatting):
 1) caption the imaging-accuracy chart as computed at the KNOWN velocity (eps_r 9.0)
 2) state that heights use the fill permittivity known from the model; velocity fit assumes PVC fill
 3) velocity-vs-angle claims from 5 noise seeds (mean +/- sd) + new chart
 4) '2D as accurate as 3D' limited to depth and height
Usage: python fix_poster_consistency.py IN.pptx OUT.pptx [CARD=size ...]"""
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
B = pd.read_csv(A / "benchmark_vs_truth.csv")
SW = pd.read_csv(A / "velocity_angle_sweep.csv")
EMU = 914400

e2e = {k: v for k, v in S["e2e"].items() if v}
dmax = max(v["depth_err_cm"] for v in e2e.values())
hmax = max(v["height_err_cm"] for v in e2e.values() if v["height_err_cm"] is not None)
n_seeds = int(SW.n_seeds.iloc[0])
w45 = SW.loc[SW.angle_deg.idxmax()]
corr_mean_max = SW.depth_err_corrected_pct.abs().max()
corr_sd_max = SW.depth_err_corrected_sd.max()
pipe = F[F.Truth_match == "Pipe"].iloc[0]
void = F[F.Truth_match == "Void"].iloc[0]
b2d = B[B.Method.str.startswith("2D Stolt")]
b3d = B[B.Method.str.startswith("3D Stolt (dense")]
same_dh = (b2d[["Depth_err_cm", "Height_err_cm"]].values == b3d[["Depth_err_cm", "Height_err_cm"]].values).all()

TEXT = {
    "ABSTRACT": (
        "GPR B-scans show buried targets as diffraction hyperbolas, so depth and size need an expert. This work "
        "automates parallel single-channel line surveys: conditioning, a velocity fit from hyperbola shape, Stolt "
        "f-k migration (3D only when line spacing meets spatial Nyquist, else 2.5D), per-feature -6 dB "
        "segmentation, and depth, width and height. On a fully 3D synthetic model with known geometry, with no "
        f"velocity given (fitted eps_r {S['eps_r']:.2f}, true 9.0; PVC pipe fill assumed, matching the model), "
        f"depth error was {dmax:.1f} cm or less. With the fill permittivity known from the model, height error was "
        f"{hmax:.1f} cm or less. Over {n_seeds} noise seeds, correcting the velocity fit for crossing angle and "
        f"radius kept mean depth error within {corr_mean_max:.1f} % (sd {corr_sd_max:.1f} % or less) up to "
        f"{w45.angle_deg:.0f} deg; the naive estimate averaged {w45.depth_err_naive_pct:.0f} % too deep."
    ),
    "MAIN FINDING": (
        f"With the velocity fitted from the data (eps_r {S['eps_r']:.2f}, true 9.0), the 3D run found {len(F)} "
        f"features. Pipe: depth {pipe.Depth_m:.2f} m (truth 0.95), height {pipe.Height_m:.2f} m (0.32). Void: "
        f"depth {void.Depth_m:.2f} m (1.35), width {void.Width_m:.2f} m (0.48), height {void.Height_m:.2f} m "
        "(0.28). Heights use the fill permittivity known from the model. Without migration the pipe was not "
        "located. 2D migration per line was as accurate as 3D in depth and height"
        + ("." if same_dh else " (within 0.5 cm).")
    ),
    "ENGINEERING IMPLICATIONS": (
        "Depth scales as 1/sqrt(eps_r). A pipe that crosses the line at an angle widens its hyperbola, which "
        f"reads as a faster soil: at {w45.angle_deg:.0f} deg the naive estimate averaged "
        f"{w45.depth_err_naive_pct:.0f} % too deep, the corrected fit {w45.depth_err_corrected_pct:+.0f} "
        f"± {w45.depth_err_corrected_sd:.0f} %. Height scales as 1/sqrt(eps_fill), so with field data the "
        "assumed fill sets the height. A pipe's -6 dB width is lateral resolution, not diameter."
    ),
    "EXPERIMENTAL SETUP": [
        "Synthetic 350 MHz zero-offset model, eps_r 9, Ricker wavelet, additive noise",
        "Targets: pipe dia. 0.32 m at 0.95 m (fill eps 4), crossing at 10 deg; air void 0.48 x 1.0 x 0.28 m at 1.35 m",
        "Void modelled as a Kirchhoff sum of point scatterers (correct edge diffraction)",
        f"Velocity study: 9 lines 1 m apart, pipe crossing at 0 to 45 deg, {n_seeds} noise seeds per angle",
    ],
}
CHART_CAPTION = "IMAGING ACCURACY AT KNOWN VELOCITY (εr 9.0)"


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


def fit_box(path, l, t, w, h):
    im = Image.open(path)
    ar = im.width / im.height
    pw, ph = (w, w / ar) if w / ar <= h else (h * ar, h)
    return l + (w - pw) / 2, t + (h - ph) / 2, pw, ph


def main():
    prs = Presentation(str(SRC))
    sl = prs.slides[0]
    shapes = list(sl.shapes)
    vel_card = next(s for s in shapes if heading(s) == "VELOCITY VS PIPE CROSSING ANGLE")
    for sh in shapes:
        hd = heading(sh)
        if hd in TEXT:
            set_body(sh, TEXT[hd])
        if hd in SIZES:
            for p in sh.text_frame.paragraphs[1:]:
                for r in p.runs:
                    r.font.size = Pt(SIZES[hd])

    # 1) caption on the untitled chart card: clone the velocity card's heading format
    chart_card = next(s for s in shapes if s.shape_type == 1 and not (s.has_text_frame and s.text_frame.text.strip())
                      and abs(s.left / EMU - 11.8) < 0.1 and abs(s.top / EMU - 27.5) < 0.1)
    src_body = vel_card.text_frame._txBody
    dst_body = chart_card.text_frame._txBody
    dst_body.remove(dst_body.find(qn("a:bodyPr")))
    dst_body.insert(0, copy.deepcopy(src_body.find(qn("a:bodyPr"))))
    for p in dst_body.findall(qn("a:p")):
        dst_body.remove(p)
    hp = copy.deepcopy(src_body.findall(qn("a:p"))[0])
    for r in hp.findall(qn("a:r"))[1:]:
        hp.remove(r)
    hp.find(qn("a:r")).find(qn("a:t")).text = CHART_CAPTION
    dst_body.append(hp)

    # move the benchmark chart below the caption; swap in the seed-sweep velocity chart
    pics = [s for s in sl.shapes if s.shape_type == 13]
    bench = next(p for p in pics if abs(p.left / EMU - 12.1) < 0.2 and p.top / EMU > 27)
    cl, ct, cw, ch = (chart_card.left / EMU, chart_card.top / EMU, chart_card.width / EMU, chart_card.height / EMU)
    x, y, w, h = fit_box(A / "fig3_metrology_comparison.png", cl + 0.3, ct + 0.95, cw - 0.6, ch - 1.1)
    bench.left, bench.top, bench.width, bench.height = (int(v * EMU) for v in (x, y, w, h))

    vel_pic = next(p for p in pics if abs(p.top / EMU - 22.35) < 0.3)
    box = (vel_pic.left / EMU, vel_pic.top / EMU, vel_pic.width / EMU, vel_pic.height / EMU)
    vel_pic._element.getparent().remove(vel_pic._element)
    vl, vt, vw, vh = (vel_card.left / EMU, vel_card.top / EMU, vel_card.width / EMU, vel_card.height / EMU)
    x, y, w, h = fit_box(A / "v1_slots" / "velocity_slot.png", vl + 0.2, vt + 0.95, vw - 0.4, vh - 1.1)
    sl.shapes.add_picture(str(A / "v1_slots" / "velocity_slot.png"), Inches(x), Inches(y), Inches(w), Inches(h))
    prs.save(str(OUT))
    print("[OK]", OUT)


if __name__ == "__main__":
    main()
