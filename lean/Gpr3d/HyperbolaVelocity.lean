/-
Gpr3d.HyperbolaVelocity — slanted-target diffraction kinematics, apparent-velocity
inflation `v * √(1 + s²)`, naive permittivity underestimation `eps / (1 + s²)`,
and crossing-angle depth overestimation `1 / cos θ` (`gpr_3d_pipeline.py`,
`make_v1_slot_figs.py`).
-/
import Gpr3d.WaveKinematics
import Mathlib.Analysis.SpecialFunctions.Trigonometric.Basic
import Mathlib.Analysis.Real.Sqrt
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Ring

namespace Gpr3d

/-- Two-way travel-time curve over a slanted cylinder of radius `r`, strike slope `s`,
crown apex `(x0, t0)`, and soil wave speed `v` (`fit_velocity_hyperbola` lines 396–397). -/
noncomputable def cylinderTravelTime (v t0 x0 s r x : ℝ) : ℝ :=
  t0 + 2 / v * (√((x - x0) ^ 2 / (1 + s ^ 2) + (v * t0 / 2 + r) ^ 2) - (v * t0 / 2 + r))

/-- Point-diffractor (`r = 0`) travel-time curve over a slanted linear scatterer
(`fit_velocity_hyperbola` line 356, `make_v1_slot_figs.py` line 154). -/
noncomputable def slantedPointTravelTime (v t0 x0 s x : ℝ) : ℝ :=
  cylinderTravelTime v t0 x0 s 0 x

/-- Apparent B-scan hyperbola velocity `v_app = v * √(1 + s²)` induced by crossing a
target with strike slope `s = tan θ` (`fit_velocity_hyperbola` lines 356–360). -/
noncomputable def apparentVelocity (v s : ℝ) : ℝ := v * √(1 + s ^ 2)

/-- **Cylinder travel-time apex.** At `x = x0`, `cylinderTravelTime` equals `t0`
for any radius `r` and slope `s`. -/
theorem cylinderTravelTime_apex (v t0 x0 s r : ℝ) (hzr : 0 ≤ v * t0 / 2 + r) :
    cylinderTravelTime v t0 x0 s r x0 = t0 := by
  unfold cylinderTravelTime
  simp [Real.sqrt_sq hzr]

/-- **Cylinder travel-time minimum.** `t0` is a global lower bound of `cylinderTravelTime`
along the B-scan when `v > 0` and `v * t0 / 2 + r ≥ 0`. -/
theorem cylinderTravelTime_ge_t0 (v t0 x0 s r x : ℝ)
    (hv : 0 < v) (hzr : 0 ≤ v * t0 / 2 + r) :
    t0 ≤ cylinderTravelTime v t0 x0 s r x := by
  unfold cylinderTravelTime
  have hdiv : 0 ≤ (x - x0) ^ 2 / (1 + s ^ 2) := by positivity
  have hle : (v * t0 / 2 + r) ^ 2 ≤ (x - x0) ^ 2 / (1 + s ^ 2) + (v * t0 / 2 + r) ^ 2 :=
    le_add_of_nonneg_left hdiv
  have hsqrt : v * t0 / 2 + r ≤ √((x - x0) ^ 2 / (1 + s ^ 2) + (v * t0 / 2 + r) ^ 2) := by
    calc v * t0 / 2 + r = √((v * t0 / 2 + r) ^ 2) := (Real.sqrt_sq hzr).symm
      _ ≤ √((x - x0) ^ 2 / (1 + s ^ 2) + (v * t0 / 2 + r) ^ 2) := Real.sqrt_le_sqrt hle
  have h2v : 0 ≤ 2 / v := by positivity
  nlinarith

/-- Explicit radical form of `slantedPointTravelTime` when `r = 0`. -/
theorem slantedPointTravelTime_eq (v t0 x0 s x : ℝ) (hv : 0 < v) :
    slantedPointTravelTime v t0 x0 s x =
      (2 / v) * √((x - x0) ^ 2 / (1 + s ^ 2) + (v * t0 / 2) ^ 2) := by
  unfold slantedPointTravelTime cylinderTravelTime
  simp only [add_zero]
  have hvne : v ≠ 0 := ne_of_gt hv
  field_simp
  ring

