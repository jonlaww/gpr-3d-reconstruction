/-
Gpr3d.SyntheticGeometry — synthetic forward-model wavelets, slanted-pipe Euclidean
distance minimization, cylinder crown range, signal conditioning invariants, and
bidirectional scan indexing (`gpr_3d_pipeline.py`, `test_ds024_geom.py`, `test_field_path.py`).
-/
import Mathlib.Analysis.SpecialFunctions.ExpDeriv
import Mathlib.Analysis.SpecialFunctions.Pow.Real
import Mathlib.Analysis.SpecialFunctions.Trigonometric.Arctan
import Mathlib.Analysis.Real.Sqrt
import Mathlib.Algebra.BigOperators.Ring.Finset
import Mathlib.Order.Bounds.Basic
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Ring

namespace Gpr3d

/-- Zero-phase Ricker wavelet `w(τ) = (1 - 2π² fc² τ²) exp(-π² fc² τ²)`
(`generate_synthetic_series` lines 134–136). -/
noncomputable def rickerWavelet (fc tau : ℝ) : ℝ :=
  (1 - 2 * Real.pi ^ 2 * fc ^ 2 * tau ^ 2) * Real.exp (-(Real.pi ^ 2 * fc ^ 2 * tau ^ 2))

/-- **Ricker wavelet unit peak at zero lag.** -/
theorem ricker_zero (fc : ℝ) : rickerWavelet fc 0 = 1 := by
  unfold rickerWavelet
  simp

/-- **Ricker wavelet even symmetry** (zero-phase property `w(-τ) = w(τ)`). -/
theorem ricker_even (fc tau : ℝ) : rickerWavelet fc (-tau) = rickerWavelet fc tau := by
  unfold rickerWavelet
  have hsq : (-tau) ^ 2 = tau ^ 2 := by ring
  rw [hsq]

/-- Planar Euclidean distance in horizontal survey coordinates `(x, y)`. -/
noncomputable def dist2D (p q : ℝ × ℝ) : ℝ :=
  √((p.1 - q.1) ^ 2 + (p.2 - q.2) ^ 2)

/-- Horizontal centerline point `(x0 + s * η, η)` of a slanted pipe with intercept `x0`
and strike slope `s = dx/dy` (`generate_synthetic_series` line 146). -/
def pipeAxisPoint (x0 s eta : ℝ) : ℝ × ℝ := (x0 + s * eta, eta)

/-- Closed-form perpendicular horizontal distance `|(x - x0) - s * y| / √(1 + s²)`
from antenna `(x, y)` to the slanted pipe axis (`generate_synthetic_series` line 148). -/
noncomputable def pipeHorizDist (x0 s x y : ℝ) : ℝ :=
  |(x - x0) - s * y| / √(1 + s ^ 2)

/-- **Slanted-pipe orthogonal projection decomposition.** Squared horizontal distance from
`(x, y)` to `(x0 + s * η, η)` splits into `pipeHorizDist²` plus a non-negative quadratic
in `η - η*`. -/
theorem pipeAxis_sq_decomp (x0 s x y eta : ℝ) :
    (x - (x0 + s * eta)) ^ 2 + (y - eta) ^ 2 =
      ((x - x0) - s * y) ^ 2 / (1 + s ^ 2) +
        (1 + s ^ 2) * (eta - (y + s * (x - x0)) / (1 + s ^ 2)) ^ 2 := by
  have hs : (1 + s ^ 2 : ℝ) ≠ 0 := by positivity
  field_simp
  ring

/-- **Minimum horizontal distance to a slanted pipe.** `pipeHorizDist x0 s x y` is the
exact least Euclidean horizontal distance from `(x, y)` to the line `{(x0 + s*η, η)}`
(`generate_synthetic_series` lines 146–148). -/
theorem pipeHorizDist_isLeast (x0 s x y : ℝ) :
    IsLeast {d | ∃ eta : ℝ, d = dist2D (x, y) (pipeAxisPoint x0 s eta)}
      (pipeHorizDist x0 s x y) := by
  have hs_pos : 0 < 1 + s ^ 2 := by positivity
  have hs_nonneg : 0 ≤ 1 + s ^ 2 := le_of_lt hs_pos
  constructor
  · refine ⟨(y + s * (x - x0)) / (1 + s ^ 2), ?_⟩
    unfold dist2D pipeAxisPoint pipeHorizDist
    dsimp only
    rw [pipeAxis_sq_decomp x0 s x y ((y + s * (x - x0)) / (1 + s ^ 2))]
    simp only [sub_self, sq, mul_zero, add_zero]
    rw [Real.sqrt_div (mul_self_nonneg _), Real.sqrt_mul_self_eq_abs, ← sq]
  · rintro d ⟨eta, rfl⟩
    unfold dist2D pipeAxisPoint pipeHorizDist
    dsimp only
    rw [pipeAxis_sq_decomp x0 s x y eta]
    have hnonneg : 0 ≤ (1 + s ^ 2) * (eta - (y + s * (x - x0)) / (1 + s ^ 2)) ^ 2 := by
      positivity
    have hle : ((x - x0) - s * y) ^ 2 / (1 + s ^ 2) ≤
        ((x - x0) - s * y) ^ 2 / (1 + s ^ 2) +
          (1 + s ^ 2) * (eta - (y + s * (x - x0)) / (1 + s ^ 2)) ^ 2 :=
      le_add_of_nonneg_right hnonneg
    have hsqrt := Real.sqrt_le_sqrt hle
    rwa [Real.sqrt_div (sq_nonneg _), Real.sqrt_sq_eq_abs] at hsqrt

