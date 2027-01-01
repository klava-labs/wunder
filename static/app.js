import { WORDS } from './words.js';
import { cinema } from './cinema.js';

const app = document.getElementById('app');
const PATHS = {
  back: 'M15 5l-7 7 7 7', next: 'M9 5l7 7-7 7', pen: 'M4 20l1-4L16 5l3 3L8 19l-4 1z', up: 'M12 19V5M6 11l6-6 6 6', film: 'M4 9h16v11H4zM4 9l1-4 15-1 0 5M9 4.7L8 9M14 4.3L13 9', play: 'M7 4.5l12 7.5-12 7.5z', pause: 'M8 5v14M16 5v14', image: 'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4', grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', bin: 'M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12', plus: 'M12 5v14M5 12h14', down: 'M7 10l5 5 5-5',
  copy: 'M9 9h11v11H9zM5 15V4h11', worlds: 'M4 5h7v14H4zM15 5h5v14h-5z', stories: 'M5 4h14v16l-7-4-7 4z', undo: 'M9 7L5 11l4 4M5 11h9a5 5 0 010 10h-3', memory: 'M6 4h12v16H6zM9 9h6M9 13h4', close: 'M6 6l12 12M18 6L6 18',
};
const cookie = document.cookie.match(/(?:^|; )lang=(en|ru)/)?.[1];
const lang = cookie ?? (navigator.language.startsWith('ru') ? 'ru' : 'en'), T = WORDS[lang];
document.documentElement.lang = lang;
let me = null, rides = [], flash = '';

// -- helpers -------------------------------------------------------------------

function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) e[k] = v; else if (k === 'class') e.className = v; else if (k in e && typeof v !== 'string') e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
  if (tag === 'textarea' && props.value) e.value = props.value;
  return e;
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('aria-hidden', 'true'); path.setAttribute('d', PATHS[name]); svg.append(path); return svg;
}
const media = (world, name) => `/media/${world}/${name}`;
const link = (href, props, ...kids) => h('a', { href, ...props }, ...kids);
const press = (cls, onclick, ...kids) => h('button', { type: 'button', class: cls, onclick }, ...kids);
const tool = (label, name, onclick, cls = 'icon') => h('button', { type: 'button', class: cls, 'aria-label': label, title: label, onclick }, icon(name));
const member = () => me && !me.guest;

// The server answers with a key, sometimes with values after it: length:title:2:50:123
function explain(detail) {
  const [key, ...values] = String(detail ?? '').split(':'), found = T.errors[key];
  return typeof found === 'function' ? found(...values) : found ?? T.failed;
}
async function api(path, { method = 'GET', body, form } = {}) {
  let r;
  try { r = await fetch('/api' + path, { method, body: form ?? (body && JSON.stringify(body)), headers: body ? { 'Content-Type': 'application/json' } : {} }); }
  catch { throw Error(T.offline); }
  const data = await r.json().catch(() => null);
  if (!r.ok) throw Object.assign(Error(explain(data?.detail)), { code: r.status });
  return data;
}
const refresh = async () => { me = await api('/me'); };
function speak(to) { document.cookie = `lang=${to}; path=/; max-age=31536000; samesite=lax`; location.reload(); }

// Whose link brought this person: kept until the first story or registration
const came = new URLSearchParams(location.search).get('ref');
if (came) { sessionStorage.setItem('ref', came); history.replaceState(null, '', location.pathname); }
const ref = () => sessionStorage.getItem('ref') ?? undefined;

// -- routes -----------------------------------------------------------------

function go(path) { history.pushState(null, '', path); show(); }
addEventListener('popstate', show);
addEventListener('click', e => {
  const a = e.target.closest('a[href^="/"]');
  if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) { e.preventDefault(); go(a.getAttribute('href')); }
});

const ROUTES = [[/^\/$/, home], [/^\/w\/([a-z0-9-]+)$/, world], [/^\/play\/(\d+)$/, play], [/^\/my$/, mine], [/^\/create$/, create], [/^\/create\/([a-z0-9-]+)$/, create],
  [/^\/login$/, login], [/^\/join$/, join], [/^\/me$/, profile]];
let visit = 0;
async function show() {
  const now = ++visit, path = location.pathname;
  document.documentElement.style.removeProperty('--accent');
  const [pattern, page] = ROUTES.find(([p]) => p.test(path)) ?? [/$/, lost];
  let out;
  try { rides = me ? await api('/rides') : []; out = await page(...(path.match(pattern) ?? []).slice(1)); }
  catch (e) { out = e.code === 401 ? (go('/login?next=' + encodeURIComponent(path)), null) : site(h('h1', {}, e.message), h('div', { class: 'actions' }, link('/', { class: 'button' }, T.home))); }
  if (now !== visit || !out) return;
  app.replaceChildren(out); scrollTo(0, 0); if (location.hash) document.querySelector(location.hash)?.scrollIntoView(); app.dispatchEvent(new Event('shown'));
}
function name(title) { document.title = title ? `${title} – Wunder` : 'Wunder'; }

