// Swipe labeler (vibecap/gallery/label.py). No frameworks. Works offline from a prefetched buffer:
// items + images live in IndexedDB / Cache Storage, answers go to an IndexedDB outbox that syncs with backoff.
'use strict';
const VER = (document.currentScript && new URL(document.currentScript.src).searchParams.get('v')) || 'dev';
const BUF = Math.max(10, Math.min(300, +(new URLSearchParams(location.search).get('buffer') || localStorage.getItem('buffer') || 100)));
const IMG = 'label-img-v1', MAP = {right: 'yes', left: 'no', up: 'unsure', skip: 'skip'};
const $ = id => document.getElementById(id);
const S = {me: null, task: null, spec: null, ready: [], hist: [], cur: null, shownAt: 0, base: 0, pending: 0, pdelta: 0,
  online: navigator.onLine, backoff: 2000, timer: 0, filling: false, more: true, heldByOthers: 0, renewedAt: 0, seq: 0,
  urls: [], first: false, flying: false, rejected: 0};
const LEASE_MS = 24 * 3600e3, RENEW_MS = 3600e3;

// ---------------------------------------------------------------------------------------------- IndexedDB
let dbp;
function db() {
  return dbp || (dbp = new Promise((ok, no) => {
    const r = indexedDB.open('vlabel', 1);
    r.onupgradeneeded = () => {
      const d = r.result;
      d.createObjectStore('items', {keyPath: ['task', 'item_id']}).createIndex('task', 'task');
      d.createObjectStore('outbox', {keyPath: 'label_id'});
      d.createObjectStore('kv', {keyPath: 'k'});
    };
    r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
  }));
}
async function tx(stores, mode, fn) {
  const d = await db();
  return new Promise((ok, no) => {
    const t = d.transaction(stores, mode); let out;
    Promise.resolve(fn(...[].concat(stores).map(s => t.objectStore(s)))).then(v => { out = v; });
    t.oncomplete = () => ok(out); t.onerror = t.onabort = () => no(t.error);
  });
}
const req = r => new Promise((ok, no) => { r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
const kvGet = k => tx('kv', 'readonly', s => req(s.get(k))).then(r => r && r.v);
const kvSet = (k, v) => tx('kv', 'readwrite', s => { s.put({k, v}); });
// the item buffer belongs to one coder: records carry the coder, other coders' records are ignored (and removed
// when the signed-in account changes, see resetBuffer)
const taskItems = t => tx('items', 'readonly', s => req(s.index('task').getAll(t)))
  .then(a => a.filter(i => S.me && i.coder === S.me.user));
const nextN = () => { const n = (+localStorage.getItem('lseq') || 0) + 1; localStorage.setItem('lseq', n); return n; };
const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : rid());
const outbox = () => tx('outbox', 'readonly', s => req(s.getAll()));

// ---------------------------------------------------------------------------------------------- network
async function api(path, body) {
  const ctl = new AbortController(), to = setTimeout(() => ctl.abort(), 20000);
  try {
    const r = await fetch(path, body === undefined ? {credentials: 'same-origin', cache: 'no-store', signal: ctl.signal} :
      {method: 'POST', credentials: 'same-origin', signal: ctl.signal, keepalive: JSON.stringify(body).length < 60000,
       headers: {'Content-Type': 'application/json', 'X-Label': '1'}, body: JSON.stringify(body)});
    net(true);
    if (r.status === 401) { warn('Signed out. <a href="/login?next=/label/">Sign in again</a> — your answers are kept on this phone.'); throw Object.assign(new Error('auth'), {auth: 1}); }
    if (!r.ok) throw Object.assign(new Error('http ' + r.status), {status: r.status});
    return await r.json();
  } catch (e) {
    if (e.name === 'AbortError' || e instanceof TypeError) net(false);
    throw e;
  } finally { clearTimeout(to); }
}
function net(on) { S.online = on && navigator.onLine; $('net').classList.toggle('on', !S.online); }
function warn(h) { const w = $('warn'); w.innerHTML = h || ''; w.classList.toggle('on', !!h); }
function warnText(t) { const w = $('warn'); w.textContent = t || ''; w.classList.toggle('on', !!t); }

// ---------------------------------------------------------------------------------------------- outbox sync
// Only the signed-in coder's answers are sent, oldest first (by a per-phone sequence number), so on this phone a later
// answer never reaches the server before an earlier one (the server's effective answer is the latest arrival).
// Answers of another account stay in the outbox until that account signs in again. Answers the server rejects move
// to a 'rejected' store: shown as a count in the header, can be sent again or downloaded, never dropped.
const ord = l => l.n || 0;
async function counts() {
  const all = await outbox(), me = S.me && S.me.user, mine = all.filter(l => l.coder === me);
  S.pending = mine.length; S.pdelta = mine.reduce((a, l) => a + (l.answer === 'retract' ? -1 : 1), 0);
  const other = all.filter(l => l.coder !== me);
  if (other.length && me) { S.warnOther = true; warnText(`${other.length} answer(s) on this phone were made under the account "${other[0].coder}". Sign in as that account to upload them; they are kept here until then.`); }
  else if (S.warnOther) { S.warnOther = false; warnText(''); }
  S.rejected = (await rejectedAll()).length;
  stats();
  return mine;
}
let flushP = null;
function flush() { return flushP || (flushP = doFlush().finally(() => { flushP = null; })); }
async function doFlush() {
  clearTimeout(S.timer);
  if (!S.me) return;
  try {
    for (;;) {
      const mine = (await counts()).sort((a, b) => ord(a) - ord(b) || (a.client_ts < b.client_ts ? -1 : a.client_ts > b.client_ts ? 1 : 0));
      if (!mine.length) { S.backoff = 2000; break; }
      const batch = mine.slice(0, 100), res = await api('/label/api/labels', {labels: batch});
      const done = new Set(res.accepted), bad = new Map(), wrong = [];
      for (const x of res.rejected || []) if (x.reason === 'wrong_coder') wrong.push(x.label_id); else bad.set(x.label_id, x.reason);
      const keep = new Map(batch.map(l => [l.label_id, l]));
      await tx(['outbox', 'kv'], 'readwrite', (o, kv) => {
        for (const id of done) o.delete(id);
        for (const [id, why] of bad) if (keep.has(id)) { kv.put({k: 'rejected:' + id, v: {label: keep.get(id), reason: why, at: new Date().toISOString()}}); o.delete(id); }
      });
      for (const id of done) { const l = keep.get(id); if (l) S.base += l.answer === 'retract' ? -1 : 1; }
      if (wrong.length) { warn('This phone thinks you are signed in as another account. <a href="/login?next=/label/">Sign in again</a>; your answers are kept.'); break; }
      if (!done.size && !bad.size) break;
    }
  } catch (e) {
    if (!e.auth) { S.backoff = Math.min(300000, S.backoff * 2); S.timer = setTimeout(flush, S.backoff * (0.75 + Math.random() / 2)); }
  } finally { await counts(); }
}
const rejectedAll = () => tx('kv', 'readonly', s => req(s.getAll())).then(a => a.filter(r => r.k.startsWith('rejected:')));
async function rejOpen() {
  const rs = await rejectedAll();
  const why = {};
  for (const r of rs) { const w = (r.v && r.v.reason) || 'rejected'; why[w] = (why[w] || 0) + 1; }
  $('rX').textContent = `${rs.length} answer(s) were not accepted by the server (${Object.entries(why).map(([k, v]) => `${v} × ${k}`).join(', ')}). ` +
    'They are kept on this phone. Send them again (for example after the task was fixed), or download them and send the file to the study team.';
  $('rejbox').hidden = false;
}
async function rejResend() {
  const rs = await rejectedAll();
  await tx(['outbox', 'kv'], 'readwrite', (o, kv) => { for (const r of rs) { o.put((r.v && r.v.label) || r.v); kv.delete(r.k); } });
  $('rejbox').hidden = true; await counts(); flush();
}
async function rejDownload() {
  const rs = await rejectedAll();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(rs.map(r => r.v), null, 1)], {type: 'application/json'}));
  a.download = `rejected_labels_${(S.me && S.me.user) || 'unknown'}_${new Date().toISOString().slice(0, 10)}.json`;
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
let deb = 0;
const soon = () => { clearTimeout(deb); deb = setTimeout(flush, 800); };

