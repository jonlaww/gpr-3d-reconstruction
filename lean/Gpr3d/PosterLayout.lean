/-
Gpr3d.PosterLayout — aspect-ratio preserving bounding-box placement (`fit_box` /
`picture_fit`), multi-seed sweep summary bounds, and damped Gabor pulse envelope bounds
(`fix_poster_consistency.py`, `simplify_poster_text.py`, `build_editable_poster.py`,
`make_v1_slot_figs.py`, `poster_icons.py`).
-/
import Mathlib.Analysis.SpecialFunctions.ExpDeriv
import Mathlib.Analysis.SpecialFunctions.Trigonometric.Basic
import Mathlib.Algebra.Order.BigOperators.Group.Finset
import Mathlib.Algebra.BigOperators.Ring.Finset
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Ring

namespace Gpr3d

/-- Aspect-ratio preserving width/height `(pw, ph)` for an image of aspect `a = W0 / H0`
inside a target slot `(w, h)` (`fix_poster_consistency.py` lines 98–103,
`simplify_poster_text.py` lines 91–94, `build_editable_poster.py` lines 132–140). -/
noncomputable def fitBoxDims (a w h : ℝ) : ℝ × ℝ :=
  if w / a ≤ h then (w, w / a) else (h * a, h)

/-- Centered top-left placement `(x, y)` inside slot `(l, t, w, h)`
(`fix_poster_consistency.py` line 103, `build_editable_poster.py` line 144). -/
noncomputable def fitBoxOrigin (a l t w h : ℝ) : ℝ × ℝ :=
  let d := fitBoxDims a w h
  (l + (w - d.1) / 2, t + (h - d.2) / 2)

/-- **Exact aspect-ratio preservation.** `fitBoxDims` preserves `pw / ph = a` without
distortion in both branches (`w / a ≤ h` and `w / a > h`). -/
theorem fitBoxDims_aspect (a w h : ℝ) (ha : 0 < a) (hw : 0 < w) (hh : 0 < h) :
    (fitBoxDims a w h).1 / (fitBoxDims a w h).2 = a := by
  unfold fitBoxDims
  have ha_ne : a ≠ 0 := ne_of_gt ha
  have hw_ne : w ≠ 0 := ne_of_gt hw
  have hh_ne : h ≠ 0 := ne_of_gt hh
  split_ifs
  · dsimp only
    field_simp
  · dsimp only
    field_simp

