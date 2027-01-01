// OldGround Scout: a short metal-detecting research guide for a town or area, written by Claude from
// OldGround's own open data (place names, map places, topo years) plus a few web searches for local history.
// POST /api/scout  {q, lat, lng, code}  ->  report JSON.  Pro only (beta code checked here, never trusted from the app).
// Reports are saved in R2 (MAPS bucket, scout/v1/...) so each place is paid for once and free for everyone after.
import Anthropic from '@anthropic-ai/sdk';
import { BETA_HASHES, OWNER_HASHES } from './beta.js';
import { record } from './costs.js';

const MODEL = 'claude-opus-5-6';
const NEW_PER_MONTH = 10;              // brand-new reports per subscriber per month; saved reports are unlimited
const OWNER = new Set(OWNER_HASHES);
const BETA = new Set([...BETA_HASHES, ...OWNER_HASHES]);
const OWNER_PER_MONTH = 200;

// ---------- small helpers ----------
const json = (o, status = 200, cors = {}) => new Response(JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...cors } });
async function sha256(t) { const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t)); return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join(''); }
const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60);
function km(a, b, c, d) { const r = Math.PI / 180, x = (d - b) * r * Math.cos((a + c) / 2 * r), y = (c - a) * r; return Math.sqrt(x * x + y * y) * 6371; }
const mem = {};
async function data(env, key) { if (mem[key]) return mem[key]; const o = await env.APP.get(key); if (!o) throw new Error('missing ' + key); return mem[key] = await o.json(); }

// ---------- what OldGround already knows about the area ----------
const NAME_KEEP = new Set(['City', 'Town', 'Village', 'Hamlet', 'Hamlet or crossroads', 'Railway feature (station, siding)', 'Conservation area or park',
  'Falls', 'Spring', 'Beach', 'Dam or canal', 'Recreational site', 'Resource site (mine, quarry)', 'Campsite', 'Site', 'Military area']);
const OSM_KEEP = new Set(['Park', 'School', 'Church or place of worship', 'Cemetery', 'Ruins', 'Historic site', 'Fairground', 'Picnic site', 'Beach',
  'Campground', 'Community hall', 'Town hall', 'Post office', 'Museum', 'Memorial', 'Monument', 'Library', 'Nature reserve', 'Marina']);

async function gather(env, lat, lng) {
  const cands = [];
  const names = await data(env, 'atlas/names.json');
  const nt = names.types.map(t => t[0]);
  const near = [];
  for (const [n, a, b, t, prev] of names.names) {
    const ty = nt[t]; if (!NAME_KEEP.has(ty)) continue;
    const d = km(lat, lng, a, b); if (d > 12) continue;
    near.push({ name: n, lat: a, lng: b, type: prev ? `${ty} (former official name, no longer in use)` : ty, d, prev: !!prev });
  }
  near.sort((x, y) => (y.prev - x.prev) || x.d - y.d);
  near.slice(0, 60).forEach((p, i) => cands.push({ id: 'N' + (i + 1), ...p }));
  // map places from OpenStreetMap, in the 0.5-degree cells around the point
  const idx = await data(env, 'atlas/osm/index.json');
  const ot = idx.types.map(t => t[0]);
  const cy = Math.floor((lat + 90) * 2), cx = Math.floor((lng + 180) * 2), osm = [];
  for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
    const k = `${cy + dy}_${cx + dx}`; if (!idx.cells || !(idx.cells.includes ? idx.cells.includes(k) : idx.cells[k])) continue;
    let rows; try { rows = await data(env, `atlas/osm/${k}.json`); } catch (e) { continue; }
    for (const r of rows) { const ty = ot[r[3]]; if (!OSM_KEEP.has(ty)) continue; const d = km(lat, lng, r[1], r[2]); if (d <= 6) osm.push({ name: r[0], lat: r[1], lng: r[2], type: ty, d }); }
  }
  osm.sort((x, y) => x.d - y.d);
  osm.slice(0, 90).forEach((p, i) => cands.push({ id: 'P' + (i + 1), ...p }));
  // which old topo maps cover the spot
  let topoYears = [];
  try { const t = await data(env, 'topos.json'); topoYears = [...new Set((t.maps || []).filter(m => m.r && lat >= m.b[0] && lat <= m.b[2] && lng >= m.b[1] && lng <= m.b[3]).map(m => m.y))].sort(); } catch (e) {}
  return { cands, topoYears };
}

