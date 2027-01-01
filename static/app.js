const app = document.getElementById('app');
const PATHS = {
  back: 'M15 5l-7 7 7 7', pen: 'M4 20l1-4L16 5l3 3L8 19l-4 1z', up: 'M12 19V5M6 11l6-6 6 6', bin: 'M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12', plus: 'M12 5v14M5 12h14',
};
let me = null;

// -- helpers -------------------------------------------------------------------

function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) e[k] = v; else if (k === 'class') e.className = v; else if (k in e && typeof v !== 'string') e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
  return e;
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('aria-hidden', 'true'); path.setAttribute('d', PATHS[name]); svg.append(path); return svg;
}
const media = (world, name) => `/media/${world}/${name}`;
const link = (href, props, ...kids) => h('a', { href, ...props }, ...kids);
const plural = (n, one, few, many) => `${n} ${n % 10 === 1 && n % 100 !== 11 ? one : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? few : many}`;
const member = () => me && !me.guest;

async function api(path, { method = 'GET', body, form } = {}) {
  let r;
  try { r = await fetch('/api' + path, { method, body: form ?? (body && JSON.stringify(body)), headers: body ? { 'Content-Type': 'application/json' } : {} }); }
  catch { throw Error('Нет связи с Вундером. Проверь, запущен ли он, и попробуй ещё раз'); }
  const data = await r.json().catch(() => null);
  if (!r.ok) throw Object.assign(Error(typeof data?.detail === 'string' ? data.detail : 'Не получилось. Попробуй ещё раз'), { code: r.status });
  return data;
}
const refresh = async () => { me = await api('/me'); };

// Whose link brought this person: kept until the first ride or registration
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

const ROUTES = [[/^\/$/, home], [/^\/w\/([a-z0-9-]+)$/, world], [/^\/play\/(\d+)$/, play], [/^\/my$/, mine], [/^\/create$/, edit], [/^\/edit\/([a-z0-9-]+)$/, edit],
  [/^\/login$/, login], [/^\/join$/, join], [/^\/me$/, profile]];
let visit = 0;
async function show() {
  const now = ++visit, [path] = location.pathname.split('?');
  document.documentElement.style.removeProperty('--accent');
  const [pattern, page] = ROUTES.find(([p]) => p.test(path)) ?? [/$/, lost];
  let out;
  try { out = await page(...(path.match(pattern) ?? []).slice(1)); }
  catch (e) { out = e.code === 401 ? (go('/login?next=' + encodeURIComponent(path)), null) : [bar(), h('main', {}, h('h1', {}, e.message), link('/', { class: 'button' }, 'На главную'))]; }
  if (now !== visit || !out) return;
  app.replaceChildren(...[out].flat()); scrollTo(0, 0); app.dispatchEvent(new Event('shown'));
}
function name(title) { document.title = title ? `${title} · Wunder` : 'Wunder'; }
function bar() {
  const at = p => location.pathname === p ? 'page' : undefined;
  return h('nav', { 'aria-label': 'Разделы' }, link('/', { class: 'logo' }, 'Wunder'),
    link('/my', { 'aria-current': at('/my') }, h('span', { class: 'long' }, 'Мои истории'), h('span', { class: 'short' }, 'Истории')),
    link('/create', { 'aria-current': at('/create') }, h('span', { class: 'long' }, 'Создать мир'), h('span', { class: 'short' }, 'Создать')),
    member() ? link('/me', { 'aria-current': at('/me') }, me.name) : link('/login', { class: 'in' }, 'Войти'));
}
function lost() { name('Не нашли'); return [bar(), h('main', {}, h('h1', {}, 'Такой страницы нет'), link('/', { class: 'button' }, 'На главную'))]; }

// -- home ------------------------------------------------------------------

const poster = w => link(`/w/${w.id}`, { class: 'poster' }, h('img', { src: media(w.id, 'cover'), alt: '', loading: 'lazy' }),
  h('div', { class: 'title' }, w.title), h('p', {}, w.line), w.by !== 'Вундер' && h('p', {}, w.by + (w.public ? '' : ' · видишь только ты')));

