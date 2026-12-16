#!/bin/bash
# Rebuilds the CURRENT design (v6) into stl/v6_next_print/. Run from the mount/ folder:  ./make.sh
#   ./make.sh        -> v6_turntable, v6_plate_turntable_imu_clamp, v6_fit_hub_imu_clamps
#   ./make.sh all    -> also v6_base, v6_cable_mast, v6_sr04_bracket
# OUT=some/dir ./make.sh   writes there instead (use it to compare before overwriting).
# stl/v1_fit_test.stl .. stl/v5_a2/ are the PRINTED versions: frozen, never rebuilt. stl/_unprinted/ holds
# superseded files that were never printed. Fit clearance: `fit` (default 0.3 mm), override with FIT=0.2 ./make.sh
set -e
cd "$(dirname "$0")"
SCAD_BIN=$(command -v openscad || true)
[ -z "$SCAD_BIN" ] && SCAD_BIN=/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD
[ -x "$SCAD_BIN" ] || { echo "openscad not found (install OpenSCAD or put it on PATH)"; exit 1; }
out=${OUT:-stl/v6_next_print}; fit=${FIT:-0.3}
mkdir -p "$out"
parts=("v6_turntable:turntable" "v6_plate_turntable_imu_clamp:plate_v6" "v6_fit_hub_imu_clamps:fit_a6")
[ "$1" = "all" ] && parts+=("v6_base:base" "v6_cable_mast:cable_mast" "v6_sr04_bracket:sr04_bracket")
for p in "${parts[@]}"; do
  n=${p%%:*}; part=${p##*:}
  "$SCAD_BIN" -q -o "$out/$n.stl" -D "PART=\"$part\"" -D "fit=$fit" droids_rig.scad &
done
wait
echo "done -> $out"
