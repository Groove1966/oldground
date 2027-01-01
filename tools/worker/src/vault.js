// OldGround tile vault: our own permanent copy of the open map layers.
//
// GET /v/<layer>/<z>/<x>/<y>  ->  R2 object v/<layer>/<z>/<x>/<y>
//   On a miss the tile is fetched once from the public source, stored in R2 for good, and returned.
//   If the source is ever down or gone, every tile already in the vault keeps working.
// A cron job (see crawl()) fills the vault ahead of time, a region at a time, politely.
//
// Every source here is open data that allows copying and commercial use with credit:
//   Ontario orthophotography SWOOP 2006, SMD 2008, SWOOP 2015 / 2020 / 2025 (Open Government Licence – Ontario)
//   NRCan LiDAR-derived hillshade (Open Government Licence – Canada)

const HALF = 20037508.342789244;
const bbox3857 = (z, x, y) => { const s = 2 * HALF / 2 ** z, x0 = -HALF + x * s, y1 = HALF - y * s; return [x0, y1 - s, x0 + s, y1].map(v => v.toFixed(2)).join(','); };
const GEO = 'https://ws.geoservices.lrc.gov.on.ca/arcgis5/rest/services/AerialImagery/GEO_Imagery_Data_Service_';
const geo = svc => (z, x, y) => `${GEO}${svc}/ImageServer/exportImage?bbox=${bbox3857(z, x, y)}&bboxSR=3857&imageSR=3857&size=256,256&format=jpg&bandIds=0,1,2&f=image`;

const ARC = 'https://tiles.arcgis.com/tiles/TJH5KDher0W13Kgo/arcgis/rest/services/';
const arc = svc => (z, x, y) => `${ARC}${svc}/MapServer/tile/${z}/${y}/${x}`;

export const LAYERS = {
  ph2025: { maxZ: 19, type: 'image/jpeg', empty: 1200,
    src: (z, x, y) => `https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_Imagery/Ontario_Imagery_Web_Map_Service/MapServer/tile/${z}/${y}/${x}` },
  ph2020: { maxZ: 19, type: 'image/jpeg', empty: 1200, src: geo('2018to2022') },
  ph2015: { maxZ: 19, type: 'image/jpeg', empty: 1200, src: geo('2013to2017') },
  // 2006 and 2008: Ontario's cached tile services on ArcGIS Online. Their tile grid is offset from the standard web grid
  // (origin -20037700, 30241100), so <x>/<y> for these two are THAT grid's numbers; the app's OffsetTiles places them.
  ph2006: { maxZ: 19, type: 'image/jpeg', empty: 900, grid: 'esri', src: arc('SWOOP_2006_TPK') },
  ph2008: { maxZ: 19, type: 'image/jpeg', empty: 900, grid: 'esri', src: arc('SMD_2008_TPK') },
  lidar: { maxZ: 17, type: 'image/png', empty: 2500,
    src: (z, x, y) => `https://datacube.services.geo.ca/ows/elevation?service=WMS&version=1.3.0&request=GetMap&layers=dtm-hillshade&styles=&format=image%2Fpng&transparent=true&crs=EPSG:3857&width=512&height=512&bbox=${bbox3857(z, x, y)}` },
};

const UA = { 'User-Agent': 'OldGround tile vault (open-data mirror; contact via app.oldground.workers.dev)' };
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS' };
const key = (l, z, x, y) => `v/${l}/${z}/${x}/${y}`;

// Fetch one tile from its source. Returns {bytes} for a real tile, {empty:true} for "nothing here", or null on a source error.
async function pull(layer, z, x, y) {
  const L = LAYERS[layer];
  let r;
  try { r = await fetch(L.src(z, x, y), { headers: UA, cf: { cacheTtl: 0 } }); } catch (e) { return null; }
  if (r.status === 404) return { empty: true };
  if (!r.ok) return null;
  const ct = r.headers.get('content-type') || '';
  if (!ct.startsWith('image/')) return ct.includes('html') || ct.includes('json') ? null : { empty: true };
  const bytes = await r.arrayBuffer();
  if (bytes.byteLength < L.empty) return { empty: true };   // blank tile: outside coverage
  return { bytes, type: ct };
}

const store = (env, k, t) => t.empty
  ? env.MAPS.put(k, new Uint8Array(0), { customMetadata: { e: '1' } })
  : env.MAPS.put(k, t.bytes, { httpMetadata: { contentType: t.type } });

export async function serveVault(req, env, ctx, layer, z, x, y) {
  const L = LAYERS[layer];
  if (!L || z > L.maxZ) return new Response('not found', { status: 404, headers: CORS });
  const edge = caches.default, hit = await edge.match(req);
  if (hit) return hit;
  const k = key(layer, z, x, y);
  const obj = await env.MAPS.get(k);
  let res;
  if (obj) {
    res = obj.size === 0
      ? new Response(null, { status: 204, headers: { ...CORS, 'Cache-Control': 'public, max-age=2592000' } })
      : new Response(obj.body, { headers: { ...CORS, 'Content-Type': obj.httpMetadata?.contentType || L.type, 'Cache-Control': 'public, max-age=2592000, immutable' } });
  } else {
    const t = await pull(layer, z, x, y);
    if (!t) return new Response('source unavailable', { status: 502, headers: { ...CORS, 'Cache-Control': 'no-store' } });
    ctx.waitUntil(store(env, k, t));
    res = t.empty
      ? new Response(null, { status: 204, headers: { ...CORS, 'Cache-Control': 'public, max-age=2592000' } })
      : new Response(t.bytes, { headers: { ...CORS, 'Content-Type': t.type, 'Cache-Control': 'public, max-age=2592000, immutable' } });
  }
  ctx.waitUntil(edge.put(req, res.clone()));
  return res;
}