async function home() {
  name();
  const [worlds, rides] = await Promise.all([api('/worlds'), me ? api('/rides') : []]);
  const last = rides.find(r => r.shot), first = worlds[0];
  const hero = last
    ? h('header', { class: 'hero' }, h('img', { src: media(last.world, last.shot), alt: '' }), h('div', {}, h('h1', {}, last.title), h('p', { class: 'quote' }, last.last),
      h('div', { class: 'actions' }, link(`/play/${last.id}`, { class: 'button' }, 'Продолжить'), link(`/w/${last.world}`, { class: 'button quiet' }, 'О мире'))))
    : h('header', { class: 'hero' }, h('img', { src: media(first.id, first.wide), alt: '' }), h('div', {}, h('h1', {}, 'Аниме, где главный герой ты'),
      h('p', {}, 'Говори и делай что хочешь. Герои отвечают, история меняется, и они помнят тебя даже через месяц.'), link(`/w/${first.id}`, { class: 'button' }, 'Начать первую историю')));
  return [bar(), hero, h('main', {}, h('h1', {}, 'Миры'), h('div', { class: 'posters' }, worlds.map(poster),
    link('/create', { class: 'new' }, icon('plus'), h('span', { class: 'title' }, 'Твой мир'), h('span', {}, 'Придумай героя и первую сцену'))))];
}

// -- world ----------------------------------------------------------------------

async function world(id) {
  const w = await api(`/worlds/${id}`); name(w.title); document.documentElement.style.setProperty('--accent', w.accent);
  const error = h('p', { class: 'error', role: 'alert' });
  const start = async e => {
    e.preventDefault(); const button = e.submitter; button.disabled = true;
    try { const { id: ride } = await api('/rides', { method: 'POST', body: { world: id, role: new FormData(e.target).get('role') ?? '', ref: ref() } }); await refresh(); go(`/play/${ride}`); }
    catch (x) { error.textContent = x.message; button.disabled = false; }
  };
  const share = h('button', { type: 'button', class: 'button quiet' }, 'Скопировать ссылку');
  share.onclick = async () => { await navigator.clipboard.writeText(`${location.origin}/w/${id}${me?.code ? `?ref=${me.code}` : ''}`); share.textContent = 'Ссылка скопирована'; };
  const drop = h('button', { type: 'button', class: 'linkish' }, 'Удалить мир');
  drop.onclick = async () => { if (drop.dataset.sure) { await api(`/worlds/${id}`, { method: 'DELETE' }); go('/'); } else { drop.dataset.sure = 1; drop.textContent = 'Точно удалить? Исчезнут и все истории в нём'; } };
  return [bar(), h('main', {}, h('div', { class: 'world' }, h('img', { src: media(id, 'cover'), alt: `Обложка: ${w.title}` }),
    h('form', { onsubmit: start }, h('h1', {}, w.title), h('p', { class: 'line' }, w.line), h('p', { class: 'about' }, w.about), h('p', { class: 'meta' }, `${w.genre} · ${w.by}`),
      w.roles.length > 0 && h('fieldset', {}, h('legend', {}, 'Кем ты будешь'), w.roles.map((r, n) => h('label', { class: 'role' },
        h('input', { type: 'radio', name: 'role', value: r.name, checked: n === 0 }), h('b', {}, r.name), h('span', {}, r.line)))),
      error, h('div', { class: 'actions' }, w.last && link(`/play/${w.last}`, { class: 'button' }, 'Продолжить'),
        h('button', { class: w.last ? 'button quiet' : 'button' }, w.last ? 'Начать заново' : 'Играть'),
        w.mine && link(`/edit/${id}`, { class: 'linkish' }, 'Изменить мир'), w.mine && drop),
      h('div', { class: 'share' }, member() ? 'Позови друзей: в профиле видно, сколько людей пришло по твоим ссылкам.' : 'Позови друзей в этот мир.', h('br'), share))))];
}

// -- play ---------------------------------------------------------------------

