#!/usr/bin/env node
/**
 * CPU-Optimized Multi-Core Parallel Playwright Renderer for kit/anim.py.
 *
 * Key CPU optimizations:
 *  1. Engine-aware worker pool: uses all CPU cores for 2D/GSAP/SVG, and floor(cores/2)
 *     (capped at 4) for 3D SwiftShader WebGL to prevent SwiftShader internal thread thrashing.
 *  2. Fast CDP JPEG frame capture (quality 88-96, optimizeForSpeed) piped via mjpeg.
 *  3. Render-FPS decimation + FFmpeg SIMD interpolation (--preset turbo: 15fps -> 30fps
 *     smooth blend, cutting WebGL frames in HALF).
 *  4. FFmpeg SIMD `--grade cinematic` pass (soft Gaussian highlight bloom + filmic contrast
 *     + vignette + micro-sharpening in ~4 ms/frame — 100x faster than WebGL EffectComposer!).
 *  5. Duplicate-frame skipping via optional window.getFrameKey(t, frameIndex) (0 ms for holds).
 *  6. Serves /vendor/cpu_upgrade.js for CPU-engineered 10-pass `/upgrade` scenes.
 */
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const KIT = path.dirname(fileURLToPath(import.meta.url));
const cfgPath = process.argv[2];
if (!cfgPath) {
  console.error('Usage: node kit/render.mjs <config.json>');
  process.exit(2);
}

const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
const {
  htmlPath,
  extraRoots = [],
  width = 1080,
  height = 1920,
  fps = 30,
  renderFps: rawRenderFps = null,
  interp = 'none',
  grade = 'none',
  duration = 4.0,
  three = false,
  snaps = null,
  snapDir = null,
  outVideo = null,
  renderScale = 1.0,
  cpuQuality = 'balanced',
  workers: requestedWorkers = 0,
  frameFormat = 'jpeg',
  jpegQuality = 92,
  x264Preset = 'veryfast',
  crf = 18,
} = cfg;

const renderFps = Math.max(1, Math.min(fps, Number(rawRenderFps) || fps));
const scale = Math.max(0.25, Math.min(1.0, Number(renderScale) || 1.0));
const viewW = Math.max(64, Math.round((width * scale) / 2) * 2);
const viewH = Math.max(64, Math.round((height * scale) / 2) * 2);
const actualScale = viewW / width;

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.ttf': 'font/ttf',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
};

function safeResolve(baseDir, relPath) {
  const full = path.resolve(baseDir, '.' + path.posix.normalize('/' + relPath));
  if (full.includes('\0')) return null;
  if (full !== baseDir && !full.startsWith(baseDir + path.sep)) return null;
  return full;
}

function resolveRequest(urlPath) {
  const clean = decodeURIComponent(urlPath.split('?')[0]);
  if (clean === '/' || clean === '/index.html') return htmlPath;
  if (clean === '/vendor/cpu_upgrade.js') return path.join(KIT, 'cpu_upgrade.js');
  if (clean.startsWith('/vendor/three/addons/')) {
    return safeResolve(path.join(KIT, 'node_modules/three/examples/jsm'), clean.slice('/vendor/three/addons/'.length));
  }
  if (clean.startsWith('/vendor/three/')) {
    return safeResolve(path.join(KIT, 'node_modules/three/build'), clean.slice('/vendor/three/'.length));
  }
  if (clean.startsWith('/vendor/')) {
    const p = safeResolve(path.join(KIT, 'vendor'), clean.slice('/vendor/'.length));
    if (p && fs.existsSync(p)) return p;
    if (clean === '/vendor/gsap.min.js') return path.join(KIT, 'node_modules/gsap/dist/gsap.min.js');
  }
  if (clean.startsWith('/fonts/')) {
    const p = safeResolve(path.join(KIT, 'fonts'), clean.slice('/fonts/'.length));
    if (p && fs.existsSync(p)) return p;
  }
  for (const root of extraRoots) {
    const p = safeResolve(root, clean);
    if (p && fs.existsSync(p) && fs.statSync(p).isFile()) return p;
  }
  return null;
}

const fileCache = new Map();
function readCached(filePath) {
  let buf = fileCache.get(filePath);
  if (!buf) {
    buf = fs.readFileSync(filePath);
    fileCache.set(filePath, buf);
  }
  return buf;
}

