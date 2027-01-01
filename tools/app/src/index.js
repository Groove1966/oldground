// OldGround app server: serves the app's files from the R2 bucket oldground-app, the Scout helper at /api/scout, the find identifier at /api/identify and tile passes at /api/pass.
import { scout } from './scout.js';
import { identify } from './identify.js';
import { costsApi, COSTS_PAGE } from './costs.js';
import { passApi } from './pass.js';
import { signupApi, signupsApi, SIGNUPS_PAGE } from './signup.js';
const TYPES = { html: 'text/html; charset=utf-8', js: 'text/javascript; charset=utf-8', css: 'text/css; charset=utf-8',
  json: 'application/json; charset=utf-8', png: 'image/png', jpg: 'image/jpeg', svg: 'image/svg+xml', webp: 'image/webp',
  ico: 'image/x-icon', txt: 'text/plain; charset=utf-8', webmanifest: 'application/manifest+json' };
// files that change and must reach phones quickly: always revalidate
const FRESH = new Set(['index.html', 'sw.js', 'manifest.json', 'topos.json', 'guide.js', 'credits.html']);

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === '/api/scout' || url.pathname === '/api/identify' || url.pathname === '/api/pass' || url.pathname === '/api/signup') {
      // the personal edition (GitHub address) calls Scout from another address
      const origin = req.headers.get('Origin') || '';
      const cors = /^https:\/\/groove1966\.github\.io$/.test(origin) ? { 'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Methods': 'POST, OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type', 'Vary': 'Origin' } : {};
      if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
      if (url.pathname === '/api/pass') return passApi(req, env, cors);
      if (url.pathname === '/api/signup') return signupApi(req, env, cors);
      return url.pathname === '/api/scout' ? scout(req, env, cors) : identify(req, env, cors);
    }
    if (url.pathname === '/api/costs') return costsApi(req, env, {});
    if (url.pathname === '/api/signups') return signupsApi(req, env);
    if (url.pathname === '/signups') return new Response(SIGNUPS_PAGE, { headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex' } });
    if (url.pathname === '/costs') return new Response(COSTS_PAGE, { headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex' } });
    if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('method', { status: 405 });
    let key = decodeURIComponent(url.pathname.slice(1));
    if (key === '' || key.endsWith('/')) key += 'index.html';
    if (key.includes('..')) return new Response('not found', { status: 404 });
    const inm = req.headers.get('If-None-Match');
    const obj = await env.APP.get(key, inm ? { onlyIf: { etagDoesNotMatch: inm.replace(/^W\//, '').replace(/"/g, '') } } : undefined);
    if (!obj) return new Response('Not found', { status: 404, headers: { 'Content-Type': 'text/plain' } });
    const ext = key.split('.').pop().toLowerCase();
    const h = new Headers({
      'Content-Type': TYPES[ext] || 'application/octet-stream',
      'ETag': obj.httpEtag,
      'Cache-Control': FRESH.has(key) ? 'no-cache' : 'public, max-age=3600',
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'strict-origin-when-cross-origin'
    });
    if (!('body' in obj)) return new Response(null, { status: 304, headers: h });
    return new Response(req.method === 'HEAD' ? null : obj.body, { headers: h });
  }
};
