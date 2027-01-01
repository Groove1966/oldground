// Beta sign-ups from the website. POST /api/signup stores one record per email address in the maps bucket under
// signups/ (not served publicly). The owner reads them at /signups with the owner code (POST /api/signups).
import { OWNER_HASHES } from './beta.js';

const enc = new TextEncoder();
const sha256 = async t => [...new Uint8Array(await crypto.subtle.digest('SHA-256', enc.encode(t)))].map(x => x.toString(16).padStart(2, '0')).join('');
const clean = (v, n) => String(v || '').replace(/[\u0000-\u001f\u007f]/g, ' ').trim().slice(0, n);
const json = (o, s, cors) => new Response(JSON.stringify(o), { status: s, headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });

export async function signupApi(req, env, cors) {
  if (req.method !== 'POST') return json({ error: 'method' }, 405, cors);
  const raw = await req.text();
  if (raw.length > 4000) return json({ error: 'bad_request' }, 400, cors);
  let b; try { b = JSON.parse(raw); } catch (e) { return json({ error: 'bad_request' }, 400, cors); }
  if (b.website) return json({ ok: true }, 200, cors);   // the hidden field only bots fill in: pretend it worked
  const name = clean(b.name, 80), email = clean(b.email, 120).toLowerCase(), area = clean(b.area, 80), exp = clean(b.exp, 40);
  if (!name) return json({ error: 'bad_request', message: 'Please add your name.' }, 400, cors);
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return json({ error: 'bad_request', message: 'Please check your email address.' }, 400, cors);
  if (b.ok !== true) return json({ error: 'bad_request', message: 'Please tick the box so we can email you.' }, 400, cors);
  const key = 'signups/' + (await sha256('oldground-signup:' + email)).slice(0, 24) + '.json';
  const old = await env.MAPS.get(key);
  const first = old ? (await old.json()).at : new Date().toISOString();
  // consent record: what they agreed to and when (Canada's anti-spam law asks us to be able to show this)
  await env.MAPS.put(key, JSON.stringify({ name, email, area, exp, at: first, updated: new Date().toISOString(),
    consent: 'Yes, email me about the OldGround beta and launch. I can unsubscribe anytime.', src: 'website' }),
    { httpMetadata: { contentType: 'application/json' } });
  return json({ ok: true }, 200, cors);
}

export async function signupsApi(req, env) {
  if (req.method !== 'POST') return json({ error: 'method' }, 405, {});
  let b; try { b = await req.json(); } catch (e) { return json({ error: 'bad_request' }, 400, {}); }
  if (!OWNER_HASHES.includes(await sha256('oldground-beta:' + String(b.code || '').toUpperCase().trim()))) return json({ error: 'owner_only' }, 403, {});
  const keys = []; let cursor;
  do { const l = await env.MAPS.list({ prefix: 'signups/', cursor }); keys.push(...l.objects.map(o => o.key)); cursor = l.truncated ? l.cursor : null; } while (cursor);
  const rows = (await Promise.all(keys.map(async k => { const o = await env.MAPS.get(k); return o ? o.json() : null; }))).filter(Boolean);
  rows.sort((a, b) => (b.at || '').localeCompare(a.at || ''));
  return json({ count: rows.length, rows }, 200, {});
}

export const SIGNUPS_PAGE = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OldGround beta sign-ups</title><meta name="robots" content="noindex">
<style>body{font:16px/1.45 system-ui,sans-serif;margin:0;padding:20px;background:#1b1a17;color:#eee;max-width:720px}
h1{font-size:22px;margin:0 0 12px}input,button{font:inherit;padding:10px 12px;border-radius:8px;border:1px solid #555;background:#2a2824;color:#eee}
button{background:#d9822b;color:#1a0e08;border:0;font-weight:700}.r{padding:12px 0;border-bottom:1px solid #333}.dim{opacity:.65;font-size:14px}
a{color:#f0b070}</style></head><body><h1>Beta sign-ups</h1>
<form id="f"><input id="c" placeholder="Owner code" autocomplete="off"> <button>Show</button></form><p id="s" class="dim"></p><div id="l"></div>
<script>
const esc=t=>String(t||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let rows=[];
f.onsubmit=async e=>{e.preventDefault();s.textContent='Loading…';
 const r=await fetch('/api/signups',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:c.value})});
 if(!r.ok){s.textContent=r.status===403?'That code is not the owner code.':'Could not load.';return}
 const j=await r.json();rows=j.rows;f.hidden=true;
 s.innerHTML=j.count+' sign-up'+(j.count===1?'':'s')+' · <a href="#" id="csv">Download spreadsheet (CSV)</a>';
 l.innerHTML=rows.map(x=>'<div class="r"><b>'+esc(x.name)+'</b> · <a href="mailto:'+esc(x.email)+'">'+esc(x.email)+'</a><br><span class="dim">'+esc(x.area||'no area given')+' · '+esc(x.exp||'experience not given')+' · '+esc((x.at||'').slice(0,10))+'</span></div>').join('');
 document.getElementById('csv').onclick=ev=>{ev.preventDefault();const q=v=>'"'+String(v||'').replace(/"/g,'""')+'"';
  const t='name,email,area,experience,signed up\\n'+rows.map(x=>[x.name,x.email,x.area,x.exp,x.at].map(q).join(',')).join('\\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/csv'}));a.download='oldground-signups.csv';a.click()}};
</script></body></html>`;
