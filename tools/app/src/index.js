// OldGround app server: serves the app's files from the R2 bucket oldground-app.
const TYPES = { html: 'text/html; charset=utf-8', js: 'text/javascript; charset=utf-8', css: 'text/css; charset=utf-8',
  json: 'application/json; charset=utf-8', png: 'image/png', jpg: 'image/jpeg', svg: 'image/svg+xml', webp: 'image/webp',
  ico: 'image/x-icon', txt: 'text/plain; charset=utf-8', webmanifest: 'application/manifest+json' };
// files that change and must reach phones quickly: always revalidate
const FRESH = new Set(['index.html', 'sw.js', 'manifest.json', 'topos.json', 'guide.js', 'credits.html']);

export default {
  async fetch(req, env) {
    if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('method', { status: 405 });
    const url = new URL(req.url);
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
