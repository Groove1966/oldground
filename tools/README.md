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

## Paid-layer lock (tile passes)

Inside the free sample area (43.45–44.05 N, 80.85–80.05 W) every layer is free. Outside it, the map server
(`tools/worker/src/gate.js`) serves every layer except the street map and the 2025 air photo only with a valid
tile pass in `?t=`. Passes are signed 30-day tickets from the app server's `/api/pass` (`tools/app/src/pass.js`),
given to Pro codes; both servers share the `TILE_SECRET` secret. The app renews a pass in its last week.
To cut off a code, add its id (first 10 hex of its fingerprint, the middle part of its passes) to the map
server's `REVOKED` variable. When billing arrives, `/api/pass` is where an active subscription gets checked.

## Beta sign-ups

The website's sign-up form posts to the app server's `/api/signup` (`tools/app/src/signup.js`). Each sign-up is one
JSON file in the maps bucket under `signups/` (not publicly served), keyed by a hash of the email so repeats don't
duplicate, with the consent wording and date kept for Canada's anti-spam law. The owner views them, and downloads a
CSV, at https://app.oldground.workers.dev/signups with the owner code.
