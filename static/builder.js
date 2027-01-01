// Making a world step by step: the form on the left, what players will see and a real game of the draft on the right. Everything is saved as you type.

const STEPS = ['profile', 'text', 'opening', 'stats', 'pictures', 'book', 'secrets', 'endings', 'publish'];
const AT = { title: 'profile', line: 'profile', need_cover: 'profile', text: 'text', genre: 'publish', about: 'publish', scene: 'opening', three_replies: 'opening', need_pictures: 'pictures' };
const stepOf = gap => AT[gap.startsWith('length:') ? gap.split(':')[1] : gap];

// ctx: {h, icon, tool, press, link, api, explain, media, go, site, T, spoken}
export async function choose({ h, icon, press, link, api, media, go, site, T }, worlds) {
  const B = T.b, start = async kind => go(`/create/${(await api('/drafts', { method: 'POST', body: { kind } })).id}`);
  const big = (kind, picture) => h('button', { type: 'button', class: 'kind', onclick: () => start(kind) }, h('img', { src: picture, alt: '' }), h('div', {}, h('b', {}, B[kind]), h('span', {}, B[`${kind}_about`])));
  return site(h('h1', {}, B.choose), h('div', { class: 'kinds' }, big('story', media('house', 'cover')), big('character', media('lord', 'proud'))),
    h('p', { class: 'agent' }, B.agent_line, ' ', link('/me#agents', {}, B.agent_link)),
    worlds.length > 0 && h('section', {}, h('h2', {}, B.yours), worlds.map(w => link(`/create/${w.id}`, { class: 'made' }, w.cover === 'none' ? h('i') : h('img', { src: media(w.id, w.cover), alt: '' }), h('b', {}, w.title || B.untitled), h('span', {}, w.public ? B.live : B.hidden)))));
}

