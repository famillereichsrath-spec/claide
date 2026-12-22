/* Contrôleur FM-1 : service worker (appli installable, hors ligne, mises à jour).
   VERSION est remplacée automatiquement par la date de publication (workflow GitHub Pages).
   Le bouton « Mise à jour » de l'appli lit cette valeur pour savoir s'il y a une nouvelle version. */
const VERSION = '__FMV__';
const CACHE = 'fm1ctl-' + VERSION;
const FILES = ['./', 'index.html', 'manifest.webmanifest', 'icon-wolf-192.png', 'icon-wolf-512.png', 'icon-wolf-maskable-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k.startsWith('fm1ctl-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin || u.searchParams.has('check')) return;
  if (r.mode === 'navigate') {
    /* la page : d'abord le réseau (toujours la dernière version), le cache si hors ligne */
    e.respondWith(fetch(r).then(res => {
      const copy = res.clone(); caches.open(CACHE).then(c => c.put('index.html', copy)); return res;
    }).catch(() => caches.match('index.html')));
    return;
  }
  e.respondWith(caches.match(r).then(hit => hit || fetch(r)));
});
