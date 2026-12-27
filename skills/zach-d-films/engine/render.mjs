// CPU-Optimized Multi-Core Parallel Renderer for zach-d-films:
//   node render.mjs stills 0.5,3,7.2 out_dir       -> PNG stills
//   node render.mjs video out.mp4 [fps] [from] [to] -> parallel multi-core chunk render + lossless concat
// Env vars:
//   WORKERS=N (default: auto CPU cores), QUALITY=draft|balanced|high (default: balanced),
//   X264_PRESET=veryfast|ultrafast|fast (default: veryfast), GL=swiftshader|hardware
import { chromium } from 'playwright';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const types = { '.html': 'text/html', '.js': 'text/javascript', '.woff2': 'font/woff2', '.m4a': 'audio/mp4' };
const cache = new Map();
const server = http.createServer((req, res) => {
  let p;
  try { p = path.resolve(ROOT, '.' + path.posix.normalize('/' + decodeURIComponent(req.url.split('?')[0]))); } catch { res.writeHead(400); res.end(); return; }
  if (p.includes('\0') || (p !== ROOT && !p.startsWith(ROOT + path.sep))) { res.writeHead(403); res.end(); return; }
  if (cache.has(p)) {
    res.writeHead(200, { 'content-type': types[path.extname(p)] || 'application/octet-stream' });
    res.end(cache.get(p));
    return;
  }
  fs.readFile(p, (e, d) => {
    if (e) { res.writeHead(404); res.end(); return; }
    cache.set(p, d);
    res.writeHead(200, { 'content-type': types[path.extname(p)] || 'application/octet-stream' });
    res.end(d);
  });
}).listen(0, '127.0.0.1');
if (!server.listening) await new Promise((ok, fail) => { server.once('listening', ok); server.once('error', fail); });
const port = server.address().port;

const QUALITY = process.env.QUALITY || 'balanced';
const X264_PRESET = process.env.X264_PRESET || (QUALITY === 'draft' || QUALITY === 'turbo' ? 'ultrafast' : 'veryfast');
const GRADE = process.env.GRADE || 'none';
const GL_ARGS = process.env.GL === 'hardware'
  ? ['--enable-gpu']
  : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'];
const BR = process.env.ANIM_BROWSER || (process.platform === 'win32' ? 'chrome' : 'bundled');

const launchBrowser = () => {
  const opts = {
    ...(BR === 'bundled' ? {} : { channel: BR }),
    args: [
      ...GL_ARGS,
      '--ignore-gpu-blocklist',
      '--no-sandbox',
      '--disable-dev-shm-usage',
      '--disable-gpu-vsync',
      '--disable-frame-rate-limit',
      '--disable-background-timer-throttling',
    ],
  };
  return chromium.launch(opts).catch(e => {
    if (process.env.ANIM_BROWSER || BR === 'bundled') throw e;
    console.log(`[render] could not start ${BR}; using Playwright's Chromium`);
    return chromium.launch({ args: opts.args });
  });
};

const [mode, a, b, c, d] = process.argv.slice(2);
const pageQ = QUALITY === 'turbo' ? 'draft' : QUALITY;

