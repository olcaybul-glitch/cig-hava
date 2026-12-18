/* Mountain SOS service worker'ı (yalnızca /mountain-sos/) */
const C = 'msos-shell-1.3.1';
const LB = 'msos-lib'; // 3D kütüphanesi (MapLibre): ilk açılışta saklanır, çevrimdışı da çalışır
const T = 'msos-karolar'; // harita karoları: görüntülenen alanlar çevrimdışı açılır
const trim = c => c.keys().then(k => { if (k.length > 12000) return Promise.all(k.slice(0, k.length - 11000).map(x => c.delete(x))); });
self.addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(['./', 'index.html', 'yasal.html', 'manifest.webmanifest', 'icon.svg', 'icon-180.png', 'icon-192.png', 'icon-512.png'])).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('msos-shell-') && k !== C).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const r = e.request; if (r.method !== 'GET') return;
  const u = new URL(r.url);
  if (/(^|\.)(tile\.opentopomap\.org|arcgisonline\.com|tile\.openstreetmap\.org)$/.test(u.hostname)) {
    const k = r.url.replace(/^https:\/\/[abc]\.tile\.opentopomap\.org\//, 'https://a.tile.opentopomap.org/'); // a/b/c alt alanları tek anahtar
    e.respondWith(caches.open(T).then(c => c.match(k).then(m => m || fetch(r).then(res => { if (res.ok) { c.put(k, res.clone()); if (Math.random() < .03) trim(c); } return res; }))));
    return;
  }
  if (u.origin === location.origin && u.pathname.includes('/vendor/')) {
    e.respondWith(caches.open(LB).then(c => c.match(r.url).then(m => m || fetch(r).then(res => { if (res.ok) c.put(r.url, res.clone()); return res; }))));
    return;
  }
  if (r.mode === 'navigate') {
    e.respondWith(fetch(r).then(res => { const cp = res.clone(); caches.open(C).then(c => c.put('index.html', cp)); return res; })
      .catch(() => caches.match('index.html')));
  }
});
