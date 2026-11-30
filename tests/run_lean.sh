#!/usr/bin/env bash
# Lean 4 proof check: compile all proofs and audit foundational axioms.
# Run `(cd lean && lake exe cache get)` first to download prebuilt mathlib oleans.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.elan/bin:$PATH"
mkdir -p results

(cd lean && lake build 2>&1) | tee results/lean_build.txt
grep -q "Build completed successfully" results/lean_build.txt

if grep -q "sorryAx" results/lean_build.txt; then
  echo "LEAN: a proof depends on sorryAx"
  exit 1
fi

if grep -rnw "sorry\|axiom" lean/Gpr3d/; then
  echo "LEAN: sorry or custom axiom found in lean/Gpr3d/"
  exit 1
fi

bad=$(python3 - <<'PY'
import pathlib, re

allowed = {"propext", "Classical.choice", "Quot.sound"}
text = pathlib.Path("results/lean_build.txt").read_text()
bad_count = 0
for line in text.splitlines():
    m = re.search(r"depends on axioms: \[(.*)\]", line)
    if m:
        axioms = {a.strip() for a in m.group(1).split(",") if a.strip()}
        if not axioms.issubset(allowed):
            bad_count += 1
print(bad_count)
PY
)

audited=$(grep -Ec "depends on axioms:|does not depend on any axioms" results/lean_build.txt || true)
{
  echo "revision: $(git rev-parse HEAD 2>/dev/null || echo unknown)$(git diff --quiet 2>/dev/null || echo ' (with local changes)')"
  echo "lean: $(cd lean && lean --version)"
  echo "mathlib: $(grep -B8 '"name": "mathlib"' lean/lake-manifest.json | grep '"rev"' | tr -d ' ",' | cut -d: -f2)"
  echo "theorems: $(cat lean/Gpr3d/*.lean | grep -c '^theorem')"
  echo "audited theorems: $audited"
  echo "audited theorems with non-standard axioms: $bad"
} | tee results/lean_summary.txt

[ "$audited" -gt 0 ]
[ "$bad" = "0" ]
echo "LEAN PROOFS: PASS"