function site(...kids) {
  const at = p => location.pathname === p ? 'page' : undefined;
  const places = [['/', 'worlds', T.worlds], ['/my', 'stories', T.stories], ['/create', 'plus', T.create]];
  const account = member() ? link('/me', { class: 'go', 'aria-current': at('/me') }, me.name) : link('/login', { class: 'go', 'aria-current': at('/login') }, T.sign_in);
  const recent = rides.filter(r => r.shot).slice(0, 8);
  return h('div', { class: 'site' },
    h('nav', { class: 'rail', 'aria-label': T.menu }, link('/', { class: 'logo' }, 'Wunder'),
      places.map(([p, i, label]) => link(p, { class: 'go', 'aria-current': at(p) }, icon(i), label)),
      h('div', { class: 'recent' }, recent.length > 0 && h('h2', {}, T.recent), recent.map(r => link(`/play/${r.id}`, {}, r.cover === 'none' ? h('i', { class: 'blank' }) : h('img', { src: media(r.world, r.cover), alt: '' }), h('div', {}, h('b', {}, r.title), h('span', {}, r.last))))),
      h('div', { class: 'foot' }, press('go', () => speak(lang === 'en' ? 'ru' : 'en'), T.other_language), account)),
    h('main', {}, ...kids),
    h('nav', { class: 'tabs', 'aria-label': T.menu }, places.map(([p, i, label]) => link(p, { 'aria-current': at(p) }, icon(i), label))));
}
function lost() { name(T.not_found); return site(h('h1', {}, T.not_found), h('div', { class: 'actions' }, link('/', { class: 'button' }, T.home))); }

// -- home ------------------------------------------------------------------

