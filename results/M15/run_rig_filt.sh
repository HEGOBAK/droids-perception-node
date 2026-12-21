#!/bin/sh
# M15 gate 8: arm order drawn with seed 20261232 (3 blocks of a random permutation of FILT 0,1,2)
cd /Users/master/Desktop/Projects/Droids
i=0
for f in 0 1 2 0 2 1 0 1 2; do
  i=$((i+1))
  .venv/bin/python host/run_trials.py docs/protocol_m15_filt$f.json -D 250 --out results/M15/rig_filt/s${i}_filt$f --port /dev/cu.usbmodem5B414838131 --boot-wait 16 --dot-level 0.5 --autostart > results/M15/rig_filt/s${i}_filt$f.log 2>&1
done
echo ALLDONE > results/M15/rig_filt/done.txt
