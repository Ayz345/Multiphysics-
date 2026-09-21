#!/bin/bash
# Roadmap stage 6b: DAGMC measured against CSG, the whole measurement.
#
#   Windows side, first (the app's own mesher, base Python with gmsh):
#     python examples/engines/dagmc/pin_surface.py . <work>
#   then, in WSL, with the throwaway env dagmc6b (ENGINE_INTEGRATIONS.md,
#   "DAGMC, measured and not adopted") and omc's OpenMC:
#     bash examples/engines/dagmc/run.sh <work, as WSL sees it>
#   then, anywhere:
#     python examples/engines/dagmc/analyse.py <work>/full
#
# Every variant at the study's own settings (20,000 particles, 150 batches,
# 30 inactive), two seeds, interleaved so that the variants' times are taken
# side by side - run it on a quiet machine: the time is one of the criteria.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$1"
cd "$WORK"
export PATH=/opt/conda/envs/omc/bin:$PATH
for mesh in 1p5 0p75; do
  /opt/conda/envs/dagmc6b/bin/python "$HERE/make_h5m.py" "pin_surface_${mesh}mm.json" "pin_${mesh}mm.h5m"
done
mkdir -p full
for seed in 1729 4242; do
  for v in csg_exact csg_equal_1p5 dagmc_1p5 csg_equal_0p75 dagmc_0p75; do
    /opt/conda/envs/omc/bin/python "$HERE/compare.py" "$v" "$seed" full | tail -1
  done
done
for v in csg_exact csg_equal_1p5 dagmc_1p5 csg_equal_0p75 dagmc_0p75; do
  /opt/conda/envs/omc/bin/python "$HERE/compare.py" "volume_$v" 0 full | tail -1
done
