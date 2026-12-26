#!/bin/bash
# build.sh [YYYYMMDD] : refresh OldGround's own street map (OpenStreetMap data via the Protomaps daily build)
# Cuts southern Ontario out of the planet build, splits it under Cloudflare's 300 MB upload limit,
# and uploads the pieces the map server reads: base-lo (z0-13), base-z14, base-z15w / base-z15e (split at tile x 9070).
# Needs: go install github.com/protomaps/go-pmtiles@latest ; wrangler (in tools/worker) with the Cloudflare token.
set -e
D=${1:-$(date -u +%Y%m%d)}; P=${PMTILES:-go-pmtiles}; W=$(mktemp -d)
$P extract https://build.protomaps.com/$D.pmtiles $W/on.pmtiles --bbox=-83.3,41.9,-77.4,45.7 --download-threads=8
$P extract $W/on.pmtiles $W/base-lo.pmtiles --maxzoom=13
$P extract $W/on.pmtiles $W/base-z14.pmtiles --minzoom=14 --maxzoom=14
$P extract $W/on.pmtiles $W/base-z15w.pmtiles --minzoom=15 --maxzoom=15 --bbox=-83.3,41.9,-80.355,45.7
$P extract $W/on.pmtiles $W/base-z15e.pmtiles --minzoom=15 --maxzoom=15 --bbox=-80.353,41.9,-77.4,45.7
cd "$(dirname "$0")/../worker"
for f in base-lo base-z14 base-z15w base-z15e; do npx wrangler r2 object put oldground-maps/$f.pmtiles --file $W/$f.pmtiles --remote; done
rm -rf $W
