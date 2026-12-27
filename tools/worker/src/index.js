// OldGround map server: serves /<map>/<z>/<x>/<y>.webp from <map>.pmtiles in R2,
// the OpenStreetMap base map /base/<z>/<x>/<y>.mvt from zoom-split base-*.pmtiles,
// and the 2020 air photos /ph2020/<z>/<x>/<y>.webp from per-region ph2020/9-<x>-<y>.pmtiles.
import { PMTiles, ResolvedValueCache } from 'pmtiles';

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
  async fetch(req, env, ctx) {
    if (req.method === 'OPTIONS') return new Response(null, { headers: CORS });
    if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('method', { status: 405, headers: CORS });
    const url = new URL(req.url);
    const m = url.pathname.match(/^\/([A-Za-z0-9_.()-]+)\/(\d{1,2})\/(\d+)\/(\d+)\.(webp|mvt)$/);
    if (!m) return new Response('OldGround map server', { status: url.pathname === '/' ? 200 : 404, headers: CORS });
    const edge = caches.default;
    const hit = await edge.match(req);
    if (hit) return hit;
    let [, map, z, x, y, ext] = m;
    if ((map === 'base') !== (ext === 'mvt')) return new Response('not found', { status: 404, headers: CORS });
    if (map === 'base') { if (+z > 15) return new Response(null, { status: 204, headers: CORS }); map = +z <= 13 ? 'base-lo' : +z === 14 ? 'base-z14' : (+x < 9070 ? 'base-z15w' : 'base-z15e'); }
    // 2020 air photos: one archive per zoom-9 region, holding zooms 9-16 (Ontario SWOOP 2020, OGL-Ontario)
    if (map === 'ph2020') { if (+z < 9 || +z > 16) return new Response(null, { status: 204, headers: CORS }); const s = +z - 9; map = `ph2020/9-${+x >> s}-${+y >> s}`; }
    let p = archives.get(map);
    if (!p) { p = new PMTiles(new R2Source(env.MAPS, map + '.pmtiles'), cache); archives.set(map, p); }
    let t;
    try { t = await p.getZxy(+z, +x, +y); }
    catch (e) { archives.delete(map); if (map.startsWith('ph2020/')) return new Response(null, { status: 204, headers: { ...CORS, 'Cache-Control': 'public, max-age=3600' } }); return new Response('not found', { status: 404, headers: CORS }); }
    if (!t) return new Response(null, { status: 204, headers: { ...CORS, 'Cache-Control': 'public, max-age=86400' } });
    const res = new Response(t.data, { headers: { ...CORS, 'Content-Type': ext === 'mvt' ? 'application/x-protobuf' : 'image/webp', 'Cache-Control': 'public, max-age=2592000, immutable' } });
    ctx.waitUntil(edge.put(req, res.clone()));
    return res;
  }
};