// ---------- the question to Claude ----------
const SYSTEM = `You write short research guides for metal detectorists in Ontario, Canada, inside the OldGround map app.
The reader is a hobbyist planning where to look and whose permission to ask. Write in plain, friendly English, no jargon.

You are given a place the user searched for, and a list of nearby candidate places from OldGround's open data, each with an id:
- N ids come from Natural Resources Canada's geographical names, including former official names. A former official name for a hamlet, post office or railway point often marks a community that has faded or vanished, which makes it a strong research lead.
- P ids are map places from OpenStreetMap: parks, schools, churches, fairgrounds, historic sites and so on.

Use web search (a few searches at most) to learn the area's history: when it was settled, mills, rail lines, stagecoach routes, fairs, schools, hotels, vanished hamlets.
Then pick the best leads. A lead is a place where people gathered, worked or travelled long ago, so old coins, tokens, buttons and relics could have been lost.

Rules you must follow:
1. Only give a lead a place_id if it is in the candidate list. If a lead you found by search is not in the list, set place_id to "" and describe where it is in words. Never invent coordinates or places.
2. Ontario's law and the hobby's ethics come first. Never suggest digging in cemeteries, on known or likely archaeological sites, on Indigenous sites, in provincial parks, or in conservation areas. If a candidate is one of these, list it under "avoid" with the reason. The Ontario Heritage Act protects archaeological sites; finding one means stopping and reporting it.
3. Every lead needs a permission line saying who to ask: the municipality for town parks and road allowances, the school board for school grounds, the church for church grounds, the landowner for private land (suggest looking up the lot and concession). Do not state specific bylaws you have not verified; say the town's own rules apply and to check them.
4. Be honest. If history for the area is thin, say so and keep the guide short. Do not pad. Do not overstate what might be found.
5. Keep it short: an overview of two to four sentences, at most eight leads, and a few practical tips (for example which OldGround layers to check: old topo maps, air photos by year, LiDAR, lot lines).`;

const SCHEMA = {
  type: 'object', additionalProperties: false,
  required: ['title', 'overview', 'history', 'leads', 'avoid', 'tips', 'sources'],
  properties: {
    title: { type: 'string', description: 'Short title, e.g. "Belwood and area"' },
    overview: { type: 'string' },
    history: { type: 'array', items: { type: 'string' }, description: 'Three to six short history notes useful for detecting' },
    leads: { type: 'array', items: { type: 'object', additionalProperties: false,
      required: ['place_id', 'name', 'kind', 'why', 'finds', 'permission'],
      properties: {
        place_id: { type: 'string', description: 'Candidate id like N3 or P12, or "" if the place is not in the list' },
        name: { type: 'string' },
        kind: { type: 'string', enum: ['vanished hamlet', 'park', 'school', 'church', 'fairground', 'railway', 'mill or industry', 'water or beach', 'crossroads or inn', 'farm or homestead', 'trail or old road', 'other'] },
        why: { type: 'string', description: 'One or two sentences on its history and why it is worth researching' },
        finds: { type: 'string', description: 'What era or kind of finds might be possible, stated cautiously' },
        permission: { type: 'string', description: 'Who to ask for permission' } } } },
    avoid: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['name', 'reason'],
      properties: { name: { type: 'string' }, reason: { type: 'string' } } } },
    tips: { type: 'array', items: { type: 'string' } },
    sources: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['title', 'url'],
      properties: { title: { type: 'string' }, url: { type: 'string' } } } }
  }
};