// ---------------------------------------------------------------------------------------------- buffer
async function cacheImages(urls) {
  const c = await caches.open(IMG);
  for (const u of urls) {
    if (await c.match(u)) continue;
    const r = await fetch(u, {credentials: 'same-origin'});
    if (!r.ok || r.redirected) throw new Error('img ' + r.status);
    await c.put(u, r);
  }
}
// Each refill renews the server leases of the items this phone holds, except items held untouched for over 24 h
// (idle_s = time since the item arrived or since this coder's last answer in the task, whichever is later), so a
// phone that is no longer used does not lock items away from other coders. With a full buffer, leases are renewed
// once an hour by a refill that asks for 0 items.
async function refill() {
  if (S.filling || !S.task || !S.me) return;
  const need = !S.ready.length || S.ready.length < BUF * 0.6, renew = Date.now() - S.renewedAt > RENEW_MS;
  if (!(need && (S.more || S.heldByOthers)) && !renew) return;
  S.filling = true;
  const task = S.task;
  try {
    const now = Date.now(), active = +(localStorage.getItem('active:' + S.me.user + ':' + task) || 0);
    const held = (await taskItems(task)).filter(i => i.state === 'ready')
      .map(i => ({id: i.item_id, idle_s: Math.max(0, Math.round((now - Math.max(i.got || 0, active)) / 1000))}));
    const n = need && (S.more || S.heldByOthers) ? BUF - S.ready.length : 0;
    const res = await api('/label/api/batch', {task, n, held});
    if (task !== S.task) return;
    S.renewedAt = Date.now(); S.base = res.n_done_by_me; S.heldByOthers = res.n_held_by_others || 0;
    if (n) S.more = res.n_more > 0 || res.items.length > 0;
    S.spec = res.task; kvSet('spec:' + task, res.task);
    let i = 0;
    const work = async () => {
      while (i < res.items.length) {
        const it = res.items[i++];
        try { await cacheImages(it.images); } catch (e) { continue; }   // not stored: the server hands it out again later
        const rec = {...it, task, coder: S.me.user, state: 'ready', seq: ++S.seq, got: Date.now()};
        await tx('items', 'readwrite', s => { s.put(rec); });
        if (task !== S.task) return;
        S.ready.push(rec); S.ready.sort((a, b) => a.seq - b.seq);
        if (!S.cur && !S.flying) show(); else stats();
      }
    };
    if (!S.ready.length && res.items.length) { const all = res.items; res.items = all.slice(0, 1); await work(); res.items = all; }
    await Promise.all([work(), work(), work()]);   // first card alone (fastest first card), then 3 in parallel
    stats();
  } catch (e) { /* offline or signed out: keep labelling from the buffer */ }
  finally {
    S.filling = false;
    if (task === S.task && !S.cur && !S.flying) show();   // after filling=false, so the message is not 'Loading…'
  }
}
async function prune(task) {   // answered and uploaded items leave the buffer (and their images the cache)
  const ob = new Set((await outbox()).map(l => l.label_id)), keep = new Set(S.hist.map(h => h.label_id));
  const gone = (await taskItems(task)).filter(i => i.state === 'done' && !ob.has(i.label_id) && !keep.has(i.label_id));
  if (!gone.length) return;
  await tx('items', 'readwrite', s => { for (const i of gone) s.delete([i.task, i.item_id]); });
  const c = await caches.open(IMG);
  for (const i of gone) for (const u of i.images) c.delete(u);
}