const server = http.createServer((req, res) => {
  try {
    const filePath = resolveRequest(req.url || '/');
    if (!filePath || !fs.existsSync(filePath)) {
      res.writeHead(404);
      res.end('Not found');
      return;
    }
    const ext = path.extname(filePath).toLowerCase();
    const buf = readCached(filePath);
    res.writeHead(200, {
      'Content-Type': MIME[ext] || 'application/octet-stream',
      'Content-Length': buf.length,
      'Cache-Control': 'public, max-age=3600',
    });
    res.end(buf);
  } catch (err) {
    res.writeHead(500);
    res.end(String(err));
  }
});

await new Promise((resolve, reject) => {
  server.once('listening', resolve);
  server.once('error', reject);
  server.listen(0, '127.0.0.1');
});

const { port } = server.address();

function findBrowserLaunchOptions() {
  const args = [
    '--ignore-gpu-blocklist',
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--autoplay-policy=no-user-gesture-required',
    '--disable-gpu-vsync',
    '--disable-frame-rate-limit',
    '--disable-background-timer-throttling',
    '--disable-renderer-backgrounding',
    '--disable-ipc-flooding-protection',
    '--disable-extensions',
    '--mute-audio',
  ];
  const useSwift =
    process.env.GL === 'swiftshader' ||
    (process.env.GL !== 'hardware' && (three || (!process.env.DISPLAY && process.platform === 'linux')));
  if (useSwift) {
    args.push('--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader');
  } else {
    args.push('--enable-gpu');
  }

  const opts = { headless: true, args };
  const custom = process.env.ANIM_BROWSER;
  if (custom && custom !== 'bundled') {
    opts.channel = custom;
  } else if (!fs.existsSync(chromium.executablePath())) {
    for (const candidate of ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser']) {
      if (fs.existsSync(candidate)) {
        opts.executablePath = candidate;
        break;
      }
    }
  }
  return opts;
}

async function openTemplatePage(browser, vpW, vpH, initScale, initQuality) {
  const context = await browser.newContext({
    viewport: { width: vpW, height: vpH },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  const pageErrors = [];

  await page.addInitScript(
    ({ s, q, disableAA }) => {
      window.__kitSeekReady = false;
      window.__hfThreeTime = 0;
      window.__CPU_SCALE = s;
      window.__CPU_QUALITY = q;
      const origAdd = window.addEventListener.bind(window);
      window.addEventListener = function (type, listener, options) {
        if (type === 'hf-seek') window.__kitSeekReady = true;
        return origAdd(type, listener, options);
      };
      if (disableAA) {
        const origGetContext = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function (type, attrs) {
          if (type === 'webgl' || type === 'webgl2' || type === 'experimental-webgl') {
            attrs = Object.assign({}, attrs || {}, { antialias: false });
          }
          return origGetContext.call(this, type, attrs);
        };
      }
    },
    { s: initScale, q: initQuality, disableAA: initQuality !== 'high' }
  );

  page.on('pageerror', (err) => {
    pageErrors.push(err.message);
    console.error('[pageerror]', err.message);
  });
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      pageErrors.push(msg.text());
      console.error('[console.error]', msg.text());
    }
  });

  await page.goto(`http://127.0.0.1:${port}/index.html`, { waitUntil: 'networkidle', timeout: 60000 });

  await page.waitForFunction(
    () => {
      const hasGsap = Boolean(window.__timelines && window.__timelines.main);
      const hasSeek = Boolean(window.__kitSeekReady);
      if (!hasGsap && !hasSeek) return false;
      if ('__built' in window && !window.__built) return false;
      return true;
    },
    null,
    { timeout: 120000 }
  );

  await page.evaluate(
    async ({ s }) => {
      if (s < 0.999) {
        document.documentElement.style.zoom = String(s);
        document.documentElement.style.overflow = 'hidden';
      }
      if (document.fonts && document.fonts.ready) {
        await document.fonts.ready;
      }
      if (window.__hf && window.__hf.buildReady) {
        await Promise.all(Object.values(window.__hf.buildReady));
      }
    },
    { s: initScale }
  );

  if (pageErrors.length > 0) {
    throw new Error(`Template threw errors during load: ${pageErrors.join(' | ')}`);
  }

  const hasFrameKey = await page.evaluate(() => typeof window.getFrameKey === 'function');
  return { context, page, hasFrameKey };
}

