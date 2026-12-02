/* PawPal service worker.
   Privacy: only public, non-personal pages are cached (Safety Center + offline page),
   so nothing private stays on a shared device after logout. */
const VERSION = 'pawpal-v3';
const PRECACHE = ['/safety', '/offline', '/static/pwa/icon-192.png', '/static/js/ui.js',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js'];
const CACHEABLE_PAGES = ['/safety', '/offline'];

self.addEventListener('install', e => {
  // credentials: 'omit' => we store the logged-out version of each page (no names, no vet numbers)
  e.waitUntil(caches.open(VERSION).then(c => Promise.all(PRECACHE.map(u =>
    // CDN files are fetched with CORS (not opaque) so pages using Subresource Integrity can use the cached copy
    fetch(new Request(u, { credentials: 'omit', mode: u.startsWith('http') ? 'cors' : 'same-origin' }))
      .then(res => c.put(u, res)).catch(() => null)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== VERSION).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (req.mode === 'navigate') {
    // Network first; never store the (possibly personalised) live page — offline we fall back
    // to the anonymous copies saved at install time.
    e.respondWith(fetch(req).catch(async () =>
      (CACHEABLE_PAGES.includes(url.pathname) && await caches.match(url.pathname)) || (await caches.match('/offline'))));
    return;
  }
  // static assets & fonts: cache-first
  if (url.pathname.startsWith('/static/pwa/') || url.host.includes('jsdelivr') || url.host.includes('fonts.g')) {
    e.respondWith(caches.match(req).then(hit => hit || fetch(req).then(res => {
      const copy = res.clone(); caches.open(VERSION).then(c => c.put(req, copy)); return res;
    })));
  }
});
