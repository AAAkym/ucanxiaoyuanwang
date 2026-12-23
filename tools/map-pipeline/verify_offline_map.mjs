import { chromium } from 'playwright-core';
import { createServer } from 'node:http';
import { createReadStream, existsSync, readFileSync, statSync, readdirSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { resolve, extname } from 'node:path';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { bytesToHeader } from 'pmtiles';
import { PbfReader } from 'pbf';
import assert from 'node:assert/strict';

const here = import.meta.dirname;
const root = resolve(here, '../../public/map');
const proof = root + '/verification';
const archive = root + '/zhengzhou.pmtiles';
const pm = process.env.PMTILES || here + '/bin/pmtiles';
const read = path => JSON.parse(readFileSync(root + '/' + path, 'utf8'));
execFileSync(pm, ['verify', archive]);
const info = JSON.parse(execFileSync(pm, ['show', archive, '--metadata']));
const bytes = readFileSync(archive);
const h = bytesToHeader(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + 127));
const layers = info.vector_layers.map(l => l.id);
for (const name of 'earth water landuse landcover roads buildings places pois boundaries transit'.split(' ')) {
  assert(layers.includes(name) && info.layer_feature_counts[name] > 0, 'Missing ' + name);
}
const bounds = [h.minLon, h.minLat, h.maxLon, h.maxLat];
assert.deepEqual(bounds, [112.7, 34.25, 114.25, 35]);
assert.equal(h.maxZoom, 15);
const style = read('style.daylight.json');
assert(!/https?:|\/\//i.test(JSON.stringify(style).replace('pmtiles:///map/', '/map/')));
assert.equal(style.sources.zz.url, 'pmtiles:///map/zhengzhou.pmtiles');
const sprites = read('sprites/campus-sprite.json');
const retina = read('sprites/campus-sprite@2x.json');
assert.equal(Object.keys(sprites).length, 12);
for (const [key, item] of Object.entries(sprites)) {
  for (const [prop, value] of Object.entries(item)) assert.equal(retina[key][prop], value * 2);
}
const glyphs = read('fonts/inventory.json');
for (const [weight, stats] of Object.entries(glyphs)) {
  const list = readdirSync(root + '/glyphs/Noto Sans ' + weight).filter(x => x.endsWith('.pbf'));
  assert.equal(list.length, stats.ranges);
  const seen = new Set();
  for (const filename of list) {
    const stack = 'Noto Sans ' + weight;
    const pbf = new PbfReader(readFileSync(root + '/glyphs/' + stack + '/' + filename));
    pbf.readFields((tag, _, reader) => {
      assert.equal(tag, 1);
      reader.readMessage((key, _, font) => {
        if (key === 1) assert.equal(font.readString(), stack);
        if (key === 2) assert.equal(font.readString() + '.pbf', filename);
        if (key !== 3) return;
        const glyph = font.readMessage((field, g, data) => {
          if (field === 2) g.bitmap = data.readBytes();
          else g[field] = data.readVarint();
        }, {});
        const cp = glyph[1];
        assert.equal(Math.floor(cp / 256) * 256, parseInt(filename));
        assert.equal(glyph.bitmap.length, (glyph[3]+6) * (glyph[4]+6));
        if (/\p{Script=Han}/u.test(String.fromCodePoint(cp))) assert(glyph.bitmap.some(x=>x>191));
        assert(!seen.has(cp));
        seen.add(cp);
      }, {});
    }, {});
  }
  assert.equal(stats.glyphs, seen.size);
  const csv = readFileSync(here + '/../../docs/reference/郑州高校候选底册.csv', 'utf8');
  for (const c of csv) if (/\p{Script=Han}/u.test(c)) assert(seen.has(c.codePointAt(0)), c);
  for (const start of [0, 256, 8192, 12288, 65280]) assert(list.includes(start + '-' + (start+255) + '.pbf'));
}
const assets = new Map([
  ['/lib/maplibre.js', here + '/node_modules/maplibre-gl/dist/maplibre-gl.js'],
  ['/lib/maplibre.css', here + '/node_modules/maplibre-gl/dist/maplibre-gl.css'],
  ['/lib/pmtiles.js', here + '/node_modules/pmtiles/dist/pmtiles.js'],
]);
const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<link rel="icon" href="data:,"><link rel="stylesheet" href="/lib/maplibre.css">
<style>body{margin:0}#map{position:fixed;inset:0}</style>
<div id="map"></div><script src="/lib/maplibre.js"></script><script src="/lib/pmtiles.js"></script></html>`;
const server = createServer((req, res) => {
  function end(status) { res.writeHead(status); res.end(); }
  if (req.url === '/') {
    res.writeHead(200, {'Content-Type':'text/html; charset=utf-8'}); res.end(html); return;
  }
  let path;
  try { path = decodeURIComponent(new URL(req.url, 'http://localhost').pathname); }
  catch { return end(400); }
  let file = assets.get(path);
  if (!file && path.startsWith('/map/')) {
    file = resolve(root, path.slice(5));
    if (!file.startsWith(root + '/')) return end(403);
  }
  if (!file || !existsSync(file) || !statSync(file).isFile()) return end(404);
  const size = statSync(file).size;
  const type = {'.json':'application/json','.js':'application/javascript','.css':'text/css',
    '.png':'image/png','.woff2':'font/woff2','.pbf':'application/x-protobuf'}[extname(file)];
  const headers = {'Content-Type': type || 'application/octet-stream', 'Accept-Ranges':'bytes'};
  let start = 0, endByte = size-1;
  if (req.headers.range) {
    const range = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range);
    if (!range || !(range[1] || range[2])) return end(416);
    if (range[1]) {
      start = Number(range[1]);
      if (range[2]) endByte = Math.min(endByte, Number(range[2]));
    } else start = Math.max(0, size - Number(range[2]));
    if (start > endByte) return end(416);
    headers['Content-Range'] = 'bytes ' + start + '-' + endByte + '/' + size;
  }
  headers['Content-Length'] = endByte - start + 1;
  res.writeHead(req.headers.range ? 206 : 200, headers);
  if (req.method === 'HEAD') return res.end();
  createReadStream(file, {start, end:endByte}).pipe(res);
});
const views = [
  {file:'zhengzhou_city_offline_proof.png',center:[113.68,34.76],zoom:11,pitch:0,bearing:0,pixelRatio:1},
  {file:'longzihu_3d_basemap_offline_proof.png',center:[113.820,34.792],zoom:14.5,pitch:55,bearing:-35,pixelRatio:2,padding:{top:310,left:500,bottom:0,right:0}}
];
const requests = [], external = [], httpErrors = [], consoleErrors = [], failures = [], mapErrors = [];
const log = new Map();
const executablePath = process.env.CHROMIUM || homedir() + '/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome';
let browser;
try {
  await new Promise(ok => server.listen(0, '127.0.0.1', ok));
  const origin = 'http://127.0.0.1:' + server.address().port;
  browser = await chromium.launch({executablePath, headless:true,
    args:['--enable-unsafe-swiftshader','--use-angle=swiftshader','--disable-background-networking']});
  const context = await browser.newContext({viewport:{width:1920,height:1080}, serviceWorkers:'block',locale:'zh-CN'});
  context.on('request', req => {
    const entry = {url:req.url(), range:req.headers().range};
    log.set(req, entry);
    requests.push(entry);
  });
  context.on('response', response => {
    const entry = log.get(response.request());
    entry.status = response.status();
    if (response.status() >= 400) httpErrors.push(entry);
  });
  context.on('requestfailed', req => failures.push({url:req.url(), error:req.failure()}));
  await context.route('**/*', route => {
    const url = route.request().url();
    if (new URL(url).origin === origin) return route.continue();
    external.push(url);
    return route.abort('blockedbyclient');
  });
  await context.routeWebSocket('**/*', ws => {external.push(ws.url()); ws.close();});
  for (const view of views) {
    const page = await context.newPage();
    page.on('console', msg => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
      if (['error','warning'].includes(msg.type())) console.warn(msg.text());
    });
    page.on('pageerror', error => { consoleErrors.push(error.message); console.error(error); });
    await page.exposeFunction('reportError', error => { mapErrors.push(error); console.error(error); });
    await page.goto(origin);
    const result = await page.evaluate(async ({center,zoom,pitch,bearing,pixelRatio,padding}) => {
      const protocol = new pmtiles.Protocol();
      maplibregl.addProtocol('pmtiles', protocol.tile);
      const {loadDaylightStyle} = await import('/map/offline.js');
      const map = new maplibregl.Map({container:'map', style:await loadDaylightStyle(),bearing,pixelRatio,
        center, zoom, pitch, localIdeographFontFamily:false, fadeDuration:0,
        canvasContextAttributes:{antialias:true}, attributionControl:false});
      if (padding) map.jumpTo({center,padding});
      map.addControl(new maplibregl.AttributionControl({compact:false}));
      map.addControl(new maplibregl.ScaleControl({unit:'metric'}));
      map.on('error', e => window.reportError(e.error.message));
      map.on('styleimagemissing', e => window.reportError('Missing sprite ' + e.id));
      await Promise.race([map.once('idle'), new Promise((_, reject) =>
        setTimeout(() => reject(new Error('Map failed to become idle')), 60000))]);
      const count = {}, labels = {};
      for (const f of map.queryRenderedFeatures()) {
        const key = f.layer.id;
        count[key] = (count[key] || 0) + 1;
        if (f.layer.type === 'symbol') {
          const text = f.properties['name:zh'] || f.properties.name;
          (labels[key] ||= new Set()).add(text);
        }
      }
      return {count, labels:Object.fromEntries(Object.entries(labels).map(([k,n]) => [k,[...n].sort()]))};
    }, view);
    await page.screenshot({path:proof + '/' + view.file});
    Object.assign(view, result);
    console.log(view.file, view.count, view.labels.universities, view.labels['lake-names']);
    await page.close();
  }
  await context.close();
  const ranges = requests.filter(r => r.url.endsWith('.pmtiles'));
  const report = {
    pmtiles:{file:'zhengzhou.pmtiles',sizeBytes:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex'),
      bounds,minzoom:h.minZoom,maxzoom:h.maxZoom,addressedTiles:h.numAddressedTiles,
      tileEntries:h.numTileEntries,tileContents:h.numTileContents,layers,features:info.layer_feature_counts,
      transit:info.vector_layers.find(l=>l.id==='transit').description,
      sourceBuild:info.source_build,version:info.version,osmTime:info['planetiler:osm:osmosisreplicationtime'],
      attribution:info.attribution,license:'Open Database License (ODbL) 1.0',source:info.description},
    browser:browser.version(),localIdeographFontFamily:false,views,
    sprites:Object.keys(sprites).length,glyphs,
    totalRequests:requests.length,localhostRequests:requests.filter(r=>new URL(r.url).origin===origin).length,
    externalRequests:external.length,httpErrors:httpErrors.length,consoleErrors:consoleErrors.length,
    failedRequests:failures.length,mapErrors:mapErrors.length,rangeResponses:ranges.filter(r=>r.status===206).length,
    details:{external,httpErrors,consoleErrors,failures,mapErrors},requests
  };
  console.log('Requests', report.totalRequests, 'Range', report.rangeResponses, report.details);
  assert.equal(report.localhostRequests, requests.length);
  for (const errors of Object.values(report.details)) assert.deepEqual(errors, []);
  assert(ranges.length && ranges.every(r=> r.range && r.status===206));
  for (const suffix of ['.png','.json','@2x.png','@2x.json']) {
    assert(requests.some(r => r.url.endsWith('/sprites/campus-sprite' + suffix) && r.status === 200));
  }
  for (const campus of ['河南农业大学（龙子湖校区）','河南财经政法大学','河南大学(郑州校区)']) {
    assert(views[1].labels.universities.includes(campus), campus);
  }
  for (const weight of Object.keys(glyphs)) {
    assert(requests.some(r => decodeURI(r.url).includes('/glyphs/Noto Sans ' + weight + '/') && r.status === 200));
  }
  assert(views[0].labels.districts.includes('郑州市'));
  assert(views[1].count['urban-blocks'] && views[1].count['road-names']);
  assert(views[1].labels['lake-names'].includes('龙子湖'));
  writeFileSync(proof + '/offline_map_report.json', JSON.stringify(report,null,2) + '\n');
} finally {
  await browser?.close();
  server.close();
}
