/* Apprendre le piano : service worker (appli installable, hors ligne, mises à jour).
   VERSION est remplacée automatiquement par la date de publication (workflow GitHub Pages). */
const VERSION = '__PIV__';
const CACHE = 'piano-' + VERSION;
const FILES = ['./', 'index.html', 'manifest.webmanifest', 'catalogue.json', 'osmd.min.js', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png'];
/* images et vidéos : un échec ne doit pas empêcher le hors ligne */
const MEDIAS = ['mascotte/chat.webp', 'mascotte/bravo.mp4', 'mascotte/ennui.mp4', 'mascotte/patte.mp4', 'mascotte/ennui.jpg', 'mascotte/patte.jpg', 'mascotte/reussi.mp4', 'mascotte/joue.mp4', 'mascotte/encore.mp4', 'mascotte/bravo.jpg', 'mascotte/reussi.jpg', 'mascotte/joue.jpg', 'mascotte/encore.jpg', 'mascotte/accueil.jpg'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES.map(f => new Request(f, { cache: 'reload' }))).then(() => Promise.allSettled(MEDIAS.map(f => c.add(f))))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k.startsWith('piano-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin || u.searchParams.has('check')) return;
  if (r.mode === 'navigate') {
    /* la page : d'abord le réseau (toujours la dernière version), le cache si hors ligne */
    e.respondWith(fetch(r.url, { cache: 'no-cache', credentials: 'same-origin' }).then(res => {
      const copy = res.clone(); caches.open(CACHE).then(c => c.put('index.html', copy)); return res;
    }).catch(() => caches.match('index.html')));
    return;
  }
  /* un morceau ouvert une fois reste disponible hors ligne */
  e.respondWith(caches.match(r).then(hit => hit || fetch(r).then(res => {
    if (res.ok && u.pathname.includes('/partitions/')) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(r, copy)); }
    return res;
  })));
});
