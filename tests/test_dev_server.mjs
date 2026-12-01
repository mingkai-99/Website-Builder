import assert from 'node:assert/strict';
import http from 'node:http';
import { test } from 'node:test';
import { createDevServer } from '../web/dev-server.mjs';

const listen = server => new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(server.address().port)));
const stop = server => new Promise(resolve => server.close(resolve));

test('web page stays available while backend restarts', async () => {
  const makeBackend = () => http.createServer((request, response) => {
    response.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
    response.end(request.url === '/builder' ? '<h1>Builder</h1>' : 'backend ready');
  });
  let backend = makeBackend();
  const backendPort = await listen(backend);
  const web = createDevServer({ backendPort });
  const webPort = await listen(web);
  const url = `http://127.0.0.1:${webPort}`;
  try {
    const page = await fetch(url + '/builder');
    assert.equal(page.status, 200);
    assert.match(await page.text(), /Builder/);
    const asset = await fetch(url + '/static/builder.js');
    assert.equal(asset.status, 200);
    assert.match(await asset.text(), /refreshPreview/);
    await stop(backend);
    backend = null;
    const login = await fetch(url + '/login');
    assert.equal(login.status, 200);
    assert.match(await login.text(), /Sign in/);
    assert.equal((await fetch(url + '/static/builder.js')).status, 200);
    const cached = await fetch(url + '/builder');
    assert.equal(cached.status, 200);
    assert.match(await cached.text(), /Builder/);
    const unavailable = await fetch(url + '/api/client/site');
    assert.equal(unavailable.status, 503);
    assert.match((await unavailable.json()).detail, /restarting/);
    backend = makeBackend();
    await new Promise(resolve => backend.listen(backendPort, '127.0.0.1', resolve));
    const recovered = await fetch(url + '/api/client/site');
    assert.equal(recovered.status, 200);
    assert.equal(await recovered.text(), 'backend ready');
  } finally {
    if (backend) await stop(backend);
    await stop(web);
  }
});
