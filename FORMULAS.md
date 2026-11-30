# Plain-Sheet Mathematical Formula Reference

This plain-sheet mathematical reference documents the equations implemented across **every program** in `gpr-3d-reconstruction` and links each formula to its machine-checked **Lean 4** proof in `lean/Gpr3d/`.

---

## Symbol & Unit Sheet

| Symbol | Units | Meaning |
|---|---|---|
| $c_0$ | $\text{m/ns}$ | Speed of light in vacuum ($0.299792458\ \text{m/ns}$) |
| $\varepsilon_r, \hat{\varepsilon}_r$ | — | True and estimated host-soil relative permittivity ($\varepsilon_r \ge 1$) |
| $\varepsilon_{\text{fill}}$ | — | Target interior relative permittivity ($\varepsilon_{\text{fill}} = 4.0$ pipe fill, $1.0$ air void) |
| $v, \hat{v}$ | $\text{m/ns}$ | True and estimated electromagnetic phase speed in soil |
| $f_c, f_{\max}$ | $\text{GHz}$ ($\text{ns}^{-1}$) | Antenna center frequency ($0.35\ \text{GHz}$) and upper $-6\ \text{dB}$ frequency ($1.5 f_c$) |
| $t, t_0, \Delta t_{\text{echo}}$ | $\text{ns}$ | Two-way travel time, crown apex arrival time, and crown-to-invert echo delay |
| $(x, y, z)$ | $\text{m}$ | In-line scan coordinate, cross-line survey coordinate, and depth below surface |
| $s, \theta$ | —, $\text{rad}$ | Pipe horizontal strike slope $s = dx/dy = \tan\theta$ and crossing angle $\theta = \arctan|s|$ |
| $r, z_0, H$ | $\text{m}$ | Outer pipe radius, crown depth, and true vertical interior chord/height |
| $(k_x, k_y, k_z), \omega$ | $\text{rad/m}, \text{rad/ns}$ | Spatial wavenumbers and angular frequency ($2\pi f$) |

---

## 1. `gpr_3d_pipeline.py` — Forward Physics, Signal Conditioning, Focusing & 3D Metrology

### 1.1 Wave Speed, Two-Way Depth & Permittivity Scaling
*(Implemented in `generate_synthetic_series`, `stolt_migrate`, `migrate_2p5d`, `run_chain`, `velocity_angle_sweep`)*

In a low-loss, non-magnetic dielectric ($\mu_r = 1$), electromagnetic phase velocity and monostatic two-way depth are:

$$v = \frac{c_0}{\sqrt{\varepsilon_r}}, \qquad z = \frac{v \, t}{2} = \frac{c_0 \, t}{2\sqrt{\varepsilon_r}}$$

If migration is performed with an estimated permittivity $\hat{\varepsilon}_r$ instead of true $\varepsilon_r$, reconstructed depth $\hat{z}$ scales identically for every travel time $t \ne 0$:

$$\frac{\hat{z}}{z} = \frac{\hat{v}}{v} = \sqrt{\frac{\varepsilon_r}{\hat{\varepsilon}_r}}, \qquad \delta_z = \frac{\hat{z} - z}{z} = \sqrt{\frac{\varepsilon_r}{\hat{\varepsilon}_r}} - 1$$

- **Lean 4 proofs (`lean/Gpr3d/WaveKinematics.lean`):** `waveSpeed_pos`, `twoWayDepth_eq_c0`, `depth_ratio_eq_sqrt_eps_ratio`, `rel_depth_error_eq`.

---

### 1.2 Synthetic Forward Model (`generate_synthetic_series`)

1. **Zero-Phase Ricker Source Wavelet:**
   $$w(\tau) = \left(1 - 2\pi^2 f_c^2 \tau^2\right) \exp\!\left(-\pi^2 f_c^2 \tau^2\right)$$
   Satisfies unit peak normalization $w(0) = 1$ and even zero-phase symmetry $w(-\tau) = w(\tau)$.

