#!/bin/bash
# build.sh : OldGround's own terrain shade for southern Ontario
# Source: NRCan Medium Resolution DEM (MRDEM, 30 m, Open Government Licence - Canada), streamed from the AWS open-data COG.
# Output: shade-on.pmtiles (WebP z8-13) uploaded to R2; the map server serves /shade-on/<z>/<x>/<y>.webp
set -e; D=$(cd "$(dirname "$0")/.." && pwd); W=$(mktemp -d); cd $W
export GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR GDAL_HTTP_MULTIRANGE=YES GDAL_HTTP_MERGE_CONSECUTIVE_RANGES=YES VSI_CACHE=TRUE GDAL_CACHEMAX=1024
gdalwarp -q -te -83.4 41.8 -77.3 45.8 -te_srs EPSG:4326 -tr 30 30 -tap -multi -co COMPRESS=DEFLATE -co TILED=YES -co BIGTIFF=YES \
  /vsicurl/https://canelevation-dem.s3.ca-central-1.amazonaws.com/mrdem-30/mrdem-30-dtm.tif dem.tif
gdaldem hillshade -q -multidirectional -z 3 -compute_edges -co COMPRESS=DEFLATE -co TILED=YES dem.tif shade.tif
gdal_translate -q -of VRT -b 1 -b 1 -b 1 -a_nodata 0 shade.tif shade3.vrt
python3.12 /usr/bin/gdal2tiles.py -q --xyz -z 8-13 -r bilinear --tiledriver=WEBP --webp-quality=70 --processes=6 -w none shade3.vrt t
python3 "$D/topo/dir2pmtiles.py" t shade-on.pmtiles "OldGround terrain shade (NRCan MRDEM, OGL-Canada)"
cd "$D/worker" && npx wrangler r2 object put oldground-maps/shade-on.pmtiles --file $W/shade-on.pmtiles --remote
rm -rf $W
