// OldGround Identify: a quick first guess at what a metal-detecting find is, from one photo, written by Claude.
// POST /api/identify  {images: [base64 JPEG, ~1024 px] (1 to 4: front, back, edge…) or image, lat, lng, depth, vdi, code}  ->  {ident}.  Pro only (beta code checked here).
// Nothing is stored: the photo goes to Claude and the answer comes back to the phone, where the find is saved.
import Anthropic from '@anthropic-ai/sdk';
import { record } from './costs.js';
import { BETA_HASHES, OWNER_HASHES } from './beta.js';

const MODEL = 'claude-opus-5-6';
const PER_MONTH = 60, OWNER_PER_MONTH = 300;          // identifications per subscriber per month
const OWNER = new Set(OWNER_HASHES);
const BETA = new Set([...BETA_HASHES, ...OWNER_HASHES]);
export const CATEGORIES = ['Coins', 'Tokens & medals', 'Jewellery', 'Buttons', 'Buckles & clasps', 'Relics', 'Military', 'Tools & hardware', 'Toys', 'Trash', 'Other'];

const json = (o, status = 200, cors = {}) => new Response(JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...cors } });
async function sha256(t) { const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t)); return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join(''); }

const SYSTEM = `You help metal detectorists in Ontario, Canada identify what they just dug up, from one phone photo taken in the field.
The object is usually dirty, corroded or partly cleaned, often still in the hand or on the ground. Typical Ontario finds: Canadian, British, US and colonial coins and tokens (1700s to today), buttons (military, livery, civilian), buckles, thimbles, jewellery, harness and farm hardware, tools, toys, musket balls and bullets, religious medals, pull tabs and other modern trash.

Give your best identification and say honestly how sure you are. When a coin or token's details aren't legible, say what it is likely to be and what to check (date position, legend, size, edge, mint mark). Prefer a broad correct answer ("a Canadian large cent, probably 1858 to 1920") over a precise guess.
Pick exactly one category from the list. Use Trash for modern junk (pull tabs, foil, can slaw, bottle caps after about 1960). Use Military for ammunition, badges and military buttons.
Care: tell them what not to do. Don't recommend harsh cleaning for anything that may be old or valuable.
Safety and the law: if it could be live ammunition or ordnance, say to leave it alone and call the police. If it could be human remains or from a burial, or the photo suggests an archaeological site (many artifacts together, pottery, worked stone, bone), say to stop digging and report it, because Ontario's Heritage Act protects archaeological sites. Leave that field empty otherwise.
Write plainly for a hobbyist. Keep each field short.`;

const SCHEMA = {
  type: 'object', additionalProperties: false,
  required: ['name', 'category', 'confidence', 'era', 'description', 'check', 'care', 'caution'],
  properties: {
    name: { type: 'string', description: 'Short name for the log, e.g. "Canadian large cent" or "Brass harness buckle"' },
    category: { type: 'string', enum: CATEGORIES },
    confidence: { type: 'string', enum: ['low', 'medium', 'high'] },
    era: { type: 'string', description: 'Likely date range, or "unknown"' },
    description: { type: 'string', description: 'Two or three sentences: what it is, what it was used for, why it might be here' },
    check: { type: 'array', items: { type: 'string' }, description: 'Up to four things to look at to confirm or narrow it down' },
    care: { type: 'string', description: 'One sentence on handling and cleaning' },
    caution: { type: 'string', description: 'Safety or legal warning, or an empty string' }
  }
};

