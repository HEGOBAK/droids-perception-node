#!/bin/sh
# AUDIT gate 9 (docs/AUDIT/R6_PREREG.md). Firmware: flash firmware/build_g9 first (idf.py -B build_g9 -DM9_BUILD=1 build). Do NOT run unattended past block 1:
# after sessions 1-3 run  results/AUDIT/rig_g9_analyze.py --block1  and obey the stop rule (prereg section 7).
# Arm order: 6 blocks, each a random permutation of FILT 0 (shipped), 3 (S), 4 (L), drawn with numpy default_rng(20261233).
cd /Users/master/Desktop/Projects/Droids
mkdir -p results/AUDIT/rig_g9
i=0
for f in 0 4 3 3 4 0 0 4 3 4 0 3 0 3 4 0 3 4; do
  i=$((i+1))
  .venv/bin/python host/run_trials.py docs/protocol_audit_g9_filt$f.json -D 250 --out results/AUDIT/rig_g9/s${i}_filt$f --port /dev/cu.usbmodem5B414838131 --boot-wait 16 --dot-level 0.5 --autostart > results/AUDIT/rig_g9/s${i}_filt$f.log 2>&1
  if [ $i -eq ${G9_STOP_AFTER:-18} ]; then echo "stopped after session $i (G9_STOP_AFTER)"; exit 0; fi
done
echo ALLDONE > results/AUDIT/rig_g9/done.txt
