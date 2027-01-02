const C='nyimbo-v41';
const A='nyimbo-audio';   // music saved by the page after the first play - never deleted on update
const FILES=['./','index.html','manifest.webmanifest','cover-eagle.jpg','icon-192.png','apple-touch-icon.png','icon-512.png'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(FILES.map(f=>new Request(f,{cache:'reload'})))).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C&&x!==A).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||new URL(e.request.url).origin!==location.origin)return;
 if(new URL(e.request.url).pathname.indexOf('/audio/')>-1)return;   // music is handled by the page itself (index.html)
 if(new URL(e.request.url).pathname.endsWith('/sw.js'))return;      // version check of the update button: always from the internet
 e.respondWith((e.request.mode==='navigate'?fetch(e.request.url,{cache:'no-cache'}):fetch(e.request)).then(r=>{if(r.ok){const cp=r.clone();caches.open(C).then(c=>c.put(e.request,cp))}return r}).catch(()=>caches.match(e.request)))});