/-- **Slot containment and tight contact.** Fitted dimensions `(pw, ph)` are strictly
positive, never exceed `(w, h)`, and touch at least one boundary (`pw = w ∨ ph = h`). -/
theorem fitBoxDims_bounds_and_tight (a w h : ℝ) (ha : 0 < a) (hw : 0 < w) (hh : 0 < h) :
    let d := fitBoxDims a w h
    0 < d.1 ∧ d.1 ≤ w ∧ 0 < d.2 ∧ d.2 ≤ h ∧ (d.1 = w ∨ d.2 = h) := by
  dsimp only
  unfold fitBoxDims
  split_ifs with hcond
  · refine ⟨hw, le_rfl, div_pos hw ha, hcond, Or.inl rfl⟩
  · have hcond' : h < w / a := lt_of_not_ge hcond
    have hha : h * a ≤ w := by
      have hmul := mul_le_mul_of_nonneg_right (le_of_lt hcond') (le_of_lt ha)
      have hsimp : w / a * a = w := div_mul_cancel₀ w (ne_of_gt ha)
      linarith
    refine ⟨mul_pos hh ha, hha, hh, le_rfl, Or.inr rfl⟩

/-- **Centered bounding-box inclusion.** The placed rectangle `[x, x + pw] × [y, y + ph]`
lies completely inside `[l, l + w] × [t, t + h]`. -/
theorem fitBoxOrigin_contained (a l t w h : ℝ) (ha : 0 < a) (hw : 0 < w) (hh : 0 < h) :
    let d := fitBoxDims a w h
    let o := fitBoxOrigin a l t w h
    l ≤ o.1 ∧ o.1 + d.1 ≤ l + w ∧ t ≤ o.2 ∧ o.2 + d.2 ≤ t + h := by
  have hb := fitBoxDims_bounds_and_tight a w h ha hw hh
  dsimp only at hb ⊢
  unfold fitBoxOrigin
  dsimp only
  rcases hb with ⟨_, hdw, _, hdh, _⟩
  refine ⟨by linarith, by linarith, by linarith, by linarith⟩

/-- **Multi-seed mean error bound.** If every seed run `i ∈ S` (`S` non-empty) has absolute
error `|err i| ≤ M`, then the sample mean error satisfies `|(∑ err_i) / |S|| ≤ M`
(`velocity_angle_sweep` lines 881–887, `fix_poster_consistency.py` lines 31–33). -/
theorem abs_sample_mean_le {ι : Type*} (S : Finset ι) (hS : S.Nonempty)
    (err : ι → ℝ) (M : ℝ) (hbound : ∀ i ∈ S, |err i| ≤ M) :
    |(∑ i ∈ S, err i) / (S.card : ℝ)| ≤ M := by
  have hN_pos : (0 : ℝ) < (S.card : ℝ) := Nat.cast_pos.mpr hS.card_pos
  rw [abs_div, abs_of_pos hN_pos, div_le_iff₀ hN_pos]
  calc |∑ i ∈ S, err i|
      ≤ ∑ i ∈ S, |err i| := Finset.abs_sum_le_sum_abs err S
    _ ≤ ∑ _i ∈ S, M := Finset.sum_le_sum hbound
    _ = (S.card : ℝ) * M := by rw [Finset.sum_const, nsmul_eq_mul]
    _ = M * (S.card : ℝ) := by ring

/-- Damped Gabor radar pulse `A * exp(-β * τ²) * sin(ω * τ)` used for ground-wave clutter
and radargram schematic icons (`generate_synthetic_series` line 168, `poster_icons.py` line 44). -/
noncomputable def gaborPulse (A beta omega tau : ℝ) : ℝ :=
  A * Real.exp (-(beta * tau ^ 2)) * Real.sin (omega * tau)

/-- **Gabor pulse amplitude bound.** For `A ≥ 0` and damping `beta ≥ 0`,
`|gaborPulse A beta omega tau| ≤ A` for all `tau`. -/
theorem abs_gaborPulse_le (A beta omega tau : ℝ) (hA : 0 ≤ A) (hbeta : 0 ≤ beta) :
    |gaborPulse A beta omega tau| ≤ A := by
  unfold gaborPulse
  rw [abs_mul, abs_mul, abs_of_nonneg hA, abs_of_pos (Real.exp_pos _)]
  have hexp_le : Real.exp (-(beta * tau ^ 2)) ≤ 1 := by
    rw [Real.exp_le_one_iff]
    have hbt : 0 ≤ beta * tau ^ 2 := mul_nonneg hbeta (sq_nonneg tau)
    linarith
  have hsin_le : |Real.sin (omega * tau)| ≤ 1 := Real.abs_sin_le_one (omega * tau)
  have hprod : Real.exp (-(beta * tau ^ 2)) * |Real.sin (omega * tau)| ≤ 1 := by
    calc Real.exp (-(beta * tau ^ 2)) * |Real.sin (omega * tau)|
        ≤ 1 * 1 := mul_le_mul hexp_le hsin_le (abs_nonneg _) zero_le_one
      _ = 1 := one_mul 1
  calc A * Real.exp (-(beta * tau ^ 2)) * |Real.sin (omega * tau)|
      = A * (Real.exp (-(beta * tau ^ 2)) * |Real.sin (omega * tau)|) := by ring
    _ ≤ A * 1 := mul_le_mul_of_nonneg_left hprod hA
    _ = A := mul_one A

end Gpr3d