if (mode === 'stills') {
  const browser = await launchBrowser();
  const page = await browser.newPage({ viewport: { width: 720, height: 1280 } });
  page.on('console', m => { if (m.type() === 'error') console.log('[page]', m.text()); });
  page.on('pageerror', e => console.log('[pageerror]', e.message));
  await page.goto(`http://127.0.0.1:${port}/index.html?render=1&quality=${pageQ}`);
  await page.waitForFunction(() => window.renderAt && window.ready);
  await page.evaluate(() => window.ready);
  fs.mkdirSync(b, { recursive: true });
  for (const t of a.split(',').map(Number)) {
    const t0 = Date.now();
    await page.evaluate(tt => window.renderAt(tt), t);
    fs.writeFileSync(path.join(b, `t_${t.toFixed(2)}.png`), await page.screenshot({ clip: { x: 0, y: 0, width: 720, height: 1280 }, type: 'png' }));
    console.log('still', t, Date.now() - t0, 'ms');
  }
  await browser.close();
} else {
  const outFps = Number(b || 30);
  const renderFps = Math.min(outFps, Number(process.env.RENDER_FPS || (QUALITY === 'turbo' ? 15 : outFps)));
  const probeBrowser = await launchBrowser();
  const probePage = await probeBrowser.newPage({ viewport: { width: 720, height: 1280 } });
  await probePage.goto(`http://127.0.0.1:${port}/index.html?render=1&quality=${pageQ}`);
  await probePage.waitForFunction(() => window.DURATION != null);
  const dur = await probePage.evaluate(() => window.DURATION);
  await probeBrowser.close();

  const from = Number(c || 0), to = Math.min(Number(d || dur), dur);
  const n0 = Math.round(from * renderFps), n1 = Math.floor(to * renderFps);
  const totalFrames = Math.max(1, n1 - n0);
  const cpuCores = Math.max(1, os.cpus().length);
  const reqWorkers = Number(process.env.WORKERS || 0);
  const idealSwift = Math.max(1, Math.min(Math.floor(cpuCores / 2), 4));
  const workers = reqWorkers > 0 ? Math.min(reqWorkers, totalFrames) : (totalFrames < 12 ? 1 : idealSwift);
  const ffThreads = Math.max(1, Math.floor(cpuCores / workers));
  const T0 = Date.now();
  let done = 0;
  console.log(`[zach-cpu] ${totalFrames} cap-frames (${renderFps}->${outFps}fps) | workers=${workers} | quality=${QUALITY} | grade=${GRADE}`);

  async function runChunk(sFrame, eFrame, outFile) {
    const browser = await launchBrowser();
    try {
      const page = await browser.newPage({ viewport: { width: 720, height: 1280 } });
      await page.goto(`http://127.0.0.1:${port}/index.html?render=1&quality=${pageQ}`);
      await page.waitForFunction(() => window.renderAt && window.ready);
      await page.evaluate(() => window.ready);
      const cdp = await page.context().newCDPSession(page);
      const ffArgs = ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(renderFps), '-c:v', 'mjpeg', '-i', '-'];
      const vf = [];
      if (renderFps < outFps) vf.push(`framerate=fps=${outFps}:interp_start=0:interp_end=255:scene=8.2`);
      if (GRADE === 'cinematic') {
        const pre = vf.length ? `${vf.join(',')},` : '';
        ffArgs.push(
          '-filter_complex',
          `[0:v]${pre}split=2[b][h];[h]lutyuv=y='if(gt(val,185),(val-185)*2.8,0)':u=128:v=128,gblur=sigma=12[bl];[b][bl]blend=all_mode=screen:all_opacity=0.24,eq=contrast=1.05:saturation=1.08,vignette=angle=PI/5.2[vout]`,
          '-map', '[vout]'
        );
      } else if (vf.length) {
        ffArgs.push('-vf', vf.join(','));
      }
      ffArgs.push('-c:v', 'libx264', '-preset', X264_PRESET, '-crf', '18', '-threads', String(ffThreads), '-pix_fmt', 'yuv420p', outFile);
      const ff = spawn('ffmpeg', ffArgs, { stdio: ['pipe', 'inherit', 'inherit'] });
      for (let n = sFrame; n < eFrame; n++) {
        await page.evaluate(tt => window.renderAt(tt), n / renderFps);
        const { data } = await cdp.send('Page.captureScreenshot', {
          format: 'jpeg', quality: 90, optimizeForSpeed: true, clip: { x: 0, y: 0, width: 720, height: 1280, scale: 1 },
        });
        if (!ff.stdin.write(Buffer.from(data, 'base64'))) await new Promise(r => ff.stdin.once('drain', r));
        done += 1;
        if (done % renderFps === 0 || done === totalFrames) {
          console.log(`frame ${done}/${totalFrames} (${((Date.now() - T0) / done).toFixed(0)} ms/cap-frame eff, ${workers}w)`);
        }
      }
      ff.stdin.end();
      const code = await new Promise(r => ff.on('close', r));
      if (code !== 0) throw new Error(`ffmpeg failed with code ${code}`);
    } finally {
      await browser.close();
    }
  }

  if (workers === 1) {
    await runChunk(n0, n1, a);
  } else {
    const segDir = fs.mkdtempSync(path.join(os.tmpdir(), 'zach_segs_'));
    try {
      const segFiles = [];
      const jobs = [];
      for (let w = 0; w < workers; w++) {
        const f0 = n0 + Math.floor((w * totalFrames) / workers);
        const f1 = n0 + Math.floor(((w + 1) * totalFrames) / workers);
        if (f1 <= f0) continue;
        const seg = path.join(segDir, `seg_${String(w).padStart(2, '0')}.mp4`);
        segFiles.push(seg);
        jobs.push(runChunk(f0, f1, seg));
      }
      await Promise.all(jobs);
      const listPath = path.join(segDir, 'concat.txt');
      fs.writeFileSync(listPath, segFiles.map(p => `file '${p.replace(/'/g, "'\\''")}'`).join('\n'));
      const concat = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', listPath, '-c', 'copy', '-movflags', '+faststart', a], { stdio: 'inherit' });
      const code = await new Promise(r => concat.on('close', r));
      if (code !== 0) throw new Error(`ffmpeg concat exited ${code}`);
    } finally {
      fs.rmSync(segDir, { recursive: true, force: true });
    }
  }
}
server.close();
