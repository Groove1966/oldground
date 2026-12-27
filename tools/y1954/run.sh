#!/bin/bash
# run.sh <workdir> : download the 1954 sheets and build regions as they complete. Kept on disk (--no-upload)
# until the University of Toronto confirms we may use the scans; then upload with upload.py.
cd "$1"
T=/home/user/oldground/tools/y1954
pgrep -f "$T/fetch.py" >/dev/null || { python3 $T/fetch.py . >> fetch.log 2>&1 & }
while pgrep -f "$T/fetch.py" >/dev/null; do python3 $T/build.py . --no-upload >> build.log 2>&1; sleep 900; done
python3 $T/build.py . --no-upload >> build.log 2>&1
python3 $T/build.py . --final --no-upload >> build.log 2>&1
echo "all done" >> build.log