// ---------------------------------------------------------------------------------------------- tasks
async function resetBuffer(user) {   // the account changed: drop the previous coder's buffered items and images
  const all = await tx('items', 'readonly', s => req(s.getAll()));
  const gone = all.filter(i => i.coder !== user);
  await tx('items', 'readwrite', s => { for (const i of gone) s.delete([i.task, i.item_id]); });
  const c = await caches.open(IMG);
  for (const i of gone) for (const u of i.images || []) c.delete(u);
  S.ready = []; S.hist = []; S.cur = null; S.more = true; S.renewedAt = 0;
}
async function start() {
  if (navigator.serviceWorker) navigator.serviceWorker.register('/label/sw.js', {scope: '/label/'}).catch(() => {});
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  S.me = await kvGet('me');
  const tasks = await kvGet('tasks');
  const last = localStorage.getItem('task');
  if (S.me && last && tasks && tasks.some(t => t.task === last)) openTask(last); else if (tasks) listTasks(tasks);
  try {
    const r = await api('/label/api/tasks'), me = r.me, t = r.tasks;
    const changed = !S.me || S.me.user !== me.user;
    S.me = me; kvSet('me', me); kvSet('tasks', t);
    if (changed) {
      await resetBuffer(me.user);
      if (S.task && t.some(x => x.task === S.task)) openTask(S.task);
      else if (S.task) listTasks(t);
    }
    if (!S.task) { if (t.length === 1 && !last) openTask(t[0].task); else listTasks(t); }
  } catch (e) {
    if (e.auth && !S.me) location.href = '/login?next=/label/';
    else if (!tasks) $('tasks').innerHTML = '<div class="msg">Offline and nothing buffered yet. Open this page once with a connection.</div>';
  }
  flush();
}
function listTasks(tasks) {
  S.task = null; $('bar').hidden = true; $('back').hidden = true; $('title').textContent = 'Label';
  clearStage();
  const box = $('tasks'); box.hidden = false; box.innerHTML = '';
  if (!tasks.length) box.innerHTML = '<div class="msg">No labelling tasks yet.</div>';
  for (const t of tasks) {
    const b = document.createElement('button'); b.className = 'task';
    b.innerHTML = '<b></b><span></span>';
    b.firstChild.textContent = t.title;
    b.lastChild.textContent = `${t.n_done_by_me} done · ${t.n_left_for_me} left for you` +
      (t.n_held_by_others ? ` · ${t.n_held_by_others} held by other coders` : '') + ` · ${t.n_items} items`;
    b.onclick = () => openTask(t.task); box.appendChild(b);
  }
  stats();
}
async function openTask(task) {
  S.task = task; S.cur = null; S.hist = []; S.more = true; S.heldByOthers = 0; S.renewedAt = 0; localStorage.setItem('task', task);
  const tasks = (await kvGet('tasks')) || [];
  S.spec = tasks.find(t => t.task === task) || (await kvGet('spec:' + task));
  if (!S.spec) { S.spec = {title: task, question: '', answers: {}}; }
  S.base = S.spec.n_done_by_me || 0;
  $('tasks').hidden = true; $('bar').hidden = false; $('back').hidden = false; $('title').textContent = S.spec.title || task;
  const a = S.spec.answers || {};
  for (const [k, id] of [['right', 'R'], ['left', 'L'], ['up', 'U']]) {
    const txt = a[k] || {right: 'Yes', left: 'No', up: "Can't tell"}[k];
    $('l' + id).textContent = txt;
    $('b' + id).setAttribute('aria-label', `${txt} (swipe ${k})`);
  }
  await prune(task);
  const items = await taskItems(task);
  S.seq = items.reduce((m, i) => Math.max(m, i.seq || 0), 0);
  S.ready = items.filter(i => i.state === 'ready').sort((a, b) => a.seq - b.seq);
  await counts();
  show();
  if (!localStorage.getItem('seen:' + task) && S.spec.instructions) intro();
  refill();
}
function intro() {
  $('iT').textContent = S.spec.title || ''; $('iQ').textContent = S.spec.question || ''; $('iX').textContent = S.spec.instructions || '';
  $('intro').hidden = false; $('iGo').focus();
  $('iGo').onclick = () => { $('intro').hidden = true; localStorage.setItem('seen:' + S.task, '1'); };
}