async function seekFrame(page, t) {
  await page.evaluate(async (time) => {
    window.__hfThreeTime = time;
    if (window.__timelines && window.__timelines.main) {
      window.__timelines.main.pause(time, false);
    }
    window.dispatchEvent(new CustomEvent('hf-seek', { detail: { time } }));
    await new Promise((r) => requestAnimationFrame(() => r()));
  }, t);
}

function buildFfmpegArgs(outFile, numWorkers) {
  const codec = frameFormat === 'png' ? 'png' : 'mjpeg';
  const args = [
    '-y',
    '-v', 'error',
    '-f', 'image2pipe',
    '-framerate', String(renderFps),
    '-c:v', codec,
    '-i', '-',
  ];

  // Build video filter graph: upscale -> optional FPS interpolation -> optional SIMD cinematic bloom/grade
  const preFilters = [];
  if (viewW !== width || viewH !== height) {
    preFilters.push(`scale=${width}:${height}:flags=lanczos`);
  }
  if (renderFps < fps) {
    if (interp === 'blend') {
      preFilters.push(`framerate=fps=${fps}:interp_start=0:interp_end=255:scene=8.2`);
    } else if (interp === 'dup') {
      preFilters.push(`fps=${fps}`);
    }
  }

  if (grade === 'cinematic') {
    // Native C/SIMD cinematic Pass 10: highlight-only soft Gaussian bloom + filmic contrast + vignette (~4ms/frame!)
    const pre = preFilters.length ? `${preFilters.join(',')},` : '';
    const fc =
      `[0:v]${pre}split=2[base][hi];` +
      `[hi]lutyuv=y='if(gt(val,185),(val-185)*2.8,0)':u=128:v=128,gblur=sigma=14[bloom];` +
      `[base][bloom]blend=all_mode=screen:all_opacity=0.26,` +
      `eq=contrast=1.05:saturation=1.09:brightness=0.01,` +
      `vignette=angle=PI/5.2,` +
      `unsharp=3:3:0.35:3:3:0.0[vout]`;
    args.push('-filter_complex', fc, '-map', '[vout]');
  } else if (preFilters.length > 0) {
    args.push('-vf', preFilters.join(','));
  }

  const ffThreads = Math.max(1, Math.floor(os.cpus().length / Math.max(1, numWorkers)));
  args.push(
    '-c:v', 'libx264',
    '-preset', x264Preset,
    '-crf', String(crf),
    '-threads', String(ffThreads),
    '-pix_fmt', 'yuv420p',
    '-movflags', '+faststart',
    outFile
  );
  return args;
}

async function renderChunk(workerId, startFrame, endFrame, outFile, numWorkers, sharedCounter) {
  const browser = await chromium.launch(findBrowserLaunchOptions());
  try {
    const { page, hasFrameKey } = await openTemplatePage(browser, viewW, viewH, actualScale, cpuQuality);
    const cdp = await page.context().newCDPSession(page);
    const ff = spawn('ffmpeg', buildFfmpegArgs(outFile, numWorkers), {
      stdio: ['pipe', 'inherit', 'inherit'],
    });
    let ffError = null;
    ff.on('error', (e) => { ffError = e; });

    const captureParams =
      frameFormat === 'png'
        ? { format: 'png', clip: { x: 0, y: 0, width: viewW, height: viewH, scale: 1 } }
        : {
            format: 'jpeg',
            quality: jpegQuality,
            optimizeForSpeed: true,
            clip: { x: 0, y: 0, width: viewW, height: viewH, scale: 1 },
          };

    let lastKey = null;
    let lastBuf = null;

    for (let f = startFrame; f < endFrame; f++) {
      if (ffError) throw ffError;
      const t = f / renderFps;
      let buf = null;

      if (hasFrameKey) {
        const key = await page.evaluate(([tm, fi]) => window.getFrameKey(tm, fi), [t, f]);
        if (key != null && key === lastKey && lastBuf) {
          buf = lastBuf;
          sharedCounter.skipped += 1;
        } else {
          lastKey = key;
        }
      }

      if (!buf) {
        await seekFrame(page, t);
        const { data } = await cdp.send('Page.captureScreenshot', captureParams);
        buf = Buffer.from(data, 'base64');
        lastBuf = buf;
      }

      if (!ff.stdin.write(buf)) {
        await new Promise((r) => ff.stdin.once('drain', r));
      }
      sharedCounter.done += 1;
      if (sharedCounter.done % renderFps === 0 || sharedCounter.done === sharedCounter.total) {
        const elapsed = Date.now() - sharedCounter.tStart;
        const msPerFrame = (elapsed / sharedCounter.done).toFixed(0);
        const skipNote = sharedCounter.skipped > 0 ? `, skipped=${sharedCounter.skipped}` : '';
        console.log(
          `frame ${sharedCounter.done}/${sharedCounter.total} (${msPerFrame} ms/cap-frame eff, ${numWorkers}w${skipNote})`
        );
      }
    }
    ff.stdin.end();
    const exitCode = await new Promise((r) => ff.on('close', r));
    if (exitCode !== 0) {
      throw new Error(`ffmpeg worker ${workerId} exited with code ${exitCode}`);
    }
  } finally {
    await browser.close();
  }
}

