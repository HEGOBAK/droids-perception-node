#!/bin/sh
# AUDIT gate 11 (docs/AUDIT/R8_PREREG.md). Firmware: build_g9 (frozen gate-9/10 binary). Usage (from repo root):
#   sh results/AUDIT/run_rig_g11.sh geom        # step 1: geometry estimate at the new placement (assumed D0 = 250), writes results/AUDIT/rig_g11_geom/geometry.json
#   SIM_PY=<sim python> sh results/AUDIT/run_rig_g11.sh run   # steps 2-4: pre-flight with the estimated D, detection sweep, then 12 sessions (G11_START=n resumes, G11_STOP_AFTER=n)
cd /Users/master/Desktop/Projects/Droids
PORT=/dev/cu.usbmodem5B414838131
park() { ( . ~/.espressif/tools/activate_idf_v6.1.sh >/dev/null 2>&1; cd firmware && idf.py -B build_m9_off -p $PORT flash >/dev/null 2>&1 ); }
if [ "$1" = geom2 ]; then   # replicate geometry run on a fresh boot (R8 Amendment 2), then pooled fit
  rm -rf results/AUDIT/rig_g11_geom2
  .venv/bin/python host/run_trials.py docs/protocol_audit_g11_geom.json -D 250 --out results/AUDIT/rig_g11_geom2 --port $PORT --boot-wait 16 --dot-level 0.5 --autostart --max-invalid 1 > results/AUDIT/rig_g11_geom2.log 2>&1
  grep -q "session complete" results/AUDIT/rig_g11_geom2.log || { echo "geometry replicate did not complete: parking"; park; exit 4; }
  park; .venv/bin/python results/AUDIT/rig_g11_geom_pooled.py results/AUDIT/rig_g11_geom results/AUDIT/rig_g11_geom2 250 12; exit $?
fi
if [ "$1" = geom ]; then
  rm -rf results/AUDIT/rig_g11_geom; mkdir -p results/AUDIT
  .venv/bin/python host/run_trials.py docs/protocol_audit_g11_geom.json -D 250 --out results/AUDIT/rig_g11_geom --port $PORT --boot-wait 16 --dot-level 0.5 --autostart --max-invalid 1 > results/AUDIT/rig_g11_geom.log 2>&1
  grep -q "session complete" results/AUDIT/rig_g11_geom.log || { echo "geometry session did not complete: parking"; park; exit 4; }
  .venv/bin/python results/AUDIT/rig_g11_geom.py results/AUDIT/rig_g11_geom 250 12; r=$?; park; exit $r
fi
[ "$1" = run ] || { echo "usage: $0 geom|run"; exit 2; }
[ -n "$SIM_PY" ] || { echo "set SIM_PY"; exit 2; }
G=results/AUDIT/rig_g11_geometry_pooled.json; [ -f $G ] || { echo "run geom first"; exit 2; }
D=$(.venv/bin/python -c "import json;print(round(json.load(open('$G'))['D_est_mm']))")
SC=$(.venv/bin/python -c "import json;d=json.load(open('$G'));print(round(max(1.0,1/(1-2*d['rel_se'])),3))")
LIM=$(.venv/bin/python -c "import math;print(round(math.degrees(math.atan(125.3/$D)),1))")
echo "D_est=$D mm, worst-case bearing scale $SC (2 SE), screen limit +-$LIM deg"
.venv/bin/python -c "import sys;sys.exit(0 if $LIM >= 16.0 else 1)" || { echo "screen limit < 16 deg: paths (amp 15) would be clamped. STOP"; exit 5; }
PROTO=docs/protocol_audit_g11_filt
(cd rl && SCALE=$SC "$SIM_PY" audit_r7_preflight.py > ../results/AUDIT/r8_preflight.txt 2>&1) || {
  # Amendment 2 fallback: if ONLY tri20 cells fail, drop tri20 for all arms (never shrink it); anything else stops
  if grep "^PREFLIGHT FAIL" results/AUDIT/r8_preflight.txt | grep -q "tri20" && [ "$(grep -c ' FAIL$' results/AUDIT/r8_preflight.txt)" = "$(grep ' FAIL$' results/AUDIT/r8_preflight.txt | grep -c '^tri20')" ]; then
    echo "PRE-FLIGHT: only tri20 fails: dropping tri20 for all arms (Amendment 2 fallback)"; PROTO=docs/protocol_audit_g11_notri_filt
  else echo "PRE-FLIGHT FAILED (scale $SC) on more than tri20, see results/AUDIT/r8_preflight.txt"; exit 3; fi; }
tail -1 results/AUDIT/r8_preflight.txt; echo "protocol family: $PROTO"
mkdir -p results/AUDIT/rig_g11
# detection sweep at the new placement (still dot -10/0/+6/+10, >= 95 % valid each)
.venv/bin/python host/run_trials.py docs/protocol_audit_g10_check.json -D $D --out results/AUDIT/rig_g11/check --port $PORT --boot-wait 16 --dot-level 0.5 --autostart --max-invalid 0 > results/AUDIT/rig_g11/check.log 2>&1
grep -q "session complete" results/AUDIT/rig_g11/check.log || { echo "detection sweep did not complete: parking"; park; exit 4; }
.venv/bin/python - <<'PY' || { echo "DETECTION SWEEP < 95 % valid somewhere: parking"; park; exit 6; }
import csv, glob, json, sys
ok = True
for f in sorted(glob.glob("results/AUDIT/rig_g11/check/B*-chk_*-PRED.csv")):
    v = []
    for r in csv.reader(open(f)):
        if len(r) > 6 and r[6].startswith('{"kind": "sample"') and 1.0 <= float(r[1]) < 8.0:
            try: v.append(1.0 if json.loads(r[6])["target_valid"] else 0.0)
            except Exception: pass
    pct = 100 * sum(v) / max(len(v), 1); print(f.split("B01-")[1][:8], f"valid {pct:.1f} %"); ok &= pct >= 95
sys.exit(0 if ok else 1)
PY
i=0
for f in 0 4 3 3 4 0 3 0 4 0 3 4; do
  i=$((i+1)); [ $i -lt ${G11_START:-1} ] && continue
  .venv/bin/python host/run_trials.py ${PROTO}$f.json -D $D --out results/AUDIT/rig_g11/s${i}_filt$f --port $PORT --boot-wait 16 --dot-level 0.5 --autostart --max-invalid 1 > results/AUDIT/rig_g11/s${i}_filt$f.log 2>&1
  if ! grep -q "session complete" results/AUDIT/rig_g11/s${i}_filt$f.log; then echo "SESSION $i DID NOT COMPLETE: parking and stopping"; park; exit 4; fi
  if [ $i -eq ${G11_STOP_AFTER:-12} ]; then echo "stopped after session $i"; exit 0; fi
done
echo ALLDONE > results/AUDIT/rig_g11/done.txt
