const C='nyimbo-v18';
const A='nyimbo-audio';   // music files: saved on the phone the first time they are played, then play offline
const FILES=['./','index.html','manifest.webmanifest','cover-eagle.jpg','icon-192.png','apple-touch-icon.png','icon-512.png'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C&&x!==A).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||new URL(e.request.url).origin!==location.origin)return;
 if(new URL(e.request.url).pathname.indexOf('/audio/')>-1){e.respondWith(audio(e.request));return}
 e.respondWith(fetch(e.request).then(r=>{const cp=r.clone();caches.open(C).then(c=>c.put(e.request,cp));return r}).catch(()=>caches.match(e.request)))});
async function audio(req){const url=req.url.split('#')[0],c=await caches.open(A);let r=await c.match(url);
 if(!r){let f;try{f=await fetch(url)}catch(err){return new Response('',{status:504})}
  if(f.status!==200)return f;try{await c.put(url,f.clone())}catch(err){}r=f}
 const rg=req.headers.get('range');if(!rg)return r;
 const buf=await r.clone().arrayBuffer(),n=buf.byteLength,m=/bytes=(\d*)-(\d*)/.exec(rg);
 let a=m&&m[1]?+m[1]:0,b=m&&m[2]?Math.min(+m[2],n-1):n-1;
 return new Response(buf.slice(a,b+1),{status:206,headers:{'Content-Type':'audio/mpeg','Content-Range':'bytes '+a+'-'+b+'/'+n,'Content-Length':String(b-a+1),'Accept-Ranges':'bytes'}})}