async function askClaude(env, images, ctx) {
  const client = new Anthropic({ apiKey: env.ANTHROPIC_API_KEY });
  const res = await client.beta.messages.create({
    model: MODEL, max_tokens: 4000,
    betas: ['server-side-fallback-2026-07-01'], fallbacks: 'default',
    system: [{ type: 'text', text: SYSTEM, cache_control: { type: 'ephemeral' } }],
    output_config: { effort: 'medium', format: { type: 'json_schema', schema: SCHEMA } },
    messages: [{ role: 'user', content: [
      ...images.map(data => ({ type: 'image', source: { type: 'base64', media_type: 'image/jpeg', data } })),
      { type: 'text', text: `${images.length > 1 ? `${images.length} photos of the same object (for example front and back). Use them together.\n` : ''}Found near ${ctx.lat.toFixed(2)}, ${ctx.lng.toFixed(2)} in Ontario.${ctx.depth != null ? ` Depth: ${ctx.depth} cm.` : ''}${ctx.vdi ? ` Detector target ID: ${ctx.vdi}.` : ''}${ctx.note ? ` The detectorist says: ${ctx.note}` : ''}\nWhat is it?` }
    ] }]
  });
  if (res.stop_reason === 'refusal') throw Object.assign(new Error('refusal'), { code: 'refusal' });
  if (res.stop_reason !== 'end_turn') throw Object.assign(new Error('no answer: ' + res.stop_reason), { code: res.stop_reason });
  const text = res.content.filter(b => b.type === 'text').map(b => b.text).join('');
  const r = JSON.parse(text);
  if (!CATEGORIES.includes(r.category)) r.category = 'Other';
  r.check = (r.check || []).slice(0, 4);
  return { ident: r, usage: [{ model: res.model, ...res.usage }] };
}

export async function identify(req, env, cors) {
  if (req.method !== 'POST') return json({ error: 'method' }, 405, cors);
  let b; try { b = await req.json(); } catch (e) { return json({ error: 'bad_request' }, 400, cors); }
  const images = (Array.isArray(b.images) ? b.images : [b.image]).filter(Boolean).slice(0, 4).map(String), code = String(b.code || '').toUpperCase().trim(), lat = +b.lat, lng = +b.lng;
  if (!images.length || images.reduce((n, i) => n + i.length, 0) > 6_000_000 || images.some(i => !/^[A-Za-z0-9+/=]+$/.test(i.slice(0, 200)))) return json({ error: 'bad_request', message: 'That photo could not be sent.' }, 400, cors);
  if (!(lat > 41.5 && lat < 57) || !(lng > -95.5 && lng < -74)) return json({ error: 'bad_request', message: 'Identify works for finds in Ontario.' }, 400, cors);
  const who = await sha256('oldground-beta:' + code);
  if (!BETA.has(who)) return json({ error: 'pro_required' }, 403, cors);
  if (!env.ANTHROPIC_API_KEY) return json({ error: 'not_set_up', message: 'Identify is not switched on yet.' }, 503, cors);
  const month = new Date().toISOString().slice(0, 7), ukey = `identify/usage/${who.slice(0, 16)}-${month}`;
  const used = +(await (await env.MAPS.get(ukey))?.text() || 0);
  const cap = OWNER.has(who) ? OWNER_PER_MONTH : PER_MONTH;
  if (used >= cap) return json({ error: 'limit', message: `You've used all ${cap} identifications for this month. They reset on the 1st.` }, 429, cors);
  try {
    const depth = b.depth === '' || b.depth == null || isNaN(+b.depth) ? null : +b.depth;
    const { ident, usage } = await askClaude(env, images, { lat, lng, depth, vdi: String(b.vdi || '').slice(0, 20), note: String(b.note || '').slice(0, 200) });
    await record(env, 'identify', usage);
    await env.MAPS.put(ukey, String(used + 1));
    return json({ ident, left: cap - used - 1 }, 200, cors);
  } catch (e) {
    if (e instanceof Anthropic.RateLimitError) return json({ error: 'busy', message: 'Identify is busy. Try again in a minute.' }, 503, cors);
    if (e instanceof Anthropic.AuthenticationError) return json({ error: 'not_set_up', message: 'Identify is not switched on yet.' }, 503, cors);
    if (e instanceof Anthropic.APIError) return json({ error: 'upstream', message: 'Identify could not answer just now. Try again shortly.' }, 502, cors);
    if (e.code === 'refusal') return json({ error: 'refused', message: 'Identify could not answer for this photo.' }, 422, cors);
    return json({ error: 'failed', message: 'Identify could not answer just now. Try again shortly.' }, 500, cors);
  }
}