try {
  if (snaps && snaps.length > 0) {
    fs.mkdirSync(snapDir, { recursive: true });
    const browser = await chromium.launch(findBrowserLaunchOptions());
    try {
      const { page } = await openTemplatePage(browser, viewW, viewH, actualScale, cpuQuality);
      for (const t of snaps) {
        const t0 = Date.now();
        await seekFrame(page, t);
        const outPng = path.join(snapDir, `snap_${t.toFixed(2).replace('.', '_')}.png`);
        await page.screenshot({
          path: outPng,
          clip: { x: 0, y: 0, width: viewW, height: viewH },
          type: 'png',
          timeout: 120000,
        });
        console.log(`snap t=${t.toFixed(2)}s -> ${outPng} (${Date.now() - t0} ms)`);
      }
    } finally {
      await browser.close();
    }
  } else if (outVideo) {
    const outAbs = path.resolve(outVideo);
    fs.mkdirSync(path.dirname(outAbs), { recursive: true });
    const totalFrames = Math.max(1, Math.round(duration * renderFps));
    const cpuCores = Math.max(1, os.cpus().length);
    // For SwiftShader 3D, cap workers at floor(cores/2) (max 4) to avoid SwiftShader thread thrashing!
    const idealMax = three ? Math.max(1, Math.min(Math.floor(cpuCores / 2), 4)) : Math.min(cpuCores, 8);
    const autoWorkers = totalFrames < 12 ? 1 : Math.min(idealMax, Math.max(1, Math.floor(totalFrames / 6)));
    const numWorkers = requestedWorkers > 0 ? Math.min(requestedWorkers, totalFrames) : autoWorkers;

    const sharedCounter = { done: 0, skipped: 0, total: totalFrames, tStart: Date.now() };
    console.log(
      `[cpu-render] ${totalFrames} cap-frames @ ${renderFps}fps->${fps}fps (${interp}) | ` +
      `render=${viewW}x${viewH}->${width}x${height} | workers=${numWorkers} | ` +
      `x264=${x264Preset} | grade=${grade} | quality=${cpuQuality}`
    );

    if (numWorkers === 1) {
      await renderChunk(0, 0, totalFrames, outAbs, 1, sharedCounter);
    } else {
      const segDir = fs.mkdtempSync(path.join(os.tmpdir(), 'anim_segs_'));
      try {
        const jobs = [];
        const segFiles = [];
        for (let w = 0; w < numWorkers; w++) {
          const f0 = Math.floor((w * totalFrames) / numWorkers);
          const f1 = Math.floor(((w + 1) * totalFrames) / numWorkers);
          if (f1 <= f0) continue;
          const segPath = path.join(segDir, `seg_${String(w).padStart(2, '0')}.mp4`);
          segFiles.push(segPath);
          jobs.push(renderChunk(w, f0, f1, segPath, numWorkers, sharedCounter));
        }
        await Promise.all(jobs);

        const listPath = path.join(segDir, 'concat.txt');
        fs.writeFileSync(listPath, segFiles.map((p) => `file '${p.replace(/'/g, "'\\''")}'`).join('\n'));
        const concat = spawn(
          'ffmpeg',
          ['-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', listPath, '-c', 'copy', '-movflags', '+faststart', outAbs],
          { stdio: 'inherit' }
        );
        const code = await new Promise((r) => concat.on('close', r));
        if (code !== 0) throw new Error(`ffmpeg concat exited with code ${code}`);
      } finally {
        fs.rmSync(segDir, { recursive: true, force: true });
      }
    }
    const totalMs = Date.now() - sharedCounter.tStart;
    console.log(`wrote ${outVideo} (${totalFrames} captured -> ${fps} fps in ${(totalMs / 1000).toFixed(2)}s)`);
  }
} finally {
  server.close();
}