2. **Minimum Horizontal Distance to a Slanted Pipe:**
   For a pipe centerline parameterized by $\mathbf{p}(\eta) = (x_0 + s\eta,\, \eta)$ ($\eta \in \mathbb{R}$) and surface antenna at $(x, y)$, completing the square in $\eta$ gives:
   $$\big(x - (x_0 + s\eta)\big)^2 + (y - \eta)^2 = \frac{\big((x - x_0) - s y\big)^2}{1 + s^2} + (1 + s^2)\left(\eta - \frac{y + s(x - x_0)}{1 + s^2}\right)^2$$
   Taking the minimum over $\eta \in \mathbb{R}$ yields the exact perpendicular horizontal distance:
   $$d_h(x, y) = \min_{\eta \in \mathbb{R}} \|\,(x, y) - (x_0 + s\eta, \eta)\,\|_2 = \frac{|(x - x_0) - s y|}{\sqrt{1 + s^2}}$$

3. **3D Shortest Surface Range & Two-Way Crown/Invert Arrivals:**
   For a cylinder of outer radius $r$ and crown depth $z_0$ (axis depth $z_c = z_0 + r \ge 0$):
   $$R(d_h) = \sqrt{d_h^2 + (z_0 + r)^2} - r \ge z_0, \qquad R(0) = z_0$$
   $$t_{\text{top}} = t_{\text{gw}} + \frac{2 R(d_h)}{v}, \qquad t_{\text{bot}} = t_{\text{top}} + \frac{4 r \sqrt{\varepsilon_{\text{fill}}}}{c_0}$$

4. **Void / Anomaly Kirchhoff-Born Point-Scatterer Integral:**
   For $M$ distributed roof and floor facets at $\{(x_m, y_m, z_m)\}$ with reflection weights $a_m$:
   $$s_{\text{void}}(x, y, t) = \sum_{m=1}^{M} a_m \, D_m(x, y) \, \frac{z_m}{R_m(x, y)^2} \, w\!\left(t - t_{\text{gw}} - \frac{2 R_m(x, y)}{v}\right), \quad R_m = \sqrt{(x - x_m)^2 + (y - y_m)^2 + z_m^2}$$

- **Lean 4 proofs (`lean/Gpr3d/SyntheticGeometry.lean`):** `ricker_zero`, `ricker_even`, `pipeAxis_sq_decomp`, `pipeHorizDist_isLeast`, `cylinderSurfaceRange_apex`, `cylinderSurfaceRange_ge_apex`.

---

### 1.3 Signal Conditioning (`preprocess_volume`)

1. **Time-Zero Alignment:** Shifts the time axis by direct ground-wave peak $t_{\text{gw}}$ (`t' = t - t_gw`).
2. **Boxcar Dewow High-Pass Filter:** Subtracting the local window mean over sample set $S$ ($|S| > 0$) removes any additive DC bias $c$ identically:
   $$(f_i + c) - \frac{1}{|S|} \sum_{j \in S} (f_j + c) = f_i - \frac{1}{|S|} \sum_{j \in S} f_j$$
3. **Cross-Trace Background Subtraction:** Subtracting the ensemble trace mean across grid $G$ ($|G| > 0$) cancels any horizontally invariant ringing/ground-wave layer $g(t)$:
   $$\big(s_k(t) + g(t)\big) - \frac{1}{|G|} \sum_{m \in G} \big(s_m(t) + g(t)\big) = s_k(t) - \frac{1}{|G|} \sum_{m \in G} s_m(t)$$
4. **Spreading & Exponential Compensation (SEC) Power Gain:**
   $$G(t) = 1 + \alpha \left(\frac{t}{t_{\max}}\right)^p \ge 1 \qquad (\alpha = 3.5,\; p = 1.35,\; t \ge 0,\; t_{\max} > 0)$$

- **Lean 4 proofs (`lean/Gpr3d/SyntheticGeometry.lean`):** `dewow_dc_invariant`, `background_sub_cancels_layer`, `secGain_ge_one`.

---

### 1.4 Slanted Diffraction Hyperbola, Crossing-Angle Bias & Echo-Delay Radius (`fit_velocity_hyperbola`)

1. **Exact Finite-Radius Slanted-Cylinder Travel Time:**
   Along a B-scan at fixed $y$ with apex $(x_0, t_0)$ and $z_0 = v t_0 / 2$:
   $$t(x) = t_0 + \frac{2}{v}\left(\sqrt{\frac{(x - x_0)^2}{1 + s^2} + \left(\frac{v t_0}{2} + r\right)^2} - \left(\frac{v t_0}{2} + r\right)\right), \qquad t(x_0) = t_0, \quad t(x) \ge t_0$$

