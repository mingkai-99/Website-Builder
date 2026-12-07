import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { dirname, extname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const projectDir = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const mimeTypes = {
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
};

export function createDevServer({ backendPort = 8000, staticDir = resolve(projectDir, 'static'), loginFile = resolve(projectDir, 'templates/login.html'), logRequest = console.log } = {}) {
  let cachedBuilder = null;
  return http.createServer(async (request, response) => {
    const pathname = new URL(request.url, 'http://localhost').pathname;
    const started = performance.now();
    response.once('finish', () => {
      const elapsed = Math.round(performance.now() - started);
      logRequest(`[${new Date().toISOString()}] WEB ${request.method} ${JSON.stringify(pathname)} ${response.statusCode} ${elapsed}ms`);
    });
    if (pathname === '/__dev/health') {
      response.writeHead(200, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' });
      response.end(JSON.stringify({ service: 'tablefront-dev-web' }));
      return;
    }
    if (pathname === '/') {
      response.writeHead(302, { location: '/login' });
      response.end();
      return;
    }
    if (request.method === 'GET' && pathname === '/login') {
      try {
        const html = await readFile(loginFile);
        response.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' });
        response.end(html);
      } catch {
        response.writeHead(500);
        response.end('Could not load the login page.');
      }
      return;
    }
    if ((request.method === 'GET' || request.method === 'HEAD') && pathname.startsWith('/static/')) {
      let file;
      try {
        file = resolve(staticDir, decodeURIComponent(pathname.slice('/static/'.length)));
        if (!file.startsWith(resolve(staticDir) + sep)) throw new Error('Invalid path');
        const bytes = await readFile(file);
        response.writeHead(200, { 'content-type': mimeTypes[extname(file).toLowerCase()] || 'application/octet-stream', 'cache-control': 'no-cache' });
        response.end(request.method === 'HEAD' ? undefined : bytes);
      } catch {
        response.writeHead(404);
        response.end('Not found');
      }
      return;
    }

    const unavailable = () => {
      if (response.writableEnded) return;
      if (response.headersSent) {
        response.destroy();
      } else if (request.method === 'GET' && pathname === '/builder' && cachedBuilder) {
        response.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' });
        response.end(cachedBuilder);
      } else {
        response.writeHead(503, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'retry-after': '1' });
        response.end(JSON.stringify({ detail: 'Backend restarting. Your edits are still in this tab.' }));
      }
    };
    const upstream = http.request({
      hostname: '127.0.0.1',
      port: backendPort,
      path: request.url,
      method: request.method,
      headers: { ...request.headers, host: `127.0.0.1:${backendPort}` },
    }, backendResponse => {
      backendResponse.on('error', unavailable);
      backendResponse.on('aborted', unavailable);
      if (request.method === 'GET' && pathname === '/builder' && backendResponse.statusCode === 200) {
        const chunks = [];
        backendResponse.on('data', chunk => chunks.push(chunk));
        backendResponse.on('end', () => {
          const body = Buffer.concat(chunks);
          cachedBuilder = body;
          response.writeHead(200, backendResponse.headers);
          response.end(body);
        });
      } else {
        response.writeHead(backendResponse.statusCode, backendResponse.headers);
        backendResponse.pipe(response);
      }
    });
    upstream.on('error', unavailable);
    request.pipe(upstream);
  });
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const port = Number(process.env.TABLEFRONT_WEB_PORT || 5174);
  const backendPort = Number(process.env.TABLEFRONT_BACKEND_PORT || 8000);
  createDevServer({ backendPort }).listen(port, '127.0.0.1', () => {
    process.stdout.write(`SiteGenie web: http://127.0.0.1:${port}/login (backend :${backendPort})\n`);
  });
}