const SPEECH = /«[^»]*(?:»|$)|“[^”]*(?:”|$)|"[^"]*(?:"|$)/g;
const spoken = text => text.match(SPEECH)?.join(' ').replace(/["»”] ["«“]/g, ' ');
// one paragraph of a story: what is said aloud is brighter than what is told
function paragraph(text) {
  if (/^\s*[—–]/.test(text)) return h('p', {}, h('span', { class: 'speech' }, text));
  const told = text.split(SPEECH), said = text.match(SPEECH) ?? [];
  return h('p', {}, told.flatMap((t, n) => [t, said[n] && h('span', { class: 'speech' }, said[n])]));
}
const paragraphs = text => text.split(/\n+/).filter(t => t.trim());
const poster = w => link(`/w/${w.id}`, { class: 'poster' }, w.cover === 'none' ? h('i', { class: 'blank' }, w.title || T.b.untitled) : h('img', { src: media(w.id, w.cover), alt: '', loading: 'lazy' }),
  h('b', {}, w.title || T.b.untitled), h('span', {}, w.line), w.by && h('span', {}, w.public ? T.made_by(w.by) : T.only_you));

async function start(world, role, said, sex) {
  const { id } = await api('/rides', { method: 'POST', body: { world, role, ref: ref() } });
  if (sex !== undefined) await api('/sex', { method: 'POST', body: { sex } });
  await refresh(); first = said ?? null; go(`/play/${id}`);
}
let first = null;   // what was answered before the story opened

// Somebody from a story speaks to you, and an answer starts the game
function meet(list) {
  const box = h('section', { class: 'meet' });
  let n = 0;
  const draw = async () => {
    const { world: w, ride } = list[n];
    const [o, answer] = ride
      ? await api(`/rides/${ride}`).then(r => [r.turns.at(-1), text => { first = text; go(`/play/${ride}`); }])
      : await api(`/worlds/${w}`).then(f => [f.opening, text => start(w, f.roles[0]?.name ?? '', text)]);
    const lines = paragraphs(o.scene), at = lines.findLastIndex(t => spoken(t) && t.length < 190), line = at < 0 ? lines.length - 1 : at;
    const turn = step => () => { n = (n + step + list.length) % list.length; draw(); };
    box.replaceChildren(
      h('div', { class: 'words' }, line > 0 && h('p', { class: 'before' }, lines[line - 1]), h('p', { class: 'line' }, spoken(lines[line]) ?? lines[line]),
        h('div', { class: 'answers' }, o.replies.map(text => h('button', { type: 'button', onclick: async e => { e.currentTarget.disabled = true; await answer(text); } }, text)))),
      h('div', { class: 'pic' }, h('img', { src: o.art === 'ready' ? `/art/${o.id}` : media(w, o.shot), alt: '' }), list.length > 1 && h('div', { class: 'turn' }, tool(T.previous, 'back', turn(-1)), tool(T.next, 'next', turn(1)))));
  };
  return draw().then(() => box);
}

async function home() {
  name();
  const worlds = await api('/worlds');
  const last = rides.find(r => r.shot), fresh = worlds.filter(w => !w.by && !rides.some(r => r.world === w.id)).slice(0, 5);
  const grid = h('div', { class: 'posters' }), genres = [...new Set(worlds.map(w => w.genre))];
  let genre = '', text = '';
  const draw = () => {
    const found = worlds.filter(w => (!genre || w.genre === genre) && `${w.title} ${w.line} ${w.genre}`.toLowerCase().includes(text));
    grid.replaceChildren(...found.map(poster), link('/create', { class: 'yours' }, icon('plus'), h('b', {}, T.your_world), h('span', {}, found.length ? T.your_world_about : T.nothing_found)));
    for (const b of chips.children) b.setAttribute('aria-pressed', String(b.dataset.genre === genre));
  };
  const chips = h('div', { class: 'chips' }, ['', ...genres].map(g => h('button', { type: 'button', 'data-genre': g, onclick: () => { genre = g; draw(); } }, g || T.all)));
  const find = h('input', { type: 'search', placeholder: T.search, 'aria-label': T.search, oninput: e => { text = e.target.value.trim().toLowerCase(); draw(); } });
  draw();
  const talk = [...(last ? [{ world: last.world, ride: last.id }] : []), ...fresh.map(w => ({ world: w.id }))];
  return site(talk.length > 0 && await meet(talk), h('div', { class: 'tools' }, chips, h('div', { class: 'find' }, find)), grid);
}

// -- world ----------------------------------------------------------------------

async function world(id) {
  const w = await api(`/worlds/${id}`); name(w.title); document.documentElement.style.setProperty('--accent', w.accent);
  const error = h('p', { class: 'error', role: 'alert' });
  const begin = async e => {
    e.preventDefault(); const button = e.submitter; button.disabled = true;
    try { const d = new FormData(e.target); await start(id, d.get('role') ?? '', null, d.get('sex') ?? ''); } catch (x) { error.textContent = x.message; button.disabled = false; }
  };
  const share = press('plain', async () => { await navigator.clipboard.writeText(`${location.origin}/w/${id}${me?.code ? `?ref=${me.code}` : ''}`); share.textContent = T.copied; }, T.copy);
  const complain = press('plain', async () => { const why = prompt(T.report_why); if (why !== null) { await api(`/worlds/${id}/report`, { method: 'POST', body: { why } }); complain.textContent = T.reported; complain.disabled = true; } }, T.report);
  const drop = press('plain', async () => { if (drop.dataset.sure) { await api(`/worlds/${id}`, { method: 'DELETE' }); go('/'); } else { drop.dataset.sure = 1; drop.textContent = T.delete_sure; } }, T.delete_world);
  return site(h('div', { class: 'world' }, w.cover === 'none' ? h('i', { class: 'blank' }, w.title) : h('img', { src: media(id, w.cover), alt: '' }),
    h('form', { onsubmit: begin }, h('h1', {}, w.title), h('p', { class: 'line' }, w.line), h('p', { class: 'of' }, h('span', {}, w.genre), w.by && h('span', {}, T.made_by(w.by))), h('p', { class: 'about' }, w.about),
      w.roles.length > 0 && h('fieldset', {}, h('legend', {}, T.who), w.roles.map((r, n) => h('label', { class: 'role' },
        h('input', { type: 'radio', name: 'role', value: r.name, checked: n === 0 }), h('b', {}, r.name), h('span', {}, r.line)))),
      h('fieldset', {}, h('legend', {}, T.sex), h('div', { class: 'pair' }, [['m', T.man], ['f', T.woman]].map(([v, label]) => h('label', {}, h('input', { type: 'radio', name: 'sex', value: v, checked: (me?.sex || 'm') === v }), h('span', {}, label))))),
      error, h('div', { class: 'actions' }, w.last && link(`/play/${w.last}`, { class: 'button' }, T.go_on), h('button', { class: w.last ? 'button second' : 'button' }, w.last ? T.again : T.play), share, w.last && member() && link('/me#agents', { class: 'plain' }, T.to_work(w.hero)),
        w.mine && link(`/create/${id}`, { class: 'button second' }, T.edit_world), w.mine && drop, !w.mine && w.by && member() && complain),
      h('section', { class: 'prologue' }, h('h2', {}, T.beginning), paragraphs(w.opening.scene).slice(0, 7).map(paragraph)))));
}

// -- play ---------------------------------------------------------------------

async function play(id) {
  const ride = await api(`/rides/${id}`), w = ride.world; name(w.title); document.documentElement.style.setProperty('--accent', w.accent);
  const info = ride.turns.length < 2 ? await api(`/worlds/${w.id}`) : {};
  const said = first, note = flash; first = null; flash = '';
  let busy = false, over = false, lastTurn = null;   // lastTurn: the scene on the screen, the place to come back to

  // The picture: what is drawn for this very scene, and a ready one of the world until then
  const frame = h('div', { class: 'frame' }), status = h('p', { class: 'drawing', role: 'status' }), turns = [];   // turns: {id, shot, art, place}
  let shown = null;
  const picture = url => {
    if (frame.dataset.url === url) return;
    frame.dataset.url = url; const img = h('img', { src: url, alt: '', class: url.startsWith('/art/') ? 'art' : undefined });
    img.onload = () => { if (frame.dataset.url !== url) return; status.before(img); requestAnimationFrame(() => img.classList.add('on')); setTimeout(() => frame.querySelectorAll('img').forEach(e => e !== img && e.remove()), 900); };
  };
  const look = t => {
    shown = t; if (!t) return;
    picture(t.art === 'ready' ? `/art/${t.id}` : media(w.id, t.shot));
    watchButton.hidden = !t;
    status.replaceChildren(...(t.art === 'drawing' ? [T.crew[t.crew?.stage ?? 'plan'] + (t.crew?.note ? `: ${t.crew.note}` : '')] : t.art === 'ready' && t.said ? [tool(T.how_made, 'film', () => making(t))] : t.art !== 'ready' && ride.draws && t.said ? [press('', () => draw(t), icon('image'), T.draw)] : []));
  };
  const watch = async t => {   // a picture takes about a minute, the reading goes on meanwhile
    while (t.art === 'drawing' && frame.isConnected) {
      await new Promise(r => setTimeout(r, 2500));
      const r = await fetch(`/art/${t.id}`).catch(() => null);
      if (!r) continue;
      if (r.status === 202) t.crew = await r.json().catch(() => null); else t.art = r.ok ? 'ready' : '';
      if (shown === t) look(t);
    }
  };
  const draw = async t => { t.art = (await api(`/art/${t.id}`, { method: 'POST' })).art; look(t); watch(t); };
  const rehearse = t => { if (ride.speaks && localStorage.aloud) api(`/sound/${t.id}`, { method: 'POST' }).then(() => fetch(`/sound/${t.id}/0`)).catch(() => {}); };   // who listens once gets the next scene ready in advance
  const film = () => (localStorage.aloud = 1) && cinema(shown, { h, tool, press, T, api, kind: w.ambience, thinks: w.thinker ? T.thinker(w.thinker) : T.thinks,
    picture: t => t.art === 'ready' ? `/art/${t.id}` : media(w.id, t.shot),
    before: t => { const p = turns[turns.indexOf(t) - 1]; return p && (p.art === 'ready' ? `/art/${p.id}` : media(w.id, p.shot)); },
    next: t => turns[turns.indexOf(t) + 1],
    choose: async text => { const last = turns.at(-1); await move(text); return turns.at(-1) !== last && turns.at(-1); } });
  const watchButton = h('button', { type: 'button', class: 'button film-button', hidden: true, onclick: film }, icon('play'), T.play_scene);
  // How the frame was made: the plan of the director, the takes, and what the inspector did not like
  const making = async t => {
    const m = await api(`/art/${t.id}`).catch(() => null), close = tool(T.close, 'close', () => sheet.remove());
    const line = (k, v) => v && v !== 'none' && [h('dt', {}, T.plan[k]), h('dd', {}, v)];
    const sheet = h('section', { class: 'memory', 'aria-label': T.how_made, onkeydown: e => { if (e.key === 'Escape') close.click(); } }, h('header', {}, h('h2', {}, T.how_made), close),
      h('div', {}, !m ? h('p', { class: 'lead' }, T.made_before) : [h('p', { class: 'lead' }, T.made_in(m.takes.length, m.seconds)),
        h('ol', { class: 'takes' }, m.takes.map((p, n) => h('li', {}, h('b', {}, n === m.chosen ? T.take_shown(n + 1) : T.take(n + 1)), (p ?? []).length ? p.map(x => h('span', {}, x.say || x.what)) : h('span', {}, T.clean)))),
        h('dl', {}, ['moment', 'camera', 'light'].map(k => line(k, m.plan[k])))]));
    side.append(sheet); close.focus();
  };
  const gallery = () => {
    const all = turns.filter(t => t.art === 'ready'), close = tool(T.close, 'close', () => sheet.remove());
    const sheet = h('section', { class: 'memory', 'aria-label': T.pictures, onkeydown: e => { if (e.key === 'Escape') close.click(); } }, h('header', {}, h('h2', {}, T.pictures), close),
      h('div', {}, all.length ? h('div', { class: 'gallery' }, all.map(t => h('button', { type: 'button', 'aria-label': t.said, onclick: () => { sheet.remove(); roll.scrollTo({ top: t.place.offsetTop - story.offsetTop - 12 }); look(t); } }, h('img', { src: `/art/${t.id}`, alt: '', loading: 'lazy' })))) : h('p', { class: 'lead' }, T.pictures_empty)));
    side.append(sheet); close.focus();
  };
  const meterBox = h('div', { class: 'meter' }), story = h('section', { class: 'story', 'aria-live': 'polite' }), replies = h('div', { class: 'replies' });
  const roll = h('div', { class: 'roll' }, story, replies);
  const box = h('textarea', { rows: 1, maxLength: 500, placeholder: T.own, 'aria-label': T.your_reply });
  const send = h('button', { class: 'button', 'aria-label': T.send }, icon('up'));
  const typed = () => send.disabled = busy || !box.value.trim();
  const form = h('form', { class: 'say', onsubmit: e => { e.preventDefault(); if (box.value.trim()) move(box.value.trim()); } }, box, send);
  box.oninput = typed;
  box.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } };

  const say = (text, cls) => { const p = h('p', { class: cls }, text); story.append(p); return p; };
  const scene = () => { const e = h('div'); story.append(e); return e; };
  const answer = (text, from) => {   // the player's line, with a way back to the moment before it
    const e = h('div', { class: 'mine' }, h('p', {}, text), from && tool(T.go_back, 'undo', async () => {
      const made = await api(`/rides/${id}/branch`, { method: 'POST', body: { turn: from } }); flash = T.went_back; go(`/play/${made.id}`);
    }));
    story.append(e); return e;
  };
  const write = (e, text) => e.replaceChildren(...paragraphs(text).map(paragraph));
  let panel = '';
  const meter = text => { panel = text; meterBox.replaceChildren(...text.split(' · ').filter(Boolean).map(t => h('span', {}, t))); };
  const finale = (e, ending) => e.append(h('div', { class: 'finale' }, h('span', {}, T.ending), h('b', {}, ending), link(`/w/${w.id}`, { class: 'button second' }, T.another_ending)));
  const aloud = (e, inner) => inner && e.append(h('p', { class: 'inner' }, h('span', {}, w.thinker ? T.thinker(w.thinker) : T.thinks), inner));
  const offer = (list, again) => {
    const wishes = h('div', { class: 'chips', hidden: true }, Object.entries(T.wishes).map(([k, label]) => press('', () => move(null, true, k || undefined), label)));
    const open = press('plain', () => { wishes.hidden = !wishes.hidden; open.setAttribute('aria-expanded', String(!wishes.hidden)); roll.scrollTop = roll.scrollHeight; }, T.rewrite);
    const twists = h('div', { class: 'chips', hidden: true }, Object.entries(T.twists).map(([k, label]) => press('', () => move(T.twist_said[k], false, undefined, k), label)));
    const other = press('plain', () => { twists.hidden = !twists.hidden; other.setAttribute('aria-expanded', String(!twists.hidden)); roll.scrollTop = roll.scrollHeight; }, T.other_move);
    replies.replaceChildren(...list.map(text => h('div', { class: 'reply' },
      tool(T.change_first + text, 'pen', () => { box.value = text + ' '; box.focus(); box.setSelectionRange(box.value.length, box.value.length); typed(); }, 'edit'),
      press('send', () => move(text), text))), h('div', { class: 'redo' }, h('div', { class: 'two' }, other, again && open), twists, wishes));
  };
  const top = e => roll.scrollTo({ top: e.offsetTop - story.offsetTop - 12, behavior: 'smooth' });
  const wall = () => {
    over = true; form.remove();
    replies.replaceChildren(h('div', { class: 'stop' }, h('h2', {}, T.wall), h('p', {}, T.wall_about), link(`/join?next=/play/${id}`, { class: 'button' }, T.register)));
  };

  async function move(said, redo = false, wish, twist) {
    if (busy || over) return;
    busy = true; typed();
    const kept = [...story.childNodes], offers = [...replies.childNodes], meant = panel, seen = shown;
    story.querySelectorAll('.note').forEach(e => e.remove());
    if (redo) story.lastElementChild.remove();
    for (const e of story.children) if (!(redo && e === story.lastElementChild)) e.classList.add('old');
    const line = said && answer(said, lastTurn), wait = say(me?.mode === 'deep' ? T.waiting_deep : T.waiting, 'wait'), anchor = redo ? [...story.querySelectorAll('.mine')].pop() ?? wait : line || wait, page = scene();
    replies.replaceChildren(); box.value = '';
    story.style.minHeight = anchor.offsetTop - story.offsetTop + roll.clientHeight + 'px'; top(anchor);
    let text = '', rest = '', done = false;
    try {
      const r = await fetch(`/api/rides/${id}/move`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ said, redo, wish, twist }) });
      if (r.status === 402) { story.replaceChildren(...kept); wall(); return; }
      if (!r.ok) throw Error();
      const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
      for (let part; !(part = await reader.read()).done;) {
        const ready = (rest + part.value).split('\n'); rest = ready.pop();
        for (const e of ready.map(JSON.parse)) {
          if (e.stop) throw Object.assign(Error(), { stop: e.stop });
          if (e.error) throw Error(e.error);
          if (e.said) line.querySelector('p').textContent = said = e.said;
          if (e.panel) meter(e.panel);
          if (e.text) { wait.remove(); write(page, text += e.text); }
          if (e.again) { text = ''; write(page, ''); page.before(wait); }
          if (e.done) { done = true; lastTurn = e.done.id; wait.remove(); write(page, e.done.scene); aloud(page, e.done.inner); if (redo) turns.pop(); turns.push({ ...e.done, said: said ?? seen?.said ?? '', place: page }); look(turns.at(-1)); watch(turns.at(-1)); rehearse(turns.at(-1)); if (e.done.ending) finale(page, e.done.ending); meter(e.done.panel); offer(e.done.replies, !!said || redo); }
        }
      }
      if (!done) throw Error();
    } catch (x) {
      story.replaceChildren(...kept); look(seen); meter(meant); replies.replaceChildren(...offers);
      for (const e of story.children) e.classList.remove('old');
      say(x.stop ? T.stopped(T.rules[x.stop]) : T.lost_line, 'note');
      if (said) box.value = said; else if (!redo) replies.replaceChildren(press('button', () => move(null), T.try_again));
      roll.scrollTop = roll.scrollHeight;
    } finally { story.style.minHeight = ''; busy = false; typed(); }
  }

  // What the story holds on to, and the player's corrections to it
  const side = h('div', { class: 'side' });
  const remember = async () => {
    const now = await api(`/rides/${id}`), good = h('p', { class: 'error good', role: 'status' });
    const known = h('div');
    const fill = ({ notes, turns }) => {
      // the last line of the notes lists used-up devices: it is for the storyteller, not for the player
      const facts = notes.split('\n').filter(Boolean).slice(0, 5).map(l => l.split(/:\s*(.*)/)).filter(([, v]) => v && v !== '-');
      const late = !facts.length && turns.length > 1;   // the notes are written a few seconds after the scene
      known.replaceChildren(h('p', { class: 'lead' }, facts.length ? T.memory_about : late ? T.memory_late : T.memory_empty), h('dl', {}, facts.flatMap(([k, v]) => [h('dt', {}, k[0] + k.slice(1).toLowerCase()), h('dd', {}, v)])));
      if (late) setTimeout(async () => known.isConnected && fill(await api(`/rides/${id}`)), 2000);
    };
    const fixes = h('textarea', { name: 'fixes', maxlength: '1000', placeholder: T.fix_hint, value: now.fixes });
    const close = tool(T.close, 'close', () => { sheet.remove(); knob.focus(); });
    const sheet = h('section', { class: 'memory', 'aria-label': T.memory, onkeydown: e => { if (e.key === 'Escape') close.click(); } }, h('header', {}, h('h2', {}, T.memory), close),
      h('div', {}, known,
        h('form', { onsubmit: async e => { e.preventDefault(); await api(`/rides/${id}`, { method: 'PATCH', body: { fixes: fixes.value } }); good.textContent = T.saved; } },
          h('label', { class: 'field' }, h('span', {}, T.fix), fixes), good, h('button', { class: 'button second' }, T.save))));
    side.append(sheet); close.focus(); fill(now);
  };
  const knob = tool(T.memory, 'memory', remember);

  if (info.comic && lang === 'ru' && ride.turns.length) story.append(h('img', { class: 'comic', src: media(w.id, info.comic), alt: T.comic }));
  ride.turns.forEach((t, n) => {
    const e = [t.said && answer(t.said, ride.turns[n - 1]?.id), scene()]; write(e[1], t.scene); aloud(e[1], t.inner);
    turns.push({ ...t, place: e[1] }); if (t.ending) finale(e[1], t.ending);
    if (n < ride.turns.length - 1) e.forEach(x => x && x.classList.add('old'));
  });
  const end = ride.turns.at(-1); lastTurn = end?.id ?? null;
  if (note) say(note, 'note');
  if (turns.length) look(turns.at(-1)); else picture(media(w.id, w.shots[0]));
  roll.onscroll = () => {   // scrolling back through the story turns the pictures back too
    if (busy) return; const line = roll.scrollTop + roll.clientHeight * .4, t = turns.findLast(t => t.place.offsetTop - story.offsetTop <= line) ?? turns[0];
    if (t && t !== shown) look(t);
  };
  meter(end?.panel ?? ''); if (end) offer(end.replies, !!end.said); typed();
  app.addEventListener('shown', () => {
    turns.forEach(t => t.art === 'drawing' && watch(t));
    if (ride.writing) {   // a scene is still being written since last time: wait for it
      busy = true; typed(); replies.replaceChildren(h('p', { class: 'plain' }, T.still_writing)); roll.scrollTop = roll.scrollHeight;
      return setTimeout(() => location.pathname === `/play/${id}` && show(), 1500);
    }
    if (!end) return move(null);   // the character knows this player and speaks first
    if (said) return move(said);
    if (note) { roll.scrollTop = roll.scrollHeight; return; }
    const you = [...story.querySelectorAll('.mine')].pop(); if (you) roll.scrollTop = you.offsetTop - story.offsetTop - 12;
  }, { once: true });
  side.append(h('div', { class: 'bar' }, meterBox, knob, quality(ride)), roll, form);
  const keys = e => {   // 1, 2, 3: the three replies
    if (!side.isConnected) return removeEventListener('keydown', keys);
    if (/^[123]$/.test(e.key) && !e.metaKey && !e.ctrlKey && !e.altKey && !/TEXTAREA|INPUT/.test(document.activeElement.tagName)) (document.querySelectorAll('.cinema .answers button:not(.again)')[e.key - 1] ?? (document.querySelector('.cinema') ? null : replies.querySelectorAll('.send')[e.key - 1]))?.click();
  };
  addEventListener('keydown', keys);
  frame.append(status, window === top ? link(`/w/${w.id}`, { class: 'icon', 'aria-label': T.leave, title: T.leave }, icon('back')) : '', ride.draws && tool(T.pictures, 'grid', gallery, 'icon right'), ride.speaks && watchButton);
  return h('div', { class: 'play' }, frame, side);
}