2. **Point-Diffractor ($r = 0$) Hyperbola & Apparent-Velocity Inflation:**
   Setting $r = 0$ collapses $t(x)$ into an exact hyperbola with apparent velocity $v_{\text{app}} = v\sqrt{1 + s^2}$:
   $$t(x)^2 = t_0^2 + \frac{4(x - x_0)^2}{\left(v\sqrt{1 + s^2}\right)^2} = t_0^2 + \frac{4(x - x_0)^2}{v_{\text{app}}^2}$$
   Whenever $s = \tan\theta \ne 0$, $v_{\text{app}} > v$, which biases an uncorrected 2D hyperbola fit to underestimate soil permittivity and **overestimate target depth**:
   $$\varepsilon_{\text{naive}} = \frac{c_0^2}{v_{\text{app}}^2} = \frac{\varepsilon_r}{1 + s^2}, \qquad \frac{\hat{z}_{\text{naive}}}{z} = \sqrt{1 + s^2} = \frac{1}{\cos\theta} > 1$$
   *(At $\theta = 45^\circ$, $s = 1 \implies \hat{z}_{\text{naive}} / z = \sqrt{2} \approx 1.414$, i.e., $+41.4\%$ analytic depth bias before finite-aperture and noise effects.)*

3. **Host-Independent Crown-to-Invert Pipe Radius:**
   Subtracting $t_{\text{top}}$ from $t_{\text{bot}}$ at the apex cancels $t_{\text{gw}}$, crown depth $R$, and host soil permittivity $\varepsilon_r$:
   $$\Delta t_{\text{echo}} = t_{\text{bot}} - t_{\text{top}} = \frac{4 r \sqrt{\varepsilon_{\text{fill}}}}{c_0} \implies r = \frac{c_0 \, \Delta t_{\text{echo}}}{4\sqrt{\varepsilon_{\text{fill}}}}$$

- **Lean 4 proofs (`lean/Gpr3d/HyperbolaVelocity.lean` & `WaveKinematics.lean`):** `cylinderTravelTime_apex`, `cylinderTravelTime_ge_t0`, `slanted_point_hyperbola_sq`, `apparentVelocity_gt`, `naive_eps_eq`, `naive_depth_overestimate_factor`, `naive_depth_factor_gt_one`, `slope_factor_eq_inv_cos`, `echo_delay_radius_host_invariant`.

---

### 1.5 Stolt $f\text{–}k$ Migration, Spatial Nyquist, 2.5D Interpolation & Varimax Focusing
*(Implemented in `stolt_migrate`, `migrate_2p5d`, `estimate_eps_by_focusing`, `main`)*

1. **Exploding-Reflector Dispersion & Stolt Jacobian (`stolt_migrate`):**
   With half-velocity $v_h = v / 2$ and total wavenumber $k = \sqrt{k_x^2 + k_y^2 + k_z^2}$:
   $$\omega(k_x, k_y, k_z) = \frac{v}{2}\sqrt{k_x^2 + k_y^2 + k_z^2} \iff \omega^2 = \left(\frac{v}{2}\right)^2 (k_x^2 + k_y^2 + k_z^2) \quad (\omega \ge 0,\; v > 0)$$
   Differentiating with respect to $k_z$ yields the exact Stolt change-of-variables Jacobian weight:
   $$\frac{\partial \omega}{\partial k_z} = \frac{v}{2} \frac{k_z}{\sqrt{k_x^2 + k_y^2 + k_z^2}} = v_h \frac{k_z}{k}$$

2. **Spatial Nyquist Anti-Aliasing Gate (`main`):**
   For two-way cross-line wavenumber $k_y = \frac{4\pi f}{v}\sin\alpha$ ($0 \le f \le f_{\max}$, $0 \le \sin\alpha \le 1$), enforcing $\Delta y \le \frac{v}{4 f_{\max}}$ guarantees unaliased sampling up to steeply dipping flanks:
   $$\Delta y \le \frac{v}{4 f_{\max}} \implies k_y = \frac{4\pi f}{v}\sin\alpha \le \frac{\pi}{\Delta y}$$

