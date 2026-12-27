#!/usr/bin/env node
/**
 * CPU-Optimized Multi-Core Parallel Playwright Renderer for kit/anim.py.
 *
 * Key CPU optimizations over sequential rendering:
 *  1. Parallel multi-core Chromium worker pool (splits frames into contiguous chunks,
 *     encodes segments concurrently, and losslessly concatenates with ffmpeg -c copy).
 *  2. Fast JPEG frame capture (--format jpeg, quality 92) via mjpeg pipe (~5-8x faster
 *     than lossless PNG zlib compression on CPU).
 *  3. Internal resolution scaling (renderScale 0.5 / 0.667 / 1.0) with WebGL pixelRatio
 *     & CSS zoom, upscaled cleanly to full 1080x1920 via FFmpeg Lanczos.
 *  4. Fast x264 presets (ultrafast / veryfast / fast) + zero-vsync Chromium flags.
 *  5. Injects window.__CPU_SCALE and window.__CPU_QUALITY so 3D templates automatically
 *     lower shadow-map sizes, PCSS taps, MSAA, and raymarch samples on CPU-only machines.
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

const scale = Math.max(0.25, Math.min(1.0, Number(renderScale) || 1.0));
// Ensure even dimensions for YUV420P / crisp CSS zoom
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
  if (clean === '/' || clean === '/index.html') {
    return htmlPath;
  }
  if (clean.startsWith('/vendor/three/addons/')) {
    return safeResolve(path.join(KIT, 'node_modules/three/examples/jsm'), clean.slice('/vendor/three/addons/'.length));
  }
  if (clean.startsWith('/vendor/three/')) {
    return safeResolve(path.join(KIT, 'node_modules/three/build'), clean.slice('/vendor/three/'.length));
  }
  if (clean.startsWith('/vendor/')) {
    const p = safeResolve(path.join(KIT, 'vendor'), clean.slice('/vendor/'.length));
    if (p && fs.existsSync(p)) return p;
    if (clean === '/vendor/gsap.min.js') {
      return path.join(KIT, 'node_modules/gsap/dist/gsap.min.js');
    }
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

// Cache static files in memory for zero-disk-I/O parallel workers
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
    process.env.GL !== 'hardware' && (three || (!process.env.DISPLAY && process.platform === 'linux'));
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
      // Automatically disable software MSAA on SwiftShader unless quality === 'high'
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

  return { context, page };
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
    '-framerate', String(fps),
    '-c:v', codec,
    '-i', '-',
  ];
  if (viewW !== width || viewH !== height) {
    args.push('-vf', `scale=${width}:${height}:flags=lanczos`);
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
    const { page } = await openTemplatePage(browser, viewW, viewH, actualScale, cpuQuality);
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

    for (let f = startFrame; f < endFrame; f++) {
      if (ffError) throw ffError;
      await seekFrame(page, f / fps);
      const { data } = await cdp.send('Page.captureScreenshot', captureParams);
      const buf = Buffer.from(data, 'base64');
      if (!ff.stdin.write(buf)) {
        await new Promise((r) => ff.stdin.once('drain', r));
      }
      sharedCounter.done += 1;
      if (sharedCounter.done % fps === 0 || sharedCounter.done === sharedCounter.total) {
        const elapsed = Date.now() - sharedCounter.tStart;
        const msPerFrame = (elapsed / sharedCounter.done).toFixed(0);
        console.log(
          `frame ${sharedCounter.done}/${sharedCounter.total} (${msPerFrame} ms/frame eff, ${numWorkers}w)`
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
    const totalFrames = Math.max(1, Math.round(duration * fps));
    const cpuCores = Math.max(1, os.cpus().length);
    const autoWorkers = totalFrames < 16 ? 1 : Math.min(cpuCores, 8, Math.max(1, Math.floor(totalFrames / 8)));
    const numWorkers = requestedWorkers > 0 ? Math.min(requestedWorkers, totalFrames) : autoWorkers;

    const sharedCounter = { done: 0, total: totalFrames, tStart: Date.now() };
    console.log(
      `[cpu-render] ${totalFrames} frames @ ${fps}fps | render=${viewW}x${viewH} -> ${width}x${height} | ` +
      `workers=${numWorkers} | fmt=${frameFormat} | x264=${x264Preset} | quality=${cpuQuality}`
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
    console.log(`wrote ${outVideo} (${totalFrames} frames @ ${fps} fps in ${(totalMs / 1000).toFixed(2)}s)`);
  }
} finally {
  server.close();
}
