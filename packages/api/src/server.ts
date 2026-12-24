import Fastify, { type FastifyReply, type FastifyRequest } from 'fastify';
import { open, readFile, realpath } from 'node:fs/promises';
import { extname, isAbsolute, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ApiError, registerApi } from './api.js';
import { loadCatalog } from './catalog.js';
import { openStore } from './store.js';
import { registerRegistry } from './registry.js';

const mimeTypes: Record<string, string> = {
  '.css': 'text/css; charset=utf-8',
  '.geojson': 'application/geo+json',
  '.glb': 'model/gltf-binary',
  '.gltf': 'model/gltf+json',
  '.hdr': 'application/octet-stream',
  '.html': 'text/html; charset=utf-8',
  '.ico': 'image/x-icon',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.js': 'application/javascript',
  '.json': 'application/json',
  '.ktx2': 'image/ktx2',
  '.mjs': 'application/javascript',
  '.pbf': 'application/x-protobuf',
  '.pmtiles': 'application/octet-stream',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.wasm': 'application/wasm',
  '.webp': 'image/webp',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
};

const csp = [
  "default-src 'self'", "connect-src 'self' blob: data:", "script-src 'self' 'wasm-unsafe-eval'",
  "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob:", "worker-src 'self' blob:",
  "object-src 'none'", "base-uri 'self'", "form-action 'self'",
].join('; ');

