// Running-cost tracker: every Scout and Identify call records what it cost, and the owner can see monthly totals at /costs.
// AI prices are Anthropic's published rates in US dollars (check https://www.anthropic.com/pricing if they change).
// One small record per call under costs/<YYYY-MM>/ in the maps bucket, so simultaneous calls never overwrite each other.
import { OWNER_HASHES } from './beta.js';

// US$ per million tokens: input, output, cache read. Cache writes (5-minute) cost 1.25x input.
const PRICES = {
  'claude-opus-5-6': [4, 20, 0.20], 'claude-opus-5-5': [4, 20, 0.20], 'claude-opus-5': [5, 25, 0.50],
  'claude-opus-4-8': [5, 25, 0.50], 'claude-opus-4-7': [5, 25, 0.50],
  'claude-sonnet-5-6': [2, 10, 0.10], 'claude-sonnet-5-5': [2, 10, 0.10], 'claude-sonnet-5': [2, 10, 0.20],
  'claude-haiku-5-5': [0.10, 0.50, 0.01]
};
const WEB_SEARCH = 0.01;   // US$10 per 1,000 searches

// Fixed monthly costs, US$. Update these when a plan changes.
export const FIXED = [
  { item: 'Cloudflare Workers plan', usd: 0, note: 'Free plan. Workers Paid is $5/month.' },
  { item: 'Cloudflare R2 map storage', usd: null, note: 'Free up to 10 GB, then $0.015 per GB a month (about $6/month once southern Ontario is copied).' },
  { item: 'Domain name', usd: 0, note: 'None yet (about CA$20–30 a year).' }
];

const priceOf = model => PRICES[String(model || '').replace(/-\d{8}$/, '')] || PRICES['claude-opus-5-6'];

export function costOf(usages) {
  let usd = 0, tin = 0, tout = 0, cr = 0, cw = 0, searches = 0;
  for (const u of usages) {
    const [pi, po, pr] = priceOf(u.model);
    const i = u.input_tokens || 0, o = u.output_tokens || 0, r = u.cache_read_input_tokens || 0, w = u.cache_creation_input_tokens || 0;
    const s = u.server_tool_use?.web_search_requests || 0;
    usd += (i * pi + o * po + r * pr + w * pi * 1.25) / 1e6 + s * WEB_SEARCH;
    tin += i; tout += o; cr += r; cw += w; searches += s;
  }
  return { usd: Math.round(usd * 10000) / 10000, in: tin, out: tout, cacheRead: cr, cacheWrite: cw, searches };
}

// Record one call. Never lets a tracking problem break the feature itself.
export async function record(env, kind, usages) {
  try {
    const now = new Date(), c = costOf(usages);
    const k = `costs/${now.toISOString().slice(0, 7)}/${now.toISOString()}-${kind}-${crypto.randomUUID().slice(0, 8)}.json`;
    await env.MAPS.put(k, JSON.stringify({ kind, at: now.toISOString(), model: usages[0]?.model, ...c }), { httpMetadata: { contentType: 'application/json' } });
  } catch (e) {}
}

async function monthTotals(env, month) {
  const t = {};
  let cursor;
  do {
    const l = await env.MAPS.list({ prefix: `costs/${month}/`, cursor, limit: 1000 });
    const rows = await Promise.all(l.objects.map(o => env.MAPS.get(o.key).then(x => x && x.json()).catch(() => null)));
    for (const r of rows) { if (!r) continue; const a = t[r.kind] || (t[r.kind] = { calls: 0, usd: 0, searches: 0, in: 0, out: 0 });
      a.calls++; a.usd += r.usd; a.searches += r.searches || 0; a.in += r.in || 0; a.out += r.out || 0; }
    cursor = l.truncated ? l.cursor : null;
  } while (cursor);
  for (const a of Object.values(t)) a.usd = Math.round(a.usd * 100) / 100;
  return t;
}

async function sha256(t) { const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t)); return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join(''); }

