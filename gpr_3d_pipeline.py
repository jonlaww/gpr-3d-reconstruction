#!/usr/bin/env python3
"""
gpr_3d_pipeline.py  (reviewed revision)

Parallel B-scan series (.DZT) -> conditioning -> Stolt f-k migration -> per-feature
-6 dB segmentation -> depth / width / height metrology -> poster figures + CSV + JSON.

Governing relations
  * Exploding-reflector Stolt map:  omega = (v/2) * sqrt(kx^2 + ky^2 + kz^2),  z = (v/2) t
    Valid for zero-offset (monostatic) data, constant host velocity, straight rays.
  * Spatial Nyquist for migration (90 deg dip): dx, dy <= v / (4 f_max)
    f_max taken as 1.5 f_c (Ricker-like antenna spectrum is ~-4 dB there).
    If the line spacing violates this, a 3D migration across lines is aliased, so the
    pipeline switches to "2.5D": 2D Stolt per line, then envelope interpolation across y.
  * Vertical resolution ~ v / (4 f_c). Top/bottom separations below this are reported
    as unresolved (NaN), not guessed.
  * Height inside the target uses the fill velocity, not the host velocity:
    H = dz_apparent * sqrt(eps_host / eps_fill). eps_fill is an ASSUMPTION
    (air void = 1, PVC/dry fill ~ 3-4, water ~ 81) and must be stated with the result.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patches as mpatches  # noqa: E402
from scipy.ndimage import uniform_filter1d, gaussian_filter, label as nd_label  # noqa: E402
from scipy.interpolate import interp1d  # noqa: E402
from scipy.signal import hilbert, find_peaks  # noqa: E402
from skimage.measure import find_contours  # noqa: E402

try:
    import readgssi.readgssi as rg

    HAS_READGSSI = True
except ImportError:
    HAS_READGSSI = False

C0 = 2.99792458e8

# Ground truth of the synthetic model (used only for the demo benchmark).
SYNTH_TRUTH = {
    "Pipe": dict(depth=0.95, width=0.32, height=0.32, fill_eps=4.0, x0=1.15, slope=0.18, r=0.16),
    "Void": dict(depth=1.35, width=0.48, height=0.28, fill_eps=1.0, xc=2.85, yc=1.60, length=1.00),
}


# ---------------------------------------------------------------------------
# 1. Ingestion
# ---------------------------------------------------------------------------
def load_dzt_series(dzt_dir: Path, line_spacing_m: float, line_length_m: float | None = None,
                    zigzag: bool = False, channel: int = 0):
    """Load parallel .DZT B-scans into V(Ny, Nx, Nt) on a common metric inline grid."""
    if not HAS_READGSSI:
        raise ImportError("Install readgssi (`pip install readgssi`) to read .DZT files.")
    files = sorted({*dzt_dir.glob("*.DZT"), *dzt_dir.glob("*.dzt")})
    if not files:
        raise FileNotFoundError(f"No .DZT files in {dzt_dir}. Use --demo for the synthetic run.")

    profiles, lengths, ranges, freqs = [], [], [], []
    for f in files:
        hdr, arrs, _ = rg.readgssi(infile=str(f), verbose=False)
        arr = np.asarray(arrs[channel], dtype=np.float32)  # (Nt, Ntraces)
        # DZT traces can carry mark/flag words in the first samples; neutralise them.
        arr[:2, :] = arr[2, :]
        spm = float(hdr.get("rhf_spm") or 0.0)
        if spm > 0:
            length = arr.shape[1] / spm
        elif line_length_m:
            length = line_length_m
        else:
            raise ValueError(f"{f.name}: no scans-per-metre in header; pass --line_length_m.")
        af = hdr.get("antfreq")
        freqs.append(float(af[channel] if isinstance(af, (list, tuple)) else af or 350.0))
        ranges.append(float(hdr["rhf_range"]))
        profiles.append(arr)
        lengths.append(length)

    if zigzag:  # bidirectional acquisition: reverse every other line
        profiles = [p[:, ::-1] if k % 2 else p for k, p in enumerate(profiles)]
    if np.ptp(ranges) > 0.01 * max(ranges):
        print(f"[WARN] Time windows differ across files: {ranges} ns. Using the first.")

    nt = min(p.shape[0] for p in profiles)
    common_len = min(lengths)
    dx = min(l / p.shape[1] for l, p in zip(lengths, profiles))
    nx = int(np.floor(common_len / dx)) + 1
    x_axis = np.arange(nx) * dx
    vol = np.zeros((len(profiles), nx, nt), dtype=np.float32)
    for j, (p, l) in enumerate(zip(profiles, lengths)):
        xj = np.linspace(0.0, l, p.shape[1])
        vol[j] = interp1d(xj, p[:nt], axis=1, bounds_error=False, fill_value=0.0)(x_axis).T
    y_axis = np.arange(len(profiles)) * line_spacing_m
    t_axis = np.linspace(0.0, ranges[0] * 1e-9, nt)
    return vol, x_axis, y_axis, t_axis, freqs[0]


def inspect_dzt(dzt_dir: Path):
    """Print the header fields this pipeline relies on, one line per file."""
    if not HAS_READGSSI:
        raise ImportError("pip install readgssi")
    files = sorted({*dzt_dir.glob("*.DZT"), *dzt_dir.glob("*.dzt")})
    print(f"{'file':<16}{'samples':>8}{'traces':>8}{'range ns':>10}{'scans/m':>9}{'length m':>10}{'ant':>12}")
    for f in files:
        hdr, arrs, _ = rg.readgssi(infile=str(f), verbose=False)
        a = np.asarray(arrs[0])
        spm = float(hdr.get("rhf_spm") or 0)
        af = hdr.get("antfreq")
        af = af[0] if isinstance(af, (list, tuple)) else af
        print(f"{f.name:<16}{a.shape[0]:>8}{a.shape[1]:>8}{float(hdr['rhf_range']):>10.1f}{spm:>9.1f}"
              f"{(a.shape[1] / spm if spm else float('nan')):>10.2f}{str(af):>12}")


def generate_synthetic_series(dy: float = 0.04, y_len: float = 3.0, nx: int = 200, x_len: float = 4.0,
                              nt: int = 256, t_max: float = 55e-9, eps_r: float = 9.0,
                              freq_mhz: float = 350.0, noise: float = 0.045, seed: int = 42):
    """Fully 3D zero-offset synthetic: diagonal cylindrical pipe + rectangular air void.

    Ray range is the true 3D distance from each antenna position to the target surface,
    so cross-line diffraction hyperboloids exist (the original version used x-only
    distance, i.e. every line was an independent 2D model and 3D migration had nothing
    to focus in y).
    """
    v = C0 / np.sqrt(eps_r)
    x = np.linspace(0.0, x_len, nx)
    ny = int(round(y_len / dy)) + 1
    y = np.linspace(0.0, y_len, ny)
    t = np.linspace(0.0, t_max, nt)
    fc = freq_mhz * 1e6
    t_gw = 3.5e-9
    X, Y = np.meshgrid(x, y)  # (ny, nx)

    def ricker(t_delay):
        tau = t[None, None, :] - np.asarray(t_delay, dtype=float)[..., None]
        a = (np.pi * fc * tau) ** 2
        return (1.0 - 2.0 * a) * np.exp(-a)

    vol = np.broadcast_to(1.4 * ricker(np.full((1, 1), t_gw)) + 0.25 * ricker(np.full((1, 1), 9e-9)),
                          (ny, nx, nt)).copy()

    p = SYNTH_TRUTH["Pipe"]
    zc = p["depth"] + p["r"]
    d_h = np.abs((X - p["x0"]) - p["slope"] * Y) / np.hypot(1.0, p["slope"])  # perpendicular to axis
    R = np.hypot(d_h, zc) - p["r"]
    obl = zc / (R + p["r"])
    amp = (0.95 * np.exp(-1.6 * R) * obl**2)[..., None]
    t_top = t_gw + 2.0 * R / v
    t_bot = t_top + 2.0 * (2.0 * p["r"]) / (C0 / np.sqrt(p["fill_eps"]))
    vol += amp * ricker(t_top) - 0.65 * amp * ricker(t_bot)

    # Void: finite flat faces -> Kirchhoff sum of point scatterers (spacing < lambda/4),
    # done in the frequency domain. Gives correct specular response plus weak edge
    # diffractions (a closed-form "nearest point on face" model makes edges as bright as
    # the face, which migration then images as bright rims).
    q = SYNTH_TRUTH["Void"]
    ds = 0.025
    px = np.arange(q["xc"] - q["width"] / 2 + ds / 2, q["xc"] + q["width"] / 2, ds)
    py = np.arange(q["yc"] - q["length"] / 2 + ds / 2, q["yc"] + q["length"] / 2, ds)
    PX, PY = [a.ravel() for a in np.meshgrid(px, py)]
    dt = t[1] - t[0]
    f = np.fft.rfftfreq(nt, dt)
    band = np.flatnonzero(f < 3.0 * fc)
    fb = f[band]
    S = np.fft.rfft(ricker(np.zeros((1, 1)))[0, 0])[band]  # zero-delay Ricker spectrum
    acc = np.zeros((ny * nx, band.size), dtype=np.complex128)
    Xf, Yf = X.ravel(), Y.ravel()
    for k in range(0, PX.size, 8):
        Rk = np.sqrt((Xf[:, None] - PX[None, k:k + 8]) ** 2 + (Yf[:, None] - PY[None, k:k + 8]) ** 2
                     + q["depth"] ** 2)  # (ntr, nb)
        wgt = (q["depth"] / Rk) / Rk * np.exp(-1.4 * Rk) * ds * ds
        tau = 2.0 * Rk / v
        acc += np.einsum("tp,tpf->tf", wgt, np.exp(-2j * np.pi * fb[None, None, :] * tau[:, :, None]))
    acc *= 1j * fb / fc  # Kirchhoff d/dt factor restores the wavelet shape after the area integral
    top = acc * S[None, :] * np.exp(-2j * np.pi * fb * t_gw)[None, :]
    bot = top * np.exp(-2j * np.pi * fb * 2.0 * q["height"] / (C0 / np.sqrt(q["fill_eps"])))[None, :]
    spec = np.zeros((ny * nx, f.size), dtype=np.complex128)
    spec[:, band] = top - (0.80 / 1.05) * bot
    tr = np.fft.irfft(spec, n=nt, axis=-1).reshape(ny, nx, nt)
    ic = np.argmin((Xf - q["xc"]) ** 2 + (Yf - q["yc"]) ** 2)
    tr *= 1.05 * np.exp(-1.4 * q["depth"]) / (np.abs(np.fft.irfft(top[ic], n=nt)).max() + 1e-30)
    vol += tr

    vol += np.random.default_rng(seed).normal(0.0, noise, size=vol.shape)
    return vol.astype(np.float32), x, y, t, freq_mhz


# ---------------------------------------------------------------------------
# 2. Conditioning
# ---------------------------------------------------------------------------
def preprocess_volume(vol: np.ndarray, t_axis: np.ndarray):
    """Time-zero (direct-wave envelope peak = surface), dewow, mean-trace removal, t-power gain."""
    nt = vol.shape[-1]
    dt = float(t_axis[1] - t_axis[0])
    mean_env = np.abs(hilbert(vol.mean(axis=(0, 1))))
    t0 = int(np.argmax(mean_env[: nt // 4]))
    out = np.roll(vol, -t0, axis=-1)
    if t0 > 0:  # original code zeroed the WHOLE volume when t0 == 0 (slice [-0:])
        out[:, :, nt - t0:] = 0.0
    t_shift = np.arange(nt) * dt

    win = max(5, int(round(1.0 / (150e6 * dt))))  # ~150 MHz high-pass boxcar
    out = out - uniform_filter1d(out, size=win, axis=-1, mode="nearest")
    out = out - np.median(out, axis=(0, 1), keepdims=True)  # strip flat layers / airwave
    tn = t_shift / (t_shift[-1] + 1e-12)
    out = out * (1.0 + 3.5 * tn**1.35)[None, None, :]
    return out.astype(np.float32), t_shift, t0


# ---------------------------------------------------------------------------
# 3. Stolt migration (vectorised, padded)
# ---------------------------------------------------------------------------
def stolt_migrate(vol: np.ndarray, dx: float, dy: float, dt: float, v: float, pad_frac: float = 0.25):
    """Constant-velocity Stolt migration of V(Ny, Nx, Nt) -> M(Ny, Nx, Nz); Ny == 1 gives 2D."""
    ny, nx, nt = vol.shape
    nyp = ny + (int(np.ceil(pad_frac * ny)) if ny > 1 else 0)
    nxp = nx + int(np.ceil(pad_frac * nx))
    ntp = int(2 ** np.ceil(np.log2(2 * nt)))  # 2x time padding -> finer omega grid for interpolation
    F = np.fft.rfftn(vol, s=(nyp, nxp, ntp), axes=(0, 1, 2)).astype(np.complex64)
    ky = 2 * np.pi * np.fft.fftfreq(nyp, d=dy)
    kx = 2 * np.pi * np.fft.fftfreq(nxp, d=dx)
    w = 2 * np.pi * np.fft.rfftfreq(ntp, d=dt)
    vh = 0.5 * v
    kz = 2 * np.pi * np.fft.rfftfreq(ntp, d=vh * dt)
    dw = w[1] - w[0]
    nw = len(w)
    out = np.zeros_like(F)
    for j in range(nyp):
        kk = np.sqrt(kx[:, None] ** 2 + ky[j] ** 2 + kz[None, :] ** 2)
        pos = vh * kk / dw
        valid = pos < nw - 1
        i0 = np.clip(np.floor(pos).astype(np.int64), 0, nw - 2)
        fr = (pos - i0).astype(np.float32)
        a = np.take_along_axis(F[j], i0, axis=1)
        b = np.take_along_axis(F[j], i0 + 1, axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            jac = np.where(kk > 0, kz[None, :] / kk, 0.0).astype(np.float32)
        out[j] = np.where(valid, ((1 - fr) * a + fr * b) * jac, 0)
    mig = np.fft.irfftn(out, s=(nyp, nxp, ntp), axes=(0, 1, 2))[:ny, :nx, :nt]
    z = vh * dt * np.arange(nt)
    return mig.astype(np.float32), z


def envelope(vol: np.ndarray, z: np.ndarray, min_depth: float):
    env = np.abs(hilbert(vol, axis=-1)).astype(np.float32)
    env = gaussian_filter(env, sigma=(0.8 if vol.shape[0] > 1 else 0, 0.8, 1.0))
    ref = env[:, :, z >= min_depth].max()
    return env / (ref + 1e-12)


def migrate_2p5d(vol, dx, dt, v, y_axis, dy_fine, min_depth, strike_slope=0.0):
    """2D Stolt per line, envelope per line, then interpolation of envelopes across y.

    strike_slope = dx/dy of the dominant linear target (from the velocity fit). If non-zero,
    each in-between position blends the two neighbouring lines after shifting them along that
    direction, so a diagonal pipe stays continuous instead of appearing as two half-amplitude
    ghosts. This ASSUMES targets between lines follow the fitted direction.
    """
    from scipy.ndimage import shift as nd_shift
    mig = np.concatenate([stolt_migrate(vol[j:j + 1], dx, 1.0, dt, v)[0] for j in range(vol.shape[0])])
    z = 0.5 * v * dt * np.arange(vol.shape[-1])
    env = np.concatenate([envelope(mig[j:j + 1], z, min_depth) for j in range(vol.shape[0])])
    env /= env[:, :, z >= min_depth].max()
    y_fine = np.arange(y_axis[0], y_axis[-1] + 1e-9, dy_fine)
    if abs(strike_slope) < 1e-6:
        env_f = interp1d(y_axis, env, axis=0, kind="linear")(y_fine).astype(np.float32)
        mig_f = interp1d(y_axis, mig, axis=0, kind="linear")(y_fine).astype(np.float32)
        return mig_f, env_f, z, y_fine
    env_f = np.zeros((len(y_fine), *env.shape[1:]), dtype=np.float32)
    mig_f = np.zeros_like(env_f)
    for k, yy in enumerate(y_fine):
        j = min(int(np.searchsorted(y_axis, yy, side="right") - 1), len(y_axis) - 2)
        dyl = y_axis[j + 1] - y_axis[j]
        w = (yy - y_axis[j]) / dyl
        s0 = strike_slope * w * dyl / dx            # shift line j forward along strike (pixels)
        s1 = -strike_slope * (1 - w) * dyl / dx     # shift line j+1 backward
        env_f[k] = (1 - w) * nd_shift(env[j], (s0, 0), order=1, mode="constant") + \
            w * nd_shift(env[j + 1], (s1, 0), order=1, mode="constant")
        mig_f[k] = (1 - w) * nd_shift(mig[j], (s0, 0), order=1, mode="constant") + \
            w * nd_shift(mig[j + 1], (s1, 0), order=1, mode="constant")
    return mig_f, env_f, z, y_fine


def estimate_eps_by_focusing(vol, dx, dt, min_depth=0.25, eps_grid=np.arange(4.0, 20.01, 0.5)):
    """Velocity by migration focusing: maximise varimax sum(E^4)/sum(E^2)^2 of the 2D-migrated
    envelope on the most energetic lines. Replaces the unimplemented 'hyperbola-curvature
    calibration' claim of the original poster text."""
    energy = (vol[:, :, vol.shape[-1] // 8:] ** 2).sum(axis=(1, 2))
    lines = np.argsort(energy)[-min(3, len(energy)):]
    scores = []
    for eps in eps_grid:
        v = C0 / np.sqrt(eps)
        s = []
        for j in lines:
            m, z = stolt_migrate(vol[j:j + 1], dx, 1.0, dt, v)
            e = np.abs(hilbert(m, axis=-1))[:, :, z >= min_depth]
            s.append((e**4).sum() / ((e**2).sum() ** 2 + 1e-30) * e.size)
        scores.append(float(np.mean(s)))
    best = float(eps_grid[int(np.argmax(scores))])
    return best, eps_grid, np.array(scores)


def detect_zigzag(vc: np.ndarray, t_skip_frac: float = 0.12):
    """Guess bidirectional acquisition: compare the envelope correlation of each adjacent line
    pair as recorded vs with the second line reversed. Returns (zigzag?, vote fraction)."""
    ny, nx, nt = vc.shape
    if ny < 3:
        return False, 0.0
    e = np.abs(hilbert(vc, axis=-1))[:, :, int(t_skip_frac * nt):]
    e = gaussian_filter(e, sigma=(0, 2, 2))
    e -= e.mean(axis=(1, 2), keepdims=True)
    votes = []
    for j in range(ny - 1):
        a, b = e[j], e[j + 1]
        same = float((a * b).sum())
        flip = float((a * b[::-1]).sum())
        votes.append(flip > same)
    frac = float(np.mean(votes))
    return frac > 0.5, frac


def fit_velocity_hyperbola(vc, x, y, t, min_depth=0.25, eps_ref=9.0, aperture=2.5,
                           eps_grid=np.arange(3.0, 30.01, 0.25), r_grid=np.arange(0.0, 0.501, 0.02),
                           min_rel=0.3):
    """Velocity from diffraction-hyperbola shape, corrected for pipe radius and crossing angle.

    Cylinder of radius r, top depth z0, crossing the survey line so that the horizontal
    distance to its axis is d_h = |x - x0| / sqrt(1 + s^2)  (s = dx_apex/dy across lines):
        t(x) = t0 + (2/v) * ( sqrt(d_h^2 + (z0 + r)^2) - (z0 + r) ),   z0 = v t0 / 2
    Ignoring s makes the hyperbola look flatter (v_apparent = v sqrt(1+s^2), so eps too low);
    ignoring r does the same near the apex. Grid search over (eps, r), envelope stacked along
    the predicted curve, summed over the lines that see the target.
    """
    dx, dt = float(x[1] - x[0]), float(t[1] - t[0])
    v_ref = C0 / np.sqrt(eps_ref)
    env = gaussian_filter(np.abs(hilbert(vc, axis=-1)), sigma=(0, 1, 1)).astype(np.float32)
    nt = env.shape[-1]

    # 1) apex per line, from a 2D migration at a reference velocity (apex time is ~v-invariant)
    ap = []
    for j in range(len(y)):
        m, z = stolt_migrate(vc[j:j + 1], dx, 1.0, dt, v_ref)
        e = np.abs(hilbert(m, axis=-1))[0]
        e[:, z < min_depth] = 0
        ix, iz = np.unravel_index(int(np.argmax(e)), e.shape)
        ap.append((ix, iz, float(e[ix, iz])))
    amp = np.array([a[2] for a in ap])
    use = amp >= min_rel * amp.max()
    x0 = np.array([x[a[0]] for a in ap])
    i0 = np.array([a[1] for a in ap])  # apex sample index (time)

    # 2) crossing slope from apex x vs line y (one outlier-rejection pass)
    s = 0.0
    if use.sum() >= 3:
        k = np.flatnonzero(use)
        p = np.polyfit(y[k], x0[k], 1)
        res = np.abs(x0[k] - np.polyval(p, y[k]))
        keep = k[res <= max(0.3, 2 * np.median(res))]
        if keep.size >= 3:
            p = np.polyfit(y[keep], x0[keep], 1)
            use = np.zeros_like(use)
            use[keep] = True
        s = float(p[0])

    if use.sum() > 12:  # dense surveys: an even subset of the target lines is enough
        k = np.flatnonzero(use)
        use = np.zeros_like(use)
        use[k[np.linspace(0, k.size - 1, 12).round().astype(int)]] = True

    def score_grid(slope, r_vals):
        f = 1.0 / np.sqrt(1.0 + slope**2)
        S = np.zeros((len(eps_grid), len(r_vals)))
        for j in np.flatnonzero(use):
            sel = np.flatnonzero((np.abs(x - x0[j]) <= aperture) & (np.abs(x - x0[j]) >= 0.15))
            if sel.size < 10:
                continue
            ej = env[j, sel, :]
            win = slice(max(0, i0[j] - 5), nt)
            ej = ej / (ej[:, win].max(axis=1, keepdims=True) + 1e-12)  # per-trace: timing, not amplitude
            dh = np.abs(x[sel] - x0[j]) * f
            for a, eps in enumerate(eps_grid):
                v = C0 / np.sqrt(eps)
                best = np.full(len(r_vals), -np.inf)
                for sh in (-2, -1, 0, 1, 2):  # refine apex time
                    t0 = (i0[j] + sh) * dt
                    zc = 0.5 * v * t0 + r_vals[:, None]  # (nr, 1)
                    tt = t0 + 2.0 / v * (np.sqrt(dh[None, :] ** 2 + zc**2) - zc)
                    q = tt / dt
                    qi = np.clip(np.floor(q).astype(int), 0, nt - 2)
                    fr = q - qi
                    rows = np.arange(sel.size)[None, :]
                    val = (1 - fr) * ej[rows, qi] + fr * ej[rows, qi + 1]
                    val[q >= nt - 1] = 0
                    best = np.maximum(best, val.mean(axis=1))
                S[a] += best
        return S

    S = score_grid(s, r_grid)
    eps_of_r = eps_grid[np.argmax(S, axis=0)]  # ridge: best eps for each assumed radius

    # 3) radius from the top-to-bottom echo delay at the apex: r = c * dt_echo / (4 sqrt(eps_fill))
    #    (depends on the fill only, not on the host velocity)
    j = int(np.flatnonzero(use)[np.argmax(amp[use])])
    col = env[j, ap[j][0], :]
    pk, _ = find_peaks(col[i0[j] - 3:], height=0.25 * col[i0[j]], prominence=0.08 * col[i0[j]])
    pk = pk + i0[j] - 3
    after = pk[pk > i0[j] + 1]
    dt_echo = float((after[0] - i0[j]) * dt) if after.size else np.nan

    def eps_for_fill(fill_eps):
        if not np.isfinite(dt_echo):
            return float(eps_of_r[0]), 0.0
        r = C0 * dt_echo / (4.0 * np.sqrt(fill_eps))
        return float(np.interp(r, r_grid, eps_of_r)), float(r)

    S0 = score_grid(0.0, np.array([0.0]))  # naive: point diffractor, line normal to the target
    return dict(slope=s, crossing_deg=float(np.degrees(np.arctan(abs(s)))),
                eps_naive=float(eps_grid[int(np.argmax(S0[:, 0]))]),
                eps_point=float(eps_of_r[0]), dt_echo_ns=dt_echo * 1e9,
                eps_air_fill=eps_for_fill(1.0), eps_pvc_fill=eps_for_fill(4.0),
                eps_water_fill=eps_for_fill(81.0),
                ridge=list(zip(r_grid.round(2).tolist(), eps_of_r.tolist())),
                n_lines=int(use.sum()), lines_used=np.flatnonzero(use).tolist(), eps_for_fill=eps_for_fill)


# ---------------------------------------------------------------------------
# 4. Segmentation & metrology
# ---------------------------------------------------------------------------
def segment_and_measure(env, x, y, z, eps_host, fill_eps=1.0, seed_rel=0.30, min_depth=0.25,
                        min_voxels=40, res_v=None):
    """Seed components at seed_rel of global max; refine each at -6 dB of its OWN peak.

    Depth  = z of envelope peak (standard apex pick, zero-phase wavelet).
    Width  = -6 dB full width along the minor principal axis of the top-reflection footprint
             (handles diagonal/linear targets; the original bbox width included the pipe's
             x-drift across all lines).
    Height = top-to-bottom envelope-peak separation at the apex column, converted with the
             assumed fill permittivity. NaN when the two reflections are not resolved.
    """
    dx = float(x[1] - x[0])
    dy = float(y[1] - y[0]) if len(y) > 1 else dx
    dz = float(z[1] - z[0])
    zmask = z >= min_depth
    seed = (env >= seed_rel) & zmask[None, None, :]
    lab, n = nd_label(seed)
    cands = []
    for k in range(1, n + 1):
        idx = np.flatnonzero(lab == k)
        if idx.size < min_voxels:
            continue
        pk = idx[np.argmax(env.ravel()[idx])]
        cands.append((env.ravel()[pk], np.unravel_index(pk, env.shape)))
    cands.sort(key=lambda c: -c[0])

    feats, masks = [], []
    for peak, (jy, ix, iz) in cands:
        if any(m2d[jy, ix] and abs(z[iz] - f["Depth_m"]) < 0.6 for f, (_, m2d) in zip(feats, masks)):
            continue  # bottom reflection / sidelobe of an already accepted feature
        # depth = FIRST strong echo in the column (top of target), not the strongest one: under-focused
        # oblique targets can make the bottom echo the maximum
        col0 = env[jy, ix]
        pk0, _ = find_peaks(col0, height=0.5 * peak, prominence=0.08 * peak)
        earlier = pk0[(pk0 < iz) & (z[pk0] >= max(min_depth, z[iz] - 0.5))]
        if earlier.size:
            iz = int(earlier[0])
            peak = float(col0[iz])
        reg_lab, _ = nd_label((env >= 0.5 * peak) & zmask[None, None, :])
        m3d = reg_lab == reg_lab[jy, ix, iz]
        slab = env[:, :, max(0, iz - 2): iz + 3].max(axis=-1)
        fl, _ = nd_label(slab >= 0.5 * peak)
        m2d = fl == fl[jy, ix]
        jj, ii = np.nonzero(m2d)
        pts = np.c_[x[ii], y[jj]]
        if len(np.unique(jj)) > 1 and len(np.unique(ii)) > 1:
            c = pts - pts.mean(0)
            _, vec = np.linalg.eigh(c.T @ c)
            proj_minor, proj_major = c @ vec[:, 0], c @ vec[:, 1]
            width = np.ptp(proj_minor) + dx
            length = np.ptp(proj_major) + dy
        else:
            width = np.ptp(pts[:, 0]) + dx
            length = np.ptp(pts[:, 1]) + dy
        col = env[jy, ix]
        lo, hi = max(0, iz - int(0.1 / dz)), min(len(z), iz + int(0.6 / dz))
        pks, _ = find_peaks(col[lo:hi], height=0.25 * peak, prominence=0.08 * peak)
        pks = pks + lo
        after = pks[pks > iz + 1]
        dz_app = float(z[after[0]] - z[iz]) if after.size else np.nan
        if res_v is not None and dz_app < res_v:
            dz_app = np.nan
        h = dz_app * np.sqrt(eps_host / fill_eps)  # v_fill/v_host
        feats.append({
            "Depth_m": round(float(z[iz]), 3),
            "Width_m": round(float(width), 3),
            "Length_m": round(float(length), 3),
            "Height_apparent_m": round(dz_app, 3) if np.isfinite(dz_app) else np.nan,
            "Height_m": round(float(h), 3) if np.isfinite(h) else np.nan,
            "Fill_eps_assumed": fill_eps,
            "Peak_rel": round(float(peak), 3),
            "Center_X_m": round(float(x[ix]), 3),
            "Center_Y_m": round(float(y[jy]), 3),
            "_peak_idx": (int(jy), int(ix), int(iz)),
        })
        masks.append((m3d, m2d))
    for k, f in enumerate(feats, 1):
        f["Feature_ID"] = f"F-{k}"
    df = pd.DataFrame(feats)
    if not df.empty:
        df = df[["Feature_ID"] + [c for c in df.columns if c != "Feature_ID"]]
    return df, [m for m, _ in masks]


def match_truth(df, truth=SYNTH_TRUTH, tol=0.45):
    """Assign detected features to synthetic ground-truth targets by horizontal distance."""
    out = {}
    for name, g in truth.items():
        best, bd = None, tol
        for _, r in df.iterrows():
            if name == "Pipe":
                d = abs((r.Center_X_m - g["x0"]) - g["slope"] * r.Center_Y_m) / np.hypot(1, g["slope"])
            else:
                d = max(0.0, abs(r.Center_Y_m - g["yc"]) - 0.5 * g["length"])
                d = np.hypot(d, max(0.0, abs(r.Center_X_m - g["xc"]) - 0.5 * g["width"]))
            if d < bd:
                best, bd = r, d
        out[name] = best
    return out


# ---------------------------------------------------------------------------
# 5. Figures (rendered at final poster size so printed text stays readable)
# ---------------------------------------------------------------------------
GREEN_FILL = (0 / 255, 200 / 255, 83 / 255)
GREEN_LINE = "#00E676"
GOLD = "#E0A100"


def _slice_index(df, y):
    if df.empty:
        return len(y) // 2
    return df.loc[df["Width_m"].idxmax(), "_peak_idx"][0]  # widest feature (void in the demo)


def fig_transverse(mig, env, masks, df, x, y, z, out_path, figsize=(13.4, 7.9), fs=20, z_show=2.2):
    jy = _slice_index(df, y)
    with plt.rc_context({"font.size": fs}):
        fig, ax = plt.subplots(figsize=figsize, dpi=150)
        bg = mig[jy].T
        vmax = np.percentile(np.abs(bg), 99)
        ext = [x[0], x[-1], z[-1], z[0]]
        ax.imshow(bg, extent=ext, cmap="gray", vmin=-vmax, vmax=vmax, aspect="auto")
        sl = np.zeros((len(z), len(x)))
        for m in masks:
            sl = np.maximum(sl, m[jy].T.astype(float))
        rgba = np.zeros((*sl.shape, 4), dtype=np.float32)
        rgba[..., :3] = GREEN_FILL
        rgba[..., 3] = 0.45 * sl
        ax.imshow(rgba, extent=ext, aspect="auto")
        for c in find_contours(sl, 0.5):
            ax.plot(np.interp(c[:, 1], np.arange(len(x)), x), np.interp(c[:, 0], np.arange(len(z)), z),
                    color=GREEN_LINE, lw=2.5)
        ax.axhline(0.0, color="#FFD54F", ls="--", lw=2)
        for k, (_, r) in enumerate(df.iterrows()):
            m = masks[k][jy]
            if not m.any():
                continue
            ii, kk = np.nonzero(m)
            cx, d = x[ii[np.argmin(kk)]], r.Depth_m
            ax.annotate("", xy=(cx, d), xytext=(cx, 0.0),
                        arrowprops=dict(arrowstyle="<->", color=GREEN_LINE, lw=2.5))
            h = "n/r" if not np.isfinite(r.Height_m) else f"{r.Height_m:.2f} m"
            txt = f"{r.Feature_ID}   d = {d:.2f} m\nW = {r.Width_m:.2f} m\nH = {h}"
            tx = cx + 0.10 if cx + 1.25 < x[-1] else cx - 1.30
            ax.text(tx, d + 0.25, txt, fontsize=fs * 0.9, fontweight="bold", color="#0B2E13", va="top",
                    bbox=dict(boxstyle="round,pad=0.4", facecolor="#D7F9E9", edgecolor="#00C853", alpha=0.95))
        ax.set_ylim(z_show, 0)
        ax.set_xlabel("x (m)")
        ax.set_ylabel("Depth (m)")
        fig.tight_layout()
        fig.savefig(out_path, dpi=150)
        plt.close(fig)
    return jy


def fig_raw_bscan(raw, y_raw, df, masks, x, y, z, y_slice, out_path, figsize=(10.8, 5.8), fs=20, z_show=2.2):
    jr = int(np.argmin(np.abs(y_raw - y_slice)))
    jy = int(np.argmin(np.abs(y - y_raw[jr])))
    with plt.rc_context({"font.size": fs}):
        fig, ax = plt.subplots(figsize=figsize, dpi=150)
        rs = raw[jr].T
        rv = np.percentile(np.abs(rs), 99)
        ax.imshow(rs, extent=[x[0], x[-1], z[-1], z[0]], cmap="seismic", vmin=-rv, vmax=rv, aspect="auto")
        ax.set_ylim(z_show, 0)
        for k, (_, r) in enumerate(df.iterrows()):
            m = masks[k][jy]
            if not m.any():
                continue
            ii, kk = np.nonzero(m)  # where this feature crosses the displayed line
            ax.annotate(r.Feature_ID, xy=(x[ii[np.argmin(kk)]], z[kk.min()]), xytext=(0, 85),
                        textcoords="offset points", ha="center", fontsize=fs, fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="k"),
                        arrowprops=dict(arrowstyle="->", lw=2.2, color="k"))
        ax.set_xlabel("x (m)")
        ax.set_ylabel("Apparent depth (m)")
        fig.tight_layout()
        fig.savefig(out_path, dpi=150)
        plt.close(fig)


def _footprint_axes(fp, x, y):
    jj, ii = np.nonzero(fp)
    pts = np.c_[x[ii], y[jj]]
    c = pts.mean(0)
    _, vec = np.linalg.eigh((pts - c).T @ (pts - c))
    u = vec[:, 1]  # major axis
    pm = (pts - c) @ u
    return c, u, pm.min(), pm.max()


def fig_xyz_model(masks, df, x, y, z, y_lines, out_path, figsize=(22.4, 13.0), fs=22, z_show=2.0,
                  legend_right=False):
    """Isometric X-Y-Z model: detected -6 dB regions (iso-surfaces, data) plus the interpreted
    target shapes built from the measured d, W, H (wireframe). Depth is drawn downward."""
    from matplotlib.colors import LightSource
    from matplotlib.lines import Line2D
    from skimage.measure import marching_cubes

    X0, X1, Y0, Y1, B = x[0], x[-1], y[0], y[-1], -z_show
    nz = int((z <= z_show).sum())
    with plt.rc_context({"font.size": fs}):
        fig = plt.figure(figsize=figsize, dpi=150)
        ax = fig.add_axes([0.0, 0.0, 0.76, 1.0] if legend_right else [0.0, 0.07, 1.0, 0.93],
                          projection="3d", computed_zorder=False)
        ax.set_proj_type("ortho")
        gx, gy = np.meshgrid([X0, X1], [Y0, Y1])
        ax.plot_surface(gx, gy, 0 * gx + B, color="#ECEFF1", alpha=0.6, shade=False, zorder=0)
        ax.plot_surface(gx, gy, 0 * gx, color="#D7B98E", alpha=0.30, shade=False, zorder=1)
        step = max(1, len(y_lines) // 10)
        for yl in y_lines[::step]:
            ax.plot([X0, X1], [yl, yl], [0, 0], color="#6D4C1F", lw=2.0, zorder=2)
        for zz in (0, B):
            ax.plot([X0, X1, X1, X0, X0], [Y0, Y0, Y1, Y1, Y0], [zz] * 5, color="#90A4AE", lw=1.2, zorder=1)
        for xx, yy in [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]:
            ax.plot([xx, xx], [yy, yy], [0, B], color="#90A4AE", lw=1.2, zorder=1)

        ls = LightSource(azdeg=300, altdeg=45)
        for k, (m, (_, r)) in enumerate(zip(masks, df.iterrows())):
            vol = gaussian_filter(np.pad(m[:, :, :nz].astype(np.float32), 2), 1.0)
            if vol.max() < 0.5:
                continue
            verts, faces, _, _ = marching_cubes(vol, 0.5, step_size=2)
            vy, vx, vz = (verts - 2).T
            Xv = np.interp(vx, np.arange(len(x)), x)
            Yv = np.interp(vy, np.arange(len(y)), y)
            Zv = -np.interp(vz, np.arange(nz), z[:nz])
            ax.plot_trisurf(Xv, Yv, Zv, triangles=faces, color="#00C853", alpha=0.95, shade=True,
                            lightsource=ls, linewidth=0, zorder=6)
            fp = m[:, :, :nz].any(-1)
            for c in find_contours(fp.astype(float), 0.5):  # footprint shadow on the floor
                ax.plot(np.interp(c[:, 1], np.arange(len(x)), x), np.interp(c[:, 0], np.arange(len(y)), y),
                        np.full(len(c), B), color="#78909C", lw=2.2, zorder=1)

            # interpreted solid from the measurements (wireframe)
            cxy, u, s0, s1 = _footprint_axes(fp, x, y)
            w = np.array([-u[1], u[0]])
            d = r.Depth_m
            H = r.Height_m if np.isfinite(r.Height_m) else r.Width_m
            if r.Length_m > 4 * r.Width_m:  # linear target -> cylinder, diameter from H
                R, zc = 0.5 * H, -(d + 0.5 * H)
                th = np.linspace(0, 2 * np.pi, 48)
                for s in np.linspace(s0, s1, 7):
                    p = cxy + s * u
                    ax.plot(p[0] + R * np.cos(th) * w[0], p[1] + R * np.cos(th) * w[1], zc + R * np.sin(th),
                            color=GOLD, lw=2.0, ls="--", zorder=7)
                for a in (0, np.pi / 2, np.pi, 3 * np.pi / 2):
                    pa, pb = cxy + s0 * u, cxy + s1 * u
                    off = R * np.cos(a) * w
                    ax.plot([pa[0] + off[0], pb[0] + off[0]], [pa[1] + off[1], pb[1] + off[1]],
                            [zc + R * np.sin(a)] * 2, color=GOLD, lw=2.0, ls="--", zorder=7)
            else:  # compact target -> box W x L x H
                L = r.Length_m
                cs = [cxy + a * 0.5 * L * u + b * 0.5 * r.Width_m * w for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
                for zz in (-d, -(d + H)):
                    ax.plot([p[0] for p in cs + cs[:1]], [p[1] for p in cs + cs[:1]], [zz] * 5,
                            color=GOLD, lw=2.4, ls="--", zorder=7)
                for p in cs:
                    ax.plot([p[0]] * 2, [p[1]] * 2, [-d, -(d + H)], color=GOLD, lw=2.4, ls="--", zorder=7)

            # flag: label above ground with a stalk down to the target top
            jy, ix, _ = r._peak_idx
            px, py = x[ix], y[jy]
            ax.plot([px, px], [py, py], [0.55, -d], color="#263238", lw=1.8, ls=":", zorder=8)
            h = "n/r" if not np.isfinite(r.Height_m) else f"{r.Height_m:.2f} m"
            ax.text(px, py, 0.62, f" {r.Feature_ID}: d {d:.2f} | W {r.Width_m:.2f} | H {h} ",
                    fontsize=fs * 0.95, fontweight="bold", color="#0B2E13", zorder=9, ha="center",
                    bbox=dict(boxstyle="round,pad=0.35", facecolor="#D7F9E9", edgecolor="#00C853"))

        ax.set_xlim(X0, X1)
        ax.set_ylim(Y0, Y1)
        ax.set_zlim(B, 0.8)
        ax.set_box_aspect((X1 - X0, Y1 - Y0, z_show + 0.8), zoom=1.08)
        ystep = 0.5 if (Y1 - Y0) <= 4 else (1.0 if (Y1 - Y0) <= 8 else 2.0)
        ax.set_yticks(np.arange(Y0 + ystep, Y1 + 1e-6, ystep))
        zt = np.arange(0, z_show + 1e-6, 0.5)
        ax.set_zticks(-zt)
        ax.set_zticklabels([f"{v:.1f}" for v in zt])
        ax.set_xlabel("X  (m)", labelpad=22)
        ax.set_ylabel("Y  (m)", labelpad=22)
        ax.set_zlabel("Z  depth (m)", labelpad=18)
        for a in (ax.xaxis, ax.yaxis, ax.zaxis):
            a.pane.set_facecolor((1, 1, 1, 0))
            a.pane.set_edgecolor((1, 1, 1, 0))
        ax.grid(False)
        ax.view_init(elev=24, azim=-58)
        handles = [mpatches.Patch(color="#00C853", label="Detected -6 dB region\n(from data)"),
                   Line2D([], [], color=GOLD, lw=3, ls="--", label="Interpreted shape\n(from d, W, H)"),
                   Line2D([], [], color="#6D4C1F", lw=3, label=(f"Survey lines\n(all {len(y_lines)})" if step == 1 else
                                                              f"Survey lines\n(every {step}th of {len(y_lines)})")),
                   Line2D([], [], color="#78909C", lw=3, label="Footprint on floor")]
        if legend_right:
            fig.legend(handles=handles, loc="center right", frameon=False, fontsize=fs, labelspacing=1.3,
                       bbox_to_anchor=(0.995, 0.5))
        else:
            fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=fs,
                       bbox_to_anchor=(0.5, 0.0), columnspacing=2.5)
        fig.savefig(out_path, dpi=150, facecolor="white", bbox_inches="tight", pad_inches=0.15)
        plt.close(fig)


def fig_benchmark(bench: pd.DataFrame, out_path, figsize=(11.0, 6.6), fs=18):
    """Absolute error vs synthetic ground truth (computed, not assumed)."""
    methods = list(dict.fromkeys(bench["Method"]))
    names = {"No migration": "No migration", "2D Stolt per line": "2D per line", "3D Stolt (dense": "3D, 4 cm lines",
             "3D Stolt on spline": "3D on spline, 1 m", "2.5D": "2.5D, 1 m"}
    short = {m: next((v for k, v in names.items() if m.startswith(k)), m) for m in methods}
    colors = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"][: len(methods)]
    metrics = [("Depth", "Depth_err_cm"), ("Width", "Width_err_cm"), ("Height", "Height_err_cm")]
    plotted = bench[[m for _, m in metrics]].copy()
    plotted.loc[bench.Feature == "Pipe", "Width_err_cm"] = np.nan
    cap = float(np.nanmax(plotted.to_numpy(dtype=float)))
    ymax = cap * 1.2
    with plt.rc_context({"font.size": fs}):
        fig, axes = plt.subplots(1, 2, figsize=figsize, dpi=150, sharey=True)
        bw = 0.8 / len(methods)
        for ax, feat in zip(axes, ["Pipe", "Void"]):
            sub = bench[bench.Feature == feat]
            for k, (meth, col) in enumerate(zip(methods, colors)):
                row = sub[sub.Method == meth]
                for g, (_, mcol) in enumerate(metrics):
                    if feat == "Pipe" and mcol == "Width_err_cm":
                        continue
                    xpos = g - 0.4 + bw * (k + 0.5)
                    val = float(row[mcol].iloc[0]) if len(row) else np.nan
                    if np.isfinite(val):
                        ax.bar(xpos, val, width=bw - 0.03, color=col)
                    else:
                        ax.text(xpos, ymax * 0.02, "miss", ha="center", va="bottom", fontsize=fs * 0.7,
                                color="#555", rotation=90)
            if feat == "Pipe":
                ax.text(1, ymax * 0.55, "width of a pipe\ncrown is not D:\nuse Height", ha="center",
                        va="center", fontsize=fs * 0.75, color="#555")
            ax.set_xticks(range(3))
            ax.set_xticklabels([m for m, _ in metrics])
            ax.set_title(feat, fontweight="bold")
            ax.set_ylim(0, ymax)
            ax.grid(axis="y", lw=0.6, color="#ddd")
            ax.set_axisbelow(True)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
        axes[0].set_ylabel("|error| (cm)")
        h = [mpatches.Patch(color=c) for c in colors]
        fig.legend(h, [short[m] for m in methods], loc="lower center", ncol=3, fontsize=fs * 0.9, frameon=False)
        fig.tight_layout(rect=(0, 0.17, 1, 1))
        fig.savefig(out_path, dpi=150)
        plt.close(fig)


# ---------------------------------------------------------------------------
# 6. Orchestration
# ---------------------------------------------------------------------------
def run_chain(vol, x, y, t, freq_mhz, eps, mode, fill_eps, min_depth=0.25, dy_fine=0.05, strike_slope=0.0):
    vc, ts, t0 = preprocess_volume(vol, t)
    v = C0 / np.sqrt(eps)
    dx, dt = float(x[1] - x[0]), float(ts[1] - ts[0])
    dy = float(y[1] - y[0]) if len(y) > 1 else dx
    if mode == "3d":
        mig, z = stolt_migrate(vc, dx, dy, dt, v)
        env, yy = envelope(mig, z, min_depth), y
    elif mode == "3d_spline":  # original approach: spline-interpolate raw lines, then 3D Stolt
        yy = np.arange(y[0], y[-1] + 1e-9, 0.06)
        vi = interp1d(y, vc, axis=0, kind="cubic" if len(y) >= 4 else "linear")(yy).astype(np.float32)
        mig, z = stolt_migrate(vi, dx, float(yy[1] - yy[0]), dt, v)
        env = envelope(mig, z, min_depth)
    elif mode == "2d":  # 2D Stolt per line on a dense set (no cross-line focusing)
        mig = np.concatenate([stolt_migrate(vc[j:j + 1], dx, 1.0, dt, v)[0] for j in range(len(y))])
        z = 0.5 * v * dt * np.arange(vc.shape[-1])
        env, yy = envelope(mig, z, min_depth), y
    elif mode == "2.5d":
        mig, env, z, yy = migrate_2p5d(vc, dx, dt, v, y, dy_fine, min_depth, strike_slope)
    elif mode == "raw":
        z = 0.5 * v * dt * np.arange(vc.shape[-1])
        mig, env, yy = vc, envelope(vc, z, min_depth), y
    else:
        raise ValueError(mode)
    res_v = 0.5 * v / (2.0 * freq_mhz * 1e6)  # lambda/4 = v/(4 fc)
    df, masks = segment_and_measure(env, x, yy, z, eps, fill_eps=fill_eps, min_depth=min_depth, res_v=res_v)
    return dict(vc=vc, mig=mig, env=env, z=z, y=yy, df=df, masks=masks, t0=t0)


def benchmark(eps, freq, dense=None):
    """Method comparison at a FIXED velocity (eps) so only the imaging geometry differs."""
    rows = []

    def score(label, res):
        mt = match_truth(res["df"])
        for feat, g in SYNTH_TRUTH.items():
            r = mt[feat]
            if r is None:
                rows.append(dict(Method=label, Feature=feat, Depth_err_cm=np.nan, Width_err_cm=np.nan,
                                 Height_err_cm=np.nan))
                continue
            h = r.Height_apparent_m * np.sqrt(eps / g["fill_eps"])  # fill eps known (synthetic)
            rows.append(dict(Method=label, Feature=feat,
                             Depth_m=r.Depth_m, Width_m=r.Width_m, Height_m=round(float(h), 3),
                             Depth_err_cm=abs(r.Depth_m - g["depth"]) * 100,
                             Width_err_cm=abs(r.Width_m - g["width"]) * 100,
                             Height_err_cm=abs(h - g["height"]) * 100 if np.isfinite(h) else np.nan))

    vol, x, y, t, f = dense if dense is not None else generate_synthetic_series(dy=0.04, eps_r=9.0,
                                                                                 freq_mhz=freq)
    for lab, mode in [("No migration (dense)", "raw"), ("2D Stolt per line (dense)", "2d"),
                      ("3D Stolt (dense 0.04 m)", "3d")]:
        score(lab, run_chain(vol, x, y, t, f, eps, mode, 1.0))
    vol, x, y, t, f = generate_synthetic_series(dy=1.0, eps_r=9.0, freq_mhz=freq)
    for lab, mode in [("3D Stolt on spline lines (1 m, original)", "3d_spline"),
                      ("2.5D: 2D Stolt + envelope interp (1 m)", "2.5d")]:
        score(lab, run_chain(vol, x, y, t, f, eps, mode, 1.0))
    return pd.DataFrame(rows).round(3)


SWEEP_SEEDS = (42, 7, 13, 21, 99)


def velocity_angle_sweep(freq, angles_deg=(0, 10, 20, 27, 35, 45), fill_eps=4.0, seeds=SWEEP_SEEDS):
    """Synthetic experiment: 9 lines at 1 m, one PVC pipe (truth eps 9, r 0.16) crossing at
    increasing angle, repeated over several noise seeds. Compares the naive per-line estimate with
    the angle+radius-corrected fit. Returns (per-run rows, per-angle mean/sd summary)."""
    saved = {k: dict(v) for k, v in SYNTH_TRUTH.items()}
    rows = []
    try:
        SYNTH_TRUTH["Void"].update(yc=50.0)  # move the void out of the survey
        for ang in angles_deg:
            slope = float(np.tan(np.radians(ang)))
            x_len = max(6.0, 3.0 + 8.0 * slope)
            SYNTH_TRUTH["Pipe"].update(x0=1.2, slope=slope)
            for seed in seeds:
                vol, x, y, t, _ = generate_synthetic_series(dy=1.0, y_len=8.0, nx=int(round(x_len / 0.02)),
                                                           x_len=x_len, eps_r=9.0, freq_mhz=freq, seed=seed)
                vc, ts, _ = preprocess_volume(vol, t)
                fit = fit_velocity_hyperbola(vc, x, y, ts)
                eps_c = fit["eps_for_fill"](fill_eps)[0]
                rows.append(dict(angle_deg=ang, seed=seed, angle_fit_deg=round(fit["crossing_deg"], 1),
                                 eps_naive=fit["eps_naive"], eps_corrected=round(eps_c, 2),
                                 depth_err_naive_pct=round(100 * (np.sqrt(9.0 / fit["eps_naive"]) - 1), 1),
                                 depth_err_corrected_pct=round(100 * (np.sqrt(9.0 / eps_c) - 1), 1)))
    finally:
        for k, v in saved.items():
            SYNTH_TRUTH[k].clear()
            SYNTH_TRUTH[k].update(v)
    runs = pd.DataFrame(rows)
    g = runs.groupby("angle_deg")
    summ = pd.DataFrame({
        "angle_deg": g.size().index,
        "n_seeds": g.size().values,
        "depth_err_naive_pct": g.depth_err_naive_pct.mean().round(1).values,
        "depth_err_naive_sd": g.depth_err_naive_pct.std(ddof=1).round(1).values,
        "depth_err_corrected_pct": g.depth_err_corrected_pct.mean().round(1).values,
        "depth_err_corrected_sd": g.depth_err_corrected_pct.std(ddof=1).round(1).values,
        "corrected_worst_abs_pct": g.depth_err_corrected_pct.apply(lambda v: v.abs().max()).values,
        "eps_corrected_mean": g.eps_corrected.mean().round(2).values,
    })
    return runs, summ


def fig_velocity_sweep(summ, out_path, figsize=(11.0, 6.2), fs=20, title=None,
                       labels=("naive", "corrected"), xlabel="Pipe crossing angle vs line normal (deg)",
                       band_label="green band = \u00B13 %", ylabel="Depth error (%)"):
    """Mean depth error vs crossing angle; error bars = +/-1 sd over noise seeds."""
    with plt.rc_context({"font.size": fs}):
        fig, ax = plt.subplots(figsize=figsize, dpi=150)
        ax.axhspan(-3, 3, color="#E3F6EC", zorder=0)
        ax.axhline(0, color="#555", lw=1.2, zorder=1)
        a = summ.angle_deg.to_numpy()
        for col, sd, c, lab in [("depth_err_naive_pct", "depth_err_naive_sd", "#eb6834", labels[0]),
                                ("depth_err_corrected_pct", "depth_err_corrected_sd", "#2a78d6", labels[1])]:
            yv, ev = summ[col].to_numpy(), summ[sd].to_numpy()
            ax.errorbar(a, yv, yerr=ev, color=c, lw=3, marker="o", ms=9, capsize=6, capthick=2, zorder=3)
            ax.annotate(lab, (a[-1], yv[-1]), xytext=(12, 0), textcoords="offset points", va="center",
                        color=c, fontweight="bold")
        lo = min(-6.0, float((summ.depth_err_corrected_pct - summ.depth_err_corrected_sd).min()) - 4.0)
        ax.set_ylim(lo, None)
        ax.text(0.5, lo + 0.8, band_label, color="#2E7D32", fontsize=fs * 0.8, va="bottom")
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        n = int(summ.n_seeds.iloc[0])
        ax.set_title(title or f"Mean \u00B1 1 sd over {n} noise seeds", fontsize=fs * 0.8, color="#555")
        ax.set_xlim(-2, a.max() + 15)
        ax.grid(axis="y", lw=0.6, color="#ddd")
        for s_ in ("top", "right"):
            ax.spines[s_].set_visible(False)
        fig.tight_layout()
        fig.savefig(out_path, dpi=150)
        plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description="GPR parallel-line reconstruction and feature metrology")
    ap.add_argument("--dzt_dir", type=Path, default=Path("./gprbase_dzt"))
    ap.add_argument("--out_dir", type=Path, default=Path("./poster_assets"))
    ap.add_argument("--spacing_m", type=float, default=1.0, help="line spacing (ds024: 1.0 m)")
    ap.add_argument("--line_length_m", type=float, default=None, help="only if DZT has no scans/m")
    ap.add_argument("--zigzag", choices=["auto", "yes", "no"], default="auto",
                    help="bidirectional survey: reverse every other line (auto = detect from data)")
    ap.add_argument("--eps_r", type=float, default=None, help="host permittivity; omit to fit from hyperbolas")
    ap.add_argument("--fill_eps", type=float, default=None,
                    help="ASSUMED target fill permittivity (air 1, PVC/dry ~4, water 81): sets height and "
                         "the pipe radius used in the velocity fit. Default: 4 for --demo (matches the model "
                         "pipe), 1 (air) for field data")
    ap.add_argument("--mode", choices=["auto", "3d", "2.5d"], default="auto")
    ap.add_argument("--inspect", action="store_true", help="print DZT headers and exit")
    ap.add_argument("--no_strike_interp", action="store_true",
                    help="2.5D: plain y-interpolation instead of following the fitted pipe direction")
    ap.add_argument("--demo", action="store_true", help="synthetic 3D model + ground-truth benchmark")
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)

    if a.fill_eps is None:
        a.fill_eps = 4.0 if a.demo else 1.0
    if a.inspect:
        inspect_dzt(a.dzt_dir)
        return

    vel = None
    if a.demo:
        vol, x, y, t, freq = generate_synthetic_series(dy=0.04)
        source, zig_note = "synthetic", "n/a"
    else:
        vol, x, y, t, freq = load_dzt_series(a.dzt_dir, a.spacing_m, a.line_length_m, zigzag=False)
        if a.zigzag == "auto":
            zig, frac = detect_zigzag(preprocess_volume(vol, t)[0])
            zig_note = f"auto: {'zig-zag' if zig else 'one direction'} ({frac:.0%} of line pairs match better reversed)"
            if 0.3 < frac < 0.7:
                print(f"[WARN] zig-zag detection is ambiguous ({frac:.0%}); check field notes, set --zigzag yes/no.")
        else:
            zig, zig_note = a.zigzag == "yes", f"user: {a.zigzag}"
        if zig:
            vol, x, y, t, freq = load_dzt_series(a.dzt_dir, a.spacing_m, a.line_length_m, zigzag=True)
        source = f"DZT ({a.dzt_dir.name}, {vol.shape[0]} lines)"
        print(f"[INFO] line direction: {zig_note}")

    vc, ts, _ = preprocess_volume(vol, t)
    eps_scan, _, _ = estimate_eps_by_focusing(vc, float(x[1] - x[0]), float(ts[1] - ts[0]))
    if True:  # field and demo: velocity from the data unless --eps_r is given
        vel = fit_velocity_hyperbola(vc, x, y, ts)
        eps_fit, r_fit = vel["eps_for_fill"](a.fill_eps)
        print(f"[INFO] velocity fit: crossing angle {vel['crossing_deg']:.0f} deg on {vel['n_lines']} lines; "
              f"top-bottom echo {vel['dt_echo_ns']:.2f} ns")
        print(f"       eps_r  naive {vel['eps_naive']:.2f} | point target {vel['eps_point']:.2f} | "
              f"air fill {vel['eps_air_fill'][0]:.2f} | PVC fill {vel['eps_pvc_fill'][0]:.2f} | "
              f"water fill {vel['eps_water_fill'][0]:.2f}  (focusing scan {eps_scan:.1f})")
    if a.eps_r is not None:
        eps = a.eps_r
        eps_note = f"user-specified eps_r = {a.eps_r:.1f} (focusing scan gave {eps_scan:.1f})"
    elif vel is not None:
        eps = eps_fit
        eps_note = (f"hyperbola fit eps_r = {eps_fit:.2f} (crossing {vel['crossing_deg']:.0f} deg, "
                    f"r = {r_fit:.3f} m from echo delay, ASSUMED fill eps {a.fill_eps:g})")
    else:
        eps, eps_note = eps_scan, f"estimated by focusing scan (varimax), eps_r = {eps_scan:.1f}"
    v = C0 / np.sqrt(eps)
    f_max = 1.5 * freq * 1e6
    d_nyq = v / (4 * f_max)
    dx = float(x[1] - x[0])
    dy = float(y[1] - y[0]) if len(y) > 1 else dx
    mode = a.mode if a.mode != "auto" else ("3d" if dy <= 1.1 * d_nyq else "2.5d")
    print(f"[INFO] source={source}  eps: {eps_note}  v={v / 1e9 * 1e0:.4f} m/ns")
    print(f"[INFO] spatial Nyquist v/(4*1.5fc) = {d_nyq * 100:.1f} cm; dx = {dx * 100:.1f} cm, "
          f"dy = {dy * 100:.1f} cm -> mode {mode.upper()}")
    if dx > 1.1 * d_nyq:
        print("[WARN] inline trace spacing is aliased for steep dips; migration tails will alias.")
    if mode == "3d" and dy > 1.1 * d_nyq:
        print("[WARN] forcing 3D migration on aliased line spacing; cross-line focusing is not valid.")

    strike = 0.0
    if vel is not None and mode == "2.5d" and abs(vel["slope"]) > 0.1 and not a.no_strike_interp:
        strike = vel["slope"]
        print(f"[INFO] 2.5D between-line interpolation follows the fitted crossing direction "
              f"(dx/dy = {strike:.2f}); disable with --no_strike_interp")
    res = run_chain(vol, x, y, t, freq, eps, mode, a.fill_eps, strike_slope=strike)
    df = res["df"]
    if a.demo and not df.empty:  # fill permittivity taken from the synthetic model, labelled as such
        for name, r in match_truth(df).items():
            if r is not None:
                fe = SYNTH_TRUTH[name]["fill_eps"]
                i = df.index[df.Feature_ID == r.Feature_ID][0]
                df.loc[i, "Fill_eps_assumed"] = fe
                if np.isfinite(r.Height_apparent_m):
                    df.loc[i, "Height_m"] = round(float(r.Height_apparent_m * np.sqrt(eps / fe)), 3)
                df.loc[i, "Truth_match"] = name
    print("\n=== Detected features ===")
    print(df.drop(columns=["_peak_idx"], errors="ignore").to_string(index=False) if not df.empty else "none")

    jy = fig_transverse(res["mig"], res["env"], res["masks"], df, x, res["y"], res["z"],
                        a.out_dir / "fig1_transverse_green_infill.png")
    fig_raw_bscan(res["vc"], y, df, res["masks"], x, res["y"], res["z"], res["y"][jy], a.out_dir / "fig_raw_bscan.png")
    fig_xyz_model(res["masks"], df, x, res["y"], res["z"], y, a.out_dir / "fig_xyz_model.png")
    df.drop(columns=["_peak_idx"], errors="ignore").to_csv(a.out_dir / "feature_schedule.csv", index=False)

    summary = dict(data_source=source, mode=mode, eps_r=eps, eps_note=eps_note, eps_scan=eps_scan,
                   velocity_fit=None if vel is None else {k: v for k, v in vel.items() if k != "eps_for_fill"}, freq_mhz=freq,
                   dx_m=dx, dy_m=dy, nyquist_m=d_nyq, fill_eps_assumed=a.fill_eps,
                   n_features=int(len(df)), benchmark=None,
                   slice_y_m=float(res["y"][jy]), n_lines=int(len(y)), strike_slope=strike)
    if a.demo:
        mt = match_truth(df)
        summary["e2e"] = {name: (None if r is None else dict(
            depth_err_cm=round(abs(r.Depth_m - SYNTH_TRUTH[name]["depth"]) * 100, 1),
            height_err_cm=(round(abs(r.Height_m - SYNTH_TRUTH[name]["height"]) * 100, 1)
                           if np.isfinite(r.Height_m) else None),
            depth_m=r.Depth_m)) for name, r in mt.items()}
        print("\n=== End-to-end (velocity fitted from data) vs ground truth ===")
        print(json.dumps(summary["e2e"], indent=1))
        runs, sweep = velocity_angle_sweep(freq)
        runs.to_csv(a.out_dir / "velocity_angle_sweep_runs.csv", index=False)
        sweep.to_csv(a.out_dir / "velocity_angle_sweep.csv", index=False)
        print(f"\n=== Velocity fit vs pipe crossing angle (9 lines, 1 m, {len(SWEEP_SEEDS)} noise seeds) ===")
        print(sweep.to_string(index=False))
        fig_velocity_sweep(sweep, a.out_dir / "fig4_velocity_sweep.png")
        summary["velocity_sweep"] = sweep.to_dict(orient="records")
        summary["sweep_seeds"] = list(SWEEP_SEEDS)
        summary["eps_true"] = 9.0
        summary["eps_scan_error_pct_v"] = round(100 * (np.sqrt(9.0 / eps_scan) - 1), 1)
        bench = benchmark(9.0, freq, dense=(vol, x, y, t, freq))
        bench.to_csv(a.out_dir / "benchmark_vs_truth.csv", index=False)
        print("\n=== Benchmark vs synthetic ground truth ===")
        print(bench.to_string(index=False))
        fig_benchmark(bench, a.out_dir / "fig3_metrology_comparison.png")
        summary["benchmark"] = bench.to_dict(orient="records")
    else:
        stale = a.out_dir / "fig3_metrology_comparison.png"
        if stale.exists():
            stale.unlink()  # no ground truth for field data -> no accuracy chart
    (a.out_dir / "run_summary.json").write_text(json.dumps(summary, indent=2, default=float))
    print(f"\n[OK] outputs in {a.out_dir.resolve()}")


if __name__ == "__main__":
    main()
