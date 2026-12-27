#!/bin/bash
# run.sh : copy the 2020 photos. Stage 1 the block around home, stage 2 the whole flight once centres.json exists.
# Publishes finished regions every 30 minutes. Safe to restart: finished pieces and regions are skipped.
cd /tmp/claude-0/s/786938536169/scratchpad/ph2020
T=/home/user/oldground/tools/photos
for stage in home full; do
  C=home_centres.json; [ $stage = full ] && { while [ ! -f centres.json ]; do sleep 120; done; C=centres.json; }
  python3 $T/harvest.py . 2 $C >> harvest.log 2>&1 &
  H=$!
  while kill -0 $H 2>/dev/null; do sleep 1800; python3 $T/build.py . $C >> build.log 2>&1; done
  python3 $T/build.py . $C --final >> build.log 2>&1
done
echo "all done" >> build.log
