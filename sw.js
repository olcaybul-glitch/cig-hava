/* Çığ & Dağ Hava — service worker. © 2026 Olcay. */
const VER = '1.4.21-df3c3b23';
const SHELL_C = 'shell-' + VER;
const TILE_C = 'tiles-v1';
const FONT_C = 'fonts-v1';
const SHELL = ["./", "index.html", "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png"];
const TILE_MAX = 1500;
const TILE_HOSTS = ['tile.openstreetmap.org', 'tile.opentopomap.org', 'server.arcgisonline.com',
  's3.amazonaws.com', 'elevation-tiles-prod'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL_C).then(c => c.addAll(SHELL).then(() => c.add('normal.json').catch(() => {}))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(
    ks.filter(k => k.startsWith('shell-') && k !== SHELL_C).map(k => caches.delete(k))
  )).then(() => self.clients.claim()));
});

// Karo önbelleği sınırı: her yazımda değil, 40 yazımda bir kırp (ana iş parçacığını ve diski yormasın)
let puts = 0;
async function trim(name, max) {
  if (++puts % 40) return;
  const c = await caches.open(name); const ks = await c.keys();
  for (let i = 0; i < ks.length - max; i++) await c.delete(ks[i]);
}

self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET') return;
  const u = new URL(r.url);

  // Ayrı uygulamalar (acil-demo, mountain-sos) kendi service worker'larıyla çalışır; ana uygulamanın kabuğuna karışmasın
  if (u.pathname.includes('/acil-demo/') || u.pathname.includes('/mountain-sos/')) return;

  // Sayfa: önce ağ, yoksa önbellekteki uygulama
  if (r.mode === 'navigate') {
    e.respondWith(fetch(r).then(res => {
      const cp = res.clone(); caches.open(SHELL_C).then(c => c.put('index.html', cp)); return res;
    }).catch(() => caches.match(r).then(m => m || caches.match('index.html'))));
    return;
  }

  // Uygulama dosyaları: önbellek önce
  if (u.origin === location.origin) {
    e.respondWith(caches.match(r).then(m => m || fetch(r).then(res => {
      if (res.ok) { const cp = res.clone(); caches.open(SHELL_C).then(c => c.put(r, cp)); }
      return res;
    })));
    return;
  }

  // Harita ve yükseklik karoları: yalnızca görüntülenenler saklanır (toplu indirme yok)
  if (TILE_HOSTS.some(h => u.hostname.includes(h)) && /\.(png|jpe?g)$|\/tile\//i.test(u.pathname + '/')) {
    e.respondWith(caches.open(TILE_C).then(c => c.match(r).then(m => m || fetch(r).then(res => {
      if (res.ok || res.type === 'opaque') { c.put(r, res.clone()); trim(TILE_C, TILE_MAX); }
      return res;
    }))));
    return;
  }

  // Yazı tipleri: eskiyi göster, arkada yenile
  if (u.hostname.endsWith('fonts.googleapis.com') || u.hostname.endsWith('fonts.gstatic.com')) {
    e.respondWith(caches.open(FONT_C).then(c => c.match(r).then(m => {
      const f = fetch(r).then(res => { if (res.ok || res.type === 'opaque') c.put(r, res.clone()); return res; }).catch(() => m);
      return m || f;
    })));
    return;
  }
  // Hava/bülten API'leri: dokunulmaz (uygulamanın kendi IndexedDB önbelleği ve 429 yönetimi var)
});
