// A scene played aloud: the picture moves slowly, the lines are spoken, the words run below, and an answer starts the next scene.

// Quiet sound of the place, made on the spot: rain, wind, a fire, the hum of a lamp
function ambience(kind) {
  if (!kind) return () => {};
  const ctx = new AudioContext(), out = ctx.createGain(), noise = ctx.createBuffer(1, ctx.sampleRate * 4, ctx.sampleRate), data = noise.getChannelData(0);
  let low = 0; for (let i = 0; i < data.length; i++) { const white = Math.random() * 2 - 1; low = (low + .02 * white) / 1.02; data[i] = kind === 'rain' ? white * .5 : low * 3.5; }
  const source = ctx.createBufferSource(); source.buffer = noise; source.loop = true;
  const filter = ctx.createBiquadFilter(); [filter.type, filter.frequency.value] = { rain: ['bandpass', 2600], wind: ['bandpass', 420], fire: ['lowpass', 320], hum: ['lowpass', 180] }[kind];
  source.connect(filter).connect(out).connect(ctx.destination); source.start();
  out.gain.value = 0; out.gain.linearRampToValueAtTime({ rain: .035, wind: .16, fire: .16, hum: .12 }[kind], ctx.currentTime + 3);
  if (kind === 'wind') { const slow = ctx.createOscillator(), deep = ctx.createGain(); slow.frequency.value = .09; deep.gain.value = 190; slow.connect(deep).connect(filter.frequency); slow.start(); }
  if (kind === 'hum') for (const [f, v] of [[100, .05], [200, .016]]) { const o = ctx.createOscillator(), g = ctx.createGain(); o.frequency.value = f; g.gain.value = v; o.connect(g).connect(out); o.start(); }
  const crackle = kind === 'fire' && setInterval(() => {
    const t = ctx.currentTime, o = ctx.createBufferSource(), g = ctx.createGain(), f = ctx.createBiquadFilter(); o.buffer = noise; f.type = 'highpass'; f.frequency.value = 1400 + Math.random() * 2200;
    g.gain.setValueAtTime(.5 + Math.random(), t); g.gain.exponentialRampToValueAtTime(.001, t + .03 + Math.random() * .05); o.connect(f).connect(g).connect(out); o.start(t, Math.random() * 3, .1);
  }, 380);
  return () => { clearInterval(crackle); out.gain.linearRampToValueAtTime(0, ctx.currentTime + .6); setTimeout(() => ctx.close(), 800); };
}

// parts: {h, tool, press, T, api, picture(turn) -> url, before(turn) -> url, next(turn), choose(text) -> Promise of the next turn, kind}
export function cinema(turn, { h, tool, press, T, api, picture, before, next, choose, kind, thinks }) {
  const box = h('section', { class: 'cinema', 'aria-label': T.play_scene, tabindex: '-1' }), frame = h('div', { class: 'film' }), who = h('p', { class: 'who' }), words = h('p', { class: 'words', 'aria-live': 'polite' });
  const bar = h('div', { class: 'passed' }, h('i')), answers = h('div', { class: 'answers' }), audio = new Audio();
  let open = true, run = 0, url = '', sizes = 0;
  const quiet = ambience(kind);
  const close = () => { open = false; audio.pause(); quiet(); box.remove(); removeEventListener('popstate', close); };
  const pause = tool(T.pause, 'pause', () => audio.paused ? audio.play() : audio.pause());
  audio.onplay = () => box.classList.remove('paused'); audio.onpause = () => box.classList.toggle('paused', !audio.ended);

  const show = to => {
    if (!to || to === url) return; url = to;
    const img = h('img', { src: to, alt: '', class: sizes++ % 2 ? 'in' : 'out' });
    img.onload = () => { if (url !== to) return; frame.append(img); requestAnimationFrame(() => img.classList.add('on')); setTimeout(() => [...frame.children].slice(0, -1).forEach(e => e.remove()), 1600); };
  };
  const speak = (id, n, text) => new Promise(done => {
    const silent = () => setTimeout(done, 900 + text.length * 55);   // a line without a sound still has to be read
    audio.onended = done; audio.onerror = silent; audio.src = `/sound/${id}/${n}`; audio.play().catch(e => e.name === 'NotAllowedError' && silent());
  });

  async function play(t) {
    const mine = ++run; answers.replaceChildren(); who.textContent = ''; words.className = 'words wait'; words.textContent = T.voices; bar.firstChild.style.width = 0;
    show(before(t) ?? picture(t));
    let lines;
    try { lines = await api(`/sound/${t.id}`, { method: 'POST' }); } catch (e) { words.textContent = e.message; return; }
    for (let n = 0; n < lines.length && open && mine === run; n++) {
      const l = lines[n]; if (n >= Math.min(3, lines.length / 3)) show(picture(t));
      await fetch(`/sound/${t.id}/${n}`).catch(() => {});   // the line is being spoken, wait for it
      if (!open || mine !== run) return;
      who.textContent = l.inner ? thinks : l.who === '?' ? '' : l.who; words.className = l.inner ? 'words inner' : l.who ? 'words speech' : 'words'; words.textContent = l.text;
      bar.firstChild.style.width = `${(n + 1) / lines.length * 100}%`;
      if (n + 1 < lines.length) fetch(`/sound/${t.id}/${n + 1}`).catch(() => {});
      await speak(t.id, n, l.text); show(n >= lines.length / 3 - 1 ? picture(t) : null);
    }
    if (!open || mine !== run) return;
    const after = next(t); if (after) return play(after);
    answers.replaceChildren(...t.replies.map(text => press('', () => go(text), text)), press('again', () => play(t), T.play_again));
  }
  async function go(text) {
    answers.replaceChildren(); who.textContent = ''; words.className = 'words wait'; words.textContent = text;
    const t = await choose(text); if (!open) return;
    if (t) play(t); else close();
  }

  box.append(frame, h('div', { class: 'top' }, tool(T.close, 'close', close), pause), h('div', { class: 'low' }, who, words, answers, bar));
  box.onkeydown = e => { if (e.key === 'Escape') close(); if (e.key === ' ' && e.target === box) { e.preventDefault(); pause.click(); } };
  document.body.append(box); box.focus(); addEventListener('popstate', close);
  play(turn);
}