// ---------------------------------------------------------------------------------------------- cards
function clearStage() {
  for (const c of document.querySelectorAll('#stage > .card, #stage > .msg')) c.remove();
  for (const u of S.urls) URL.revokeObjectURL(u); S.urls = [];
}
async function imgSrc(u) {
  try { const r = await (await caches.open(IMG)).match(u); if (r) { const o = URL.createObjectURL(await r.blob()); S.urls.push(o); return o; } } catch (e) {}
  return u;
}
function card(it, back) {
  const c = document.createElement('div'); c.className = 'card' + (back ? ' back' : '');
  c.innerHTML = '<div class="q"></div><div class="imgs"></div><div class="t"></div><div class="hint r"></div><div class="hint l"></div><div class="hint u"></div>';
  c.querySelector('.q').textContent = it.prompt || S.spec.question || '';
  const t = c.querySelector('.t'); if (it.text) t.textContent = it.text; else t.remove();
  const a = S.spec.answers || {};
  c.querySelector('.hint.r').textContent = a.right || 'Yes'; c.querySelector('.hint.l').textContent = a.left || 'No'; c.querySelector('.hint.u').textContent = a.up || "Can't tell";
  const box = c.querySelector('.imgs');
  for (const u of it.images) {
    const im = document.createElement('img'); im.alt = 'Screenshot ' + (box.children.length + 1) + ' (tap to enlarge)';
    im.decoding = 'async'; imgSrc(u).then(s => { im.src = s; }); box.appendChild(im);
  }
  return c;
}
function show() {
  clearStage();
  const st = $('stage');
  S.cur = S.ready[0] || null;
  if (!S.cur) {
    const m = document.createElement('div'); m.className = 'msg';
    m.textContent = S.filling ? 'Loading…' : S.more ? (S.online ? 'Loading…' : 'Buffer empty. Reconnect to load more items.')
      : S.heldByOthers ? `No items free right now: the remaining ${S.heldByOthers} are held by other coders' phones. ` +
        'Items they leave untouched come free within 24 hours; check back later.'
      : 'All done for this task. Thank you!';
    st.appendChild(m); stats(); buttons(); return;
  }
  if (S.ready[1]) st.appendChild(card(S.ready[1], true));
  const c = card(S.cur, false); st.appendChild(c); drag(c);
  S.shownAt = performance.now();
  if (!S.first) { S.first = true; window.__ttfc = performance.now(); performance.mark && performance.mark('first-card'); }
  stats(); buttons();
}
function buttons() {
  for (const id of ['bL', 'bU', 'bR', 'bS']) $(id).disabled = !S.cur;
  $('bUndo').disabled = !S.hist.length;
}
function stats() {
  const done = S.base + S.pdelta;
  $('stats').textContent = S.task ? `${done} done · ${S.ready.length} ready · ${S.pending} to upload` : (S.pending ? `${S.pending} to upload` : '');
  const r = $('rej'); r.hidden = !S.rejected; r.textContent = `${S.rejected} not accepted`;
}

