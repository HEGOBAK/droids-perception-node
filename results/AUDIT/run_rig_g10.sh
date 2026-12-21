#!/bin/sh
# AUDIT gate 10 (docs/AUDIT/R7_PREREG.md). Firmware: flash firmware/build_g9 (frozen gate-9 binary, NOT rebuilt). Block-1 stop: G10_STOP_AFTER=3, then rig_g10_analyze.py --block1.
# Arm order, 5 blocks (numpy default_rng(20261251) permutations of FILT 0,3,4): 3 0 4 | 0 3 4 | 0 3 4 | 0 4 3 | 0 4 3. G10_START=n resumes at session n.
cd /Users/master/Desktop/Projects/Droids
# PRE-FLIGHT (standing lesson: >= 2 deg margin to the command limit 20 and LIMP 22 for every arm x path). Needs a python with numpy+gymnasium+sklearn: SIM_PY=<that python>. Blocks the run on FAIL.
[ -n "$SIM_PY" ] || { echo "set SIM_PY to the sim python (numpy, gymnasium, scikit-learn) for the pre-flight"; exit 2; }
(cd rl && "$SIM_PY" audit_r7_preflight.py > ../results/AUDIT/r7_preflight.txt 2>&1) || { echo "PRE-FLIGHT FAILED, see results/AUDIT/r7_preflight.txt"; exit 3; }
tail -1 results/AUDIT/r7_preflight.txt
mkdir -p results/AUDIT/rig_g10
i=0
for f in 3 0 4 0 3 4 0 3 4 0 4 3 0 4 3; do
  i=$((i+1)); [ $i -lt ${G10_START:-1} ] && continue
  .venv/bin/python host/run_trials.py docs/protocol_audit_g10_filt$f.json -D 250 --out results/AUDIT/rig_g10/s${i}_filt$f --port /dev/cu.usbmodem5B414838131 --boot-wait 16 --dot-level 0.5 --autostart > results/AUDIT/rig_g10/s${i}_filt$f.log 2>&1
  if [ $i -eq ${G10_STOP_AFTER:-15} ]; then echo "stopped after session $i"; exit 0; fi
done
echo ALLDONE > results/AUDIT/rig_g10/done.txt