function hasExternalHtmlUrl(html: Buffer): boolean {
  return /(?:\b[a-z][a-z\d+.-]*:\/\/|(?:\b(?:src|href|srcset|action|poster)\s*=\s*["']?\s*|url\(\s*["']?)\/\/)/i.test(html.toString('utf8'));
}

type ByteRange = { start: number; end: number };

function parseRange(value: string, size: number): ByteRange | 'unsatisfiable' | null {
  // Other units and requests for multiple ranges may be answered with the full representation.
  if (!/^bytes=/i.test(value) || value.includes(',')) return null;
  const match = /^bytes=(\d*)-(\d*)$/i.exec(value.trim());
  if (!match || (!match[1] && !match[2]) || size === 0) return 'unsatisfiable';

  const length = BigInt(size);
  if (!match[1]) {
    const suffix = BigInt(match[2]);
    if (suffix === 0n) return 'unsatisfiable';
    return { start: suffix >= length ? 0 : Number(length - suffix), end: size - 1 };
  }
  const start = BigInt(match[1]);
  const end = match[2] ? BigInt(match[2]) : length - 1n;
  if (start >= length || end < start) return 'unsatisfiable';
  return { start: Number(start), end: end >= length ? size - 1 : Number(end) };
}

function decodePath(request: FastifyRequest): string {
  const raw = (request.raw.url ?? '/').split('?', 1)[0];
  let name: string;
  try {
    name = decodeURIComponent(raw);
  } catch {
    throw new ApiError(400, '无效的静态资源路径。');
  }
  if (!name.startsWith('/') || name.startsWith('//') || /[\\\u0000-\u001f\u007f]/.test(name) ||
      name.split('/').some(part => part.startsWith('.'))) {
    throw new ApiError(404, '资源不存在。');
  }
  return name;
}

async function findFile(directory: string, fileName: string) {
  if (!fileName) return null;
  try {
    const root = await realpath(directory);
    const file = await realpath(resolve(root, fileName));
    const inside = relative(root, file);
    if (!inside || isAbsolute(inside) || inside === '..' || inside.startsWith('..' + sep)) return null;
    const handle = await open(file, 'r');
    try {
      const info = await handle.stat();
      if (info.isFile()) return { handle, info, file };
    } catch (error) {
      await handle.close();
      throw error;
    }
    await handle.close();
    return null;
  } catch (error) {
    const code = (error as NodeJS.ErrnoException).code;
    if (code === 'ENOENT' || code === 'ENOTDIR' || code === 'ELOOP') return null;
    throw error;
  }
}

export function createServer(repoRoot: string, stateFile = resolve(repoRoot, 'private/demo-state/state.json')) {
  const app = Fastify({ bodyLimit: 64 * 1024 });
  const catalog = loadCatalog(repoRoot);
  const store = openStore(stateFile, catalog);
  const map = resolve(repoRoot, 'public/map');
  const assets = resolve(repoRoot, 'public/assets');
  const spatial = resolve(repoRoot, 'data/spatial');
  const desktop = resolve(repoRoot, 'packages/desktop-shell/dist');
  const mobile = resolve(repoRoot, 'packages/mobile-shell/dist');

  app.setErrorHandler((error, request, reply) => {
    if (error instanceof ApiError) {
      return reply.code(error.statusCode).send({ error: error.message, ...error.details });
    }
    const status = (error as { statusCode?: number }).statusCode;
    if (status && status >= 400 && status < 500) {
      return reply.code(status).send({ error: '请求无效。' });
    }
    console.error(request.method, request.routeOptions.url, error);
    return reply.code(500).send({ error: '本地服务处理失败。' });
  });

  app.setNotFoundHandler((_request, reply) => reply.code(404).send({ error: '资源不存在。' }));
  app.register(async api => registerApi(api, catalog, store, repoRoot), { prefix: '/api/v1' });
  app.register(async api => registerRegistry(api, repoRoot, process.env.REGISTRY_PATH, catalog), { prefix: '/api/registry' });

  async function staticFile(path: string) {
    if (path === '/api' || path.startsWith('/api/')) return null;
    if (path.startsWith('/map/')) return findFile(map, path.slice('/map/'.length));
    if (path.startsWith('/data/spatial/')) return findFile(spatial, path.slice('/data/spatial/'.length));
    if (path.startsWith('/assets/')) {
      // Vite's default desktop bundle also uses /assets/. Public offline assets take precedence.
      return await findFile(assets, path.slice('/assets/'.length)) ?? findFile(desktop, path.slice(1));
    }
    if (['/map', '/assets', '/data/spatial'].includes(path)) return null;

    const mobileShell = path === '/m' || path.startsWith('/m/');
    const root = mobileShell ? mobile : desktop;
    const fileName = mobileShell ? path.slice('/m/'.length) : path.slice(1);
    return await findFile(root, fileName) ?? (extname(fileName) ? null : findFile(root, 'index.html'));
  }

  async function serveStatic(request: FastifyRequest, reply: FastifyReply) {
    const asset = await staticFile(decodePath(request));
    if (!asset) return reply.callNotFound();
    const { file, handle, info } = asset;
    let ownsHandle = true;
    try {
      const extension = extname(file).toLowerCase();
      const html = extension === '.html' ? await readFile(handle) : null;
      if (html && hasExternalHtmlUrl(html)) throw new ApiError(503, '页面含外部地址，无法同源离线提供。');
      const etag = `"${info.size.toString(16)}-${info.mtimeMs.toString(16)}"`;
      const modified = info.mtime.toUTCString();
      reply.headers({
        'Accept-Ranges': 'bytes',
        'Last-Modified': modified,
        ETag: etag,
        'Content-Type': mimeTypes[extension] ?? 'application/octet-stream',
        'Content-Security-Policy': csp,
        'X-Content-Type-Options': 'nosniff',
        'Cache-Control': 'no-cache',
      });

      const { headers } = request;
      const ifMatch = headers['if-match']?.split(',').map(tag => tag.trim());
      if (ifMatch && !ifMatch.includes('*') && !ifMatch.includes(etag)) return reply.code(412).send();
      const ifNoneMatch = headers['if-none-match']?.split(',').map(tag => tag.trim().replace(/^W\//, ''));
      if (ifNoneMatch?.includes('*') || ifNoneMatch?.includes(etag)) return reply.code(304).send();

      const ifRange = headers['if-range'];
      const range = request.method === 'GET' && headers.range && (!ifRange || ifRange === etag || ifRange === modified)
        ? parseRange(headers.range, info.size) : null;
      if (range === 'unsatisfiable') return reply.header('Content-Range', `bytes */${info.size}`).code(416).send();
      if (range) {
        reply.code(206).header('Content-Range', `bytes ${range.start}-${range.end}/${info.size}`)
          .header('Content-Length', range.end - range.start + 1);
      } else {
        reply.header('Content-Length', info.size);
      }

      if (request.method === 'HEAD') return reply.send();
      if (html) return reply.send(range ? html.subarray(range.start, range.end + 1) : html);
      const stream = handle.createReadStream(range ?? {});
      ownsHandle = false;
      return reply.send(stream);
    } finally {
      if (ownsHandle) await handle.close();
    }
  }

  app.route({ method: ['GET', 'HEAD'], url: '/', handler: serveStatic });
  app.route({ method: ['GET', 'HEAD'], url: '/*', handler: serveStatic });
  return app;
}

const entry = process.argv[1] ? resolve(process.argv[1]) : '';
if (entry === fileURLToPath(import.meta.url)) {
  const repoRoot = fileURLToPath(new URL('../../../', import.meta.url));
  const host = process.env.HOST ?? '127.0.0.1';
  const port = Number(process.env.PORT ?? '3000');
  if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error('PORT must be between 0 and 65535.');
  const app = createServer(repoRoot, process.env.DEMO_STATE_PATH);
  const shutdown = () => {
    void app.close().catch(error => {
      console.error(error);
      process.exitCode = 1;
    });
  };
  process.once('SIGINT', shutdown);
  process.once('SIGTERM', shutdown);
  app.listen({ port, host }).then(() => {
    console.log(`Campus LAN API listening on ${host}:${(app.server.address() as { port: number }).port}`);
  }).catch(error => {
    console.error(error);
    process.exitCode = 1;
  });
}
