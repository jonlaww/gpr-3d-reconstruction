/-
Gpr3d.StoltMigration — exploding-reflector Stolt f–k dispersion, exact Jacobian
derivative `∂ω/∂kz`, spatial Nyquist anti-aliasing criterion, quarter-wavelength
vertical resolution, 2.5D strike-aligned interpolation, and Varimax focusing bounds
(`gpr_3d_pipeline.py`, `make_v1_slot_figs.py`).
-/
import Gpr3d.WaveKinematics
import Mathlib.Analysis.SpecialFunctions.Pow.Deriv
import Mathlib.Analysis.SpecialFunctions.Sqrt
import Mathlib.Analysis.SpecialFunctions.Trigonometric.Basic
import Mathlib.Analysis.Real.Sqrt
import Mathlib.Algebra.Order.BigOperators.Group.Finset
import Mathlib.Algebra.BigOperators.Ring.Finset
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Ring

namespace Gpr3d

/-- Exploding-reflector Stolt radial frequency mapping
`ω(kx, ky, kz) = (v / 2) * √(kx² + ky² + kz²)` (`stolt_migrate` lines 224, 235). -/
noncomputable def stoltOmega (v kx ky kz : ℝ) : ℝ :=
  (v / 2) * √(kx ^ 2 + ky ^ 2 + kz ^ 2)

/-- **Stolt dispersion equivalence.** For `v > 0` and `ω ≥ 0`, the forward mapping
`ω = (v / 2) * √(kx² + ky² + kz²)` holds iff `ω² = (v / 2)² * (kx² + ky² + kz²)`. -/
theorem stolt_dispersion_iff (v omega kx ky kz : ℝ) (hv : 0 < v) (homega : 0 ≤ omega) :
    omega = stoltOmega v kx ky kz ↔
      omega ^ 2 = (v / 2) ^ 2 * (kx ^ 2 + ky ^ 2 + kz ^ 2) := by
  unfold stoltOmega
  have hk0 : 0 ≤ kx ^ 2 + ky ^ 2 + kz ^ 2 := by positivity
  have hrhs0 : 0 ≤ (v / 2) * √(kx ^ 2 + ky ^ 2 + kz ^ 2) := by positivity
  constructor
  · intro h
    rw [h, mul_pow, Real.sq_sqrt hk0]
  · intro h
    have hsq : √(omega ^ 2) = √(((v / 2) * √(kx ^ 2 + ky ^ 2 + kz ^ 2)) ^ 2) := by
      rw [mul_pow, Real.sq_sqrt hk0, h]
    rwa [Real.sqrt_sq homega, Real.sqrt_sq hrhs0] at hsq

/-- **Stolt Jacobian factor (`∂ω/∂kz`).** Differentiating `stoltOmega v kx ky kz` with
respect to vertical wavenumber `kz` yields `(v / 2) * kz / √(kx² + ky² + kz²)`, which
supplies the `kz / k` obliquity/Jacobian weight in `stolt_migrate` (line 240). -/
theorem stolt_hasDerivAt_kz (v kx ky kz : ℝ) (hk : 0 < kx ^ 2 + ky ^ 2 + kz ^ 2) :
    HasDerivAt (fun q => stoltOmega v kx ky q)
      ((v / 2) * kz / √(kx ^ 2 + ky ^ 2 + kz ^ 2)) kz := by
  unfold stoltOmega
  have hpoly : HasDerivAt (fun q : ℝ => (kx ^ 2 + ky ^ 2) + q ^ 2) (0 + 2 * kz ^ 1) kz :=
    (hasDerivAt_const kz (kx ^ 2 + ky ^ 2)).add (hasDerivAt_pow 2 kz)
  have hsqrt := hpoly.sqrt (ne_of_gt hk)
  have hmul := hsqrt.const_mul (v / 2)
  refine hmul.congr_deriv ?_
  have hkne : √(kx ^ 2 + ky ^ 2 + kz ^ 2) ≠ 0 := ne_of_gt (Real.sqrt_pos.mpr hk)
  field_simp
  ring