/-- Shortest 3D straight-ray distance `R = √(dh² + (z0 + r)²) - r` from surface antenna
to the outer wall of a cylinder of radius `r` and crown depth `z0`
(`generate_synthetic_series` line 149). -/
noncomputable def cylinderSurfaceRange (dh z0 r : ℝ) : ℝ :=
  √(dh ^ 2 + (z0 + r) ^ 2) - r

/-- **Cylinder apex range.** Directly over the pipe (`dh = 0`), shortest range equals
the crown depth `z0` (`generate_synthetic_series` line 149). -/
theorem cylinderSurfaceRange_apex (z0 r : ℝ) (hzr : 0 ≤ z0 + r) :
    cylinderSurfaceRange 0 z0 r = z0 := by
  unfold cylinderSurfaceRange
  simp [Real.sqrt_sq hzr]

/-- **Cylinder crown is minimum range.** For every lateral offset `dh`,
`z0 ≤ cylinderSurfaceRange dh z0 r`. -/
theorem cylinderSurfaceRange_ge_apex (dh z0 r : ℝ) (hzr : 0 ≤ z0 + r) :
    z0 ≤ cylinderSurfaceRange dh z0 r := by
  unfold cylinderSurfaceRange
  have hle : (z0 + r) ^ 2 ≤ dh ^ 2 + (z0 + r) ^ 2 := le_add_of_nonneg_left (sq_nonneg dh)
  have hsqrt : z0 + r ≤ √(dh ^ 2 + (z0 + r) ^ 2) := by
    calc z0 + r = √((z0 + r) ^ 2) := (Real.sqrt_sq hzr).symm
      _ ≤ √(dh ^ 2 + (z0 + r) ^ 2) := Real.sqrt_le_sqrt hle
  linarith

/-- **Dewow DC-offset cancellation.** Subtracting the moving-window average over any
non-empty finite sample set `S` cancels any constant DC bias `c` identically
(`preprocess_volume` lines 206–209). -/
theorem dewow_dc_invariant {ι : Type*} (S : Finset ι) (hS : S.Nonempty)
    (f : ι → ℝ) (c : ℝ) (i : ι) :
    (f i + c) - (∑ j ∈ S, (f j + c)) / (S.card : ℝ) =
      f i - (∑ j ∈ S, f j) / (S.card : ℝ) := by
  have hcard : (S.card : ℝ) ≠ 0 := Nat.cast_ne_zero.mpr hS.card_pos.ne'
  rw [Finset.sum_add_distrib, Finset.sum_const, nsmul_eq_mul]
  field_simp
  ring

/-- **Background subtraction removes flat clutter layers.** Subtracting the cross-trace
mean at depth sample `t` cancels any horizontally uniform clutter/ringing `g t`
(`preprocess_volume` line 212). -/
theorem background_sub_cancels_layer {κ τ : Type*} (G : Finset κ) (hG : G.Nonempty)
    (s : κ → τ → ℝ) (g : τ → ℝ) (k : κ) (t : τ) :
    (s k t + g t) - (∑ m ∈ G, (s m t + g t)) / (G.card : ℝ) =
      s k t - (∑ m ∈ G, s m t) / (G.card : ℝ) :=
  dewow_dc_invariant G hG (fun m => s m t) (g t) k

/-- **Time-power SEC gain lower bound.** For `alpha ≥ 0`, `0 ≤ t`, and `0 < tMax`,
the gain curve `1 + alpha * (t / tMax) ^ p` never attenuates (`≥ 1`)
(`preprocess_volume` line 215). -/
theorem secGain_ge_one (alpha t tMax p : ℝ)
    (ha : 0 ≤ alpha) (ht : 0 ≤ t) (htMax : 0 < tMax) :
    1 ≤ 1 + alpha * (t / tMax) ^ p := by
  have hbase : 0 ≤ t / tMax := div_nonneg ht (le_of_lt htMax)
  have hpow : 0 ≤ (t / tMax) ^ p := Real.rpow_nonneg hbase p
  nlinarith

/-- **Bidirectional zigzag reversal involution.** Reversing trace coordinate `x ↦ L - x`
twice restores `x` (`load_dzt_series` line 87, `test_field_path.py` line 40). -/
theorem zigzag_metric_flip_involutive (L x : ℝ) : L - (L - x) = x := by
  ring

/-- **Discrete trace-index reversal involution.** Reversing index `k < n` via `(n - 1) - k`
twice restores `k` (`load_dzt_series` line 87, `test_field_path.py` line 40). -/
theorem flipTraceIndex_involutive (n k : ℕ) (hk : k < n) :
    (n - 1) - ((n - 1) - k) = k := by
  omega

/-- **Crossing-angle recovery from strike slope.** For `θ = arctan |s|`, `tan θ = |s|`
and `0 ≤ θ < π / 2` (`fit_velocity_hyperbola` line 380, `test_ds024_geom.py` line 21). -/
theorem crossingAngle_spec (s : ℝ) :
    Real.tan (Real.arctan |s|) = |s| ∧
      0 ≤ Real.arctan |s| ∧ Real.arctan |s| < Real.pi / 2 :=
  ⟨Real.tan_arctan |s|, Real.arctan_nonneg.mpr (abs_nonneg s), Real.arctan_lt_pi_div_two |s|⟩

end Gpr3d