// How well the story is told: one choice for all stories. And in what manner: for this one
function quality(ride) {
  if (!me?.modes) return '';
  const title = m => T.modes[m.id][0];
  const label = h('span', {}, title(me.modes.find(m => m.id === me.mode))), button = h('button', { type: 'button', 'aria-haspopup': 'true', 'aria-expanded': 'false', title: T.quality }, label, icon('down'));
  const menu = h('div', { class: 'list', role: 'menu', 'aria-label': T.quality, hidden: true }), box = h('div', { class: 'choose' }, button, menu);
  const open = on => { menu.hidden = !on; button.setAttribute('aria-expanded', String(on)); if (on) menu.querySelector('[aria-checked=true]').focus(); };
  menu.append(...me.modes.map(m => h('button', { type: 'button', role: 'menuitemradio', 'aria-checked': String(m.id === me.mode), onclick: async e => {
    const chosen = e.currentTarget;
    await api('/mode', { method: 'POST', body: { mode: m.id } }); me.mode = m.id; label.textContent = title(m);
    for (const b of menu.querySelectorAll('[role]')) b.setAttribute('aria-checked', String(b === chosen));
    open(false); button.focus();
  } }, h('b', {}, title(m)), h('small', {}, m.paid ? T.paid : T.free), h('span', {}, T.modes[m.id][1]))));
  menu.append(h('div', { class: 'manner' }, h('p', {}, T.manner), h('div', { class: 'chips' }, Object.entries(T.manners).map(([k, name]) => h('button', { type: 'button', 'aria-pressed': String(ride.style === k), onclick: async e => {
    await api(`/rides/${ride.id}`, { method: 'PATCH', body: { style: k } }); ride.style = k;
    for (const b of e.target.parentNode.children) b.setAttribute('aria-pressed', String(b === e.target));
  } }, name)))));
  button.onclick = () => open(menu.hidden);
  box.onkeydown = e => {
    if (e.key === 'Escape') { open(false); button.focus(); }
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], all = [...menu.querySelectorAll('button')];
    if (step && !menu.hidden) { e.preventDefault(); all[(all.indexOf(document.activeElement) + step + all.length) % all.length].focus(); }
  };
  addEventListener('pointerdown', e => box.contains(e.target) || open(false));
  return box;
}

