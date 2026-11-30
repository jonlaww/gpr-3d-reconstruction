# Parallel-Line GPR Reconstruction & Automated Subsurface Feature Metrology

Research poster project, Department of Electrical and Computer Engineering,
Prairie View A&M University. Author: Jonathan Lawson. Faculty advisor: Dr. Annamalai Annamalai.

The software turns parallel single-channel ground-penetrating-radar (GPR) scans into a 3D map
of buried objects, with depth, width and height for each one. It estimates the soil's radar
speed from the data and corrects that estimate for the pipe's angle and size.

**All results come from a computer simulation with a known answer. No field data were used.**

![Poster preview](poster/poster_v3_preview.png)

## Results (simulation, true soil dielectric constant 9.0)

| Quantity | Result |
|---|---|
| Soil dielectric constant found from the data | 9.50 |
| Pipe depth | 0.92 m (true 0.95 m) |
| Air-pocket depth | 1.33 m (true 1.35 m) |
| Height error (fill material known from the model) | 1.0 cm or less |
| Depth error at a 45° pipe angle, simple method | +47 % ± 8.6 % (5 noise runs) |
| Depth error at a 45° pipe angle, corrected method | −2 % ± 5 % (5 noise runs) |

Tables: `results/`. Figures: `figures/`. Poster: `poster/GPR_3D_Engineering_Poster_4col_final_v3.pptx`.

## Reproduce
Fixed noise seeds, so the commands below regenerate every CSV in `results/` exactly
(about 3 minutes). Outputs are written to `poster_assets/`.

    pip install -r requirements.txt
    python gpr_3d_pipeline.py --demo        # simulation, benchmark, 5-run angle test, figures
    python make_v1_slot_figs.py             # figures sized for the 4-column poster
    python fix_poster_consistency.py poster/GPR_3D_Engineering_Poster_4col_final.pptx \
           poster_v2.pptx ABSTRACT=30       # captions, fill disclosure, 5-run numbers
    python simplify_poster_text.py poster_v2.pptx poster_v3.pptx   # plain-language sections
    python build_editable_poster.py         # optional: an alternative poster layout

## Files
| File | Purpose |
|---|---|
| `gpr_3d_pipeline.py` | Simulation, signal clean-up, soil-speed fit, focusing (Stolt migration), target outlining, measurements, benchmark, angle test, figures. Also reads real GSSI `.DZT` files. |
| `make_v1_slot_figs.py` | 3D model, before/after scans and angle chart sized for the poster |
| `fix_poster_consistency.py` | Writes the consistency fixes into the poster |
| `simplify_poster_text.py` | Plain-language rewrite of the technical poster sections |
| `build_editable_poster.py`, `poster_icons.py` | Alternative poster layout with pipeline icons |
| `test_ds024_geom.py`, `test_field_path.py` | Tests of the `.DZT` reading path on simulated lines with the geometry of the GPRbase ds024 survey (no ds024 data used) |
| [`FORMULAS.md`](FORMULAS.md) | Plain-sheet mathematical formulas for every program in the repository, paired with exact Lean 4 theorem names |
| [`lean/`](lean/), [`tests/run_lean.sh`](tests/run_lean.sh) | Machine-checked Lean 4 (`v4.36.0` + `mathlib`) formal proofs and foundational-axiom audit for all 40 theorems |

## Mathematical Formulas & Lean 4 Proofs
Every equation used across the simulation, conditioning, slanted-hyperbola velocity inversion, Stolt $f\text{–}k$ migration, 2.5D strike interpolation, 3D metrology, and poster layout scripts is documented on a single reference sheet in [`FORMULAS.md`](FORMULAS.md) and formally proved in [`lean/Gpr3d/`](lean/Gpr3d):

- `Gpr3d/WaveKinematics.lean` — phase velocity, two-way depth, permittivity-mismatch depth scaling, sensitivity-table rescaling, crown-to-invert echo-delay pipe radius, and fill-corrected vertical height.
- `Gpr3d/SyntheticGeometry.lean` — zero-phase Ricker wavelet normalization/symmetry, slanted-pipe minimum Euclidean horizontal distance (`IsLeast`), cylinder crown range, dewow DC invariance, background layer cancellation, SEC gain bound, and zigzag scan reversal involutions.
- `Gpr3d/HyperbolaVelocity.lean` — exact slanted diffraction hyperbola, apparent velocity inflation $v\sqrt{1+s^2}$, naive permittivity bias $\varepsilon_r/(1+s^2)$, and crossing-angle depth overestimation $1/\cos\theta$.
- `Gpr3d/StoltMigration.lean` — exploding-reflector dispersion, exact calculus derivative $\partial\omega/\partial k_z$ (`HasDerivAt`) for the Stolt Jacobian, spatial Nyquist anti-aliasing bound, quarter-wavelength resolution, 2.5D strike alignment, and Varimax bounds ($1 \le V(e) \le N$).
- `Gpr3d/PosterLayout.lean` — distortion-free `fit_box` / `picture_fit` aspect-ratio preservation, tight bounding-box containment, multi-seed mean error bound, and Gabor pulse envelope bound.

To compile all Lean 4 proofs and run the axiom audit locally (requires [`elan`](https://github.com/leanprover/elan)):

    (cd lean && lake exe cache get)
    bash tests/run_lean.sh

## Method in brief
1. Clean the scans: align time zero to the ground surface, remove slow drift and flat layers.
2. Estimate soil radar speed from the curved echo of the pipe, correcting for pipe angle and size.
3. Focus the image: full 3D if the survey lines are closer than a quarter wavelength in the soil
   (about 4.6 cm at 350 MHz), otherwise line by line ("2.5D").
4. Outline each target where its echo is at least half its own peak strength.
5. Measure depth (first strong echo), width, and height (time between top and bottom echoes).

## Assumptions and limits
- Simple simulated physics: straight-line radar paths, one uniform soil.
- The soil-speed fit assumes the pipe is filled with plastic or dry material (dielectric constant 4),
  which matches the simulated pipe. Heights use each object's true fill from the model.
- The main run uses one noise realization; the angle test uses five.
- The next step is a field survey with at least one depth confirmed by digging or a locator.

## Funding
NCIT (TAMU–PVAMU) research.