let busy = Promise.resolve();
function answer(dir, el) {
  const it = S.cur; if (!it || !S.me) return;
  if (navigator.vibrate) navigator.vibrate(12);
  const lab = {label_id: uuid(), task: it.task, item_id: it.item_id, coder: S.me.user, n: nextN(),
    answer: MAP[dir], ms_to_answer: Math.round(performance.now() - S.shownAt), client_ts: new Date().toISOString(), app_version: VER};
  localStorage.setItem('active:' + S.me.user + ':' + it.task, Date.now());
  S.ready.shift(); S.cur = null;
  S.hist.push({item: it, label_id: lab.label_id}); if (S.hist.length > 5) S.hist.shift();
  S.pending++; S.pdelta++;
  busy = busy.then(() => tx(['items', 'outbox'], 'readwrite', (s, o) => { o.put(lab); s.put({...it, state: 'done', label_id: lab.label_id}); }))
    .catch(e => warn('Could not save an answer on this phone: ' + e));
  const fly = el || document.querySelector('.card:not(.back)');
  if (fly) {
    const w = innerWidth * 1.3, m = {right: [w, 0, 25], left: [-w, 0, -25], up: [0, -innerHeight, 0], skip: [0, innerHeight, 0]}[dir];
    fly.classList.add('fly'); fly.style.transform = `translate(${m[0]}px,${m[1]}px) rotate(${m[2]}deg)`; fly.style.opacity = '0';
    S.flying = true; setTimeout(() => { S.flying = false; show(); }, 160);
  } else show();
  busy.then(soon); refill();
}
// Undo before upload deletes the answer from the outbox. Undo after upload queues an explicit 'retract' answer, which
// becomes the effective answer on the server (the item then counts as not answered until it is answered again).
// Undo of an answer the server had rejected removes it from the rejected store (so "Send again" cannot bring it back)
// and sends nothing: the server never accepted it.
async function undo() {
  const h = S.hist.pop(); if (!h || !S.me) return;
  await busy;
  if (flushP) await flushP.catch(() => {});      // never decide "still in the outbox" while an upload is in flight
  const it = {...h.item, state: 'ready', seq: Math.min(0, ...S.ready.map(i => i.seq)) - 1, got: Date.now()};
  const ret = {label_id: uuid(), task: it.task, item_id: it.item_id, coder: S.me.user, n: nextN(), answer: 'retract',
    ms_to_answer: 0, client_ts: new Date().toISOString(), app_version: VER};
  let inbox = false, rej = false;
  await tx(['items', 'outbox', 'kv'], 'readwrite', (s, o, kv) =>                            // check + change atomically
    Promise.all([req(o.get(h.label_id)), req(kv.get('rejected:' + h.label_id))]).then(([x, r]) => {
      inbox = !!x; rej = !x && !!r;
      if (inbox) o.delete(h.label_id); else if (rej) kv.delete('rejected:' + h.label_id); else o.put(ret);
      s.put(it);
    }));
  if (inbox) { S.pending--; S.pdelta--; } else if (!rej) { S.pending++; S.pdelta--; soon(); }
  if (rej) await counts();
  S.ready.unshift(it); show();
}
const rid = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');

