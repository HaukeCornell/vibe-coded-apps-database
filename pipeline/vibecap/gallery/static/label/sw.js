// Service worker for the swipe labeler: the app shell is served from cache (works with no network at all);
// task images are cache-first (the page prefetches them into the same cache). API calls always go to the network.
'use strict';
const V = '__SHELL_VERSION__', SHELL = 'label-shell-' + V, IMG = 'label-img-v1';
const FILES = ['/label/', '/label/app.js', '/label/manifest.webmanifest'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => Promise.all(FILES.map(u =>
    fetch(u, {cache: 'no-cache', credentials: 'same-origin'}).then(r => {
      if (!r.ok || r.redirected) throw new Error('shell ' + u + ' ' + r.status);   // never cache the sign-in page
      return c.put(u, r);
    })))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('label-shell-') && k !== SHELL)
    .map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin) return;
  if (u.pathname.startsWith('/label/img/')) {
    e.respondWith(caches.open(IMG).then(c => c.match(r).then(hit => hit || fetch(r).then(res => {
      if (res.ok && !res.redirected) c.put(r, res.clone());
      return res;
    }))));
  } else if (FILES.includes(u.pathname)) {
    e.respondWith(caches.open(SHELL).then(c => c.match(u.pathname)).then(hit => hit || fetch(r)));
  }
});
