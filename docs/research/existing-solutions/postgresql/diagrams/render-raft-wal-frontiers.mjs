// Render the three HTML models as PNGs for GitHub Markdown.
// Requires Node.js 22+ and Chrome/Chromium. No npm dependencies.
// Run: node docs/research/existing-solutions/postgresql/diagrams/render-raft-wal-frontiers.mjs
// Optional: PGIRAFFE_CHROME_BIN and PGIRAFFE_BROWSER_CACHE.
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const output = path.dirname(fileURLToPath(import.meta.url));
const source = path.resolve(output, '../raft-wal-frontiers.html');
const scratch = fs.mkdtempSync(path.join(process.env.PGIRAFFE_BROWSER_CACHE || os.tmpdir(), 'pgiraffe-frontiers-'));
const profile = path.join(scratch, 'profile');
fs.mkdirSync(profile);
const log = fs.openSync(path.join(scratch, 'chrome.log'), 'w');
const chrome = spawn(process.env.PGIRAFFE_CHROME_BIN || 'google-chrome', [
  '--headless=new', '--no-sandbox', '--disable-gpu', '--disable-background-networking',
  '--disable-extensions', '--no-first-run', '--no-default-browser-check',
  `--user-data-dir=${profile}`, '--remote-debugging-port=0', 'about:blank',
], { stdio: ['ignore', log, log] });
let launchError;
chrome.on('error', error => { launchError = error; });
let ws;
let id = 0;
const pending = new Map();
const errors = [];
const remoteRequests = [];
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    const requestId = ++id;
    const timer = setTimeout(() => { pending.delete(requestId); reject(new Error(`CDP timeout: ${method}`)); }, 15000);
    pending.set(requestId, { resolve, reject, timer });
    ws.send(JSON.stringify({ id: requestId, method, params }));
  });
}

async function evaluate(expression) {
  const result = await call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
  return result.result.value;
}

try {
  const active = path.join(profile, 'DevToolsActivePort');
  for (let i = 0; i < 150 && !fs.existsSync(active); i++) {
    if (launchError) throw launchError;
    if (chrome.exitCode !== null) throw new Error(fs.readFileSync(path.join(scratch, 'chrome.log'), 'utf8'));
    await pause(100);
  }
  if (!fs.existsSync(active)) throw new Error('Chrome did not expose its debugging port');
  const port = fs.readFileSync(active, 'utf8').split('\n')[0];
  const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const page = pages.find(item => item.type === 'page');
  ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });
  ws.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (message.id) {
      const request = pending.get(message.id);
      if (!request) return;
      pending.delete(message.id);
      clearTimeout(request.timer);
      message.error ? request.reject(new Error(JSON.stringify(message.error))) : request.resolve(message.result);
    }
    if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails);
    if (message.method === 'Network.requestWillBeSent' && /^https?:/.test(message.params.request.url)) {
      remoteRequests.push(message.params.request.url);
    }
  });
  ws.addEventListener('close', () => {
    for (const request of pending.values()) {
      clearTimeout(request.timer);
      request.reject(new Error('Chrome connection closed'));
    }
    pending.clear();
  });
  await call('Page.enable');
  await call('Runtime.enable');
  await call('Network.enable');
  await call('Emulation.setDeviceMetricsOverride', { width: 1000, height: 900, deviceScaleFactor: 2, mobile: false });
  // Keep the layout width fixed when captureBeyondViewport temporarily changes scrollbar visibility.
  await call('Emulation.setScrollbarsHidden', { hidden: true });
  const rendered = [];
  for (const language of ['ru', 'en']) {
    await call('Page.navigate', { url: pathToFileURL(source).href + '#' + language });
    let ready = false;
    for (let i = 0; i < 50; i++) {
      ready = await evaluate(`document.documentElement.lang === '${language}' &&
        document.querySelectorAll('svg').length === 3 &&
        [...document.querySelectorAll('svg')].every(svg => svg.querySelectorAll('rect').length === 12)`);
      if (ready) break;
      await pause(100);
    }
    if (!ready) throw new Error(`Models did not render: ${language}`);
    await evaluate('document.fonts.ready.then(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))');
    const box = await evaluate(`(() => {
      const models = document.querySelector('.models');
      const figures = [...models.querySelectorAll('svg')];
      if (new Set(figures.map(svg => svg.getBoundingClientRect().width)).size !== 1) throw Error('Unequal log lengths');
      if (figures.some(svg => [...svg.querySelectorAll('text')].some(text => {
        const b = text.getBBox();
        return text.textContent === 'undefined' || b.x < -1 || b.x + b.width > svg.viewBox.baseVal.width + 1;
      }))) throw Error('Invalid or clipped SVG labels');
      const r = models.getBoundingClientRect();
      return { x: r.x + scrollX - 2, y: r.y + scrollY - 2, width: r.width + 4, height: r.height + 4, scale: 1 };
    })()`);
    const shot = await call('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: box });
    const name = language === 'ru' ? 'raft-wal-frontiers.ru.png' : 'raft-wal-frontiers.png';
    fs.writeFileSync(path.join(output, name), Buffer.from(shot.data, 'base64'));
    rendered.push(name);
  }
  if (errors.length || remoteRequests.length) throw new Error(JSON.stringify({ errors, remoteRequests }));
  console.log(JSON.stringify({ source: path.basename(source), sha256: crypto.createHash('sha256').update(fs.readFileSync(source)).digest('hex'), rendered }));
  await call('Browser.close');
} finally {
  if (ws) ws.close();
  if (chrome.exitCode === null && chrome.signalCode === null) {
    const stopped = new Promise(resolve => chrome.once('exit', resolve));
    chrome.kill();
    await Promise.race([stopped, pause(2000)]);
  }
  for (const request of pending.values()) clearTimeout(request.timer);
  fs.closeSync(log);
  fs.rmSync(scratch, { recursive: true, force: true });
}