async function play(id) {
  const ride = await api(`/rides/${id}`), w = ride.world; name(w.title); document.documentElement.style.setProperty('--accent', w.accent);
  const info = ride.turns.length < 2 ? await api(`/worlds/${w.id}`) : {};
  let busy = false, over = false;

  const shots = Object.fromEntries(w.shots.map(s => [s, h('img', { src: media(w.id, s), alt: '' })]));
  const picture = shot => { for (const [s, img] of Object.entries(shots)) img.classList.toggle('on', s === shot); };
  const panel = h('div', { class: 'panel', hidden: true }), story = h('section', { class: 'story', 'aria-live': 'polite' }), replies = h('div', { class: 'replies' });
  const roll = h('div', { class: 'scroll' }, story, replies);
  const box = h('textarea', { rows: 1, maxLength: 500, placeholder: 'Или напиши своё', 'aria-label': 'Твой ответ' });
  const send = h('button', { class: 'button', 'aria-label': 'Отправить' }, icon('up'));
  const typed = () => send.disabled = busy || !box.value.trim();
  const form = h('form', { class: 'say', onsubmit: e => { e.preventDefault(); if (box.value.trim()) move(box.value.trim()); } }, box, send);
  box.oninput = typed;
  box.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } };

  const say = (text, cls) => { const p = h('p', { class: cls }, text); story.append(p); return p; };
  const scene = () => { const e = h('div'); story.append(e); return e; };
  // lines of dialogue are brighter than the narration
  const write = (e, text) => e.replaceChildren(...text.split(/\n+/).filter(t => t.trim()).map(t => h('p', { class: /^\s*[—–]|[«"“]/.test(t) ? 'speech' : undefined }, t)));
  const meter = text => { panel.textContent = text; panel.hidden = !text; };
  const offer = (list, again) => replies.replaceChildren(...list.map(text => h('div', { class: 'reply' },
    h('button', { class: 'edit', 'aria-label': 'Дописать: ' + text, onclick: () => { box.value = text + ' '; box.focus(); box.setSelectionRange(box.value.length, box.value.length); typed(); } }, icon('pen')),
    h('button', { class: 'send', onclick: () => move(text) }, text))), again ? h('button', { class: 'linkish', onclick: () => move(null, true) }, 'Переписать эту сцену') : '');
  const top = e => roll.scrollTo({ top: e.offsetTop - story.offsetTop - 16, behavior: 'smooth' });
  const wall = () => {
    over = true; form.remove();
    replies.replaceChildren(h('div', { class: 'stop' }, h('h2', {}, 'Дальше будет интереснее'), h('p', {}, 'Зарегистрируйся, и история продолжится с этого места. А герои запомнят тебя.'),
      link(`/join?next=/play/${id}`, { class: 'button' }, 'Зарегистрироваться')));
  };

  async function move(said, redo = false) {
    if (busy || over) return;
    busy = true; typed();
    const kept = [...story.childNodes], offers = [...replies.childNodes], shot = w.shots.find(s => shots[s].classList.contains('on')), meant = panel.textContent;
    story.querySelector('.fail')?.remove();
    if (redo) story.lastElementChild.remove();
    for (const e of story.children) if (!(redo && e === story.lastElementChild)) e.classList.add('old');
    const mine = said && say(said, 'you'), wait = say('…', 'wait'), anchor = redo ? story.querySelector('.you:last-of-type') ?? wait : mine ?? wait, page = scene();
    replies.replaceChildren(); box.value = '';
    story.style.minHeight = anchor.offsetTop - story.offsetTop + roll.clientHeight + 'px'; top(anchor);
    let text = '', rest = '', done = false;
    try {
      const r = await fetch(`/api/rides/${id}/move`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ said, redo }) });
      if (r.status === 402) { story.replaceChildren(...kept); wall(); return; }
      if (!r.ok) throw Error();
      const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
      for (let part; !(part = await reader.read()).done;) {
        const ready = (rest + part.value).split('\n'); rest = ready.pop();
        for (const e of ready.map(JSON.parse)) {
          if (e.error) throw Error(e.error);
          if (e.shot) { picture(e.shot); if (e.panel) meter(e.panel); }
          if (e.text) { wait.remove(); write(page, text += e.text); }
          if (e.again) { text = ''; write(page, ''); page.before(wait); }
          if (e.done) { done = true; wait.remove(); write(page, e.done.scene); picture(e.done.shot); meter(e.done.panel); offer(e.done.replies, !!said || redo); }
        }
      }
      if (!done) throw Error();
    } catch {
      story.replaceChildren(...kept); picture(shot); meter(meant); replies.replaceChildren(...offers);
      for (const e of story.children) e.classList.remove('old');
      say('Связь с миром оборвалась. Попробуй ещё раз, история сохранена.', 'fail');
      if (said) box.value = said; else if (!redo) replies.replaceChildren(h('button', { class: 'button', onclick: () => move(null) }, 'Попробовать ещё раз'));
      roll.scrollTop = roll.scrollHeight;
    } finally { story.style.minHeight = ''; busy = false; typed(); }
  }

  if (info.comic) story.append(h('img', { class: 'comic', src: media(w.id, info.comic), alt: 'Комикс: как всё началось' }));
  ride.turns.forEach((t, n) => {
    const last = n === ride.turns.length - 1;
    const e = [t.said && say(t.said, 'you'), scene()]; write(e[1], t.scene);
    if (!last) e.forEach(x => x && x.classList.add('old'));
  });
  const end = ride.turns.at(-1);
  picture(end?.shot ?? w.shots[0]); meter(end?.panel ?? ''); if (end) offer(end.replies, !!end.said); typed();
  app.addEventListener('shown', () => {
    if (ride.writing) {   // a scene is still being written since last time: wait for it
      busy = true; typed(); replies.replaceChildren(h('p', { class: 'linkish' }, 'Сцена дописывается…')); roll.scrollTop = roll.scrollHeight;
      return setTimeout(() => location.pathname === `/play/${id}` && show(), 1500);
    }
    if (!end) return move(null);   // the character knows this player and speaks first
    const you = [...story.querySelectorAll('.you')].pop(); if (you) roll.scrollTop = you.offsetTop - story.offsetTop - 16;
  }, { once: true });
  return h('div', { class: 'play' }, h('div', { class: 'frame' }, Object.values(shots), link(`/w/${w.id}`, { class: 'icon', 'aria-label': 'Выйти из истории' }, icon('back'))),
    h('div', { class: 'side' }, panel, roll, form));
}

// -- my stories --------------------------------------------------------------

async function mine() {
  name('Мои истории');
  const rides = me ? await api('/rides') : [];
  const row = r => {
    const e = h('div', { class: 'ride' }, link(`/play/${r.id}`, { tabindex: '-1', 'aria-hidden': 'true' }, h('img', { src: media(r.world, r.shot ?? 'cover'), alt: '' })),
      link(`/play/${r.id}`, {}, h('div', { class: 'title' }, r.title), h('p', { class: 'last' }, r.last), h('p', {}, [r.role, plural(r.moves, 'ход', 'хода', 'ходов')].filter(Boolean).join(' · '))));
    const drop = h('button', { class: 'icon', 'aria-label': `Удалить историю «${r.title}»` }, icon('bin'));
    drop.onclick = async () => { if (confirm('Удалить эту историю? Герои забудут всё, что в ней было.')) { await api(`/rides/${r.id}`, { method: 'DELETE' }); e.remove(); } };
    e.append(drop); return e;
  };
  return [bar(), h('main', {}, h('h1', {}, 'Мои истории'), rides.length ? rides.map(row) : [h('p', {}, 'Пока пусто. Выбери мир, и первая история появится здесь.'), h('br'), link('/', { class: 'button' }, 'Выбрать мир')])];
}

// -- sign in, register -------------------------------------------------------

const next = () => { const n = new URLSearchParams(location.search).get('next') ?? '/'; return /^\/(?!\/)/.test(n) ? n : '/'; };
const field = (label, props, hint) => h('label', { class: 'field' }, h('span', {}, label), h(props.tag ?? 'input', { type: props.tag ? undefined : 'text', ...props, tag: undefined }), hint && h('small', {}, hint));
function sender(run, button, ...kids) {
  const error = h('p', { class: 'error', role: 'alert' });
  return h('form', { onsubmit: async e => {
    e.preventDefault(); const b = e.submitter; if (b) b.disabled = true; error.textContent = ''; error.className = 'error';
    try { const note = await run(new FormData(e.target), e.target); if (note) { error.className = 'error good'; error.textContent = note; } } catch (x) { error.textContent = x.message; }
    if (b) b.disabled = false;
  } }, ...kids, error, h('button', { class: 'button' }, button));
}
function login() {
  if (member()) { go(next()); return null; }
  name('Вход');
  return [bar(), h('main', {}, h('div', { class: 'form' }, h('h1', {}, 'С возвращением'), h('p', {}, 'Твои истории ждут там, где ты остановился.'),
    sender(async d => { await api('/login', { method: 'POST', body: Object.fromEntries(d) }); await refresh(); go(next()); }, 'Войти',
      field('Почта', { type: 'email', name: 'email', autocomplete: 'email', required: true }), field('Пароль', { type: 'password', name: 'password', autocomplete: 'current-password', required: true })),
    h('p', { class: 'after' }, 'Впервые здесь? ', link('/join' + location.search, {}, 'Зарегистрируйся'))))];
}
function join() {
  if (member()) { go(next()); return null; }
  name('Регистрация');
  return [bar(), h('main', {}, h('div', { class: 'form' }, h('h1', {}, 'Как тебя запомнить?'), h('p', {}, me ? 'Истории, которые ты уже начал, останутся с тобой.' : 'Герои будут узнавать тебя в каждой новой истории.'),
    sender(async d => { await api('/register', { method: 'POST', body: { ...Object.fromEntries(d), adult: d.has('adult'), ref: ref() } }); await refresh(); go(next()); }, 'Зарегистрироваться',
      field('Имя', { name: 'name', autocomplete: 'nickname', required: true, minlength: '2', maxlength: '30' }), field('Почта', { type: 'email', name: 'email', autocomplete: 'email', required: true }),
      field('Пароль', { type: 'password', name: 'password', autocomplete: 'new-password', required: true, minlength: '8' }, 'Не короче 8 знаков'),
      h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'adult', required: true }), h('span', {}, 'Мне уже есть 18 лет'))),
    h('p', { class: 'after' }, 'Уже есть аккаунт? ', link('/login' + location.search, {}, 'Войди'))))];
}

