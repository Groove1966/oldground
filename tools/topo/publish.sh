#!/bin/bash
# publish.sh <tiledir> <catalogue id> : pack to PMTiles, upload to R2, log it
set -e
cd /tmp/claude-0/s/786938536169/scratchpad/topo
python3 dir2pmtiles.py "$1" "pm/$2.pmtiles" "$2"
(cd ../worker && CLOUDFLARE_API_TOKEN=dummy WRANGLER_SEND_METRICS=false npx wrangler r2 object put "oldground-maps/$2.pmtiles" --file "../topo/pm/$2.pmtiles" --content-type application/octet-stream --remote 2>&1 | grep -q 'Upload complete')
echo "$2 $(stat -c %s pm/$2.pmtiles)" >> published.txt
rm -f "pm/$2.pmtiles"
echo "published $2"
