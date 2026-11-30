#!/usr/bin/env python3
"""poster_icons.py - draws the six scan-pipeline pictograph icons (transparent PNGs)."""
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle, Circle, FancyArrowPatch, FancyBboxPatch  # noqa: E402

PURPLE, GOLD, GREEN, INK, SOIL = "#4F2D7F", "#E0A100", "#00C853", "#263238", "#C8A27A"


def _canvas():
    fig = plt.figure(figsize=(3, 3), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")
    return fig, ax


def _arrow(ax, p0, p1, color=INK, lw=4, ms=28):
    ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=ms, lw=lw, color=color))


def icon_scan(ax):
    ax.add_patch(Polygon([(0.5, 1.5), (7.5, 1.5), (9.5, 5.0), (2.5, 5.0)], color=SOIL, alpha=0.55))
    for t in np.linspace(0.12, 0.88, 5):  # parallel survey lines
        ax.plot([0.5 + 2 * t, 7.5 + 2 * t], [1.5 + 3.5 * t] * 2, color="#6D4C1F", lw=2.5)
    ax.add_patch(FancyBboxPatch((3.0, 5.2), 3.4, 1.9, boxstyle="round,pad=0.15", color=PURPLE))
    ax.add_patch(Rectangle((3.4, 4.75), 2.6, 0.5, color=GOLD))  # antenna
    for cx in (3.4, 6.0):
        ax.add_patch(Circle((cx, 4.75), 0.45, color=INK))
    ax.plot([6.2, 7.6], [7.0, 8.6], color=INK, lw=4)  # handle
    _arrow(ax, (6.9, 3.4), (9.3, 3.4), color=PURPLE)


def icon_record(ax):
    x = np.linspace(-1, 1, 60)
    for k, (ox, oy) in enumerate([(2.2, 1.0), (1.3, 2.0), (0.4, 3.0)]):
        ax.add_patch(Rectangle((ox, oy), 6.6, 5.4, facecolor="white", edgecolor=INK, lw=2.5, zorder=2 * k))
        ax.plot(ox + 3.3 + 2.8 * x, oy + 3.6 - 2.2 * (np.sqrt(0.08 + x**2) - np.sqrt(0.08)),
                color="#D32F2F" if k == 2 else "#9E9E9E", lw=4, zorder=2 * k + 1)


def icon_clean(ax):
    t = np.linspace(0, 1, 300)
    pulse = np.exp(-((t - 0.5) / 0.05) ** 2) * np.cos(2 * np.pi * 9 * (t - 0.5))
    rng = np.random.default_rng(1)
    noisy = pulse + 0.8 * np.sin(2 * np.pi * 1.2 * t) + 0.18 * rng.normal(size=t.size)
    ax.plot(0.8 + 3.4 * t, 5 + 1.4 * noisy, color="#9E9E9E", lw=2)
    ax.plot(5.8 + 3.4 * t, 5 + 2.0 * pulse, color=PURPLE, lw=3)
    _arrow(ax, (4.3, 5), (5.6, 5), color=GOLD, lw=5)
    ax.text(2.5, 1.6, "raw", ha="center", fontsize=20, color=INK)
    ax.text(7.5, 1.6, "clean", ha="center", fontsize=20, color=INK)


def icon_focus(ax):
    x = np.linspace(-1, 1, 80)
    ax.plot(5 + 4.2 * x, 8.0 - 3.6 * (np.sqrt(0.06 + x**2) - np.sqrt(0.06)), color="#9E9E9E", lw=4)
    for xs in (-0.85, -0.45, 0.45, 0.85):
        y0 = 8.0 - 3.6 * (np.sqrt(0.06 + xs**2) - np.sqrt(0.06))
        _arrow(ax, (5 + 4.2 * xs, y0 - 0.2), (5 + 0.6 * np.sign(xs) * 0.6, 3.3), color=GOLD, lw=3, ms=22)
    ax.add_patch(Circle((5, 2.7), 0.75, color=GREEN))


def icon_segment(ax):
    ax.add_patch(Rectangle((0.8, 1.2), 8.4, 7.6, facecolor="#37474F", edgecolor=INK, lw=2))
    yy, xx = np.mgrid[0:1:120j, 0:1:120j]
    blob = np.exp(-(((xx - 0.5) / 0.22) ** 2 + ((yy - 0.45) / 0.12) ** 2))
    ax.imshow(blob, extent=[0.8, 9.2, 1.2, 8.8], cmap="gray", origin="lower", zorder=1)
    th = np.linspace(0, 2 * np.pi, 100)
    ax.fill(5 + 2.6 * np.cos(th), 4.6 + 1.25 * np.sin(th), color=GREEN, alpha=0.45, zorder=2)
    ax.plot(5 + 2.6 * np.cos(th), 4.6 + 1.25 * np.sin(th), color="#00E676", lw=4, zorder=3)
    ax.text(5, 7.2, "-6 dB", ha="center", fontsize=24, color="white", fontweight="bold", zorder=4)


def icon_measure(ax):
    ax.plot([0.5, 9.5], [8.6, 8.6], color="#6D4C1F", lw=4)  # surface
    ax.add_patch(Rectangle((3.4, 2.6), 4.0, 2.4, facecolor=GREEN, alpha=0.5, edgecolor="#00A846", lw=3))
    _arrow(ax, (2.4, 8.5), (2.4, 5.1), lw=3, ms=22)
    _arrow(ax, (2.4, 5.1), (2.4, 8.5), lw=3, ms=22)
    ax.text(0.7, 6.4, "d", fontsize=30, fontweight="bold", color=INK)
    _arrow(ax, (3.4, 1.8), (7.4, 1.8), lw=3, ms=22)
    _arrow(ax, (7.4, 1.8), (3.4, 1.8), lw=3, ms=22)
    ax.text(5.4, 0.3, "W", fontsize=30, fontweight="bold", color=INK, ha="center")
    _arrow(ax, (8.2, 2.6), (8.2, 5.0), lw=3, ms=22)
    _arrow(ax, (8.2, 5.0), (8.2, 2.6), lw=3, ms=22)
    ax.text(8.55, 3.3, "H", fontsize=30, fontweight="bold", color=INK)


ICONS = [("scan", icon_scan), ("record", icon_record), ("clean", icon_clean),
         ("focus", icon_focus), ("segment", icon_segment), ("measure", icon_measure)]


def make_icons(out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, fn in ICONS:
        fig, ax = _canvas()
        fn(ax)
        p = out_dir / f"icon_{name}.png"
        fig.savefig(p, transparent=True)
        plt.close(fig)
        paths.append(p)
    return paths


if __name__ == "__main__":
    make_icons(Path("./poster_assets/icons"))