// -- profile ------------------------------------------------------------------

async function profile() {
  await refresh(); if (!member()) throw Object.assign(Error(), { code: 401 });
  name(me.name);
  const out = h('button', { class: 'button quiet', onclick: async () => { await api('/logout', { method: 'POST' }); me = null; go('/'); } }, 'Выйти');
  return [bar(), h('main', {}, h('h1', {}, me.name), h('p', {}, me.email), h('br'), out,
    h('section', { class: 'block' }, h('h2', {}, 'Кто пришёл от тебя'), h('p', {}, me.came ? `${plural(me.came, 'человек', 'человека', 'человек')}, вместе они сделали ${plural(me.moves, 'ход', 'хода', 'ходов')}.` : 'Пока никто. Скопируй ссылку на странице любого мира и отправь друзьям.')),
    h('section', { class: 'block' }, h('h2', {}, 'Имя'), sender(async d => { await api('/me', { method: 'PATCH', body: { name: d.get('name') } }); await refresh(); document.querySelector('main > h1').textContent = me.name; document.querySelector('nav').replaceWith(bar()); return 'Сохранено'; },
      'Сохранить имя', field('Как тебя называть', { name: 'name', value: me.name, required: true, minlength: '2', maxlength: '30' }))),
    h('section', { class: 'block' }, h('h2', {}, 'Пароль'), sender(async (d, f) => { await api('/me', { method: 'PATCH', body: Object.fromEntries(d) }); f.reset(); return 'Пароль изменён. На других устройствах нужно войти заново'; }, 'Сменить пароль',
      field('Старый пароль', { type: 'password', name: 'old', autocomplete: 'current-password', required: true }), field('Новый пароль', { type: 'password', name: 'new', autocomplete: 'new-password', required: true, minlength: '8' }, 'Не короче 8 знаков'))),
    h('section', { class: 'block' }, h('h2', {}, 'Удалить аккаунт'), h('p', {}, 'Исчезнут все твои истории, миры и память героев о тебе. Вернуть их будет нельзя.'), h('br'),
      sender(async d => { await api('/me', { method: 'DELETE', body: Object.fromEntries(d) }); me = null; go('/'); }, 'Удалить навсегда', field('Пароль', { type: 'password', name: 'password', autocomplete: 'current-password', required: true }))))];
}

