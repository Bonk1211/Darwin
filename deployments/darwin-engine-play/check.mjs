import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const source = readFileSync('dist/server/index.js', 'utf8');
const worker = (await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)).default;
for (const path of ['/', '/monitor/']) {
 const response = await worker.fetch(new Request('https://example.com' + path));
 assert.equal(response.status, 200);
 const html = await response.text();
 const asset = html.match(/src="([^"]+\.js)"/)[1];
 assert.equal((await worker.fetch(new Request('https://example.com' + asset))).status, 200);
}
globalThis.fetch = async request => {
 assert.equal(new URL(request.url).origin, 'https://darwin-backend-nxf2.onrender.com');
 assert.equal(request.headers.has('cookie'), false);
 assert.equal(request.headers.has('authorization'), false);
 assert.equal(await request.text(), '{"seed":1}');
 return Response.json({ status: 'ok' });
};
assert.equal((await worker.fetch(new Request('https://example.com/api/v1/sessions', { method: 'POST', headers: { cookie: 'private', authorization: 'private' }, body: '{"seed":1}' }))).status, 200);
console.log('Game, monitor assets, and backend proxy checks passed.');