/-- **Spatial Nyquist anti-aliasing bound.** If cross-line spacing satisfies
`0 < dy ≤ v / (4 * fMax)`, then for every frequency `0 ≤ f ≤ fMax` and reflector dip
factor `sinAlpha ≤ 1`, the two-way horizontal wavenumber
`ky = 2 * (2π f / v) * sinAlpha` lies within the Nyquist limit `π / dy`
(`gpr_3d_pipeline.py` `main` lines 997–999). -/
theorem spatial_nyquist_unaliased (v f fMax sinAlpha dy : ℝ)
    (hv : 0 < v) (hfMax : 0 < fMax) (hf0 : 0 ≤ f) (hf : f ≤ fMax)
    (hsin1 : sinAlpha ≤ 1)
    (hdy0 : 0 < dy) (hdy : dy ≤ v / (4 * fMax)) :
    2 * (2 * Real.pi * f) / v * sinAlpha ≤ Real.pi / dy := by
  have hpi : 0 < Real.pi := Real.pi_pos
  have hfsin : f * sinAlpha ≤ fMax := by nlinarith
  have hstep1 : 2 * (2 * Real.pi * f) / v * sinAlpha ≤ 4 * Real.pi * fMax / v := by
    have h4piv : 0 ≤ 4 * Real.pi / v := by positivity
    calc 2 * (2 * Real.pi * f) / v * sinAlpha
        = (4 * Real.pi / v) * (f * sinAlpha) := by ring
      _ ≤ (4 * Real.pi / v) * fMax := mul_le_mul_of_nonneg_left hfsin h4piv
      _ = 4 * Real.pi * fMax / v := by ring
  have hstep2 : 4 * Real.pi * fMax / v ≤ Real.pi / dy := by
    rw [div_le_div_iff₀ hv hdy0]
    have hmul : 4 * fMax * dy ≤ v := by
      have h4f : 0 < 4 * fMax := by positivity
      calc 4 * fMax * dy ≤ 4 * fMax * (v / (4 * fMax)) :=
            mul_le_mul_of_nonneg_left hdy (le_of_lt h4f)
        _ = v := by field_simp
    nlinarith
  exact le_trans hstep1 hstep2

/-- **Quarter-wavelength vertical resolution limit.** At center frequency `fc` in host
dielectric `eps`, `λ / 4 = (v / fc) / 4 = c0 / (4 * fc * √eps)`
(`segment_and_measure` line 499, `make_v1_slot_figs.py` line 66). -/
theorem quarter_wave_resolution_eq (c0 eps fc : ℝ) :
    (waveSpeed c0 eps / fc) / 4 = c0 / (4 * fc * √eps) := by
  unfold waveSpeed
  ring

/-- **2.5D strike-aligned interpolation identity.** For a linear target at `xc(y) = x0 + s*y`
between adjacent B-scans `y0` and `y1` (`dy = y1 - y0`), shifting line `y0` by `+s * w * dy`
and line `y1` by `-s * (1 - w) * dy` aligns both envelopes at `xc((1 - w)*y0 + w*y1)`
(`migrate_2p5d` lines 281–285). -/
theorem strike_shift_alignment (x0 s y0 y1 w : ℝ) :
    let y := (1 - w) * y0 + w * y1
    let dy := y1 - y0
    (x0 + s * y0) + s * w * dy = x0 + s * y ∧
      (x0 + s * y1) - s * (1 - w) * dy = x0 + s * y := by
  dsimp only
  constructor <;> ring

/-- Discrete Varimax focusing sharpness `N * (∑ e_i⁴) / (∑ e_i²)²`
(`estimate_eps_by_focusing` line 303). -/
noncomputable def varimax {ι : Type*} (S : Finset ι) (e : ι → ℝ) : ℝ :=
  (S.card : ℝ) * (∑ i ∈ S, (e i) ^ 4) / (∑ i ∈ S, (e i) ^ 2) ^ 2

/-- **Varimax scale invariance.** Scaling an envelope volume by any nonzero constant `a`
leaves the Varimax focusing score unchanged (`varimax S (a • e) = varimax S e`). -/
theorem varimax_scale_invariant {ι : Type*} (S : Finset ι) (e : ι → ℝ) (a : ℝ) (ha : a ≠ 0) :
    varimax S (fun i => a * e i) = varimax S e := by
  unfold varimax
  have h4 : ∑ i ∈ S, (a * e i) ^ 4 = a ^ 4 * ∑ i ∈ S, (e i) ^ 4 := by
    rw [Finset.mul_sum]
    refine Finset.sum_congr rfl fun i _ => ?_
    ring
  have h2 : ∑ i ∈ S, (a * e i) ^ 2 = a ^ 2 * ∑ i ∈ S, (e i) ^ 2 := by
    rw [Finset.mul_sum]
    refine Finset.sum_congr rfl fun i _ => ?_
    ring
  rw [h4, h2]
  have ha4 : a ^ 4 ≠ 0 := pow_ne_zero 4 ha
  calc (S.card : ℝ) * (a ^ 4 * ∑ i ∈ S, e i ^ 4) / (a ^ 2 * ∑ i ∈ S, e i ^ 2) ^ 2
      = (a ^ 4 * ((S.card : ℝ) * ∑ i ∈ S, e i ^ 4)) /
          (a ^ 4 * (∑ i ∈ S, e i ^ 2) ^ 2) := by ring
    _ = (S.card : ℝ) * (∑ i ∈ S, e i ^ 4) / (∑ i ∈ S, e i ^ 2) ^ 2 :=
          mul_div_mul_left _ _ ha4

