"""Figures sized for the slots of the first-revision (4-column) poster layout."""
import json, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
from skimage.measure import find_contours
import gpr_3d_pipeline as g

A = Path("poster_assets"); O = A / "v1_slots"; O.mkdir(exist_ok=True)
s = json.loads((A / "run_summary.json").read_text())
vol, x, y, t, f = g.generate_synthetic_series(dy=0.04)
res = g.run_chain(vol, x, y, t, f, s["eps_r"], "3d", 4.0)
df = res["df"]
for name, r in g.match_truth(df).items():  # same per-feature fill labelling as the demo run
    i = df.index[df.Feature_ID == r.Feature_ID][0]; fe = g.SYNTH_TRUTH[name]["fill_eps"]
    df.loc[i, "Height_m"] = round(float(r.Height_apparent_m * np.sqrt(s["eps_r"] / fe)), 3)

# 1) 3D model for the 14.3 x 8.1 slot (legend at right)
g.fig_xyz_model(res["masks"], df, x, res["y"], res["z"], y, O / "xyz_wide.png", figsize=(14.3, 8.1),
                fs=15, legend_right=True)

# 2) before / after panel for the 14.3 x 6.3 slot
jy = g._slice_index(df, res["y"]); z = res["z"]; zs = 2.2
jr = int(np.argmin(np.abs(y - res["y"][jy])))
with plt.rc_context({"font.size": 16}):
    fig, ax = plt.subplots(1, 2, figsize=(14.3, 6.3), dpi=150, sharey=True)
    rs = res["vc"][jr].T; rv = np.percentile(np.abs(rs), 99)
    ax[0].imshow(rs, extent=[x[0], x[-1], z[-1], z[0]], cmap="seismic", vmin=-rv, vmax=rv, aspect="auto")
    ax[0].set_title("A. Raw B-scan: hyperbolas", fontweight="bold")
    bg = res["mig"][jy].T; vm = np.percentile(np.abs(bg), 99)
    ax[1].imshow(bg, extent=[x[0], x[-1], z[-1], z[0]], cmap="gray", vmin=-vm, vmax=vm, aspect="auto")
    sl = np.zeros((len(z), len(x)))
    for m in res["masks"]:
        sl = np.maximum(sl, m[jy].T.astype(float))
    rgba = np.zeros((*sl.shape, 4), np.float32); rgba[..., :3] = g.GREEN_FILL; rgba[..., 3] = 0.45 * sl
    ax[1].imshow(rgba, extent=[x[0], x[-1], z[-1], z[0]], aspect="auto")
    for c in find_contours(sl, 0.5):
        ax[1].plot(np.interp(c[:, 1], np.arange(len(x)), x), np.interp(c[:, 0], np.arange(len(z)), z), color=g.GREEN_LINE, lw=2)
    for k, (_, r) in enumerate(df.iterrows()):
        m = res["masks"][k][jy]
        if not m.any():
            continue
        ii, kk = np.nonzero(m); cx = x[ii[np.argmin(kk)]]
        h = "n/r" if not np.isfinite(r.Height_m) else f"{r.Height_m:.2f}"
        ax[1].annotate("", xy=(cx, r.Depth_m), xytext=(cx, 0), arrowprops=dict(arrowstyle="<->", color=g.GREEN_LINE, lw=2))
        tx = min(max(cx, x[0] + 0.8), x[-1] - 0.8)
        ax[1].text(tx, r.Depth_m + 0.28, f"{r.Feature_ID}  d {r.Depth_m:.2f}\nW {r.Width_m:.2f}  H {h} m", va="top", ha="center",
                   fontsize=14, fontweight="bold", color="#0B2E13",
                   bbox=dict(boxstyle="round,pad=0.3", facecolor="#D7F9E9", edgecolor="#00C853", alpha=0.95))
    ax[1].set_title("B. After 3D Stolt: focused, -6 dB regions", fontweight="bold")
    for a_ in ax:
        a_.set_ylim(zs, 0); a_.set_xlabel("x (m)")
    ax[0].set_ylabel("Depth (m)")
    fig.tight_layout(); fig.savefig(O / "before_after.png", dpi=150); plt.close(fig)

# 3) velocity sweep for the 11.6 x 4.7 slot (mean +/- 1 sd over noise seeds)
sw = pd.read_csv(A / "velocity_angle_sweep.csv")
n = int(sw.n_seeds.iloc[0])
g.fig_velocity_sweep(sw, O / "velocity_slot.png", figsize=(11.6, 4.7), fs=16,
                     title=f"Simulated: 9 survey lines 1 m apart, plastic pipe 0.95 m deep. Dots = average of {n} runs, bars = spread",
                     labels=("simple method", "our method"),
                     xlabel="Pipe angle (0\u00B0 = pipe crosses the survey lines squarely)",
                     band_label="green band = within 3 %", ylabel="Depth error (%, + = too deep)")
print("ok", sorted(p.name for p in O.iterdir()))
