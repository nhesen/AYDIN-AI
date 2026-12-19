'use strict';
const cacheName = 'digicell-app-v17';
const files=['index.html','integration.css','theme.js','theme.css','optimizer.js','voice.js','sign-core.js','sign-avatar.js','signs.js','signs.css','app.js','start.js','app.css','motion.css','style.css','manifest.webmanifest','assets/mascot.png','assets/font-inter-latin.woff2','assets/font-inter-latin-ext.woff2','assets/favicon.svg','assets/icon-192.png','assets/icon-512.png'];
const onDemand=['assets/signs/azsl.json','assets/signs/ATTRIBUTION.txt'];
const urls = new Set([...files,...onDemand].map(file => new URL(file, self.registration.scope).href));

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(cacheName);
    await cache.addAll(files.map(file => new Request(new URL(file,self.registration.scope).href, {cache:'reload'})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    // Discard only this app's previous static assets after a successful install.
    const names = await caches.keys();
    await Promise.all(names
      .filter(name => /^(?:digicell-app-|nebz-app-(?:ayla-)?)v\d+$/.test(name) && name !== cacheName)
      .map(name => caches.delete(name)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET' || !urls.has(request.url)) return;
  event.respondWith((async () => {
    let response;
    try {
      response = await fetch(request, {cache:'no-store'});
    } catch (error) {
      const saved = await caches.match(request, {cacheName});
      if (saved) return saved;
      throw error;
    }
    if (response.ok && !response.redirected && response.status === 200) {
      // Keep the offline copy current even when only an asset changed.
      try {
        const cache = await caches.open(cacheName);
        await cache.put(request, response.clone());
      } catch {
        // Cache quota or storage errors must not block the live UI.
      }
    }
    return response;
  })());
});