3. **2.5D Strike-Aligned Envelope Interpolation (`migrate_2p5d`):**
   When $\Delta y > \frac{v}{4 f_{\max}}$, each line is migrated in 2D and interpolated at $y = (1 - w) y_0 + w y_1$ ($w \in [0, 1]$, $\Delta y_l = y_1 - y_0$) after shifting line $y_0$ by $+s w \Delta y_l$ and line $y_1$ by $-s(1 - w)\Delta y_l$. Both shifts align a linear target $x_c(y) = x_0 + s y$ at the exact interpolated centerline:
   $$(x_0 + s y_0) + s w (y_1 - y_0) = x_0 + s y, \qquad (x_0 + s y_1) - s(1 - w)(y_1 - y_0) = x_0 + s y$$

4. **Varimax Focusing Sharpness (`estimate_eps_by_focusing`):**
   For envelope amplitudes $\{e_i\}_{i \in S}$ ($|S| = N$, $\sum_{i \in S} e_i^2 > 0$):
   $$V(e) = \frac{N \sum_{i \in S} e_i^4}{\left(\sum_{i \in S} e_i^2\right)^2}, \qquad V(a \cdot e) = V(e) \;\; (a \ne 0), \qquad 1 \le V(e) \le N$$

- **Lean 4 proofs (`lean/Gpr3d/StoltMigration.lean`):** `stolt_dispersion_iff`, `stolt_hasDerivAt_kz`, `spatial_nyquist_unaliased`, `strike_shift_alignment`, `varimax_scale_invariant`, `varimax_bounds`.

---

### 1.6 3D Segmentation, PCA Footprint & Fill-Corrected Metrology (`segment_and_measure`)

1. **3D Analytic-Signal Envelope (`envelope`):** $E(y, x, z) = |\mathcal{H}_z\{m(y, x, z)\}|$.
2. **Quarter-Wavelength Vertical Resolution Gate:**
   $$\Delta z_{\min} = \frac{\lambda}{4} = \frac{v / f_c}{4} = \frac{c_0}{4 f_c \sqrt{\varepsilon_r}}$$
3. **Fill-Corrected Vertical Height:**
   Multiplying host-migrated apparent thickness $\Delta z_{\text{app}} = \frac{v_{\text{host}} \Delta t}{2}$ by $\frac{v_{\text{fill}}}{v_{\text{host}}} = \sqrt{\frac{\varepsilon_{\text{host}}}{\varepsilon_{\text{fill}}}}$ recovers the true interior chord $H = \frac{v_{\text{fill}} \Delta t}{2}$:
   $$H = \Delta z_{\text{app}} \sqrt{\frac{\varepsilon_{\text{host}}}{\varepsilon_{\text{fill}}}} = \frac{c_0 \, \Delta t}{2\sqrt{\varepsilon_{\text{fill}}}}$$
4. **Horizontal PCA Footprint Width/Length (`segment_and_measure`, `_footprint_axes`):**
   Eigen-decomposition of the $2 \times 2$ footprint covariance $\Sigma = \operatorname{Cov}(X, Y)$ projects cluster coordinates onto minor/major eigenvectors $\mathbf{u}_{\min}, \mathbf{u}_{\max}$ to measure cross-strike width $W$ and along-strike length $L$.

- **Lean 4 proofs (`lean/Gpr3d/StoltMigration.lean` & `WaveKinematics.lean`):** `quarter_wave_resolution_eq`, `fill_corrected_height_eq`.

---

## 2. `make_v1_slot_figs.py` — Poster Slot Visuals & Slanted Hyperbola Overlay

1. **Quarter-Wave Soil Wavelength:** $\lambda_{\text{soil}} / 4 = \frac{c_0}{4 f_c \sqrt{\varepsilon_r}}$ (`fig_xyz_v1` line 66).
2. **Overlay of Naive vs. True-Soil Hyperbola (`fig_bscan_before_after` line 154):**
   $$t_{\text{curve}}(x; \varepsilon) = \sqrt{t_0^2 + \frac{4(x - x_0)^2}{(c_0 / \sqrt{\varepsilon})^2 (1 + s^2)}}$$
   which equals `slantedPointTravelTime` squared by `slanted_point_hyperbola_sq`.

- **Lean 4 proofs:** `quarter_wave_resolution_eq`, `slanted_point_hyperbola_sq`.