/-- **Exact slanted-diffractor hyperbola equation.** For `r = 0`, `t(x)²` is a pure
hyperbola with apparent velocity `v_app = v * √(1 + s²)`:
`t(x)² = t0² + 4 * (x - x0)² / (v * √(1 + s²))²`
(`fit_velocity_hyperbola` line 356, `make_v1_slot_figs.py` line 154). -/
theorem slanted_point_hyperbola_sq (v t0 x0 s x : ℝ) (hv : 0 < v) :
    (slantedPointTravelTime v t0 x0 s x) ^ 2 =
      t0 ^ 2 + 4 * (x - x0) ^ 2 / (apparentVelocity v s) ^ 2 := by
  rw [slantedPointTravelTime_eq v t0 x0 s x hv]
  unfold apparentVelocity
  have hrad : 0 ≤ (x - x0) ^ 2 / (1 + s ^ 2) + (v * t0 / 2) ^ 2 := by positivity
  have hs0 : 0 ≤ 1 + s ^ 2 := by positivity
  have hvne : v ≠ 0 := ne_of_gt hv
  have hsne : 1 + s ^ 2 ≠ 0 := by positivity
  rw [mul_pow, Real.sq_sqrt hrad, mul_pow, Real.sq_sqrt hs0]
  field_simp
  ring

/-- **Strict depth overestimation for oblique pipes.** Whenever `s ≠ 0`, the uncorrected
depth factor satisfies `1 < √(1 + s²)`. -/
theorem naive_depth_factor_gt_one (s : ℝ) (hs : s ≠ 0) :
    1 < √(1 + s ^ 2) := by
  have hs2 : 0 < s ^ 2 := sq_pos_of_ne_zero hs
  calc (1 : ℝ) = √1 := Real.sqrt_one.symm
    _ < √(1 + s ^ 2) := Real.sqrt_lt_sqrt zero_le_one (by linarith)

/-- **Apparent velocity inflation.** Any oblique crossing (`s ≠ 0`) strictly inflates
apparent B-scan velocity `apparentVelocity v s > v`. -/
theorem apparentVelocity_gt (v s : ℝ) (hv : 0 < v) (hs : s ≠ 0) :
    v < apparentVelocity v s := by
  unfold apparentVelocity
  have hgt1 := naive_depth_factor_gt_one s hs
  nlinarith

/-- **Naive permittivity underestimation.** Treating `apparentVelocity` as the true soil
speed biases estimated dielectric downward to `eps / (1 + s²)`
(`fit_velocity_hyperbola` line 360). -/
theorem naive_eps_eq (c0 eps s : ℝ) (hc0 : c0 ≠ 0) (heps : 0 < eps) :
    c0 ^ 2 / (apparentVelocity (waveSpeed c0 eps) s) ^ 2 = eps / (1 + s ^ 2) := by
  unfold apparentVelocity waveSpeed
  have hs0 : 0 ≤ 1 + s ^ 2 := by positivity
  have hsne : 1 + s ^ 2 ≠ 0 := by positivity
  have heps0 : 0 ≤ eps := le_of_lt heps
  have hsqrt_ne : √eps ≠ 0 := ne_of_gt (Real.sqrt_pos.mpr heps)
  rw [mul_pow, div_pow, Real.sq_sqrt heps0, Real.sq_sqrt hs0]
  field_simp

/-- **Naive crossing-angle depth overestimate.** Migrating with the uncorrected dielectric
`eps / (1 + s²)` overestimates true target depth by the factor `√(1 + s²)`
(`velocity_angle_sweep` lines 870–871). -/
theorem naive_depth_overestimate_factor (c0 eps s t : ℝ)
    (hc0 : c0 ≠ 0) (ht : t ≠ 0) (heps : 0 < eps) :
    twoWayDepth (waveSpeed c0 (eps / (1 + s ^ 2))) t /
      twoWayDepth (waveSpeed c0 eps) t = √(1 + s ^ 2) := by
  have hs_pos : 0 < 1 + s ^ 2 := by positivity
  have heps_naive : 0 < eps / (1 + s ^ 2) := div_pos heps hs_pos
  rw [depth_ratio_eq_sqrt_eps_ratio c0 eps (eps / (1 + s ^ 2)) t hc0 ht heps heps_naive]
  have heps_ne : eps ≠ 0 := ne_of_gt heps
  have hsimp : eps / (eps / (1 + s ^ 2)) = 1 + s ^ 2 := by field_simp
  rw [hsimp]

/-- **Secant law for crossing angle `θ`.** Setting `s = tan θ` with `cos θ > 0` yields
`√(1 + tan² θ) = 1 / cos θ` (at `θ = 45°`, `1 / cos 45° = √2 ≈ 1.414`, explaining the
theoretical `+41.4%` baseline of the 5-seed angle sweep). -/
theorem slope_factor_eq_inv_cos (theta : ℝ) (hcos : 0 < Real.cos theta) :
    √(1 + Real.tan theta ^ 2) = 1 / Real.cos theta := by
  have hcos_ne : Real.cos theta ≠ 0 := ne_of_gt hcos
  have hid : 1 + Real.tan theta ^ 2 = (1 / Real.cos theta) ^ 2 := by
    rw [Real.tan_eq_sin_div_cos]
    have hsc := Real.sin_sq_add_cos_sq theta
    field_simp
    linarith
  rw [hid, Real.sqrt_sq (by positivity)]

end Gpr3d