export async function build(ctx, id) {
  const { h, icon, tool, press, link, api, explain, media, go, T } = ctx, B = T.b;
  let d = await api(`/drafts/${id}`), doc = d.doc, step = 'profile', story = null;
  const left = h('div', { class: 'steps' }), right = h('div', { class: 'look' }), tabs = h('nav', { class: 'path', 'aria-label': B.steps }), saved = h('span', { class: 'saved', role: 'status' }), error = h('p', { class: 'error', role: 'alert' });

  // -- saving: what has changed goes out half a second after the last key
  let waiting = {}, timer = null, sending = Promise.resolve();
  const take = s => { d = { ...d, ...s }; doc = d.doc; trail(); };
  const flush = () => { clearTimeout(timer); const c = waiting; waiting = {}; if (!Object.keys(c).length) return sending; saved.textContent = B.saving; return sending = sending.then(() => api(`/drafts/${id}`, { method: 'PATCH', body: c })).then(s => { const kept = doc; take(s); doc = { ...s.doc, ...Object.fromEntries(Object.keys(waiting).map(k => [k, kept[k]])) }; saved.textContent = B.saved; }, e => { saved.textContent = e.message; }); };
  const set = (k, v) => { doc[k] = v; waiting[k] = v; clearTimeout(timer); timer = setTimeout(flush, 500); if (step === 'profile' || step === 'publish') poster(); };

  // -- parts of the form
  const limit = (k, low, high) => high && h('em', {}, '');
  const input = (label, k, { big, max, hint, type, example } = {}) => {
    const count = h('em', {}), e = h(big ? 'textarea' : 'input', { type: big ? undefined : type ?? 'text', maxlength: max && String(max), placeholder: example, value: doc[k] ?? '' });
    const show = () => { count.textContent = max ? `${e.value.length} / ${max}` : ''; };
    e.oninput = () => { set(k, e.value); show(); }; show();
    return h('label', { class: 'field' }, h('span', {}, label, count), h('small', {}, hint ?? ''), e);
  };
  const rows = (k, parts, max, blank) => {   // a list of small records: figures, secrets, notes, endings
    const box = h('div', { class: 'rows' }), list = () => doc[k];
    const draw = () => box.replaceChildren(...list().map((r, n) => h('fieldset', { class: 'row' }, ...parts.map(([p, label, big, narrow, example]) => {
      const e = h(big ? 'textarea' : 'input', { type: big ? undefined : 'text', value: r[p] ?? '', placeholder: example }); e.oninput = () => { r[p] = e.value; set(k, [...list()]); };
      return h('label', { class: narrow ? 'field narrow' : 'field' }, h('span', {}, label), e);
    }), tool(B.remove, 'bin', () => { set(k, list().filter(x => x !== r)); draw(); }))), list().length < max && press('button second', () => { doc[k] = [...list(), { ...blank }]; draw(); box.querySelector('fieldset:last-of-type input, fieldset:last-of-type textarea')?.focus(); }, icon('plus'), B.add[k]));
    draw(); return box;
  };
  const writer = (part, label = B.write) => {   // the model writes a first version, the author decides
    const idea = h('textarea', { rows: 2, placeholder: part === 'all' ? B.idea_example : B.wish_example, 'aria-label': B.idea }), out = h('p', { class: 'error', role: 'alert' });
    const button = press('button second', async () => {
      button.disabled = true; out.className = 'error good'; out.textContent = B.writing; saved.textContent = B.writing;
      try {
        await flush();
        for (const p of part === 'all' ? ['start', 'rest'] : [part]) {
          const got = await api(`/drafts/${id}/write`, { method: 'POST', body: { part: p, idea: idea.value } }); Object.assign(doc, got); await api(`/drafts/${id}`, { method: 'PATCH', body: got }).then(take); await show(step);
          saved.textContent = p === 'start' ? B.writing_rest : B.written;
        }
      } catch (e) { out.className = 'error'; out.textContent = saved.textContent = e.message; button.disabled = false; }
    }, icon('pen'), label);
    return h('div', { class: 'writer' }, part === 'all' && h('b', {}, B.idea), idea, button, out);
  };
  const title = (name, about) => [h('h2', {}, name), about && h('p', { class: 'why' }, about)];

  // -- pictures
  const upload = async (file, slot, when = '') => { const form = new FormData(); form.append('file', file); form.append('slot', slot); form.append('when', when); await flush(); await api(`/drafts/${id}/picture`, { method: 'POST', form }); take(await api(`/drafts/${id}`)); };
  const chosen = (slot, label, src, many) => {
    const e = h('input', { type: 'file', accept: 'image/jpeg,image/png,image/webp', multiple: many, 'aria-label': label });
    e.onchange = async () => { error.textContent = ''; try { for (const f of e.files) await upload(f, slot, many ? f.name.replace(/\.\w+$/, '').replace(/[_-]+/g, ' ') : ''); } catch (x) { error.textContent = x.message; } show(step); };
    return h('label', { class: slot === 'cover' ? 'pick cover' : 'pick' }, src ? h('img', { src, alt: '' }) : h('span', {}, label), e);
  };
  const artist = slot => {
    if (!d.artist) return '';
    const what = h('textarea', { rows: 2, placeholder: B.draw_example[slot], 'aria-label': B.draw_what }), out = h('p', { class: 'error', role: 'alert' });
    const button = press('button second', async () => { try { await flush(); await api(`/drafts/${id}/draw`, { method: 'POST', body: { what: what.value, slot } }); d.drawing = [...d.drawing, slot]; show(step); wait(); } catch (e) { out.textContent = e.message; } }, icon('image'), B.draw);
    return h('div', { class: 'writer' }, d.drawing.includes(slot) ? h('p', { class: 'why' }, B.drawing) : [what, button, out]);
  };
  let looking = false;
  const wait = async () => { if (looking) return; looking = true; while (left.isConnected && d.drawing.length) { await new Promise(r => setTimeout(r, 3000)); const s = await api(`/drafts/${id}`).catch(() => null); if (!s) continue; const before = d.drawing.length; d = { ...d, drawing: s.drawing, missing: s.missing }; doc.cover = s.doc.cover; doc.shots = s.doc.shots; if (s.drawing.length !== before) show(step); } looking = false; };

  const PAGES = {
    profile: () => [...title(B.profile, B.profile_why), writer('all', B.write_all), h('div', { class: 'duo' }, h('div', {}, chosen('cover', B.cover, doc.cover && media(id, doc.cover))), h('div', {}, input(T.f_title, 'title', { max: 50 }), input(T.f_line, 'line', { max: 90, hint: T.f_line_hint }), artist('cover')))],
    text: () => [...title(B.text, B.text_why), input(T.f_text, 'text', { big: true, max: 8000, example: T.f_text_example }), input(B.always, 'always', { big: true, max: 600, hint: B.always_why }), input(B.style, 'style', { max: 300, hint: B.style_why }), input(B.thinker, 'thinker', { max: 30, hint: B.thinker_why }), writer('text')],
    opening: () => {
      const o = doc.opening, put = () => set('opening', { ...o }), area = (v, f, rows) => { const e = h('textarea', { value: v, rows }); e.oninput = () => { f(e.value); put(); }; return e; };
      return [...title(B.opening, B.opening_why), h('label', { class: 'field' }, h('span', {}, T.f_scene), h('small', {}, T.f_scene_hint), area(o.scene, v => { o.scene = v; }, 10)),
        doc.thinker && h('label', { class: 'field' }, h('span', {}, T.thinker(doc.thinker)), area(o.inner ?? '', v => { o.inner = v; }, 2)),
        h('fieldset', {}, h('legend', {}, T.f_replies), [0, 1, 2].map(n => h('label', { class: 'field' }, h('span', {}, T.f_reply[n]), area(o.replies[n], v => { o.replies[n] = v; }, 2)))),
        h('h3', {}, B.roles), h('p', { class: 'why' }, B.roles_why), rows('roles', [['name', B.role_name], ['line', B.role_line]], 6, { name: '', line: '' }), writer('opening')];
    },
    stats: () => [...title(B.stats, B.stats_why), rows('stats', [['name', B.stat_name, 0, 1, B.stat_example], ['start', B.stat_start, 0, 1, '10'], ['unit', B.stat_unit, 0, 1, '%'], ['rule', B.stat_rule, 1, 0, B.stat_rule_example]], 5, { name: '', start: '', unit: '', rule: '' }), writer('stats')],
    pictures: () => [...title(B.pictures, B.pictures_why), h('div', { class: 'shots' }, Object.entries(doc.shots).map(([name, when]) => { const e = h('input', { type: 'text', value: when, placeholder: T.f_when_example, 'aria-label': T.f_when }); e.oninput = () => set('shots', { ...doc.shots, [name]: e.value });
      return h('div', { class: 'one' }, chosen(name, T.f_picture, media(id, name)), e, tool(T.remove_picture, 'bin', async () => { await api(`/drafts/${id}/picture/${name}`, { method: 'DELETE' }); take(await api(`/drafts/${id}`)); show(step); })); }), h('div', { class: 'one' }, chosen('scene', B.upload, '', true))), artist('scene')],
    book: () => [...title(B.book, B.book_why), rows('book', [['keys', B.keys, 0, 0, B.keys_example], ['text', B.note, 1]], 30, { keys: '', text: '' }), writer('book')],
    secrets: () => [...title(B.secrets, B.secrets_why), rows('secrets', [['clue', B.clue, 1], ['truth', B.truth, 1]], 6, { clue: '', truth: '' }), writer('secrets')],
    endings: () => [...title(B.endings, B.endings_why), rows('endings', [['name', B.ending_name], ['when', B.ending_when, 1], ['after', B.ending_after, 0, 1, '15']], 10, { name: '', when: '', after: '' }), writer('endings')],
    publish: () => {
      const tags = h('input', { type: 'text', value: doc.tags.join(', ') }), out = h('div', { class: 'verdict', role: 'status' }); tags.oninput = () => set('tags', tags.value.split(',').map(t => t.trim()).filter(Boolean));
      const sounds = h('div', { class: 'chips' }, Object.entries(B.sounds).map(([k, label]) => h('button', { type: 'button', 'aria-pressed': String(doc.ambience === k), onclick: e => { set('ambience', k); for (const b of sounds.children) b.setAttribute('aria-pressed', String(b === e.currentTarget)); } }, label)));
      const radio = (v, label, about) => h('label', { class: 'role' }, h('input', { type: 'radio', name: 'public', value: String(v), checked: d.public === v }), h('b', {}, label), h('span', {}, about));
      const problems = list => list.length ? list.map(p => h('div', { class: 'problem' }, h('b', {}, T.rules[p.rule]), p.why && h('p', {}, p.why), p.fix && h('p', { class: 'why' }, p.fix))) : [h('p', {}, B.clean)];
      const gaps = () => h('ul', { class: 'gaps' }, d.missing.map(g => h('li', {}, press('plain', () => show(stepOf(g)), explain(g)))));
      if (d.verdict) out.replaceChildren(...problems(d.verdict.problems));
      const go2 = press('button', async () => {
        go2.disabled = true; error.textContent = ''; out.replaceChildren(h('p', { class: 'why' }, B.checking));
        try { await flush(); await api(`/drafts/${id}/publish`, { method: 'POST', body: { public: Number(left.querySelector('[name=public]:checked').value) } }); go(`/w/${id}`); return; }
        catch (e) { take(await api(`/drafts/${id}`)); out.replaceChildren(...(d.verdict ? problems(d.verdict.problems) : [])); error.textContent = e.message; }
        go2.disabled = false;
      }, B.publish_now);
      return [...title(B.publish, B.publish_why), input(T.f_about, 'about', { big: true, max: 1500, hint: T.f_about_hint }), h('div', { class: 'duo even' }, input(T.f_genre, 'genre', { max: 24 }), h('label', { class: 'field' }, h('span', {}, B.tags), h('small', {}), tags)), h('div', { class: 'field' }, h('span', {}, B.sound), sounds), writer('profile'),
        h('fieldset', {}, h('legend', {}, B.who_sees), radio(0, B.private, B.private_why), radio(2, B.link, B.link_why), radio(1, B.public, B.public_why)), d.missing.length > 0 && [h('h3', {}, B.gaps), gaps()], out, error, h('div', { class: 'actions' }, go2)];
    },
  };

  // -- the right side: the poster, or the draft being played
  const poster = () => { if (story) return; right.replaceChildren(h('div', { class: 'preview' }, h('div', { class: 'poster' }, doc.cover ? h('img', { src: media(id, doc.cover), alt: '' }) : h('i', { class: 'blank' }, doc.title || B.untitled), h('b', {}, doc.title || B.untitled), h('span', {}, doc.line)), h('div', {}, doc.genre && h('p', { class: 'why' }, doc.genre), h('p', {}, doc.about)), trial())); };
  const trial = () => press('button', play, icon('play'), B.try);
  async function play() {
    error.textContent = ''; await flush();
    try { const r = await api('/rides', { method: 'POST', body: { world: id, role: doc.roles[0]?.name ?? '' } }); story = r.id; }
    catch (e) { error.textContent = e.message; return; }
    right.replaceChildren(h('div', { class: 'trial' }, h('div', { class: 'again' }, press('plain', play, B.try_again), press('plain', () => { story = null; poster(); }, B.stop)), h('iframe', { src: `/play/${story}`, title: B.try })));
  }
  const trail = () => { const bad = new Set(d.missing.map(stepOf)); tabs.replaceChildren(...STEPS.map(s => h('button', { type: 'button', 'aria-current': s === step ? 'step' : undefined, onclick: () => show(s) }, B[s], bad.has(s) && h('i', { title: B.not_ready })))); };
  async function show(s) {
    await flush(); step = s; trail(); const n = STEPS.indexOf(s);
    left.replaceChildren(...PAGES[s]().flat(3).filter(x => x), s !== 'publish' ? error : '', h('div', { class: 'walk' }, n > 0 ? press('button second', () => show(STEPS[n - 1]), B.back) : h('i'), n < STEPS.length - 1 && press('button', () => show(STEPS[n + 1]), B.next)));
    left.scrollTop = 0; tabs.querySelector('[aria-current]')?.scrollIntoView({ inline: 'center', block: 'nearest' }); poster();
  }
  document.title = `${doc.title || B.untitled} – Wunder`; await show('profile'); if (d.drawing.length) wait();
  return h('div', { class: 'builder' }, h('header', {}, link('/create', { class: 'icon', 'aria-label': B.leave, title: B.leave }, icon('back')), h('b', {}, doc.kind === 'character' ? B.character : B.story), saved, press('button', () => show('publish'), B.publish)), tabs, h('div', { class: 'halves' }, left, right));
}