---

## 3. `fix_poster_consistency.py` & `simplify_poster_text.py` — Aspect-Preserving Slot Geometry & Multi-Seed Error Bounds

1. **Aspect-Ratio Preserving Bounding-Box Placement (`fit_box`):**
   Given source image aspect ratio $a = W_0 / H_0 > 0$ and target poster slot $(l, t, w, h)$ with $w, h > 0$:
   $$(p_w, p_h) = \begin{cases} (w,\; w / a) & \text{if } w / a \le h \\ (h a,\; h) & \text{otherwise} \end{cases}, \qquad (x, y) = \left(l + \frac{w - p_w}{2},\; t + \frac{h - p_h}{2}\right)$$
   Guarantees distortion-free aspect ratio ($p_w / p_h = a$), tight boundary contact ($p_w = w \lor p_h = h$), and complete inclusion $[x, x + p_w] \times [y, y + p_h] \subseteq [l, l + w] \times [t, t + h]$.

2. **Multi-Seed Mean Error Bound (`SWEEP_SEEDS`, 5-seed summary):**
   For any non-empty finite run set $S$ with per-seed errors $|e_i| \le M$, the sample mean satisfies:
   $$\left|\frac{1}{|S|} \sum_{i \in S} e_i\right| \le M$$

- **Lean 4 proofs (`lean/Gpr3d/PosterLayout.lean`):** `fitBoxDims_aspect`, `fitBoxDims_bounds_and_tight`, `fitBoxOrigin_contained`, `abs_sample_mean_le`.

---

## 4. `build_editable_poster.py` & `poster_icons.py` — Sensitivity Rescaling & Gabor Schematic Curves

1. **Dielectric Sensitivity Table Rescaling (`build_editable_poster.py` line 405):**
   Given a reconstructed depth $d_{\text{used}} = \frac{c_0 t_0}{2\sqrt{\varepsilon_{\text{used}}}}$, rescaling to any candidate fill-implied permittivity $\varepsilon_k > 0$ recovers the exact two-way depth at $\varepsilon_k$ without re-picking $t_0$:
   $$d_k = d_{\text{used}} \sqrt{\frac{\varepsilon_{\text{used}}}{\varepsilon_k}} = \frac{c_0 \, t_0}{2\sqrt{\varepsilon_k}}$$

2. **Aspect-Ratio Fit (`picture_fit`):** Identical geometry to `fit_box` above.

3. **Damped Gabor Radar Pulse (`poster_icons.py` `icon_record` line 44 & `generate_synthetic_series` line 168):**
   $$g(\tau) = A \exp(-\beta \tau^2) \sin(\omega \tau), \qquad |g(\tau)| \le A \quad (A \ge 0,\; \beta \ge 0)$$

- **Lean 4 proofs (`lean/Gpr3d/WaveKinematics.lean` & `PosterLayout.lean`):** `sensitivity_depth_rescale`, `fitBoxDims_aspect`, `abs_gaborPulse_le`.

---

## 5. `test_ds024_geom.py` & `test_field_path.py` — Survey Geometry & Bidirectional `.DZT` Ingestion

1. **Crossing Angle from Strike Slope (`test_ds024_geom.py` line 21):**
   $$\theta = \arctan(|s|) \implies \tan\theta = |s|, \qquad 0 \le \theta < \frac{\pi}{2}$$

2. **Bidirectional Zigzag Reversal Involution (`test_field_path.py` line 40, `load_dzt_series` line 87):**
   Flipping odd-numbered survey lines reverses continuous coordinate $x \mapsto L - x$ and discrete trace index $k \mapsto (n - 1) - k$ ($0 \le k < n$); applying reversal twice restores the original trace order identically:
   $$L - (L - x) = x, \qquad (n - 1) - \big((n - 1) - k\big) = k$$

- **Lean 4 proofs (`lean/Gpr3d/SyntheticGeometry.lean`):** `crossingAngle_spec`, `zigzag_metric_flip_involutive`, `flipTraceIndex_involutive`.

---

## 6. Verifying All Proofs Locally

```bash
# 1. Fetch prebuilt mathlib oleans (once)
(cd lean && lake exe cache get)

# 2. Build all Lean 4 modules and run the foundational-axioms audit
tests/run_lean.sh
```
