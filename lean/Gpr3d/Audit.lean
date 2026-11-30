/-
Gpr3d.Audit — prints the foundational axioms that every headline theorem depends on.
Each verified theorem depends only on subsets of Lean's three standard axioms
(`propext`, `Classical.choice`, `Quot.sound`) and never `sorryAx`.
-/
import Gpr3d.WaveKinematics
import Gpr3d.SyntheticGeometry
import Gpr3d.HyperbolaVelocity
import Gpr3d.StoltMigration
import Gpr3d.PosterLayout

open Gpr3d

-- WaveKinematics
#print axioms waveSpeed_pos
#print axioms twoWayDepth_eq_c0
#print axioms depth_ratio_eq_sqrt_eps_ratio
#print axioms rel_depth_error_eq
#print axioms sensitivity_depth_rescale
#print axioms echo_delay_radius_host_invariant
#print axioms fill_corrected_height_eq

-- SyntheticGeometry
#print axioms ricker_zero
#print axioms ricker_even
#print axioms pipeAxis_sq_decomp
#print axioms pipeHorizDist_isLeast
#print axioms cylinderSurfaceRange_apex
#print axioms cylinderSurfaceRange_ge_apex
#print axioms dewow_dc_invariant
#print axioms background_sub_cancels_layer
#print axioms secGain_ge_one
#print axioms zigzag_metric_flip_involutive
#print axioms flipTraceIndex_involutive
#print axioms crossingAngle_spec

-- HyperbolaVelocity
#print axioms cylinderTravelTime_apex
#print axioms cylinderTravelTime_ge_t0
#print axioms slantedPointTravelTime_eq
#print axioms slanted_point_hyperbola_sq
#print axioms apparentVelocity_gt
#print axioms naive_eps_eq
#print axioms naive_depth_overestimate_factor
#print axioms naive_depth_factor_gt_one
#print axioms slope_factor_eq_inv_cos

-- StoltMigration
#print axioms stolt_dispersion_iff
#print axioms stolt_hasDerivAt_kz
#print axioms spatial_nyquist_unaliased
#print axioms quarter_wave_resolution_eq
#print axioms strike_shift_alignment
#print axioms varimax_scale_invariant
#print axioms varimax_bounds

-- PosterLayout
#print axioms fitBoxDims_aspect
#print axioms fitBoxDims_bounds_and_tight
#print axioms fitBoxOrigin_contained
#print axioms abs_sample_mean_le
#print axioms abs_gaborPulse_le
