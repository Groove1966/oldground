#!/bin/bash
# build.sh <series/item> [maxzoom] : turn one NRCan National Air Photo Library mosaic (open data, OGL-Canada) into map tiles
# on our own map server. Downloads the mosaic, cuts WebP tiles (zoom 10 to maxzoom, default 17), packs one PMTiles file,
# uploads it to R2 as <item>.pmtiles, then deletes the local copies. Safe to rerun: finished items are skipped.
# Example: build.sh napl-markham/napl-markham-1960
set -e
W=/tmp/claude-0/s/786938536169/scratchpad/napl; mkdir -p $W; cd $W
SRC=https://datacube-prod-data-public.s3.ca-central-1.amazonaws.com/store/imagery/aerial/napl
ITEM=$(basename $1); MAXZ=${2:-17}
grep -qx "$ITEM" done.txt 2>/dev/null && { echo "$ITEM already published"; exit 0; }
echo "$(date -u +%T) $ITEM: download"
SIZE=$(curl -sI "$SRC/$1-mosaic.tif" | tr -d '\r' | awk 'tolower($1)=="content-length:"{print $2}')
[ "$(stat -c %s $ITEM.tif 2>/dev/null)" = "$SIZE" ] || curl -sS --retry 5 -C - -o $ITEM.tif "$SRC/$1-mosaic.tif"   # resumes a partial download
echo "$(date -u +%T) $ITEM: tiles to zoom $MAXZ"
# the film scans are grayscale: present them as three identical colour bands (no copy on disk) so WebP tiles can be written
[ -f $ITEM.vrt ] || gdalbuildvrt -q -separate -srcnodata 0 -vrtnodata 0 $ITEM.vrt $ITEM.tif $ITEM.tif $ITEM.tif
/usr/bin/python3.12 /usr/bin/gdal2tiles.py -q --xyz -z 10-$MAXZ -r bilinear --tiledriver=WEBP --webp-quality=70 --processes=4 -w none --resume $ITEM.vrt t_$ITEM
echo "$(date -u +%T) $ITEM: pack and upload ($(du -sh t_$ITEM | cut -f1))"
python3 /home/user/oldground/tools/topo/dir2pmtiles.py t_$ITEM $ITEM.pmtiles $ITEM
(cd /home/user/oldground/tools/worker && CLOUDFLARE_API_TOKEN=dummy WRANGLER_SEND_METRICS=false npx -y wrangler r2 object put "oldground-maps/$ITEM.pmtiles" --file "$W/$ITEM.pmtiles" --content-type application/octet-stream --remote 2>&1 | grep -q 'Upload complete')
echo "$ITEM $(stat -c %s $ITEM.pmtiles)" >> sizes.txt
echo "$ITEM" >> done.txt
rm -rf $ITEM.tif $ITEM.vrt t_$ITEM $ITEM.pmtiles
echo "$(date -u +%T) $ITEM: published"