// -- my stories --------------------------------------------------------------

function mine() {
  name(T.stories);
  const row = r => {
    const e = h('div', { class: 'ride' }, link(`/play/${r.id}`, { tabindex: '-1', 'aria-hidden': 'true' }, h('img', { src: r.art ? `/art/${r.art}` : media(r.world, r.shot ?? 'cover'), alt: '' })),
      link(`/play/${r.id}`, {}, h('b', {}, r.title), h('p', { class: 'last' }, r.last), h('p', {}, T.moves(r.moves))));
    e.append(tool(T.delete_story(r.title), 'bin', async () => { if (confirm(T.delete_story_sure)) { await api(`/rides/${r.id}`, { method: 'DELETE' }); show(); } }));
    return e;
  };
  return site(h('h1', {}, T.stories), h('br'), rides.length ? rides.map(row) : [h('p', {}, T.stories_empty), h('div', { class: 'actions' }, link('/', { class: 'button' }, T.pick_world))]);
}

// -- sign in, register -------------------------------------------------------

const next = () => { const n = new URLSearchParams(location.search).get('next') ?? '/'; return /^\/(?![\/\\])/.test(n) ? n : '/'; };
const field = (label, props, hint) => h('label', { class: 'field' }, h('span', {}, label), h(props.tag ?? 'input', { type: props.tag ? undefined : 'text', ...props, tag: undefined }), hint && h('small', {}, hint));
function sender(run, button, ...kids) {
  const error = h('p', { class: 'error', role: 'alert' });
  return h('form', { onsubmit: async e => {
    e.preventDefault(); const b = e.submitter, f = e.target; if (b) b.disabled = true; error.textContent = ''; error.className = 'error';
    try { const note = await run(new FormData(f), f); if (note) { error.className = 'error good'; error.textContent = note; } } catch (x) { error.textContent = x.message; }
    if (b) b.disabled = false;
  } }, ...kids, error, h('button', { class: 'button' }, button));
}
function login() {
  if (member()) { go(next()); return null; }
  name(T.welcome_back);
  return site(h('div', { class: 'form' }, h('h1', {}, T.welcome_back),
    sender(async d => { await api('/login', { method: 'POST', body: Object.fromEntries(d) }); await refresh(); go(next()); }, T.sign_in,
      field(T.email, { type: 'email', name: 'email', autocomplete: 'email', required: true }), field(T.password, { type: 'password', name: 'password', autocomplete: 'current-password', required: true })),
    h('p', { class: 'aside' }, T.first_time, ' ', link('/join' + location.search, {}, T.join))));
}
function join() {
  if (member()) { go(next()); return null; }
  name(T.join);
  return site(h('div', { class: 'form' }, h('h1', {}, T.join), me && h('p', {}, T.kept),
    sender(async d => { await api('/register', { method: 'POST', body: { ...Object.fromEntries(d), adult: d.has('adult'), ref: ref() } }); await refresh(); go(next()); }, T.join,
      field(T.name, { name: 'name', autocomplete: 'nickname', required: true, minlength: '2', maxlength: '30' }), field(T.email, { type: 'email', name: 'email', autocomplete: 'email', required: true }),
      field(T.password, { type: 'password', name: 'password', autocomplete: 'new-password', required: true, minlength: '8' }, T.eight),
      h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'adult', required: true }), h('span', {}, T.adult))),
    h('p', { class: 'aside' }, T.have_account, ' ', link('/login' + location.search, {}, T.sign_in))));
}

