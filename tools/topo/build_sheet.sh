#!/bin/bash
# build_sheet.sh <jpg> <sheet> <outdir> <maxzoom>
# Georeference an OCUL topo JPG from its neatline corners, warp to Web Mercator, cut at the neatline, tile to WebP.
set -euo pipefail
JPG=$1; SHEET=$2; OUT=$3; MAXZ=${4:-16}
D=$(cd "$(dirname "$0")" && pwd)
NAD27='+proj=longlat +ellps=clrk66 +nadgrids=/root/.local/share/proj/ca_nrc_ntv2_0.tif +no_defs'
read -r W S E N <<<"$(node -e "const [s,w,n,e]=require('$D/nts.js').fp('$SHEET');console.log(w,s,e,n)")"
EXP=$("$D/expect.sh" "$SHEET")
C=$(python3 "$D/corners.py" "$JPG" - "$EXP")
read -r TLX TLY TRX TRY BLX BLY BRX BRY <<<"$(echo "$C" | python3 -c "import json,sys;c=json.load(sys.stdin)['corners'];print(*[round(v,2) for k in ('tl','tr','bl','br') for v in c[k]])")"
TMP=$(mktemp -d)
gdal_translate -q -of VRT -a_srs "$NAD27" \
  -gcp $TLX $TLY $W $N -gcp $TRX $TRY $E $N -gcp $BLX $BLY $W $S -gcp $BRX $BRY $E $S \
  "$JPG" "$TMP/g.vrt"
read -r CW <<<"$(printf '%s %s\n%s %s\n%s %s\n%s %s\n' $W $S $E $S $E $N $W $N | cs2cs -f %.3f $NAD27 +to EPSG:3857 | awk '{printf "[%s,%s],",$1,$2}')"
FIRST=${CW%%],*}]
echo "{\"type\":\"FeatureCollection\",\"crs\":{\"type\":\"name\",\"properties\":{\"name\":\"EPSG:3857\"}},\"features\":[{\"type\":\"Feature\",\"properties\":{},\"geometry\":{\"type\":\"Polygon\",\"coordinates\":[[${CW}${FIRST}]]}}]}" > "$TMP/cut.geojson"
gdalwarp -q -tps -s_srs "$NAD27" -t_srs EPSG:3857 -r bilinear -dstalpha \
  -cutline "$TMP/cut.geojson" -crop_to_cutline \
  -co COMPRESS=DEFLATE -co TILED=YES -co BIGTIFF=IF_SAFER -wm 1024 -multi \
  "$TMP/g.vrt" "$TMP/w.tif"
rm -rf "$OUT"
/usr/bin/python3.12 /usr/bin/gdal2tiles.py -q --xyz -z 10-$MAXZ -r bilinear --tiledriver=WEBP --webp-quality=72 --processes=4 -w none "$TMP/w.tif" "$OUT"
echo "$C" > "$OUT/corners.json"
rm -rf "$TMP"
