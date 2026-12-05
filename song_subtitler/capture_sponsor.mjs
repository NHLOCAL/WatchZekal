/** Render the repository's own HTML credit to a silent 1280×720, 25 FPS MP4. */
import { spawn } from 'node:child_process';
import fs from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';

const [browser, htmlPath, secondsStr, output] = process.argv.slice(2);
const seconds = Number(secondsStr);
const width = 1280, height = 720, fps = 25;
if (!browser || !htmlPath || !output || !Number.isInteger(seconds) || seconds < 1 || seconds > 30) {
  throw Error('Usage: node capture_sponsor.mjs CHROMIUM SPONSOR.html SECONDS OUTPUT.mp4');
}
const html = resolve(htmlPath);
const dir = dirname(html);
const assets = [
  ['../fonts/Assistant-Regular.ttf', 'font/ttf'],
  ['../fonts/Assistant-Bold.ttf', 'font/ttf'],
  ['alefbot-logo.png', 'image/png'],
];
let markup = await fs.readFile(html, 'utf8');
for (const [file, type] of assets) {
  if (!markup.includes(file)) throw Error('Missing sponsor asset reference: ' + file);
  const bytes = await fs.readFile(join(dir, file));
  markup = markup.replaceAll(file, 'data:' + type + ';base64,' + bytes.toString('base64'));
}

const profile = await fs.mkdtemp(join(dirname(resolve(output)), 'chromium-'));
const args = [
  '--headless', '--disable-gpu', '--disable-background-networking', '--disable-component-update',
  '--disable-sync', '--disable-default-apps', '--no-first-run', '--no-default-browser-check',
  '--hide-scrollbars', '--force-device-scale-factor=1', '--window-size=' + width + ',' + height,
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost',
  '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0', '--user-data-dir=' + profile,
  'about:blank',
];
if (process.env.WATCHZEKAL_CHROMIUM_NO_SANDBOX === '1') args.unshift('--no-sandbox');
const child = spawn(browser, args, { stdio: ['ignore', 'ignore', 'pipe'] });
let browserLog = '', browserStopped = false, enc, encDone, ws;
child.stderr.on('data', chunk => browserLog = (browserLog + chunk).slice(-2000));
child.on('error', error => { browserStopped = true; browserLog += error.message; });
const childExit = new Promise(done => child.on('close', () => { browserStopped = true; done(); }));

async function endpoint() {
  for (let attempt = 0; attempt < 150 && !browserStopped; attempt++) {
    try {
      const [port, path] = (await fs.readFile(join(profile, 'DevToolsActivePort'), 'utf8')).trim().split(/\r?\n/);
      if (/^[0-9]+$/.test(port) && /^\/devtools\/browser\/[a-f0-9-]+$/.test(path)) {
        return 'ws://127.0.0.1:' + port + path;
      }
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
    }
    await delay(100);
  }
  throw Error('Chromium did not start: ' + browserLog);
}

const pending = new Map();
let commandId = 0;
const describe = detail => detail.exception?.description || detail.text || 'evaluation failed';
function request(method, params = {}, sessionId) {
  return new Promise((resolve, reject) => {
    const id = ++commandId;
    const timeout = setTimeout(() => {
      pending.delete(id);
      reject(Error('Chromium timed out: ' + method));
    }, 12000);
    pending.set(id, { resolve, reject, timeout });
    try { ws.send(JSON.stringify({ id, method, params, sessionId })); }
    catch (error) { clearTimeout(timeout); pending.delete(id); reject(error); }
  });
}

