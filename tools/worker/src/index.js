// OldGround map server: serves /<map>/<z>/<x>/<y>.webp from <map>.pmtiles in R2.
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
    const m = url.pathname.match(/^\/([A-Za-z0-9_.()-]+)\/(\d{1,2})\/(\d+)\/(\d+)\.webp$/);
    if (!m) return new Response('OldGround map server', { status: url.pathname === '/' ? 200 : 404, headers: CORS });
    const edge = caches.default;
    const hit = await edge.match(req);
    if (hit) return hit;
    const [, map, z, x, y] = m;
    let p = archives.get(map);
    if (!p) { p = new PMTiles(new R2Source(env.MAPS, map + '.pmtiles'), cache); archives.set(map, p); }
    let t;
    try { t = await p.getZxy(+z, +x, +y); }
    catch (e) { archives.delete(map); return new Response('not found', { status: 404, headers: CORS }); }
    if (!t) return new Response(null, { status: 204, headers: { ...CORS, 'Cache-Control': 'public, max-age=86400' } });
    const res = new Response(t.data, { headers: { ...CORS, 'Content-Type': 'image/webp', 'Cache-Control': 'public, max-age=2592000, immutable' } });
    ctx.waitUntil(edge.put(req, res.clone()));
    return res;
  }
};
