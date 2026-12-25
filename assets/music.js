// Özet için özgün müzik: kayıt ya da örnek ses kullanmaz, ekran sürelerine göre tarayıcıda üretilir.
// 120 BPM, Fa – Sol – Mi m – La m, sonda Do. Sonuç: 48 kHz stereo Int16Array.
async function renderMusic(scenes) {
  const RATE = 48000, total = scenes.reduce((a, b) => a + b, 0), N = scenes.length;
  const starts = scenes.map((_, i) => scenes.slice(0, i).reduce((a, b) => a + b, 0)), last = starts[N - 1], title = starts[N - 2], finale = last + 4;
  const ctx = new OfflineAudioContext(2, total * RATE, RATE), hz = m => 440 * 2 ** ((m - 69) / 12);
  let seed = 7;
  const rnd = () => ((seed = seed * 16807 % 2147483647) / 2147483647) * 2 - 1;
  const noise = ctx.createBuffer(1, RATE * 2, RATE);
  noise.getChannelData(0).forEach((_, i, a) => a[i] = rnd());
  const gain = (v, to) => { const g = ctx.createGain(); g.gain.value = v; g.connect(to); return g; };

  // Ana çıkış, yankı ve davulla kısılan kanal
  const out = gain(1, ctx.destination), comp = ctx.createDynamicsCompressor(), verb = ctx.createConvolver(), wet = ctx.createBiquadFilter();
  out.gain.setValueAtTime(1, total - 1.6); out.gain.linearRampToValueAtTime(0, total - .05);
  comp.threshold.value = -16; comp.ratio.value = 3; comp.attack.value = .008; comp.release.value = .18; comp.connect(out);
  const ir = ctx.createBuffer(2, RATE * 2, RATE);
  for (const c of [0, 1]) ir.getChannelData(c).forEach((_, i, a) => a[i] = rnd() * Math.exp(-i / RATE * 3.6) * Math.min(1, i / 400));
  verb.buffer = ir; wet.type = 'highpass'; wet.frequency.value = 300; verb.connect(wet); wet.connect(gain(.32, comp));
  const duck = gain(1, comp), drums = gain(1, comp), lead = gain(1, comp);
  lead.connect(gain(.5, verb)); duck.connect(gain(.28, verb));

  // Sesler sıraya yazılır, zamanı yaklaşınca kurulur. Hepsini baştan kurmak on kat yavaştır.
  const events = [], at = fn => (t, ...a) => events.push([t, () => fn(t, ...a)]);
  const tone = at((t, m, len, {type = 'triangle', v = .1, cut = 3000, to = lead, a = .005, pan = 0, det = 0, end = cut * .35}) => {
    const o = ctx.createOscillator(), f = ctx.createBiquadFilter(), g = ctx.createGain(), p = ctx.createStereoPanner();
    o.type = type; o.frequency.value = hz(m); o.detune.value = det; p.pan.value = pan;
    f.frequency.setValueAtTime(cut, t); f.frequency.exponentialRampToValueAtTime(end, t + len);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + a); g.gain.exponentialRampToValueAtTime(.0005, t + len);
    o.connect(f).connect(g).connect(p).connect(to); o.start(t); o.stop(t + len + .02);
  });
  const hiss = at((t, len, {v, type = 'highpass', f = 7000, f2 = f, a = .002, q = .7, to = drums, pan = 0}) => {
    const s = ctx.createBufferSource(), b = ctx.createBiquadFilter(), g = ctx.createGain(), p = ctx.createStereoPanner();
    s.buffer = noise; s.loop = true; b.type = type; b.Q.value = q; p.pan.value = pan;
    b.frequency.setValueAtTime(f, t); b.frequency.exponentialRampToValueAtTime(f2, t + a + len);
    g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(v, t + a); g.gain.exponentialRampToValueAtTime(.0005, t + a + len);
    s.connect(b).connect(g).connect(p).connect(to); s.start(t, (t * 7) % 1); s.stop(t + a + len + .02);
  });
  const kick = at((t, v = .32) => {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.setValueAtTime(140, t); o.frequency.exponentialRampToValueAtTime(48, t + .09);
    g.gain.setValueAtTime(v, t); g.gain.exponentialRampToValueAtTime(.001, t + .3);
    o.connect(g).connect(drums); o.start(t); o.stop(t + .32);
    duck.gain.setValueAtTime(.45, t); duck.gain.linearRampToValueAtTime(1, t + .24);
  });

  const F = [53, 57, 60, 64], G = [55, 59, 62, 67], Em = [52, 55, 59, 64], Am = [57, 60, 64, 67], C = [48, 55, 60, 64, 67], LOOP = [F, G, Em, Am];
  const chordAt = t => t >= last ? [F, G, C][Math.min(2, Math.floor((t - last) / 2))] : LOOP[Math.floor((t >= title ? t - title : t) / 2) % 4];
  // Yoğunluk: 0 giriş, 1 hafif, 2 dolu
  const level = i => i === 0 ? 0 : i === N - 2 ? 2 : i === 1 || i === N - 4 || i === N - 1 ? 1 : 2;
  const sceneAt = t => starts.filter(s => s <= t).length - 1;

  // Akorlar
  const bars = [];
  for (const [from, to] of [[0, title], [title, last], [last, finale + 1]]) for (let t = from; t < to; t += 2) bars.push(t);
  bars.forEach((t, k) => {
    const len = (bars[k + 1] ?? total) - t;
    for (const m of chordAt(t)) for (const d of [-7, 7]) tone(t, m + (m < 52 ? 12 : 0), len + .25, {type: 'sawtooth', v: .045 * (t < starts[1] ? 1.5 : 1), cut: 2000, end: 1300, a: .06, to: duck, det: d, pan: d / 14});
  });
  // Arpej, bas ve davul
  for (let s = 0; s * .125 < finale; s++) {
    const t = s * .125, L = level(sceneAt(t)), ch = chordAt(t), beat = s % 4 === 0, swell = L ? 1 : .55 + .45 * t / starts[1];
    tone(t, ch[[0, 2, 1, 3, 2, 1, 3, 2][s % 8]] + 12, .22, {type: 'square', v: .06 * swell * (beat ? 1 : .75), cut: 5200, pan: s % 2 ? .35 : -.35});
    if (L && s % 2 === 0) tone(t, ch[0] - (ch[0] > 52 ? 12 : 0), .26, {v: .12, cut: 900, end: 300, to: duck});
    if (L === 2 ? beat : L && s % 8 === 0) kick(t);
    if (L === 2 && s % 8 === 4) for (const d of [0, .012, .024]) hiss(t + d, .11, {v: .32, type: 'bandpass', f: 1900, q: .9});
    if (L && s % 4 === 2) hiss(t, .06, {v: .17, pan: .15});
    if (L === 2 && s % 2) hiss(t, .03, {v: .07, pan: -.25});
  }
  // Ezgi: [vuruş, nota]
  const HOOK = [[0, 76], [.75, 79], [1.5, 81], [2.5, 79], [4, 74], [4.75, 79], [5.5, 83], [6.5, 79], [8, 71], [8.75, 74], [9.5, 79], [10.5, 76], [12, 72], [12.75, 76], [13.5, 81], [14.5, 79]];
  const hook = (from, to, base) => {
    for (let r = base; r < to; r += 8) for (const [b, m] of HOOK) {
      const t = r + b * .5;
      if (t < from || t >= to) continue;
      tone(t, m, .5, {v: .24, cut: 9000}); tone(t, m, .3, {type: 'sawtooth', v: .06, cut: 7000, end: 1500, det: 6}); tone(t, m + 12, .3, {type: 'sine', v: .035, cut: 8000});
    }
  };
  for (let i = 2; i < N - 2; i++) if (level(i) === 2) hook(starts[i], starts[i + 1], 0);
  hook(title, last, title);
  // Ekran geçişleri, ünvan vurgusu ve kapanış
  for (const t of starts.slice(1)) hiss(t - .3, .4, {v: .09, type: 'bandpass', f: 500, f2: 5000, a: .3, q: .8, to: lead});
  hiss(title - 1.2, .05, {v: .12, type: 'bandpass', f: 400, f2: 7000, a: 1.15, to: lead}); hiss(title, 1.6, {v: .16, f: 5000, to: lead});
  kick(finale, .45); hiss(finale, 1.6, {v: .09, f: 5500, to: lead}); tone(finale, 36, 2, {v: .22, cut: 600, to: comp});
  [72, 76, 79, 84].forEach((m, j) => tone(finale + j * .09, m, 1.9, {v: .11, cut: 5000, pan: (j - 1.5) / 4}));

  events.sort((a, b) => a[0] - b[0]);
  let next = 0;
  const build = until => { while (next < events.length && events[next][0] < until) events[next++][1](); };
  build(2);
  for (let t = 1.5; t < total; t++) ctx.suspend(t).then(() => { build(t + 1.5); ctx.resume(); });
  const buffer = await ctx.startRendering(), ch = [0, 1].map(c => buffer.getChannelData(c));

  // Ses düzeyini eşitle, tepeleri yumuşakça sınırla
  let sum = 0;
  for (const c of ch) for (const x of c) sum += x * x;
  const k = .16 / Math.sqrt(sum / (2 * buffer.length)), soft = x => { const a = Math.abs(x); return a < .5 ? x : Math.sign(x) * (.5 + .34 * Math.tanh((a - .5) / .34)); };
  const pcm = new Int16Array(buffer.length * 2);
  for (let i = 0; i < buffer.length; i++) for (const c of [0, 1]) pcm[i * 2 + c] = soft(ch[c][i] * k) * 32767;
  return pcm;
}
