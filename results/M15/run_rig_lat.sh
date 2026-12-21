#!/bin/sh
# M15 rig check 2: pre-registered order lat0, lat60, lat120, lat0, lat60, lat120 (docs/M15/LOG.md)
cd /Users/master/Desktop/Projects/Droids
i=0
for lat in 0 60 120 0 60 120; do
  i=$((i+1))
  .venv/bin/python host/run_trials.py docs/protocol_m15_lat$lat.json -D 250 --out results/M15/rig_lat/s${i}_lat$lat --port /dev/cu.usbmodem5B414838131 --boot-wait 16 --dot-level 0.5 --autostart > results/M15/rig_lat/s${i}_lat$lat.log 2>&1
done
echo ALLDONE > results/M15/rig_lat/done.txt
