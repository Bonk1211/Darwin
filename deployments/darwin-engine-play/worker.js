export default {
 async fetch(request) {
  const url = new URL(request.url);
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/assets/audio_')) {
   const target = new URL(url.pathname + url.search, 'https://darwin-backend-nxf2.onrender.com');
   const headers = new Headers(request.headers);
   for (const key of [...headers.keys()]) {
    if (['cookie', 'authorization', 'host'].includes(key) || key.startsWith('oai-')) headers.delete(key);
   }
   try {
    return await fetch(new Request(target, { method: request.method, headers,
     body: ['GET', 'HEAD'].includes(request.method) ? undefined : request.body, redirect: 'manual', duplex: 'half' }));
   } catch {
    return Response.json({ error: { code: 'BACKEND_UNAVAILABLE', message: 'The backend is waking up. Please retry shortly.' } }, { status: 502 });
   }
  }
  const path = url.pathname === '/' ? '/index.html' : ['/monitor','/monitor/'].includes(url.pathname) ? '/monitor/index.html' : url.pathname;
  const asset = files[path];
  if (!asset) return new Response('Not found', { status: 404 });
  return new Response(request.method === 'HEAD' ? null : Uint8Array.from(atob(asset[1]), c => c.charCodeAt(0)), {
   headers: { 'Content-Type': asset[0], 'Cache-Control': path.endsWith('.html') ? 'no-cache' : 'public, max-age=31536000, immutable' },
  });
 },
};
