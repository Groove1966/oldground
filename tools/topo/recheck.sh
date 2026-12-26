#!/bin/bash
cd /tmp/claude-0/s/786938536169/scratchpad/topo
for ID in $(grep -oE '^\S+' published.txt | tail -n +9); do
  read _ SRC SHEET SC <<<"$(grep "^$ID " batch_list.txt)"
  curl -s -f -m 600 -o cal/r.jpg "https://ocul.on.ca/topomaps/map-images/$SRC.jpg" || { echo "$ID download"; continue; }
  EB=$(python3 edgeband.py cal/r.jpg - $(./expect.sh $SHEET))
  echo "$ID $EB"; sleep 2
done
rm -f cal/r.jpg
