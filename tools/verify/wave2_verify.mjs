#!/usr/bin/env node
/**
 * Wave 2 Real-Machine RTX 4060 WebGL Verification Harness.
 * Captures far overview + 360° close-up angles + FPS / DrawCalls / GLB size / 0-idle-spin /
 * zero external network checks across:
 *   1. HUEL Zhengdong (68 buildings + T1 sculpted landmarks)
 *   2. HENAU Longzihu (92 buildings + T1 sculpted landmarks)
 *   3. Demo Isolated Sandbox (24 buildings + sunken lake + G07 slice)
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '../..');
const OUT_DIR = path.join(ROOT, process.env.WAVE2_OUT_DIR || 'public/verification/wave2');
const CHROMIUM_EXEC = '/home/wang/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome';
const PORT = Number(process.env.VERIFY_PORT || 3143);
const BASE_URL = `http://127.0.0.1:${PORT}`;
const TARGETS = (process.env.WAVE2_TARGETS || 'huel,henau,demo').split(',').map((s) => s.trim()).filter(Boolean);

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

async function verifyIdleZeroSpin(page, settleMs = 1000, windowMs = 1800) {
  await wait(settleMs);
  const start = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics().renderCount ?? 0);
  await wait(windowMs);
  const end = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics().renderCount ?? 0);
  return { start, end, delta: end - start, passed: end - start === 0 };
}

async function measureOrbitFps(page, durationMs = 1800) {
  const start = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics().renderCount ?? 0);
  const t0 = Date.now();
  await wait(durationMs);
  const elapsed = (Date.now() - t0) / 1000;
  const diag = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics());
  return {
    measuredFps: Number((((diag.renderCount ?? 0) - start) / elapsed).toFixed(1)),
    drawCalls: diag.drawCalls,
    triangles: diag.triangles,
  };
}

function glbSizeMB(relPath) {
  const p = path.join(ROOT, relPath);
  return fs.existsSync(p) ? Number((fs.statSync(p).size / 1e6).toFixed(2)) : null;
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
    browser = await chromium.launch({
      executablePath: CHROMIUM_EXEC,
      headless: true,
      args: [
        '--no-sandbox', '--disable-setuid-sandbox', '--enable-webgl',
        '--ignore-gpu-blocklist', '--use-gl=angle', '--use-angle=gl-egl', '--enable-unsafe-swiftshader',
      ],
    });
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
    const audit = { externalRequests: [], httpErrors: [], consoleErrors: [], pageErrors: [] };
    await ctx.route('**/*', (route) => {
      const u = route.request().url();
      if (u.startsWith('data:') || u.startsWith('blob:')) return route.continue();
      const parsed = new URL(u);
      if (parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost') return route.continue();
      audit.externalRequests.push(u);
      return route.abort('blockedbyclient');
    });
    const page = await ctx.newPage();
    page.on('console', (m) => { if (m.type() === 'error') audit.consoleErrors.push(m.text()); });
    page.on('pageerror', (e) => audit.pageErrors.push(String(e)));
    page.on('response', (res) => {
      const u = res.url();
      if (!u.startsWith('data:') && !u.startsWith('blob:') && res.status() >= 400) {
        audit.httpErrors.push({ url: u, status: res.status() });
      }
    });

    await page.goto(`${BASE_URL}/`, { waitUntil: 'networkidle' });
    await page.waitForFunction(() => Boolean(window.__UCAN_APP__?.engine), { timeout: 20000 });
    await page.evaluate(() => window.__UCAN_APP__.engine.ready);
    await waitForStableFrame(page, 1200);

    const glInfo = await page.evaluate(() => {
      const c = document.createElement('canvas');
      const gl = c.getContext('webgl2') || c.getContext('webgl');
      const ext = gl?.getExtension('WEBGL_debug_renderer_info');
      return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'unknown';
    });
    console.log('WebGL GPU:', glInfo);

    const report = { verifiedAt: new Date().toISOString(), glInfo, campuses: {}, audit };

    // ---------- 1. HUEL ZHENGDONG ----------
    if (TARGETS.includes('huel') && fs.existsSync(path.join(ROOT, 'public/assets/models/huel-zhengdong.glb'))) {
      await page.evaluate(() => window.__UCAN_APP__.enterSite('site-huel-zhengdong', 'campus-huel-zhengdong'));
      await page.waitForFunction(
        () => window.__UCAN_APP__.engine.getDiagnostics().activeSiteId === 'site-huel-zhengdong' &&
              window.__UCAN_APP__.engine.getDiagnostics().buildingCount >= 65,
        { timeout: 30000 },
      );
      await waitForStableFrame(page, 2200);
      await page.screenshot({ path: path.join(OUT_DIR, 'huel_01_overview.png') });
      const huelDiag = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics());
      const huelIdle = await verifyIdleZeroSpin(page);

      const closeups = {};
      for (const [tag, bid, angle] of [
        ['huel_02_library', 'huel-bldg-574058103', 'front'],
        ['huel_03_southgate', 'huel-bldg-south-w', 'front'],
        ['huel_04_zhixing', 'huel-bldg-574058101', 'auto'],
        ['huel_05_clocktower', 'huel-bldg-central-ne', 'back'],
      ]) {
        await page.evaluate(async ([id, ang]) => {
          await window.__UCAN_APP__.selectBuilding(id, ang, false);
          if (id === 'huel-bldg-574058101') window.__UCAN_APP__.setOcclusion('xray_occluders');
          else window.__UCAN_APP__.setOcclusion('none');
        }, [bid, angle]);
        await waitForStableFrame(page, 1400);
        if (bid === 'huel-bldg-central-ne') {
          await page.evaluate(() => {
            const map = window.__UCAN_APP__.engine.map;
            // Center on Dingxin plaza midpoint between A (138,359) & B (41,325), looking SE (bearing 135)
            if (map) map.jumpTo({ center: [113.81434, 34.78556], bearing: 135, pitch: 64, zoom: 17.55 });
          });
          await waitForStableFrame(page, 1000);
        }
        await page.screenshot({ path: path.join(OUT_DIR, `${tag}.png`) });
        closeups[tag] = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics());
      }
      await page.evaluate(() => window.__UCAN_APP__.setOcclusion('none'));
      // Orbit FPS check around Library
      await page.evaluate(() => window.__UCAN_APP__.selectBuilding('huel-bldg-574058103', 'auto', true));
      await waitForStableFrame(page, 900);
      const huelOrbit = await measureOrbitFps(page, 1800);
      await page.screenshot({ path: path.join(OUT_DIR, 'huel_06_library_orbit.png') });

      report.campuses.huel = {
        baseGlbMB: glbSizeMB('public/assets/models/huel-zhengdong.glb'),
        landmarksMB: {
          library: glbSizeMB('public/assets/models/landmarks/huel-bldg-574058103.glb'),
          southGate: glbSizeMB('public/assets/models/landmarks/huel-bldg-south-w.glb'),
          zhixing: glbSizeMB('public/assets/models/landmarks/huel-bldg-574058101.glb'),
          clocktower: glbSizeMB('public/assets/models/landmarks/huel-bldg-central-ne.glb'),
        },
        overviewDiag: huelDiag,
        idleCheck: huelIdle,
        orbitPerf: huelOrbit,
      };
      console.log('HUEL verified:', JSON.stringify(report.campuses.huel));
    }

    // ---------- 2. HENAU LONGZIHU ----------
    if (TARGETS.includes('henau')) {
      await page.evaluate(() => window.__UCAN_APP__.enterSite('site-henau-longzihu', 'campus-henau-longzihu'));
      await page.waitForFunction(
        () => window.__UCAN_APP__.engine.getDiagnostics().activeSiteId === 'site-henau-longzihu' &&
              window.__UCAN_APP__.engine.getDiagnostics().buildingCount >= 90,
        { timeout: 30000 },
      );
      await waitForStableFrame(page, 2200);
      await page.screenshot({ path: path.join(OUT_DIR, 'henau_01_overview.png') });
      const henauDiag = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics());
      const henauIdle = await verifyIdleZeroSpin(page);

      for (const [tag, bid, angle] of [
        ['henau_02_library', 'henau-bldg-574091420', 'front'],
        ['henau_03_southgate', 'henau-bldg-1079770665', 'front'],
        ['henau_04_yinglin', 'henau-bldg-574392449', 'front'],
      ]) {
        await page.evaluate(async ([id, ang]) => {
          await window.__UCAN_APP__.selectBuilding(id, ang, false);
        }, [bid, angle]);
        await waitForStableFrame(page, 1600);
        await page.screenshot({ path: path.join(OUT_DIR, `${tag}.png`) });
      }
      await page.evaluate(() => window.__UCAN_APP__.selectBuilding('henau-bldg-574091420', 'auto', true));
      await waitForStableFrame(page, 900);
      const henauOrbit = await measureOrbitFps(page, 1800);
      await page.screenshot({ path: path.join(OUT_DIR, 'henau_05_library_orbit.png') });

      report.campuses.henau = {
        baseGlbMB: glbSizeMB('public/assets/models/henau-longzihu.glb'),
        landmarksMB: {
          library: glbSizeMB('public/assets/models/landmarks/henau-bldg-574091420.glb'),
          southGate: glbSizeMB('public/assets/models/landmarks/henau-bldg-1079770665.glb'),
          yinglin: glbSizeMB('public/assets/models/landmarks/henau-bldg-574392449.glb'),
        },
        overviewDiag: henauDiag,
        idleCheck: henauIdle,
        orbitPerf: henauOrbit,
      };
      console.log('HENAU verified:', JSON.stringify(report.campuses.henau));
    }

    // ---------- 3. DEMO ISOLATED SANDBOX ----------
    if (TARGETS.includes('demo')) {
      await page.evaluate(async () => {
        await window.__UCAN_APP__.enterDemo('east-demo');
        await window.__UCAN_APP__.setLayer('original');
      });
      await page.waitForFunction(
        () => window.__UCAN_APP__.engine.getDiagnostics().activeSiteId === 'site-demo-isolated' &&
              window.__UCAN_APP__.engine.getDiagnostics().buildingCount === 24,
        { timeout: 25000 },
      );
      await waitForStableFrame(page, 1400);
      await page.screenshot({ path: path.join(OUT_DIR, 'demo_01_overview.png') });
      const demoDiag = await page.evaluate(() => window.__UCAN_APP__.engine.getDiagnostics());
      const demoIdle = await verifyIdleZeroSpin(page);

      await page.evaluate(async () => {
        await window.__UCAN_APP__.selectBuilding('d10', 'auto', true);
      });
      await waitForStableFrame(page, 900);
      const demoOrbit = await measureOrbitFps(page, 1800);
      await page.screenshot({ path: path.join(OUT_DIR, 'demo_02_d10_closeup.png') });

      // Lake view (xihu-demo)
      await page.evaluate(async () => {
        await window.__UCAN_APP__.enterDemo('xihu-demo');
      });
      await waitForStableFrame(page, 1400);
      await page.screenshot({ path: path.join(OUT_DIR, 'demo_03_xihu_lake.png') });

      report.campuses.demo = {
        baseGlbMB: glbSizeMB('public/assets/models/demo-isolated.glb'),
        overviewDiag: demoDiag,
        idleCheck: demoIdle,
        orbitPerf: demoOrbit,
      };
      console.log('DEMO verified:', JSON.stringify(report.campuses.demo));
    }

    fs.writeFileSync(path.join(OUT_DIR, 'wave2_report.json'), JSON.stringify(report, null, 2) + '\n');
    console.log('\n=== WAVE 2 AUDIT ===', JSON.stringify(audit));
    if (audit.externalRequests.length || audit.httpErrors.length || audit.consoleErrors.length || audit.pageErrors.length) {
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
