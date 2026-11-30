/-
Gpr3d.WaveKinematics — electromagnetic wave propagation, two-way travel-time depth,
permittivity-mismatch scaling, crown-to-invert echo-delay pipe radius, and
fill-corrected vertical metrology (`gpr_3d_pipeline.py`, `build_editable_poster.py`).

Scope: exact real arithmetic over positive wave speeds and relative permittivities.
-/
import Mathlib.Analysis.Real.Sqrt
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Ring

namespace Gpr3d

/-- Electromagnetic phase speed `v = c0 / √eps` in a lossless non-magnetic medium
(`gpr_3d_pipeline.py`: `generate_synthetic_series`, `run_chain`, `velocity_angle_sweep`). -/
noncomputable def waveSpeed (c0 eps : ℝ) : ℝ := c0 / √eps

/-- Monostatic two-way travel-time depth `z = v * t / 2`
(`gpr_3d_pipeline.py`: `stolt_migrate`, `migrate_2p5d`, `fit_velocity_hyperbola`). -/
noncomputable def twoWayDepth (v t : ℝ) : ℝ := v * t / 2

/-- Crown-to-invert two-way echo delay `Δt = 4 * r * √epsFill / c0` across a cylinder of
radius `r` filled with dielectric `epsFill` (`generate_synthetic_series` line 152). -/
noncomputable def twoWayEchoDelay (c0 r epsFill : ℝ) : ℝ := 4 * r * √epsFill / c0

/-- Pipe radius recovered from crown-to-invert echo delay `r = c0 * Δt / (4 * √epsFill)`
(`fit_velocity_hyperbola` line 394). -/
noncomputable def radiusFromEchoDelay (c0 dtEcho epsFill : ℝ) : ℝ :=
  c0 * dtEcho / (4 * √epsFill)

/-- **Positive wave speed.** If `c0 > 0` and `eps > 0`, then `waveSpeed c0 eps > 0`. -/
theorem waveSpeed_pos (c0 eps : ℝ) (hc0 : 0 < c0) (heps : 0 < eps) :
    0 < waveSpeed c0 eps := by
  unfold waveSpeed
  have hs : 0 < √eps := Real.sqrt_pos.mpr heps
  positivity

/-- **Explicit two-way depth formula** `z = c0 * t / (2 * √eps)`. -/
theorem twoWayDepth_eq_c0 (c0 eps t : ℝ) :
    twoWayDepth (waveSpeed c0 eps) t = c0 * t / (2 * √eps) := by
  unfold twoWayDepth waveSpeed
  ring

/-- **Depth scaling under permittivity mismatch.** Reconstructing at estimated dielectric
`epsHat` when true soil dielectric is `eps` scales every depth by `√(eps / epsHat)`
(`velocity_angle_sweep` lines 870–871). -/
theorem depth_ratio_eq_sqrt_eps_ratio (c0 eps epsHat t : ℝ)
    (hc0 : c0 ≠ 0) (ht : t ≠ 0) (heps : 0 < eps) (hepsHat : 0 < epsHat) :
    twoWayDepth (waveSpeed c0 epsHat) t / twoWayDepth (waveSpeed c0 eps) t = √(eps / epsHat) := by
  unfold twoWayDepth waveSpeed
  rw [Real.sqrt_div (le_of_lt heps)]
  have hs : √eps ≠ 0 := ne_of_gt (Real.sqrt_pos.mpr heps)
  have hsHat : √epsHat ≠ 0 := ne_of_gt (Real.sqrt_pos.mpr hepsHat)
  field_simp

/-- **Relative depth error under permittivity mismatch** `(zHat - z) / z = √(eps / epsHat) - 1`
(`velocity_angle_sweep` lines 870–871). -/
theorem rel_depth_error_eq (c0 eps epsHat t : ℝ)
    (hc0 : c0 ≠ 0) (ht : t ≠ 0) (heps : 0 < eps) (hepsHat : 0 < epsHat) :
    (twoWayDepth (waveSpeed c0 epsHat) t - twoWayDepth (waveSpeed c0 eps) t) /
      twoWayDepth (waveSpeed c0 eps) t = √(eps / epsHat) - 1 := by
  have hz : twoWayDepth (waveSpeed c0 eps) t ≠ 0 := by
    unfold twoWayDepth waveSpeed
    have hs : √eps ≠ 0 := ne_of_gt (Real.sqrt_pos.mpr heps)
    exact div_ne_zero (mul_ne_zero (div_ne_zero hc0 hs) ht) two_ne_zero
  rw [sub_div, div_self hz, depth_ratio_eq_sqrt_eps_ratio c0 eps epsHat t hc0 ht heps hepsHat]

/-- **Poster sensitivity-table depth rescaling.** Rescaling a depth `dUsed` measured at
`epsUsed` by `√(epsUsed / epsAlt)` recovers the exact two-way depth at `epsAlt`
without re-picking `t0` (`build_editable_poster.py` line 405). -/
theorem sensitivity_depth_rescale (c0 epsUsed epsAlt t0 : ℝ)
    (hepsUsed : 0 < epsUsed) (hepsAlt : 0 < epsAlt) :
    twoWayDepth (waveSpeed c0 epsUsed) t0 * √(epsUsed / epsAlt) =
      twoWayDepth (waveSpeed c0 epsAlt) t0 := by
  unfold twoWayDepth waveSpeed
  rw [Real.sqrt_div (le_of_lt hepsUsed)]
  have hsUsed : √epsUsed ≠ 0 := ne_of_gt (Real.sqrt_pos.mpr hepsUsed)
  have hsAlt : √epsAlt ≠ 0 := ne_of_gt (Real.sqrt_pos.mpr hepsAlt)
  field_simp

/-- **Crown-to-invert echo-delay pipe radius recovery.** Subtracting the crown arrival
`tTop = tGw + 2 * R / waveSpeed c0 epsHost` from the invert arrival
`tBot = tTop + 4 * r / waveSpeed c0 epsFill` cancels `tGw`, range `R`, and host soil
dielectric `epsHost`, recovering `r` exactly (`fit_velocity_hyperbola` line 394). -/
theorem echo_delay_radius_host_invariant (c0 tGw R r epsHost epsFill : ℝ)
    (hc0 : c0 ≠ 0) (hepsFill : 0 < epsFill) :
    let tTop := tGw + 2 * R / waveSpeed c0 epsHost
    let tBot := tTop + 4 * r / waveSpeed c0 epsFill
    radiusFromEchoDelay c0 (tBot - tTop) epsFill = r := by
  dsimp only
  unfold radiusFromEchoDelay waveSpeed
  have hsFill : √epsFill ≠ 0 := ne_of_gt (Real.sqrt_pos.mpr hepsFill)
  field_simp
  ring

/-- **Fill-corrected vertical thickness.** Multiplying apparent host-migrated height
`Δz_app = waveSpeed c0 epsHost * dt / 2` by `√(epsHost / epsFill)` recovers the true
interior vertical chord `waveSpeed c0 epsFill * dt / 2` (`segment_and_measure` line 501). -/
theorem fill_corrected_height_eq (c0 epsHost epsFill dt : ℝ)
    (hepsHost : 0 < epsHost) (hepsFill : 0 < epsFill) :
    twoWayDepth (waveSpeed c0 epsHost) dt * √(epsHost / epsFill) =
      twoWayDepth (waveSpeed c0 epsFill) dt :=
  sensitivity_depth_rescale c0 epsHost epsFill dt hepsHost hepsFill

end Gpr3d
