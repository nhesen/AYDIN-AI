const cacheName='nebz-app-ayla-v4';
const files=['index.html','azercell.svg','theme.js','theme.css','optimizer.js','app.js','start.js','app.css','motion.css','style.css','manifest.webmanifest','assets/mascot.png','assets/font-inter-latin.woff2','assets/font-inter-latin-ext.woff2','assets/favicon.svg','assets/icon-192.png','assets/icon-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(cacheName).then(c=>c.addAll(files))));
self.addEventListener('fetch',e=>{
 const url=new URL(e.request.url);
 if(e.request.method==='GET' && files.some(f=>url.href===new URL(f,self.registration.scope).href))
 e.respondWith(fetch(e.request).catch(()=>caches.open(cacheName).then(cache=>cache.match(e.request))));
});
