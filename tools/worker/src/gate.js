// Paid-layer gate. Everything on the map server is free inside the free sample area (Fergus, Elora, Guelph and around).
// Outside it, every layer except the OpenStreetMap base map and the 2025 air photo needs a valid tile pass (?t=...),
// issued by the app server's /api/pass with the same TILE_SECRET. Passes for a code can be cut off with REVOKED.
const FREE = [43.45, -80.85, 44.05, -80.05];   // s, w, n, e: must match FREE_AREA in the app
export const OPEN_LAYERS = new Set(['base', 'ph2025']);
const HALF = 20037508.342789244, R = 6378137;
const lat = ym => Math.atan(Math.sinh(ym / R)) * 180 / Math.PI;
const lng = xm => xm / HALF * 180;

// a tile's box [s, w, n, e] in degrees; esri = Esri's offset grid used by ph2006 / ph2008
function box(z, x, y, esri) {
  const s = 2 * HALF / 2 ** z;
  const x0 = esri ? x * s - 20037700 : -HALF + x * s, y1 = esri ? 30241100 - y * s : HALF - y * s;
  return [lat(y1 - s), lng(x0), lat(y1), lng(x0 + s)];
}
export const inFree = (z, x, y, esri) => { const [s, w, n, e] = box(z, x, y, esri); return s < FREE[2] && n > FREE[0] && w < FREE[3] && e > FREE[1]; };

const enc = new TextEncoder();
const b64u = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const good = new Map();   // pass -> expiry, so a busy map checks each pass once per worker

export async function passOk(env, t) {
  if (!t || !env.TILE_SECRET) return false;
  const now = Date.now() / 1000, seen = good.get(t);
  if (seen) return seen > now;
  const [exp, id, sig] = t.split('.');
  if (!(+exp > now) || !id || !sig) return false;
  if ((env.REVOKED || '').split(',').map(s => s.trim()).includes(id)) return false;
  const k = await crypto.subtle.importKey('raw', enc.encode(env.TILE_SECRET), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const want = b64u(await crypto.subtle.sign('HMAC', k, enc.encode(`${exp}.${id}`))).slice(0, 32);
  let diff = want.length ^ sig.length; for (let i = 0; i < want.length; i++) diff |= want.charCodeAt(i) ^ (sig.charCodeAt(i) || 0);
  if (diff) return false;
  if (good.size > 5000) good.clear();
  good.set(t, +exp);
  return true;
}

export const PRO_ONLY = cors => new Response('pro_required', { status: 403, headers: { ...cors, 'Cache-Control': 'no-store' } });