// Keys for agents: the key is shown once, the site keeps only its print
async function agents() {
  const A = T.agents, list = h('div'), out = h('div'), url = `${location.origin}/mcp`;
  const code = text => { const b = tool(T.copy_code, 'copy', async () => { await navigator.clipboard.writeText(text); b.title = T.copied; }); return h('div', { class: 'code' }, h('code', {}, text), b); };
  const draw = async () => list.replaceChildren(...(await api('/keys')).map(k => h('div', { class: 'key' }, h('b', {}, k.name), h('span', {}, k.used ? A.used(k.used.slice(0, 10)) : A.unused), tool(A.drop, 'bin', async () => { await api(`/keys/${k.id}`, { method: 'DELETE' }); draw(); }))));
  await draw();
  return h('section', { class: 'part wide', id: 'agents' }, h('h2', {}, A.title), h('p', {}, A.about), list, sender(async d => {
    const { key } = await api('/keys', { method: 'POST', body: { name: d.get('name') } }); draw();
    out.replaceChildren(h('p', {}, A.once), h('h3', {}, 'Claude Code'), code(`claude mcp add --transport http wunder ${url} --header "Authorization: Bearer ${key}"`), h('h3', {}, A.others), code(JSON.stringify({ mcpServers: { wunder: { url, headers: { Authorization: `Bearer ${key}` } } } })), h('p', {}, A.say));
  }, A.make, field(A.name, { name: 'name', maxlength: '40', placeholder: 'Claude Code' })), out);
}

