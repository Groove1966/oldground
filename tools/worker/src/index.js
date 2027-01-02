// OldGround map server: serves /<map>/<z>/<x>/<y>.webp from <map>.pmtiles in R2,
// the OpenStreetMap base map /base/<z>/<x>/<y>.mvt from zoom-split base-*.pmtiles,
// and the 2020 air photos /ph2020/<z>/<x>/<y>.webp from per-region ph2020/9-<x>-<y>.pmtiles.
import { PMTiles, ResolvedValueCache } from 'pmtiles';
import { serveVault, crawl, LAYERS } from './vault.js';
import { OPEN_LAYERS, inFree, passOk, PRO_ONLY } from './gate.js';

class R2Source {
  constructor(bucket, key) { this.bucket = bucket; this.key = key; }
  getKey() { return this.key; }
  async getBytes(offset, length, signal, etag) {
    const obj = await this.bucket.get(this.key, { range: { offset, length }, onlyIf: etag ? { etagMatches: etag } : undefined });
    if (!obj) throw new Error('missing ' + this.key);
    if (!('body' in obj)) throw new Error('etag mismatch');
    return { data: await obj.arrayBuffer(), etag: obj.etag };
  }
}

const cache = new ResolvedValueCache(50, false);
const archives = new Map();
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS' };

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil((async () => {
      const beat = { at: new Date().toISOString(), cron: event.cron };
      try { await crawl(env, +(env.CRAWL_BATCH || 15)); beat.ok = true; } catch (e) { beat.error = String(e && e.stack || e); }
      await env.MAPS.put('v/_cron.json', JSON.stringify(beat), { httpMetadata: { contentType: 'application/json' } });
    })());
  },
  async fetch(req, env, ctx) {
    if (req.method === 'OPTIONS') return new Response(null, { headers: CORS });
    if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('method', { status: 405, headers: CORS });
    const url = new URL(req.url);
    // the tile vault: our own permanent copy of the open photo and LiDAR layers
    const v = url.pathname.match(/^\/v\/([a-z0-9]+)\/(\d{1,2})\/(\d+)\/(\d+)$/);
    // the cache key leaves out the pass, so every subscriber shares one cached copy of each tile
    const ck = new Request(url.origin + url.pathname);
    if (v) {
      if (!OPEN_LAYERS.has(v[1]) && !inFree(+v[2], +v[3], +v[4], LAYERS[v[1]]?.grid === 'esri') && !(await passOk(env, url.searchParams.get('t')))) return PRO_ONLY(CORS);
      return serveVault(ck, env, ctx, v[1], +v[2], +v[3], +v[4]);
    }
    if (url.pathname === '/v/_status' || url.pathname === '/v/_cron') { const o = await env.MAPS.get(url.pathname === '/v/_cron' ? 'v/_cron.json' : 'v/_crawl.json'); return new Response(o ? o.body : '{}', { headers: { ...CORS, 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } }); }
    if (url.pathname === '/v/_crawl') {   // manual run, for testing: needs the CRAWL_KEY secret
      if (!env.CRAWL_KEY || url.searchParams.get('k') !== env.CRAWL_KEY) return new Response('forbidden', { status: 403, headers: CORS });
      try { return Response.json(await crawl(env, Math.min(+url.searchParams.get('n') || 10, 400)), { headers: CORS }); }
      catch (e) { return new Response('crawl error: ' + e.message, { status: 500, headers: CORS }); }
    }
    const m = url.pathname.match(/^\/([A-Za-z0-9_.()-]+)\/(\d{1,2})\/(\d+)\/(\d+)\.(webp|mvt)$/);
    if (!m) return new Response('OldGround map server', { status: url.pathname === '/' ? 200 : 404, headers: CORS });
    let [, map, z, x, y, ext] = m;
    if (!OPEN_LAYERS.has(map) && !inFree(+z, +x, +y, false) && !(await passOk(env, url.searchParams.get('t')))) return PRO_ONLY(CORS);
    const edge = caches.default;
    const hit = await edge.match(ck);
    if (hit) return hit;
    if ((map === 'base') !== (ext === 'mvt')) return new Response('not found', { status: 404, headers: CORS });
    if (map === 'base') { if (+z > 15) return new Response(null, { status: 204, headers: CORS }); map = +z <= 13 ? 'base-lo' : +z === 14 ? 'base-z14' : (+x < 9070 ? 'base-z15w' : 'base-z15e'); }
    // 2020 air photos: one archive per zoom-9 region, holding zooms 9-16 (Ontario SWOOP 2020, OGL-Ontario)
    if (map === 'ph2020') { if (+z < 9 || +z > 16) return new Response(null, { status: 204, headers: CORS }); const s = +z - 9; map = `ph2020/9-${+x >> s}-${+y >> s}`; }
    let p = archives.get(map);
    if (!p) { p = new PMTiles(new R2Source(env.MAPS, map + '.pmtiles'), cache); archives.set(map, p); }
    let t;
    try { t = await p.getZxy(+z, +x, +y); }
    catch (e) { archives.delete(map); if (map.startsWith('ph2020/')) return new Response(null, { status: 204, headers: { ...CORS, 'Cache-Control': 'public, max-age=3600' } }); return new Response('not found', { status: 404, headers: CORS }); }
    // big NRCan air photo years keep zoom 17 (and for the biggest, 16) in pieces <map>/<z>-<x>>5>-<y>>5>.pmtiles (tools/napl/splitpack.py)
    if (!t && (+z === 17 || +z === 16) && map.startsWith('napl-')) {
      const piece = `${map}/${+z}-${+x >> 5}-${+y >> 5}`;
      let q = archives.get(piece);
      if (!q) { q = new PMTiles(new R2Source(env.MAPS, piece + '.pmtiles'), cache); archives.set(piece, q); }
      try { t = await q.getZxy(+z, +x, +y); } catch (e) { archives.delete(piece); }
    }
    if (!t) return new Response(null, { status: 204, headers: { ...CORS, 'Cache-Control': 'public, max-age=86400' } });
    const res = new Response(t.data, { headers: { ...CORS, 'Content-Type': ext === 'mvt' ? 'application/x-protobuf' : 'image/webp', 'Cache-Control': 'public, max-age=2592000, immutable' } });
    ctx.waitUntil(edge.put(ck, res.clone()));
    return res;
  }
};
