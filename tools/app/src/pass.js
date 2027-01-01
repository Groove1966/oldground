// Tile pass: a signed, 30-day ticket that lets a Pro phone load the paid map layers outside the free area.
// POST /api/pass {code} -> {t, exp}. The map server checks the signature with the same TILE_SECRET.
// Pass format: <expiry, unix seconds>.<id>.<signature>; id = first 10 hex of the code's fingerprint, so a code can be revoked
// on the map server (REVOKED list) without knowing the code. When billing arrives, this is where a subscription is checked.
import { BETA_HASHES, OWNER_HASHES } from './beta.js';

const OK = new Set([...BETA_HASHES, ...OWNER_HASHES]);
const DAYS = 30;
const enc = new TextEncoder();
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
const b64u = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const sha256 = async t => hex(await crypto.subtle.digest('SHA-256', enc.encode(t)));

export async function sign(secret, body) {
  const k = await crypto.subtle.importKey('raw', enc.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return b64u(await crypto.subtle.sign('HMAC', k, enc.encode(body))).slice(0, 32);
}

export async function passApi(req, env, cors) {
  const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });
  if (req.method !== 'POST') return json({ error: 'method' }, 405);
  if (!env.TILE_SECRET) return json({ error: 'not_configured' }, 500);
  let b; try { b = await req.json(); } catch (e) { return json({ error: 'bad_request' }, 400); }
  const code = String(b.code || '').toUpperCase().trim();
  const who = await sha256('oldground-beta:' + code);
  if (!OK.has(who)) return json({ error: 'pro_required' }, 403);
  const exp = Math.floor(Date.now() / 1000) + DAYS * 86400, id = who.slice(0, 10);
  return json({ t: `${exp}.${id}.${await sign(env.TILE_SECRET, `${exp}.${id}`)}`, exp });
}
