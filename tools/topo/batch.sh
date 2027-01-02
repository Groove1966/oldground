#!/bin/bash
# batch.sh <worker#> <workers> [list] : build + publish every map in the list (default batch_list.txt; resumable).
# A map is published only if its corners pass all four checks (shape, edge band, rectangle, frame lines); otherwise it is held in review.txt.
cd /tmp/claude-0/s/786938536169/scratchpad/topo
W=$1; NW=$2; LIST=${3:-batch_list.txt}; mkdir -p qa work
i=0
while read ID SRC SHEET SC; do
  i=$((i+1)); [ $(( (i-1) % NW )) -eq $W ] || continue
  grep -q "^$ID " published.txt 2>/dev/null && continue
  grep -q "^$ID " review.txt 2>/dev/null && continue
  grep -q "^$ID " failed.txt 2>/dev/null && continue
  [ -f STOP ] && { echo "stopped"; exit 0; }
  if [ ${#SHEET} -gt 7 ]; then echo "$ID combined-sheet" >> failed.txt; continue; fi
  J=work/$ID.jpg; T=work/t_$ID; MZ=16; [ "$SC" = 25000 ] && MZ=17
  for k in 1 2 3; do curl -s -f -m 600 -o "$J" "https://ocul.on.ca/topomaps/map-images/$SRC.jpg" && [ $(stat -c %s "$J") -gt 1000000 ] && break; rm -f "$J"; sleep 20; done
  [ -f "$J" ] || { echo "$ID download" >> failed.txt; continue; }
  if ./build_sheet.sh "$J" "$SHEET" "$T" $MZ > work/log_$ID.txt 2>&1; then
    python3 - "$J" "$T/corners.json" "qa/$ID.jpg" <<'PY'
import sys,json
from PIL import Image,ImageDraw
Image.MAX_IMAGE_PIXELS=None
im=Image.open(sys.argv[1]);c=json.load(open(sys.argv[2]))['corners'];o=Image.new('RGB',(960,240))
for i,k in enumerate(['tl','tr','bl','br']):
  x,y=c[k];m=im.crop((int(x)-120,int(y)-120,int(x)+120,int(y)+120)).convert('RGB');d=ImageDraw.Draw(m)
  d.line([(105,120),(135,120)],fill=(255,0,0),width=2);d.line([(120,105),(120,135)],fill=(255,0,0),width=2);o.paste(m,(i*240,0))
o.save(sys.argv[3],quality=70)
PY
    cp "$T/corners.json" "qa/$ID.corners.json"
    EB=$(python3 edgeband.py "$J" "$T/corners.json")
    V=$(echo "$EB" | python3 -c "import json,sys;d=json.load(sys.stdin);o=max(d['out'].values());i=min(d['in'].values());print('bad' if o>0.09 else 'review' if i<0.03 else 'ok')")
    # two more checks on the corners: the frame is a true rectangle, and frame lines really run from each corner
    R=$(python3 rectcheck.py "qa/$ID.corners.json" | awk '{print $4}')
    CL=$(python3 cornerline.py qa "$ID" | awk '{print $3}')
    if [ "$V" != bad ] && [ "$R" = ok ] && [ "$CL" = ok ]; then V=ok
    elif [ "$V" != bad ]; then V=review; EB="$EB rect=$R lines=$CL"; fi
    if [ "$V" = ok ]; then
      ./publish.sh "$T" "$ID" > /dev/null 2>work/pub_$ID.txt || echo "$ID upload" >> failed.txt
    elif [ "$V" = review ]; then
      echo "$ID $SRC $SHEET $SC $EB" >> review.txt
    else
      echo "$ID edge-check $EB" >> failed.txt
    fi
    rm -f work/log_$ID.txt work/pub_$ID.txt
  else
    echo "$ID corners $(grep -o 'shape_err_pct[^,}]*' work/log_$ID.txt | tail -1)" >> failed.txt
  fi
  rm -rf "$J" "$T"
  sleep 2
done < "$LIST"
echo "worker $W finished"
