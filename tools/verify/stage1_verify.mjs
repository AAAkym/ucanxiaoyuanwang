#!/usr/bin/env node
/**
 * Stage 1 Golden Vertical Slice — Real Headless Chromium Verification & Telemetry Harness.
 * Boots the compiled same-origin LAN server (@ucan/api), opens BOTH PC Desktop (/) and
 * Mobile H5 (/m/) in cached Playwright Chromium with STRICT zero-external-network interception,
 * captures 6 real viewport screenshots, verifies interactive states & co-located zero-reload,
 * and records GLB size / DrawCalls / Triangles / Geometries / Textures / FPS / Load Times.
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '../..');
const OUT_DIR = path.join(ROOT, 'public/verification/stage1');
const CHROMIUM_EXEC = '/home/wang/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome';
const PORT = Number(process.env.VERIFY_PORT || 3141);
const BASE_URL = `http://127.0.0.1:${PORT}`;

fs.mkdirSync(OUT_DIR, { recursive: true });

function wait(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function waitForServer(url, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(`${url}/api/v1/me`);
      if (res.ok) return;
    } catch {}
    await wait(250);
  }
  throw new Error(`Server did not start within ${timeoutMs}ms at ${url}`);
}

async function waitForStableFrame(page, ms = 1800) {
  await page.evaluate(
    () =>
      new Promise((resolve) => {
        let count = 0;
        const tick = () => {
          if (++count >= 12) resolve();
          else requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      }),
  );
  await wait(ms);
}

async function measureFps(page, durationMs = 2000) {
  return page.evaluate(
    (dur) =>
      new Promise((resolve) => {
        const times = [];
        const start = performance.now();
        function step(now) {
          times.push(now);
          if (now - start < dur) requestAnimationFrame(step);
          else {
            if (times.length < 2) return resolve({ medianFps: 0, avgFps: 0, frames: times.length });
            const dts = [];
            for (let i = 1; i < times.length; i++) dts.push(times[i] - times[i - 1]);
            dts.sort((a, b) => a - b);
            const medDt = dts[Math.floor(dts.length / 2)] || 16.67;
            const avgFps = ((times.length - 1) * 1000) / (times[times.length - 1] - times[0]);
            resolve({
              medianFps: Number((1000 / medDt).toFixed(1)),
              avgFps: Number(avgFps.toFixed(1)),
              frames: times.length,
            });
          }
        }
        requestAnimationFrame(step);
      }),
    durationMs,
  );
}

function attachNetworkAudit(page, bucket) {
  page.on('console', (msg) => {
    if (msg.type() === 'error') bucket.consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => {
    bucket.pageErrors.push(String(err));
  });
  page.on('request', (req) => {
    const u = req.url();
    if (u.startsWith('data:') || u.startsWith('blob:')) return;
    bucket.totalRequests++;
    let parsed;
    try {
      parsed = new URL(u);
    } catch {
      bucket.externalRequests.push(u);
      return;
    }
    if (parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost') {
      bucket.localhostRequests++;
    } else {
      bucket.externalRequests.push(u);
    }
  });
  page.on('response', (res) => {
    const u = res.url();
    if (u.startsWith('data:') || u.startsWith('blob:')) return;
    if (res.status() === 206) bucket.rangeResponses++;
    if (res.status() >= 400) bucket.httpErrors.push({ url: u, status: res.status() });
  });
}

async function launchBrowser() {
  const gpuArgs = [
    '--no-sandbox',
    '--disable-setuid-sandbox',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--use-gl=angle',
    '--use-angle=gl-egl',
    '--enable-unsafe-swiftshader',
  ];
  try {
    const browser = await chromium.launch({ executablePath: CHROMIUM_EXEC, headless: true, args: gpuArgs });
    const ctx = await browser.newContext({ viewport: { width: 800, height: 600 } });
    const p = await ctx.newPage();
    const glInfo = await p.evaluate(() => {
      const c = document.createElement('canvas');
      const gl = c.getContext('webgl2') || c.getContext('webgl');
      if (!gl) return null;
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      return {
        version: gl.getParameter(gl.VERSION),
        renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
      };
    });
    await ctx.close();
    if (glInfo && glInfo.renderer) return { browser, glInfo };
    await browser.close();
  } catch {}
  const fallbackBrowser = await chromium.launch({
    executablePath: CHROMIUM_EXEC,
    headless: true,
    args: ['--no-sandbox', '--enable-webgl', '--ignore-gpu-blocklist', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  });
  const ctx = await fallbackBrowser.newContext({ viewport: { width: 800, height: 600 } });
  const p = await ctx.newPage();
  const glInfo = await p.evaluate(() => {
    const c = document.createElement('canvas');
    const gl = c.getContext('webgl2') || c.getContext('webgl');
    const ext = gl?.getExtension('WEBGL_debug_renderer_info');
    return gl
      ? { version: gl.getParameter(gl.VERSION), renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER) }
      : { version: 'none', renderer: 'none' };
  });
  await ctx.close();
  return { browser: fallbackBrowser, glInfo };
}

async function main() {
  const serverProc = spawn('node', ['packages/api/dist/server.js'], {
    cwd: ROOT,
    env: { ...process.env, HOST: '127.0.0.1', PORT: String(PORT) },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let serverStderr = '';
  serverProc.stderr.on('data', (d) => (serverStderr += d.toString()));

  let browser;
  try {
    await waitForServer(BASE_URL);
    // Reset demo database to clean 20/24 baseline before tests
    await fetch(`${BASE_URL}/api/v1/demo/reset`, {
      method: 'POST',
      headers: { 'X-Demo-User': 'admin_zz' },
    });

    const launched = await launchBrowser();
    browser = launched.browser;
    const glInfo = launched.glInfo;
    console.log('WebGL backend:', glInfo);

    const audit = {
      totalRequests: 0,
      localhostRequests: 0,
      externalRequests: [],
      rangeResponses: 0,
      httpErrors: [],
      consoleErrors: [],
      pageErrors: [],
    };
    const shots = {};

    // ======================== 1. PC DESKTOP SHELL (1440x900) ========================
    const desktopCtx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
    await desktopCtx.route('**/*', (route) => {
      const u = route.request().url();
      if (u.startsWith('data:') || u.startsWith('blob:')) return route.continue();
      const parsed = new URL(u);
      if (parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost') return route.continue();
      audit.externalRequests.push(u);
      return route.abort('blockedbyclient');
    });
    const page = await desktopCtx.newPage();
    attachNetworkAudit(page, audit);

    const t0 = Date.now();
    await page.goto(`${BASE_URL}/`, { waitUntil: 'networkidle' });
    await page.waitForFunction(() => Boolean(window.__UCAN_APP__ && window.__UCAN_APP__.engine), { timeout: 20000 });
    await page.evaluate(() => window.__UCAN_APP__.engine.ready);
    await waitForStableFrame(page, 1800);
    const desktopColdStartMs = Date.now() - t0;

    // Shot 1: Zhengzhou City Overview
    await page.screenshot({ path: path.join(OUT_DIR, '01_desktop_city_overview.png') });
    shots.city = {
      file: 'public/verification/stage1/01_desktop_city_overview.png',
      coldStartMs: desktopColdStartMs,
      diagnostics: await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics()),
      fps: await measureFps(page, 1600),
    };
    console.log('Shot 1 (City):', shots.city.diagnostics, shots.city.fps);

    // Shot 2: HENAU Longzihu Real Georeferenced 3D Campus on MapLibre + Three.js
    const tHenau = Date.now();
    await page.evaluate(() => window.__UCAN_APP__.enterSite('site-henau-longzihu', 'campus-henau-longzihu'));
    await page.waitForFunction(
      () => window.__UCAN_APP__.engine.getDiagnostics().activeSiteId === 'site-henau-longzihu' &&
            window.__UCAN_APP__.engine.getDiagnostics().buildingCount >= 90,
      { timeout: 25000 },
    );
    await waitForStableFrame(page, 2200);
    const henauLoadMs = Date.now() - tHenau;
    await page.screenshot({ path: path.join(OUT_DIR, '02_desktop_henau_longzihu_3d.png') });
    shots.henau = {
      file: 'public/verification/stage1/02_desktop_henau_longzihu_3d.png',
      loadMs: henauLoadMs,
      diagnostics: await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics()),
      fps: await measureFps(page, 2000),
    };
    console.log('Shot 2 (HENAU 3D):', shots.henau.diagnostics, shots.henau.fps);

    // Shot 3: Isolated Demo — Wi-Fi Coverage Overlay + Independent Orange Suggestion Badge (d09)
    const tDemo = Date.now();
    await page.evaluate(async () => {
      await window.__UCAN_APP__.enterDemo('east-demo');
      await window.__UCAN_APP__.setLayer('wifi');
      await window.__UCAN_APP__.selectBuilding('d09');
    });
    await page.waitForFunction(
      () => window.__UCAN_APP__.engine.getDiagnostics().activeSiteId === 'site-demo-isolated' &&
            window.__UCAN_APP__.engine.getDiagnostics().buildingCount === 24,
      { timeout: 25000 },
    );
    await waitForStableFrame(page, 1800);
    const demoLoadMs = Date.now() - tDemo;
    await page.screenshot({ path: path.join(OUT_DIR, '03_desktop_demo_wifi_badges.png') });
    shots.demoWifi = {
      file: 'public/verification/stage1/03_desktop_demo_wifi_badges.png',
      loadMs: demoLoadMs,
      diagnostics: await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics()),
      fps: await measureFps(page, 2000),
    };
    console.log('Shot 3 (Demo Wi-Fi):', shots.demoWifi.diagnostics, shots.demoWifi.fps);

    // Verify Co-Located Zero-Reload Switch (east-demo -> east-demo-colocated-b -> east-demo)
    const beforeColoc = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics());
    await page.evaluate(async () => {
      await window.__UCAN_APP__.engine.switchColocatedCampus('east-demo-colocated-b', '2026-12');
    });
    await wait(300);
    const duringColoc = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics());
    await page.evaluate(async () => {
      await window.__UCAN_APP__.engine.switchColocatedCampus('east-demo', '2026-12');
    });
    const colocatedZeroReloadPass =
      duringColoc.activeCampusId === 'east-demo-colocated-b' &&
      duringColoc.geometries === beforeColoc.geometries &&
      duringColoc.textures === beforeColoc.textures;

    // Shot 4: X-Ray Front-Row Occluder Fading + Crimson Outline + 360° Ground Orbit Ring (d10)
    await page.evaluate(async () => {
      await window.__UCAN_APP__.setLayer('original');
      await window.__UCAN_APP__.selectBuilding('d10');
      await window.__UCAN_APP__.setOcclusion('xray_occluders');
      await window.__UCAN_APP__.engine.focusBuilding('d10', { angle: 'front', orbit: true });
    });
    await waitForStableFrame(page, 1600);
    await page.screenshot({ path: path.join(OUT_DIR, '04_desktop_demo_xray_d10.png') });
    shots.demoXray = {
      file: 'public/verification/stage1/04_desktop_demo_xray_d10.png',
      diagnostics: await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics()),
    };
    console.log('Shot 4 (Demo X-Ray d10):', shots.demoXray.diagnostics);

    // Shot 5: G07 6-Floor Drawer Slice on d10 (4F highlighted)
    await page.evaluate(async () => {
      await window.__UCAN_APP__.setOcclusion('none');
      await window.__UCAN_APP__.setFloorSlice('d10', true, 'd10-F4');
    });
    await waitForStableFrame(page, 1800);
    await page.screenshot({ path: path.join(OUT_DIR, '05_desktop_demo_g07_slice_d10.png') });
    shots.demoSlice = {
      file: 'public/verification/stage1/05_desktop_demo_g07_slice_d10.png',
      diagnostics: await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics()),
    };
    console.log('Shot 5 (Demo G07 Slice d10):', shots.demoSlice.diagnostics);

    await desktopCtx.close();

    // ======================== 2. MOBILE H5 FIELD SHELL (390x844) ========================
    const mobileCtx = await browser.newContext({
      viewport: { width: 390, height: 844 },
      deviceScaleFactor: 2,
      hasTouch: true,
      isMobile: true,
    });
    await mobileCtx.route('**/*', (route) => {
      const u = route.request().url();
      if (u.startsWith('data:') || u.startsWith('blob:')) return route.continue();
      const parsed = new URL(u);
      if (parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost') return route.continue();
      audit.externalRequests.push(u);
      return route.abort('blockedbyclient');
    });
    const mPage = await mobileCtx.newPage();
    attachNetworkAudit(mPage, audit);

    const tMob = Date.now();
    await mPage.goto(`${BASE_URL}/m/`, { waitUntil: 'networkidle' });
    await mPage.waitForFunction(() => Boolean(window.__UCAN_MOBILE__ && window.__UCAN_MOBILE__.engine), { timeout: 20000 });
    await mPage.evaluate(() => window.__UCAN_MOBILE__.engine.ready);
    await mPage.evaluate(async () => {
      await window.__UCAN_MOBILE__.enterDemo('east-demo');
      await window.__UCAN_MOBILE__.setLayer('wifi');
      await window.__UCAN_MOBILE__.selectBuilding('d10');
    });
    await mPage.waitForFunction(
      () => window.__UCAN_MOBILE__.engine.getDiagnostics().activeSiteId === 'site-demo-isolated',
      { timeout: 25000 },
    );
    await waitForStableFrame(mPage, 1800);
    const mobileLoadMs = Date.now() - tMob;
    await mPage.screenshot({ path: path.join(OUT_DIR, '06_mobile_h5_390x844.png') });
    shots.mobileH5 = {
      file: 'public/verification/stage1/06_mobile_h5_390x844.png',
      loadMs: mobileLoadMs,
      diagnostics: await mPage.evaluate(() => window.__UCAN_MOBILE__.engine.getDiagnostics()),
      fps: await measureFps(mPage, 1800),
    };
    console.log('Shot 6 (Mobile H5 390x844):', shots.mobileH5.diagnostics, shots.mobileH5.fps);

    await mobileCtx.close();

    const assetSizes = {
      'zhengzhou.pmtiles': fs.statSync(path.join(ROOT, 'public/map/zhengzhou.pmtiles')).size,
      'henau-longzihu.glb': fs.statSync(path.join(ROOT, 'public/assets/models/henau-longzihu.glb')).size,
      'demo-isolated.glb': fs.statSync(path.join(ROOT, 'public/assets/models/demo-isolated.glb')).size,
    };

    const report = {
      verifiedAt: new Date().toISOString(),
      glInfo,
      assetSizesBytes: assetSizes,
      colocatedZeroReloadPass,
      networkAudit: {
        totalRequests: audit.totalRequests,
        localhostRequests: audit.localhostRequests,
        externalRequestCount: audit.externalRequests.length,
        externalRequests: audit.externalRequests,
        range206Count: audit.rangeResponses,
        httpErrorCount: audit.httpErrors.length,
        httpErrors: audit.httpErrors,
        consoleErrorCount: audit.consoleErrors.length,
        consoleErrors: audit.consoleErrors,
        pageErrorCount: audit.pageErrors.length,
        pageErrors: audit.pageErrors,
      },
      shots,
    };

    fs.writeFileSync(path.join(OUT_DIR, 'stage1_report.json'), JSON.stringify(report, null, 2) + '\n');
    console.log('\n=== STAGE 1 VERIFICATION SUMMARY ===');
    console.log(JSON.stringify({ glInfo, assetSizes, colocatedZeroReloadPass, networkAudit: report.networkAudit }, null, 2));

    if (
      audit.externalRequests.length > 0 ||
      audit.httpErrors.length > 0 ||
      audit.consoleErrors.length > 0 ||
      audit.pageErrors.length > 0 ||
      !colocatedZeroReloadPass
    ) {
      process.exitCode = 1;
    }
  } finally {
    if (browser) await browser.close();
    serverProc.kill('SIGTERM');
    if (serverStderr.trim()) console.error('Server stderr:', serverStderr.slice(0, 800));
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