// POST /api/costs {code, months}: owner only
export async function costsApi(req, env, cors) {
  const j = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });
  if (req.method !== 'POST') return j({ error: 'method' }, 405);
  let b; try { b = await req.json(); } catch (e) { return j({ error: 'bad_request' }, 400); }
  if (!OWNER_HASHES.includes(await sha256('oldground-beta:' + String(b.code || '').toUpperCase().trim()))) return j({ error: 'owner_only' }, 403);
  const months = [], d = new Date();
  for (let i = 0; i < Math.min(+b.months || 3, 12); i++) { const m = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - i, 1)).toISOString().slice(0, 7); if (m >= '2027-01') months.push(m); }   // tracking began January 2027
  const out = [];
  for (const m of months) out.push({ month: m, ai: await monthTotals(env, m) });
  return j({ months: out, fixed: FIXED, note: 'AI costs since tracking began on 2027-01-01. Earlier calls are in the Anthropic Console.' });
}

// GET /costs: a small page for the owner's phone
export const COSTS_PAGE = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OldGround running costs</title><meta name="robots" content="noindex">
<style>body{font:16px/1.45 system-ui,sans-serif;margin:0;padding:20px;background:#1b1a17;color:#eee;max-width:640px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:22px 0 6px}.dim{opacity:.7;font-size:14px}
table{width:100%;border-collapse:collapse;margin:6px 0}td,th{padding:6px 4px;border-bottom:1px solid #333;text-align:left}td.n,th.n{text-align:right}
input,button{font:inherit;padding:10px;border-radius:8px;border:1px solid #555;background:#2a2824;color:#eee}button{background:#c8643b;border:0;font-weight:600}
.tot{font-weight:700}</style></head><body>
<h1>OldGround running costs</h1><div class="dim">US dollars. AI costs are worked out from each call's token counts at Anthropic's published prices.</div>
<div id="f" hidden><p>Owner code:</p><input id="c" autocomplete="off" autocapitalize="characters"> <button id="go">Show</button></div>
<div id="out"></div>
<script>
const $=s=>document.querySelector(s),money=v=>v==null?'—':'$'+v.toFixed(2);
const NAMES={scout:'Scout town guides',identify:'Identify a find'};
async function load(code){const r=await fetch('/api/costs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code,months:6})});
  if(r.status===403){$('#f').hidden=false;$('#out').innerHTML='<p>That code is not the owner code.</p>';return}
  const d=await r.json();localStorage.setItem('ownerCode',code);$('#f').hidden=true;
  let h='';for(const m of d.months){const rows=Object.entries(m.ai);let t=0;
    h+='<h2>'+new Date(m.month+'-15').toLocaleDateString('en-CA',{month:'long',year:'numeric'})+'</h2><table><tr><th>AI feature</th><th class="n">Uses</th><th class="n">Cost</th><th class="n">Each</th></tr>';
    for(const [k,a] of rows){t+=a.usd;h+='<tr><td>'+(NAMES[k]||k)+'</td><td class="n">'+a.calls+'</td><td class="n">'+money(a.usd)+'</td><td class="n">'+money(a.usd/a.calls)+'</td></tr>'}
    if(!rows.length)h+='<tr><td colspan="4" class="dim">No AI use recorded.</td></tr>';
    h+='<tr class="tot"><td>AI total</td><td></td><td class="n">'+money(t)+'</td><td></td></tr></table>'}
  h+='<h2>Fixed monthly costs</h2><table>'+d.fixed.map(f=>'<tr><td>'+f.item+'<div class="dim">'+f.note+'</div></td><td class="n">'+money(f.usd)+'</td></tr>').join('')+'</table><p class="dim">'+d.note+'</p>';
  $('#out').innerHTML=h}
$('#go').onclick=()=>load($('#c').value.trim());
const saved=localStorage.getItem('ownerCode')||(()=>{try{return JSON.parse(localStorage.getItem('pro')||'null')?.code}catch(e){return null}})();
saved?load(saved):($('#f').hidden=false);
</script></body></html>`;