async function askClaude(env, q, lat, lng, g) {
  const client = new Anthropic({ apiKey: env.ANTHROPIC_API_KEY });
  const list = g.cands.map(c => `${c.id} | ${c.name} | ${c.type} | ${c.d.toFixed(1)} km`).join('\n');
  const user = `Place searched: ${q} (${lat.toFixed(4)}, ${lng.toFixed(4)}), Ontario.
Old topographic maps OldGround has for this spot: ${g.topoYears.length ? g.topoYears.join(', ') : 'none yet'}. Ontario air photos are available for 2015, 2020 and 2025 in most of southern Ontario.

Candidate places (id | name | type | distance):
${list || '(none found nearby)'}

Write the guide.`;
  const messages = [{ role: 'user', content: user }];
  let res, usage = [];
  for (let i = 0; i < 4; i++) {            // web search can pause a long turn; resume it unchanged
    res = await client.beta.messages.create({
      model: MODEL, max_tokens: 16000,
      betas: ['server-side-fallback-2026-07-01'], fallbacks: 'default',
      system: [{ type: 'text', text: SYSTEM, cache_control: { type: 'ephemeral' } }],
      tools: [{ type: 'web_search_20260318', name: 'web_search', max_uses: 4,
        user_location: { type: 'approximate', country: 'CA', region: 'Ontario' } }],
      output_config: { effort: 'medium', format: { type: 'json_schema', schema: SCHEMA } },
      messages
    });
    usage.push({ model: res.model, ...res.usage });
    if (res.stop_reason !== 'pause_turn') break;
    messages.push({ role: 'assistant', content: res.content });
  }
  if (res.stop_reason !== 'end_turn') throw Object.assign(new Error('no report: ' + res.stop_reason), { code: res.stop_reason });
  const text = res.content.filter(b => b.type === 'text').map(b => b.text).join('');
  const r = JSON.parse(text);
  const byId = Object.fromEntries(g.cands.map(c => [c.id, c]));
  r.leads = (r.leads || []).slice(0, 8).map(l => { const c = byId[l.place_id]; return c ? { ...l, lat: c.lat, lng: c.lng } : { ...l, place_id: '' }; });
  r.sources = (r.sources || []).filter(s => /^https?:\/\//.test(s.url)).slice(0, 8);
  return { report: r, usage };
}

// ---------- give leads Claude couldn't pin a position from places we know ----------
// Exact: the lead's name contains a known place name. Approximate: its text mentions a known place nearby.
async function anchorLeads(env, rep, lat, lng) {
  const todo = (rep.leads || []).filter(l => l.lat == null && !l.checked);
  if (!todo.length) return false;
  const places = [];
  try { const names = await data(env, 'atlas/names.json');
    for (const [n, a, b] of names.names) if (n.length >= 4 && km(lat, lng, a, b) <= 15) places.push({ n, a, b }); } catch (e) {}
  try { const idx = await data(env, 'atlas/osm/index.json'), ot = idx.types.map(t => t[0]);
    const cy = Math.floor((lat + 90) * 2), cx = Math.floor((lng + 180) * 2);
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const k = `${cy + dy}_${cx + dx}`; if (!idx.cells[k]) continue;
      let rows; try { rows = await data(env, `atlas/osm/${k}.json`); } catch (e) { continue; }
      for (const r of rows) if (r[0].length >= 6 && !/^(Road|Highway|Trail|Highway or county road|County or regional road)$/.test(ot[r[3]]) && km(lat, lng, r[1], r[2]) <= 15) places.push({ n: r[0], a: r[1], b: r[2] }); } } catch (e) {}
  const low = s => ' ' + String(s).toLowerCase().replace(/[^a-z0-9']+/g, ' ') + ' ';
  const find = (text, min) => { const t = low(text); let best = null;
    for (const p of places) { if (p.n.length < min) continue; const n = low(p.n).trim(); if (t.includes(' ' + n + ' ') && (!best || p.n.length > best.n.length)) best = p; }
    return best; };
  for (const l of todo) {
    l.checked = true;
    // the lead's own name, without "(also called …)" or ", near Moorefield" / ", in Drayton": exact only if it IS a known place
    const core = String(l.name).replace(/\([^)]*\)/g, ' ').split(/,|\s+(?:near|in|at|by|outside|off|east of|west of|north of|south of)\s+/i)[0];
    let p = find(core, 4);
    if (p) { l.lat = p.a; l.lng = p.b; if (low(core).trim() !== low(p.n).trim()) l.approx = p.n; continue; }
    p = find(l.name, 4);
    if (p) { l.lat = p.a; l.lng = p.b; l.approx = p.n; continue; }
    p = find(l.why, 6);
    if (p) { l.lat = p.a; l.lng = p.b; l.approx = p.n; }
  }
  return true;
}

// ---------- the endpoint ----------
export async function scout(req, env, cors) {
  if (req.method !== 'POST') return json({ error: 'method' }, 405, cors);
  let b; try { b = await req.json(); } catch (e) { return json({ error: 'bad_request' }, 400, cors); }
  const q = String(b.q || '').trim().slice(0, 80), lat = +b.lat, lng = +b.lng, code = String(b.code || '').toUpperCase().trim();
  if (!q || !(lat > 41.5 && lat < 57) || !(lng > -95.5 && lng < -74)) return json({ error: 'bad_request', message: 'Scout works for places in Ontario.' }, 400, cors);
  const who = await sha256('oldground-beta:' + code);
  if (!BETA.has(who)) return json({ error: 'pro_required' }, 403, cors);
  const key = `scout/v1/${norm(q)}_${lat.toFixed(2)}_${lng.toFixed(2)}.json`;
  const saved = await env.MAPS.get(key);
  if (saved && !b.refresh) {
    const o = await saved.json();
    if (await anchorLeads(env, o.report, o.lat, o.lng)) await env.MAPS.put(key, JSON.stringify(o), { httpMetadata: { contentType: 'application/json' } });
    return json({ ...o, saved: true }, 200, cors);
  }
  if (!env.ANTHROPIC_API_KEY) return json({ error: 'not_set_up', message: 'Scout is not switched on yet.' }, 503, cors);
  // monthly limit on brand-new reports
  const month = new Date().toISOString().slice(0, 7), ukey = `scout/usage/${who.slice(0, 16)}-${month}`;
  const used = +(await (await env.MAPS.get(ukey))?.text() || 0);
  const cap = OWNER.has(who) ? OWNER_PER_MONTH : NEW_PER_MONTH;
  if (used >= cap) return json({ error: 'limit', message: `You've scouted ${cap} new places this month. Places someone has already scouted are still free; the limit resets on the 1st.` }, 429, cors);
  try {
    const g = await gather(env, lat, lng);
    const { report, usage } = await askClaude(env, q, lat, lng, g);
    await record(env, 'scout', usage);
    await anchorLeads(env, report, lat, lng);
    const out = { q, lat, lng, created: new Date().toISOString(), report, meta: { usage, candidates: g.cands.length } };
    await env.MAPS.put(key, JSON.stringify(out), { httpMetadata: { contentType: 'application/json' } });
    await env.MAPS.put(ukey, String(used + 1));
    return json(out, 200, cors);
  } catch (e) {
    if (e instanceof Anthropic.RateLimitError) return json({ error: 'busy', message: 'Scout is busy. Try again in a minute.' }, 503, cors);
    if (e instanceof Anthropic.AuthenticationError) return json({ error: 'not_set_up', message: 'Scout is not switched on yet.' }, 503, cors);
    if (e instanceof Anthropic.APIError) return json({ error: 'upstream', message: 'Scout could not write a report just now. Try again shortly.' }, 502, cors);
    if (e.code === 'refusal') return json({ error: 'refused', message: 'Scout could not write a report for this place.' }, 422, cors);
    return json({ error: 'failed', message: 'Scout could not write a report just now. Try again shortly.' }, 500, cors);
  }
}
