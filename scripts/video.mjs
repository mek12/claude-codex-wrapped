#!/usr/bin/env node
// Özet sayfasından MP4 video ve PNG kart üretir. Ek paket gerekmez: Node 22+, Chrome ve ffmpeg (macOS'ta ffmpeg yerine swift de olur).
// Müzik sayfada üretilir. Müzik eklenemezse video sessiz olarak yazılır.
// Kullanım: node scripts/video.mjs [klasör]   Bunlar yoksa sayfadaki "Videoyu kaydet" düğmesi aynı videoyu üretir.
import {spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const folder = path.resolve(process.argv[2] || path.join(here, '..', 'output'));
const FPS = 30;
let chrome, tmp;
const clean = () => { chrome?.kill(); try { if (tmp) fs.rmSync(tmp, {recursive: true, force: true, maxRetries: 10, retryDelay: 100}); } catch {} };
const fail = why => {
  console.error(`VİDEO ÜRETİLEMEDİ: ${why}\nrecap.html dosyasını Chrome ile açıp "Kartı kaydet" ve "Videoyu kaydet" düğmelerini kullan.`);
  clean();
  process.exit(1);
};
const has = (cmd, ...args) => spawnSync(cmd, args, {stdio: 'ignore'}).status === 0;

if (!globalThis.WebSocket) fail('Node 22 ya da üstü gerekiyor');
if (!fs.existsSync(path.join(folder, 'recap.html'))) fail(`${folder} içinde recap.html yok`);
const env = process.env, bin = [
  env.CHROME, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  ...['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'].flatMap(n => (env.PATH || '').split(path.delimiter).map(d => path.join(d, n))),
  ...[env.PROGRAMFILES, env['PROGRAMFILES(X86)'], env.LOCALAPPDATA].filter(Boolean).flatMap(d => [path.join(d, 'Google/Chrome/Application/chrome.exe'), path.join(d, 'Microsoft/Edge/Application/msedge.exe')])
].find(p => p && fs.existsSync(p));
if (!bin) fail('Chrome bulunamadı');

tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'recap-'));
const wait = ms => new Promise(r => setTimeout(r, ms));
chrome = spawn(bin, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${path.join(tmp, 'profile')}`, '--no-first-run', pathToFileURL(path.join(folder, 'recap.html')).href], {stdio: ['ignore', 'ignore', 'pipe']});
const host = await new Promise(resolve => {
  let log = '';
  chrome.stderr.on('data', d => { log += d; const m = log.match(/ws:\/\/([^/]+)\//); if (m) resolve(m[1]); });
  chrome.on('error', () => resolve(null));
  chrome.on('exit', () => resolve(null));
  setTimeout(() => resolve(null), 20000).unref();
});
if (!host) fail('Chrome açılamadı');
let page;
for (let i = 0; i < 50 && !page; i++) {
  page = (await (await fetch(`http://${host}/json`)).json()).find(t => t.type === 'page' && t.url.startsWith('file:'));
  if (!page) await wait(200);
}
if (!page) fail('sayfa açılamadı');
const ws = new WebSocket(page.webSocketDebuggerUrl), waiting = new Map();
await new Promise(r => { ws.onopen = r; });
ws.onclose = () => fail('Chrome beklenmedik şekilde kapandı');
ws.onmessage = e => { const m = JSON.parse(e.data); waiting.get(m.id)?.(m); waiting.delete(m.id); };
let id = 0;
const run = expression => new Promise((resolve, reject) => {
  waiting.set(++id, m => m.error || m.result.exceptionDetails ? reject(new Error(m.error?.message || m.result.exceptionDetails.exception?.description)) : resolve(m.result.result.value));
  ws.send(JSON.stringify({id, method: 'Runtime.evaluate', params: {expression, awaitPromise: true, returnByValue: true}}));
});
const frame = async (time, type) => Buffer.from((await run(`recap.stop(), recap.drawAt(${time}), recap.canvas.toDataURL(${type})`)).split(',')[1], 'base64');

try {
  for (let i = 0; i < 50 && !await run('!!window.recap'); i++) await wait(100);
  await run('recap.ready.then(() => 1)');
  const duration = await run('recap.duration'), count = Math.round(duration * FPS);
  fs.writeFileSync(path.join(folder, 'card.png'), await frame(duration, "'image/png'"));
  console.log(`Yazıldı: ${path.join(folder, 'card.png')}`);

  const ffmpeg = has('ffmpeg', '-version'), out = path.join(folder, 'recap.mp4');
  if (!ffmpeg && !(process.platform === 'darwin' && has('swift', '--version'))) fail('ffmpeg kurulu değil (kart üretildi)');
  const frames = path.join(tmp, 'frames');
  fs.mkdirSync(frames);
  for (let i = 0; i < count; i++) fs.writeFileSync(path.join(frames, `${String(i).padStart(5, '0')}.jpg`), await frame(i / FPS, "'image/jpeg', .94"));
  let song = null;
  try {
    const pcm = Buffer.from(await run(`recap.music().then(p => { const b = new Uint8Array(p.buffer); let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(s); })`), 'base64');
    const head = Buffer.alloc(44);
    head.write('RIFF', 0); head.writeUInt32LE(36 + pcm.length, 4); head.write('WAVEfmt ', 8); head.writeUInt32LE(16, 16); head.writeUInt16LE(1, 20); head.writeUInt16LE(2, 22);
    head.writeUInt32LE(48000, 24); head.writeUInt32LE(192000, 28); head.writeUInt16LE(4, 32); head.writeUInt16LE(16, 34); head.write('data', 36); head.writeUInt32LE(pcm.length, 40);
    song = path.join(tmp, 'music.wav');
    fs.writeFileSync(song, Buffer.concat([head, pcm]));
  } catch (e) { console.error(`UYARI: müzik üretilemedi, video sessiz olacak: ${e.message.split('\n')[0]}`); }
  const done = ffmpeg
    ? spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', path.join(frames, '%05d.jpg'), ...(song ? ['-i', song, '-c:a', 'aac', '-b:a', '192k'] : []), '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-crf', '18', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', out], {stdio: 'inherit'})
    : spawnSync('swift', [path.join(here, 'video.swift'), frames, path.join(tmp, 'v.mp4'), ...(song ? [song] : [])], {stdio: 'inherit'});
  if (done.status) fail('video kodlanamadı');
  if (!ffmpeg) fs.copyFileSync(path.join(tmp, 'v.mp4'), out);
  console.log(`Yazıldı: ${out} (${duration} sn)`);
} catch (e) { fail(e.message); }
ws.close();
clean();
process.exit(0);