try {
  ws = new WebSocket(await endpoint());
  await new Promise((done, fail) => {
    const timeout = setTimeout(() => fail(Error('Chromium WebSocket did not connect')), 5000);
    ws.addEventListener('open', () => { clearTimeout(timeout); done(); }, { once: true });
    ws.addEventListener('error', () => { clearTimeout(timeout); fail(Error('Chromium WebSocket error')); }, { once: true });
  });
  ws.addEventListener('close', () => {
    for (const entry of pending.values()) { clearTimeout(entry.timeout); entry.reject(Error('Chromium connection closed')); }
    pending.clear();
  });
  ws.addEventListener('message', event => {
    const data = JSON.parse(event.data), entry = pending.get(data.id);
    if (!entry) return;
    clearTimeout(entry.timeout);
    pending.delete(data.id);
    if (data.error) entry.reject(Error(data.error.message));
    else entry.resolve(data.result);
  });
  const targets = await request('Target.getTargets');
  const existing = targets.targetInfos.find(target => target.type === 'page' && target.url === 'about:blank');
  const { targetId } = existing || await request('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await request('Target.attachToTarget', { targetId, flatten: true });
  const page = (method, params) => request(method, params, sessionId);
  const evaluate = async expression => {
    const value = await page('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (value.exceptionDetails) throw Error(describe(value.exceptionDetails));
    return value.result.value;
  };
  await page('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  await page('Network.enable');
  await page('Network.setBlockedURLs', { urls: ['http://*','https://*','ws://*','wss://*','file://*'] });
  const frame = await page('Page.getFrameTree');
  await page('Page.setDocumentContent', { frameId: frame.frameTree.frame.id, html: markup });
  await evaluate(`(async () => {
    const loaded = await Promise.all([document.fonts.load('400 47px Assistant','אב'),
      document.fonts.load('700 112px Assistant','אב'), ...Array.from(document.images, i => i.decode())]);
    const box = document.querySelector('main').getBoundingClientRect();
    if (typeof window.renderAt !== 'function' || box.width !== ${width} || box.height !== ${height} ||
        !loaded[0].length || !loaded[1].length || !document.querySelector('.mark img')?.naturalWidth)
      throw Error('Sponsor HTML, fonts, logo, or viewport did not initialize');
    return true;
  })()`);

  enc = spawn('ffmpeg', ['-nostdin', '-v', 'error', '-f', 'image2pipe', '-framerate', String(fps),
    '-c:v', 'mjpeg', '-i', 'pipe:0', '-an', '-c:v', 'libx264', '-tune', 'stillimage',
    '-preset', 'veryfast', '-crf', '15', '-threads:v', '2', '-pix_fmt', 'yuv420p',
    '-movflags', '+faststart', output], { stdio: ['pipe', 'ignore', 'pipe'] });
  let encoderLog = '';
  enc.stderr.on('data', chunk => encoderLog = (encoderLog + chunk).slice(-2000));
  enc.stdin.on('error', error => { encoderLog += error.message; });
  encDone = new Promise(done => {
    enc.on('error', error => { encoderLog += error.message; done(false); });
    enc.on('close', code => done(code === 0));
  });
  for (let i = 0; i < fps * seconds; i++) {
    // Stretch the approved ten-second HTML timeline if a different screen duration was explicitly configured.
    await evaluate('window.renderAt(' + (i * 10 / (fps * seconds)) + ');');
    const frame = await page('Page.captureScreenshot', { format: 'jpeg', quality: 94,
      clip: { x: 0, y: 0, width, height, scale: 1 }, captureBeyondViewport: false, fromSurface: true });
    await new Promise((done, fail) => enc.stdin.write(Buffer.from(frame.data, 'base64'), error => error ? fail(error) : done()));
  }
  enc.stdin.end();
  if (!await encDone) throw Error('Could not encode the sponsor: ' + encoderLog);
} finally {
  if (enc && enc.exitCode === null) { enc.stdin.destroy(); enc.kill(); }
  if (encDone) await encDone;
  if (ws) ws.close();
  if (!browserStopped) child.kill();
  await Promise.race([childExit, delay(1500)]);
  if (!browserStopped) { child.kill('SIGKILL'); await childExit; }
  await fs.rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
}