// -- a world of your own -----------------------------------------------------------------

async function edit(id) {
  if (!member()) throw Object.assign(Error(), { code: 401 });
  const w = id ? await api(`/worlds/${id}`) : null, old = w?.edit;
  if (id && !old) throw Error('Это не твой мир');
  name(id ? w.title : 'Новый мир');
  const pick = (cls, label, src, name) => {
    const input = h('input', { type: 'file', accept: 'image/jpeg,image/png,image/webp', 'aria-label': label, ...(name && { name }) }), e = h('label', { class: 'pick ' + cls }, h('span', {}, label), input);
    const set = url => { e.querySelector('img')?.remove(); e.append(h('img', { src: url, alt: '' })); };
    if (src) set(src);
    input.onchange = () => input.files[0] && set(URL.createObjectURL(input.files[0])); e.file = () => input.files[0]; return e;
  };
  const shots = h('div'), cover = pick('cover', 'Обложка, 2 на 3', id && media(id, 'cover'));
  const add = (when = '', src) => {
    const p = pick('', 'Картинка', src), t = h('input', { type: 'text', value: when, maxLength: 200, placeholder: 'Когда показывать: герой улыбается', 'aria-label': 'Когда показывать' });
    const row = h('div', { class: 'shot' }, p, t, h('button', { type: 'button', class: 'icon', 'aria-label': 'Убрать картинку', onclick: () => row.remove() }, icon('bin')));
    row.data = () => ({ file: p.file(), when: t.value, src }); shots.append(row);
  };
  if (old) Object.entries(old.shots).forEach(([k, when]) => add(when, media(id, k))); else add();
  const save = async d => {
    const rows = [...shots.children].map(r => r.data()), form = new FormData();
    if (rows.some(r => !r.file && !r.src)) throw Error('Выбери картинку в каждой строке или убери пустую');
    // the server takes the whole set of pictures, so the old ones are sent along with the new
    for (const r of rows) form.append('shots', r.file ?? await (await fetch(r.src)).blob(), r.file?.name ?? 'old.jpg');
    if (cover.file()) form.append('cover', cover.file());
    form.append('id', id ?? '');
    form.append('doc', JSON.stringify({ ...Object.fromEntries(['title', 'line', 'genre', 'about', 'text', 'scene'].map(k => [k, d.get(k)])), replies: d.getAll('reply'), shots: rows.map(r => r.when), public: d.has('public') }));
    go(`/w/${(await api('/worlds', { method: 'POST', form })).id}`);
  };
  return [bar(), h('main', {}, h('div', { class: 'form wide' }, h('h1', {}, id ? 'Изменить мир' : 'Новый мир'), h('p', {}, 'Напиши, кто в нём живёт и с чего всё начинается. Остальное герои сделают сами.'),
    sender(save, id ? 'Сохранить' : 'Создать мир',
      field('Название', { name: 'title', required: true, maxlength: '50', value: w?.title }), field('Строка о мире', { name: 'line', required: true, maxlength: '90', value: w?.line, placeholder: 'Соблюдай правила. Даже глупые' }, 'Её видят под обложкой'),
      field('Жанр', { name: 'genre', required: true, maxlength: '24', value: w?.genre, placeholder: 'Драма' }), field('О мире', { tag: 'textarea', name: 'about', maxlength: '1500' }, 'Чем зацепить игрока до начала. Без разгадок'),
      h('div', { class: 'field' }, cover), h('br'),
      field('Мир и герои', { tag: 'textarea', name: 'text', required: true, maxlength: '8000', placeholder: 'Где всё происходит и какие там правила.\nКак зовут главного героя, как он выглядит, как говорит, чего хочет и что скрывает.\nК чему идёт история.' }, 'Это читает только ИИ, игроки не увидят. Внешность опиши точно как на картинках'),
      field('Первая сцена', { tag: 'textarea', name: 'scene', required: true, maxlength: '3000' }, 'С неё начнёт каждый игрок. Говори ему «ты» и закончи вопросом героя'),
      h('fieldset', {}, h('legend', {}, 'Три первых ответа игрока'), [0, 1, 2].map(n => field(['Подойти ближе', 'Выждать', 'Сделать что-то дерзкое'][n], { name: 'reply', required: true, maxlength: '200', value: old?.opening.replies[n] }))),
      h('fieldset', {}, h('legend', {}, 'Картинки сцен'), shots, h('button', { type: 'button', class: 'button quiet', onclick: () => shots.children.length < 6 && add() }, icon('plus'), 'Ещё картинка')),
      h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'public', checked: !!(w?.public) }), h('span', {}, 'Показать всем. Без этого мир видишь только ты')))))]
    .map(e => { if (old) { const f = n => e.querySelector(`[name=${n}]`); if (f('text')) { f('about').value = w.about; f('text').value = old.text; f('scene').value = old.opening.scene; } } return e; });
}

await refresh().catch(() => {});
show();
