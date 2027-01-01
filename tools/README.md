# OldGround map tools

## Data rule: open licences only

Every map, photo and dataset in the product must come from a **standing open licence or the public domain**, such as
the Open Government Licence – Ontario or – Canada, CC-BY, or ODbL. Nothing that depends on someone's permission,
a research-only or non-commercial term, a signed agreement, or a purchase whose reuse terms are unclear:
permissions can be withdrawn and we would lose control of the product. We keep our own copy of everything we use.

Ruled out under this rule (January 2027): Archives of Ontario air photos, U of T 1954 air photos, McGill atlas-owner
names, Canadiana scans, NRCan air photos sold one at a time, Esri imagery (personal edition only, never copied).


Not part of the app. These scripts build the ready-made historical topo maps and the server that delivers them.

- `topo/`: turns an OCUL historical topo JPG into lined-up map tiles.
  - `corners.py`: finds the map's neatline corners.
  - `build_sheet.sh`: georeferences the sheet (NAD27 → Web Mercator) and makes WebP tiles at zoom 10–16.
  - `dir2pmtiles.py`: packs the tiles into one PMTiles file.
  - `publish.sh`: uploads that file to the R2 bucket `oldground-maps`.
  - `mkcat.py`: rebuilds the app's `topos.json`.
- `worker/`: the Cloudflare Worker at https://maps.oldground.workers.dev that serves `/<map id>/<z>/<x>/<y>.webp` from the PMTiles files in R2.
  - `src/vault.js`: the tile vault, `/v/<layer>/<z>/<x>/<y>` for the open photo and LiDAR layers (ph2025, ph2020, ph2015, lidar).
    A tile is fetched once from Ontario or NRCan, then kept in R2 for good. A cron job fills the vault ahead of time,
    Wellington first, then southern Ontario. Progress: https://maps.oldground.workers.dev/v/_status (last cron run: /v/_cron).
  - `CRAWL_BATCH` in wrangler.toml: tiles per minute. The free Workers plan allows about 45; Workers Paid allows far more.
  - Deploy: `npx wrangler deploy`.

Source maps: OCUL Historical Topographic Map Digitization Project (public domain).

The scripts use the scratch paths from the session that built them. Change those paths before rerunning.