// -- profile ------------------------------------------------------------------

async function profile() {
  await refresh(); if (!member()) throw Object.assign(Error(), { code: 401 });
  name(me.name);
  const out = press('button second', async () => { await api('/logout', { method: 'POST' }); me = null; go('/'); }, T.sign_out);
  return site(h('h1', {}, me.name), h('p', {}, me.email), h('div', { class: 'actions' }, out),
    h('section', { class: 'part' }, h('h2', {}, T.invited), h('p', {}, me.came ? T.invited_some(me.came, me.moves) : T.invited_none)),
    h('section', { class: 'part' }, sender(async d => { await api('/me', { method: 'PATCH', body: { name: d.get('name') } }); await refresh(); show(); }, T.save,
      field(T.call_you, { name: 'name', value: me.name, required: true, minlength: '2', maxlength: '30' }))),
    h('section', { class: 'part' }, sender(async d => { await api('/me', { method: 'PATCH', body: { about: d.get('about') } }); await refresh(); return T.about_saved; }, T.save,
      field(T.about_you, { tag: 'textarea', name: 'about', maxlength: '600', placeholder: T.about_you_hint, value: me.about }, T.about_you_why))),
    await agents(),
    h('section', { class: 'part' }, h('h2', {}, T.change_password), sender(async (d, f) => { await api('/me', { method: 'PATCH', body: Object.fromEntries(d) }); f.reset(); return T.password_changed; }, T.change_password,
      field(T.old_password, { type: 'password', name: 'old', autocomplete: 'current-password', required: true }), field(T.new_password, { type: 'password', name: 'new', autocomplete: 'new-password', required: true, minlength: '8' }, T.eight))),
    h('section', { class: 'part' }, h('h2', {}, T.leave_for_good), h('p', {}, T.leave_about),
      sender(async d => { await api('/me', { method: 'DELETE', body: Object.fromEntries(d) }); me = null; go('/'); }, T.delete_forever, field(T.password, { type: 'password', name: 'password', autocomplete: 'current-password', required: true }))));
}

// -- a world of your own -----------------------------------------------------------------

const ctx = { h, icon, tool, press, link, api, explain, media, go, site, T };
async function create(id) {
  if (!member()) throw Object.assign(Error(), { code: 401 });
  const { build, choose } = await import('./builder.js'); name(T.create);
  return id ? build(ctx, id) : choose(ctx, (await api('/worlds')).filter(w => w.mine));
}

await refresh().catch(() => {});
show();
