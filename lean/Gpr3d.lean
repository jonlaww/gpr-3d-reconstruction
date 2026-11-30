/-
Root module for the Lean 4 proofs of the mathematical formulas in
`gpr-3d-reconstruction`. `lake build` compiles every submodule and runs the
foundational-axioms check in `Gpr3d.Audit`.
-/
import Gpr3d.WaveKinematics
import Gpr3d.SyntheticGeometry
import Gpr3d.HyperbolaVelocity
import Gpr3d.StoltMigration
import Gpr3d.PosterLayout
import Gpr3d.Audit