// ---------- Filling the vault ahead of time ----------
// Jobs run in order. Each job walks its box zoom by zoom, row by row. Progress lives in R2 at v/_crawl.json.
const CORE = [43.45, -80.85, 44.05, -80.05];    // Wellington and around: the free-edition area
const SOUTH = [41.6, -83.6, 46.3, -74.3];       // southern Ontario
export const JOBS = [
  { layer: 'ph2025', box: CORE, z0: 9, z1: 19 },
  { layer: 'lidar', box: CORE, z0: 9, z1: 17 },
  { layer: 'ph2020', box: CORE, z0: 9, z1: 18 },
  { layer: 'ph2015', box: CORE, z0: 9, z1: 18 },
  { layer: 'ph2006', box: CORE, z0: 9, z1: 18 },
  { layer: 'ph2008', box: CORE, z0: 9, z1: 18 },
  { layer: 'ph2025', box: SOUTH, z0: 9, z1: 17 },
  { layer: 'lidar', box: SOUTH, z0: 9, z1: 16 },
  { layer: 'ph2020', box: SOUTH, z0: 9, z1: 17 },
  { layer: 'ph2015', box: SOUTH, z0: 9, z1: 17 },
];
const txy = (lat, lng, z) => { const n = 2 ** z; return [Math.floor((lng + 180) / 360 * n), Math.floor((1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * n)]; };
// Esri's offset grid (ph2006, ph2008): origin -20037700, 30241100 in web-Mercator metres, standard resolutions
const txyEsri = (lat, lng, z) => { const r = 156543.03392804097 / 2 ** z, X = lng * HALF / 180, Y = Math.log(Math.tan((90 + lat) * Math.PI / 360)) * 6378137;
  return [Math.floor((X + 20037700) / (256 * r)), Math.floor((30241100 - Y) / (256 * r))]; };
const range = (box, z, layer) => { const f = LAYERS[layer]?.grid === 'esri' ? txyEsri : txy, [s, w, n, e] = box, [x0, y0] = f(n, w, z), [x1, y1] = f(s, e, z); return { x0, x1, y0, y1 }; };

export async function crawl(env, n) {
  const sk = 'v/_crawl.json';
  const so = await env.MAPS.get(sk);
  const st = so ? await so.json() : { job: 0, z: null, x: null, y: null, done: 0, stored: 0, empty: 0, fail: 0, runs: 0 };
  if (st.pauseUntil && Date.now() < st.pauseUntil) return st;   // a source was failing: wait before trying again
  st.runs++; st.last = new Date().toISOString();
  let budget = n, work = [];
  st.retry = st.retry || [];
  while (budget > 0 && st.retry.length) { work.push(st.retry.shift()); budget--; }   // earlier failures first
  while (budget > 0 && st.job < JOBS.length) {
    const j = JOBS[st.job];
    if (st.z === null) { st.z = j.z0; const r = range(j.box, st.z, j.layer); st.x = r.x0; st.y = r.y0; }
    const r = range(j.box, st.z, j.layer);
    work.push([j.layer, st.z, st.x, st.y]); budget--;
    // advance the cursor
    if (++st.x > r.x1) { st.x = r.x0; if (++st.y > r.y1) { if (++st.z > j.z1) { st.job++; st.z = null; } else { const r2 = range(j.box, st.z, j.layer); st.x = r2.x0; st.y = r2.y0; } } }
  }
  const results = await Promise.all(work.map(async ([l, z, x, y]) => {
    const k = key(l, z, x, y);
    if (await env.MAPS.head(k)) return 'have';
    const t = await pull(l, z, x, y);
    if (!t) return 'fail';
    if (t.empty) return 'empty';          // not stored while crawling: mostly lake and the US
    await store(env, k, t); return 'stored';
  }));
  results.forEach((r, i) => { if (r === 'fail') { if (st.retry.length < 5000) st.retry.push(work[i]); } else st.done++; if (r in st) st[r]++; });
  // a source that is mostly failing (down or throttling us): rewind this batch and pause 10 minutes
  const fails = results.filter(r => r === 'fail').length;
  if (work.length && fails > work.length / 2) { st.pauseUntil = Date.now() + 600000; st.note = `paused: ${fails}/${work.length} source errors at ${st.last}`; }
  else delete st.pauseUntil;
  st.now = st.job < JOBS.length ? `${JOBS[st.job].layer} zoom ${st.z} (job ${st.job + 1} of ${JOBS.length})` : 'all done';
  await env.MAPS.put(sk, JSON.stringify(st), { httpMetadata: { contentType: 'application/json' } });
  return st;
}
