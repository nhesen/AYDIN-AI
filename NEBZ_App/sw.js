const cacheName='nebz-app-v2';
const files=['./','index.html','theme.js','theme.css','app.js','start.js','app.css','motion.css','style.css','manifest.webmanifest','assets/mascot.png','assets/font-inter-latin.woff2','assets/font-inter-latin-ext.woff2','assets/favicon.svg','assets/icon-192.png','assets/icon-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(cacheName).then(c=>c.addAll(files))));
self.addEventListener('fetch',e=>{
 if(e.request.method==='GET'&&new URL(e.request.url).origin===location.origin)
 e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));
});
