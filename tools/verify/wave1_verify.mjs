#!/usr/bin/env node
/**
 * Wave 1 Verification Harness — Captures exact same-camera views as Stage 1 into
 * public/verification/wave1/, verifies 0-idle-spin (renderCount delta == 0 over 2000ms
 * in BOTH MapLibre Geo and Sandbox), measures active orbit FPS on RTX 4060, and verifies
 * zero external requests / zero errors / DPR cap <= 1.5.
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '../..');
const OUT_DIR = path.join(ROOT, 'public/verification/wave1');
const CHROMIUM_EXEC = '/home/wang/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome';
const PORT = Number(process.env.VERIFY_PORT || 3142);
const BASE_URL = `http://127.0.0.1:${PORT}`;

fs.mkdirSync(OUT_DIR, { recursive: true });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForServer(url, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(`${url}/api/v1/me`);
      if (res.ok) return;
    } catch {}
    await wait(200);
  }
  throw new Error(`Server did not start within ${timeoutMs}ms at ${url}`);
}

async function waitForStableFrame(page, ms = 1600) {
  await page.evaluate(
    () =>
      new Promise((resolve) => {
        let count = 0;
        const tick = () => (++count >= 8 ? resolve() : requestAnimationFrame(tick));
        requestAnimationFrame(tick);
      }),
  );
  await wait(ms);
}

async function verifyIdleZeroSpin(page, getterExpr, settleMs = 1400, windowMs = 2000) {
  await wait(settleMs);
  const start = await page.evaluate((expr) => {
    const d = eval(expr).getDiagnostics();
    return { renderCount: d.renderCount ?? 0, fps: d.fps, drawCalls: d.drawCalls };
  }, getterExpr);
  await wait(windowMs);
  const end = await page.evaluate((expr) => {
    const d = eval(expr).getDiagnostics();
    return { renderCount: d.renderCount ?? 0, fps: d.fps, drawCalls: d.drawCalls };
  }, getterExpr);
  return {
    startRenderCount: start.renderCount,
    endRenderCount: end.renderCount,
    idleRenderDelta: end.renderCount - start.renderCount,
    idleFpsReported: end.fps,
    passed: end.renderCount - start.renderCount === 0,
  };
}

async function measureActiveOrbitFps(page, getterExpr, durationMs = 2000) {
  const startCount = await page.evaluate((expr) => eval(expr).getDiagnostics().renderCount ?? 0, getterExpr);
  const t0 = Date.now();
  await wait(durationMs);
  const elapsed = (Date.now() - t0) / 1000;
  const endDiag = await page.evaluate((expr) => eval(expr).getDiagnostics(), getterExpr);
  const rendered = (endDiag.renderCount ?? 0) - startCount;
  return {
    renderedFrames: rendered,
    measuredEngineFps: Number((rendered / elapsed).toFixed(1)),
    reportedFps: endDiag.fps,
    drawCalls: endDiag.drawCalls,
    triangles: endDiag.triangles,
  };
}

function attachAudit(page, bucket) {
  page.on('console', (msg) => {
    if (msg.type() === 'error') bucket.consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => bucket.pageErrors.push(String(err)));
  page.on('request', (req) => {
    const u = req.url();
    if (u.startsWith('data:') || u.startsWith('blob:')) return;
    const parsed = new URL(u);
    if (parsed.hostname !== '127.0.0.1' && parsed.hostname !== 'localhost') bucket.externalRequests.push(u);
  });
  page.on('response', (res) => {
    const u = res.url();
    if (!u.startsWith('data:') && !u.startsWith('blob:') && res.status() >= 400) {
      bucket.httpErrors.push({ url: u, status: res.status() });
    }
  });
}

async function launchBrowser() {
  const gpuArgs = [
    '--no-sandbox', '--disable-setuid-sandbox', '--enable-webgl',
    '--ignore-gpu-blocklist', '--use-gl=angle', '--use-angle=gl-egl', '--enable-unsafe-swiftshader',
  ];
  const browser = await chromium.launch({ executablePath: CHROMIUM_EXEC, headless: true, args: gpuArgs });
  const ctx = await browser.newContext({ viewport: { width: 800, height: 600 } });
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
  return { browser, glInfo };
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
    await fetch(`${BASE_URL}/api/v1/demo/reset`, { method: 'POST', headers: { 'X-Demo-User': 'admin_zz' } });
    const launched = await launchBrowser();
    browser = launched.browser;
    console.log('WebGL backend:', launched.glInfo);

    const audit = { externalRequests: [], httpErrors: [], consoleErrors: [], pageErrors: [] };
    const shots = {};

    // 1. PC Desktop (1440x900, simulate DPR=2 display to verify 1.5 cap!)
    const desktopCtx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
    await desktopCtx.route('**/*', (route) => {
      const u = route.request().url();
      if (u.startsWith('data:') || u.startsWith('blob:')) return route.continue();
      const parsed = new URL(u);
      if (parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost') return route.continue();
      audit.externalRequests.push(u);
      return route.abort('blockedbyclient');
    });
    const page = await desktopCtx.newPage();
    attachAudit(page, audit);

    await page.goto(`${BASE_URL}/`, { waitUntil: 'networkidle' });
    await page.waitForFunction(() => Boolean(window.__UCAN_APP__?.engine), { timeout: 20000 });
    await page.evaluate(() => window.__UCAN_APP__.engine.ready);
    await waitForStableFrame(page, 1800);

    // Shot 1: City overview
    await page.screenshot({ path: path.join(OUT_DIR, '01_desktop_city_overview.png') });
    const desktopDprCap = await page.evaluate(() => {
      const c = document.querySelector('#stage canvas');
      return c ? { canvasW: c.width, cssW: c.clientWidth, effectiveDpr: Number((c.width / Math.max(1, c.clientWidth)).toFixed(2)) } : null;
    });
    shots.city = { file: 'public/verification/wave1/01_desktop_city_overview.png', desktopDprCap };
    console.log('Shot 1 (City): DPR cap check:', desktopDprCap);

    // Shot 2: HENAU Longzihu 3D (MapLibre Geo)
    await page.evaluate(() => window.__UCAN_APP__.enterSite('site-henau-longzihu', 'campus-henau-longzihu'));
    await page.waitForFunction(
      () => window.__UCAN_APP__.engine.getDiagnostics().activeSiteId === 'site-henau-longzihu' &&
            window.__UCAN_APP__.engine.getDiagnostics().buildingCount >= 90,
      { timeout: 25000 },
    );
    await waitForStableFrame(page, 2200);
    await page.screenshot({ path: path.join(OUT_DIR, '02_desktop_henau_longzihu_3d.png') });
    const geoIdle = await verifyIdleZeroSpin(page, 'window.__UCAN_APP__.engine', 800, 2000);
    shots.henau = {
      file: 'public/verification/wave1/02_desktop_henau_longzihu_3d.png',
      diagnostics: await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics()),
      idleCheck: geoIdle,
    };
    console.log('Shot 2 (HENAU Geo):', shots.henau.diagnostics, 'Idle 0-spin:', geoIdle);

    // Shot 3: Demo Wi-Fi Overlay (d09) + Idle 0-spin check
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
    await waitForStableFrame(page, 1400);
    await page.screenshot({ path: path.join(OUT_DIR, '03_desktop_demo_wifi_badges.png') });
    const sandboxDprCap = await page.evaluate(() => {
      const canvases = Array.from(document.querySelectorAll('#stage canvas'));
      const c = canvases[canvases.length - 1];
      return c ? { canvasW: c.width, cssW: c.clientWidth, effectiveDpr: Number((c.width / Math.max(1, c.clientWidth)).toFixed(2)) } : null;
    });
    const sandboxIdle = await verifyIdleZeroSpin(page, 'window.__UCAN_APP__.engine', 600, 2000);
    shots.demoWifi = {
      file: 'public/verification/wave1/03_desktop_demo_wifi_badges.png',
      diagnostics: await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics()),
      sandboxDprCap,
      idleCheck: sandboxIdle,
    };
    console.log('Shot 3 (Demo Wi-Fi):', shots.demoWifi.diagnostics, 'DPR:', sandboxDprCap, 'Idle 0-spin:', sandboxIdle);

    // Shot 4: Demo X-Ray + Active 360 Orbit FPS check (d10)
    await page.evaluate(async () => {
      await window.__UCAN_APP__.setLayer('original');
      await window.__UCAN_APP__.selectBuilding('d10');
      await window.__UCAN_APP__.setOcclusion('xray_occluders');
      await window.__UCAN_APP__.engine.focusBuilding('d10', { angle: 'front', orbit: true });
    });
    await waitForStableFrame(page, 1200);
    const orbitPerf = await measureActiveOrbitFps(page, 'window.__UCAN_APP__.engine', 2000);
    await page.screenshot({ path: path.join(OUT_DIR, '04_desktop_demo_xray_d10.png') });
    shots.demoXray = {
      file: 'public/verification/wave1/04_desktop_demo_xray_d10.png',
      orbitPerf,
    };
    console.log('Shot 4 (Demo X-Ray Orbit):', orbitPerf);

    // Shot 5: G07 6-Floor Slice on d10 (4F ice-blue/white highlight)
    await page.evaluate(async () => {
      await window.__UCAN_APP__.setOcclusion('none');
      await window.__UCAN_APP__.setFloorSlice('d10', true, 'd10-F4');
    });
    await waitForStableFrame(page, 1400);
    await page.screenshot({ path: path.join(OUT_DIR, '05_desktop_demo_g07_slice_d10.png') });
    shots.demoSlice = {
      file: 'public/verification/wave1/05_desktop_demo_g07_slice_d10.png',
      diagnostics: await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics()),
    };
    console.log('Shot 5 (G07 Slice):', shots.demoSlice.diagnostics);

    await desktopCtx.close();

    // 2. Mobile H5 (390x844)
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
    attachAudit(mPage, audit);

    await mPage.goto(`${BASE_URL}/m/`, { waitUntil: 'networkidle' });
    await mPage.waitForFunction(() => Boolean(window.__UCAN_MOBILE__?.engine), { timeout: 20000 });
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
    await waitForStableFrame(mPage, 1400);
    await mPage.screenshot({ path: path.join(OUT_DIR, '06_mobile_h5_390x844.png') });
    const mobileIdle = await verifyIdleZeroSpin(mPage, 'window.__UCAN_MOBILE__.engine', 500, 1500);
    shots.mobileH5 = {
      file: 'public/verification/wave1/06_mobile_h5_390x844.png',
      diagnostics: await mPage.evaluate(() => window.__UCAN_MOBILE__.engine.getDiagnostics()),
      idleCheck: mobileIdle,
    };
    console.log('Shot 6 (Mobile H5):', shots.mobileH5.diagnostics, 'Idle 0-spin:', mobileIdle);

    await mobileCtx.close();

    const report = {
      verifiedAt: new Date().toISOString(),
      glInfo: launched.glInfo,
      audit,
      shots,
      checks: {
        geoIdleZeroSpin: geoIdle.passed,
        sandboxIdleZeroSpin: sandboxIdle.passed,
        mobileIdleZeroSpin: mobileIdle.passed,
        desktopDprCapped15: (sandboxDprCap?.effectiveDpr ?? 99) <= 1.51 && (desktopDprCap?.effectiveDpr ?? 99) <= 1.51,
        activeOrbitFpsPass: orbitPerf.measuredEngineFps >= 50,
        zeroExternalNetwork: audit.externalRequests.length === 0,
        zeroErrors: audit.httpErrors.length === 0 && audit.consoleErrors.length === 0 && audit.pageErrors.length === 0,
      },
    };
    fs.writeFileSync(path.join(OUT_DIR, 'wave1_report.json'), JSON.stringify(report, null, 2) + '\n');
    console.log('\n=== WAVE 1 SUMMARY ===\n', JSON.stringify(report.checks, null, 2));
    if (Object.values(report.checks).some((v) => !v)) process.exitCode = 1;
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