function drag(c) {
  let x0 = 0, y0 = 0, t0 = 0, dx = 0, dy = 0, on = false;
  const hr = c.querySelector('.hint.r'), hl = c.querySelector('.hint.l'), hu = c.querySelector('.hint.u');
  c.addEventListener('pointerdown', e => { on = true; x0 = e.clientX; y0 = e.clientY; t0 = performance.now(); dx = dy = 0; c.setPointerCapture(e.pointerId); c.classList.remove('snap'); });
  c.addEventListener('pointermove', e => {
    if (!on) return; dx = e.clientX - x0; dy = e.clientY - y0;
    c.style.transform = `translate(${dx}px,${Math.min(dy, 40)}px) rotate(${dx / 18}deg)`;
    const w = c.offsetWidth;
    hr.style.opacity = Math.max(0, Math.min(1, dx / (w * 0.25)));
    hl.style.opacity = Math.max(0, Math.min(1, -dx / (w * 0.25)));
    hu.style.opacity = Math.abs(dx) < 40 ? Math.max(0, Math.min(1, -dy / (c.offsetHeight * 0.15))) : 0;
  });
  const end = e => {
    if (!on) return; on = false;
    const w = c.offsetWidth, h = c.offsetHeight, v = Math.abs(dx) / Math.max(1, performance.now() - t0);
    if (Math.abs(dx) < 8 && Math.abs(dy) < 8 && e.type === 'pointerup') {
      const t = document.elementFromPoint(e.clientX, e.clientY);
      c.style.transform = '';
      return t && t.tagName === 'IMG' ? zoom(t) : undefined;
    }
    if (dx > w * 0.25 || (dx > 50 && v > 0.6)) return answer('right', c);
    if (dx < -w * 0.25 || (dx < -50 && v > 0.6)) return answer('left', c);
    if (dy < -h * 0.15 && Math.abs(dx) < w * 0.2) return answer('up', c);
    c.classList.add('snap'); c.style.transform = ''; hr.style.opacity = hl.style.opacity = hu.style.opacity = 0;
  };
  c.addEventListener('pointerup', end); c.addEventListener('pointercancel', end);
}
function zoom(img) {
  const z = $('zoom'); z.innerHTML = ''; const i = document.createElement('img'); i.src = img.src; i.alt = img.alt; z.appendChild(i);
  z.hidden = false; z.onclick = () => { z.hidden = true; z.innerHTML = ''; };
}

// ---------------------------------------------------------------------------------------------- wiring
$('bR').onclick = () => answer('right'); $('bL').onclick = () => answer('left'); $('bU').onclick = () => answer('up');
$('bS').onclick = () => answer('skip'); $('bUndo').onclick = undo;
$('rej').onclick = rejOpen; $('rSend').onclick = rejResend; $('rDl').onclick = rejDownload; $('rClose').onclick = () => { $('rejbox').hidden = true; };
$('back').onclick = async () => { localStorage.removeItem('task'); listTasks((await kvGet('tasks')) || []);
  api('/label/api/tasks').then(r => { kvSet('tasks', r.tasks); if (!S.task) listTasks(r.tasks); }).catch(() => {}); };
addEventListener('keydown', e => {
  if (!S.task || !$('intro').hidden || e.metaKey || e.ctrlKey || e.altKey) return;
  if (!$('zoom').hidden) { if (e.key === 'Escape') $('zoom').click(); return; }
  const k = {ArrowRight: 'right', ArrowLeft: 'left', ArrowUp: 'up', ArrowDown: 'skip', s: 'skip'}[e.key];
  if (k) { e.preventDefault(); answer(k); } else if (e.key === 'Backspace' || e.key === 'z' || e.key === 'u') { e.preventDefault(); undo(); }
});
addEventListener('online', () => { net(true); flush(); refill(); });
addEventListener('offline', () => net(false));
document.addEventListener('visibilitychange', () => { flush(); if (document.visibilityState === 'visible') refill(); });
setInterval(() => { if (S.pending && !flushP) flush(); if (S.task) refill(); }, 30000);
net(navigator.onLine);
start();