/-- **Varimax sharp bounds (`1 ≤ V(e) ≤ N`).** For any non-zero envelope `e` on `S`,
the Varimax criterion is bounded below by `1` (uniform energy) and above by `S.card`
(single-voxel impulse focus) (`estimate_eps_by_focusing` line 303). -/
theorem varimax_bounds {ι : Type*} (S : Finset ι) (e : ι → ℝ)
    (he : 0 < ∑ i ∈ S, (e i) ^ 2) :
    1 ≤ varimax S e ∧ varimax S e ≤ (S.card : ℝ) := by
  unfold varimax
  set sum2 : ℝ := ∑ i ∈ S, (e i) ^ 2
  set sum4 : ℝ := ∑ i ∈ S, (e i) ^ 4
  have hS_nonempty : S.Nonempty := by
    by_contra hEmpty
    rw [Finset.not_nonempty_iff_eq_empty] at hEmpty
    subst hEmpty
    simp [sum2] at he
  have hN_pos : (0 : ℝ) < (S.card : ℝ) := Nat.cast_pos.mpr hS_nonempty.card_pos
  have hN_ne : (S.card : ℝ) ≠ 0 := ne_of_gt hN_pos
  have hden_pos : 0 < sum2 ^ 2 := sq_pos_of_pos he
  constructor
  · -- Lower bound `1 ≤ N * sum4 / sum2²` via non-negativity of `∑ (e_i² - sum2 / N)²`.
    rw [le_div_iff₀ hden_pos, one_mul]
    have hvar : 0 ≤ ∑ i ∈ S, ((e i) ^ 2 - sum2 / (S.card : ℝ)) ^ 2 :=
      Finset.sum_nonneg fun i _ => sq_nonneg _
    have hexp : ∑ i ∈ S, ((e i) ^ 2 - sum2 / (S.card : ℝ)) ^ 2 =
        sum4 - sum2 ^ 2 / (S.card : ℝ) := by
      have hterm : ∀ i ∈ S, ((e i) ^ 2 - sum2 / (S.card : ℝ)) ^ 2 =
          (e i) ^ 4 - 2 * (sum2 / (S.card : ℝ)) * (e i) ^ 2 + (sum2 / (S.card : ℝ)) ^ 2 := by
        intro i _
        ring
      rw [Finset.sum_congr rfl hterm, Finset.sum_add_distrib, Finset.sum_sub_distrib,
        ← Finset.mul_sum, Finset.sum_const, nsmul_eq_mul]
      change sum4 - 2 * (sum2 / (S.card : ℝ)) * sum2 +
        (S.card : ℝ) * (sum2 / (S.card : ℝ)) ^ 2 = sum4 - sum2 ^ 2 / (S.card : ℝ)
      field_simp
      ring
    rw [hexp] at hvar
    have hmul := mul_le_mul_of_nonneg_left hvar (le_of_lt hN_pos)
    have hsimp : (S.card : ℝ) * (sum4 - sum2 ^ 2 / (S.card : ℝ)) =
        (S.card : ℝ) * sum4 - sum2 ^ 2 := by
      field_simp
    linarith
  · -- Upper bound `N * sum4 / sum2² ≤ N` via `sum4 ≤ sum2²` for non-negative `e_i²`.
    rw [div_le_iff₀ hden_pos]
    have hsum4_le : sum4 ≤ sum2 ^ 2 := by
      have hle_each : ∀ i ∈ S, (e i) ^ 4 ≤ (e i) ^ 2 * sum2 := by
        intro i hi
        have hisub : (e i) ^ 2 ≤ sum2 :=
          Finset.single_le_sum (fun j _ => sq_nonneg (e j)) hi
        calc (e i) ^ 4 = (e i) ^ 2 * (e i) ^ 2 := by ring
          _ ≤ (e i) ^ 2 * sum2 := mul_le_mul_of_nonneg_left hisub (sq_nonneg (e i))
      calc sum4 = ∑ i ∈ S, (e i) ^ 4 := rfl
        _ ≤ ∑ i ∈ S, (e i) ^ 2 * sum2 := Finset.sum_le_sum hle_each
        _ = (∑ i ∈ S, (e i) ^ 2) * sum2 := (Finset.sum_mul S (fun i => (e i) ^ 2) sum2).symm
        _ = sum2 ^ 2 := by ring
    nlinarith

end Gpr3d
