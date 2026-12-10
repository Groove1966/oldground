// OldGround service worker: keeps the app and downloaded map tiles available with no signal.
const SHELL = 'og-shell-v2';
const TILES = 'og-tiles-v1';
const SHELL_FILES = ['./', 'index.html', 'vendor/leaflet.js', 'vendor/leaflet.css', 'manifest.json', 'icon-180.png', 'icon-512.png'];
const TILE_HOSTS = ['server.arcgisonline.com'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith('og-shell-') && k !== SHELL).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  // Map tiles: downloaded copy first, network otherwise.
  if (TILE_HOSTS.includes(url.hostname)) {
    e.respondWith(caches.open(TILES).then(c => c.match(req.url)).then(hit => hit || fetch(req)));
    return;
  }

  if (url.origin !== self.location.origin) return;

  // The page itself: network first so updates arrive, cached copy when there's no signal.
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).then(r => {
      const copy = r.clone();
      caches.open(SHELL).then(c => c.put('index.html', copy));
      return r;
    }).catch(() => caches.match('index.html', { ignoreSearch: true })));
    return;
  }

  // Other app files: cached copy first.
  e.respondWith(caches.match(req, { ignoreSearch: true }).then(hit => hit || fetch(req)));
});
