/* The moving pictures. Every sheet keeps the game's own frames and speeds (assets/anim/anim.json):
   m: {motion: [row, frames, frames a second, first column]}, ax: the column its feet stand on,
   stride: how far one round of steps carries it, so feet never slide on the ground. */
{
const { anim: ANIM, roads: ROADS } = window.TL;
const root = document.documentElement;
const BASE = root.dataset.base || '';
const CALM = matchMedia('(prefers-reduced-motion: reduce)');
const CELL = 24;
const EL = { wood: '#8fc25a', fire: '#f77934', earth: '#e0a552', metal: '#dfe4ea', water: '#7fb4ea' };
const GOLD = '#f2c14e';
const SPEED = { e_thorn_wood: 1, e_mender: .9, e_skitter: 1.75, e_hushmoth: 1.3, e_anvil_metal: 1, e_mirror: .95, e_deep_water: 1.1, e_eel: 1.05, e_burrower: 1, e_ledger_rat: 1.6, river_shape: 1 };
const BEASTS = ['e_thorn_wood', 'e_mender', 'e_skitter', 'e_hushmoth', 'e_anvil_metal', 'e_mirror', 'e_deep_water', 'e_eel', 'e_burrower', 'e_ledger_rat'];

const pics = {};
function pic(path) {
  if (!pics[path]) {
    pics[path] = new Image();
    pics[path].onload = () => stages.forEach(s => { s.dirty = true; });
    pics[path].src = `${BASE}assets/${path}`;
  }
  return pics[path];
}
const ready = im => im.complete && im.naturalWidth > 0;
const sheet = name => pic(name.startsWith('fx/') ? `${name}.png` : `anim/${name}.png`);
const mod = (a, n) => ((a % n) + n) % n;

/* One frame, feet on (x, y). The game's pictures face left. */
function draw(c, name, motion, frame, x, y, right) {
  const a = ANIM[name], im = sheet(name), m = a.m[motion];
  if (!m || !ready(im)) return;
  const f = (m[3] || 0) + Math.max(0, Math.min(m[1] - 1, frame));
  c.save();
  c.translate(Math.round(x), Math.round(y));
  if (right) c.scale(-1, 1);
  c.drawImage(im, f * a.cw, m[0] * a.ch, a.cw, a.ch, -a.ax, -a.ch, a.cw, a.ch);
  c.restore();
}
function shade(c, x, y, w) {
  c.fillStyle = 'rgba(12,6,16,.35)';
  c.beginPath(); c.ellipse(Math.round(x), Math.round(y) - 1, w, w * .36, 0, 0, 7); c.fill();
}

/* A road from the game: where you are after walking d pixels along it. */
const roadCache = {};
function road(name) {
  if (roadCache[name]) return roadCache[name];
  const p = ROADS[name].path, at = [0];
  for (let i = 1; i < p.length; i++) at.push(at[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]));
  const len = at[at.length - 1];
  const pos = d => {
    d = Math.max(0, Math.min(len, d));
    let i = 1;
    while (i < at.length - 1 && at[i] < d) i++;
    const k = (d - at[i - 1]) / (at[i] - at[i - 1] || 1), a = p[i - 1], b = p[i];
    return { x: a[0] + (b[0] - a[0]) * k, y: a[1] + (b[1] - a[1]) * k };
  };
  return (roadCache[name] = { len, pos, right: d => pos(d + 7).x > pos(d - 7).x });
}

/* An original picture: one image for each pose, all of them already in place. A motion of several poses goes round. */
class Fig {
  constructor(el) { this.imgs = [...el.querySelectorAll('img')]; this.poses = JSON.parse(el.dataset.poses); }
  show(act) {
    const list = this.poses[act] || this.poses.idle; let i = 0;
    const put = () => this.imgs.forEach(m => m.classList.toggle('on', m.dataset.n === list[i]));
    clearInterval(this.timer); put();
    if (list.length > 1) this.timer = setInterval(() => { i = (i + 1) % list.length; put(); }, 190);
  }
}

const stages = [];
class Stage {
  constructor(el) {
    this.el = el; this.d = el.dataset; this.canvas = el.tagName === 'CANVAS' ? el : el.querySelector('canvas');
    this.c = this.canvas.getContext('2d'); this.t = 0; this.seen = false; this.dirty = true;
    this.H = 96; this.scale = 3;
    el.querySelectorAll('[data-act]').forEach(b => b.addEventListener('click', () => { this.press(b.dataset.act, b); this.touched = true; this.dirty = true; }));
    const art = el.classList.contains('drawn') && el.querySelector('.fig');
    this.setup();
    if (art) {
      this.fig = new Fig(art); this.press('idle');
      const b = el.querySelector('[data-swap]');
      b.addEventListener('click', () => { const on = el.classList.toggle('drawn'); b.textContent = on ? b.dataset.off : b.dataset.on; this.press('idle'); this.dirty = true; });
    }
  }
  setup() {}
  press() {}
  mark(act) { this.el.querySelectorAll('.acts [data-act]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.act === act))); if (this.fig) this.fig.show(act); }
  size() {
    const box = this.canvas.parentElement.clientWidth;
    if (!box) return;
    let s = this.scale;
    if (box / s > 480) s = Math.ceil(box / 480);
    const w = Math.ceil(box / s);
    if (w !== this.W || this.canvas.height !== this.H) {
      this.W = w; this.canvas.width = w; this.canvas.height = this.H;
      this.canvas.style.width = `${w * s}px`; this.canvas.style.height = `${this.H * s}px`;
    }
    this.s = s; this.dirty = true;
  }
  at(e) {
    const r = this.canvas.getBoundingClientRect();
    return { x: (e.clientX - r.left) / r.width * this.canvas.width, y: (e.clientY - r.top) / r.height * this.canvas.height };
  }
  tick(dt) { this.t += dt; this.step(dt); this.c.imageSmoothingEnabled = false; this.paint(this.c); }
  step() {}
  paint() {}
}
/* The part of a battlefield seen through the window, following (x, y). */
function ground(st, x, y) {
  const im = pic(`map/${st.d.map}.png`);
  st.cx = Math.round(Math.max(0, Math.min(480 - st.W, x - st.W / 2)));
  st.cy = Math.round(Math.max(0, Math.min(270 - st.H, y - st.H * .62)));
  st.c.clearRect(0, 0, st.W, st.H);
  if (ready(im)) st.c.drawImage(im, -st.cx, -st.cy);
}

/* Someone or something walking its road, the window following. */
class Road extends Stage {
  setup() {
    this.a = ANIM[this.d.s]; this.r = road(this.d.map); this.p = 40;
    this.H = this.el.closest('.live') ? 118 : 96; this.scale = this.H > 100 ? 4 : 3;
    this.base = this.a.gait === 'hop' ? 'idle' : 'walk'; this.act = this.base; this.at0 = 0;
    this.v = this.a.gait === 'hop' ? 40 : (SPEED[this.d.s] || 1) * CELL * .85;
    this.mark(this.act);
  }
  press(act) { this.act = act; this.at0 = this.t; this.mark(act); if (act === 'idle' || act === 'walk') this.base = act; }
  step(dt) {
    const m = this.a.m[this.act];
    if (this.act === 'walk') { this.p += this.v * dt; if (this.p > this.r.len) this.p = 0; return; }
    if (this.act === 'idle') return;
    if (Math.floor((this.t - this.at0) * m[2]) >= m[1]) {
      if (this.act === 'death' && this.t - this.at0 < m[1] / m[2] + .5) return;
      this.act = this.act === 'death' ? 'spawn' : this.base; this.at0 = this.t; this.mark(this.act === 'spawn' ? 'death' : this.act);
    }
  }
  paint(c) {
    const q = this.r.pos(this.p), m = this.a.m[this.act];
    ground(this, q.x, q.y);
    if (this.veil) { c.fillStyle = this.veil; c.fillRect(0, 0, this.W, this.H); }
    const x = q.x - this.cx, y = q.y - this.cy + 6;
    let f, hop = 0;
    if (this.act === 'walk') {
      const k = this.p / this.a.stride;
      f = Math.floor(mod(k, 1) * m[1]);
      if (this.a.gait === 'hop') hop = Math.abs(Math.sin(k * m[1] * Math.PI)) * 1.5;
    } else f = Math.floor((this.t - this.at0) * m[2]);
    if (this.a.gait === 'flap' || this.a.gait === 'float') hop = 4 + Math.sin(this.t * 3) * 1.5;
    if (this.act === 'death' && f >= m[1]) return;
    shade(c, x, y, this.a.cw * .26);
    draw(c, this.d.s, this.act, f, x, y - hop, this.r.right(this.p));
  }
}
class River extends Road {
  setup() { super.setup(); this.veil = 'rgba(96,108,124,.62)'; this.v = CELL * .8; }
}

/* An Ancient on the last stretch of road before the Gate, facing whatever comes. */
class Gate extends Stage {
  setup() { this.set(this.d.s, this.d.map); this.act = 'idle'; this.at0 = 0; this.mark('idle'); this.H = 104; }
  set(s, map) { this.d.s = s; this.d.map = map; this.a = ANIM[s]; this.dirty = true; }
  press(act) { this.act = act; this.at0 = this.t; this.mark(act); }
  step() {
    const m = this.a.m[this.act], long = this.act === 'guard' ? 1.6 : m[1] / m[2] + .08;
    if (this.act !== 'idle' && this.t - this.at0 > long) { this.act = 'idle'; this.mark('idle'); }
  }
  paint(c) {
    const r = road(this.d.map), at = r.pos(r.len - 78), g = [at.x, at.y], right = r.pos(r.len - 130).x > g[0];
    ground(this, g[0] + (right ? 16 : -16), g[1] + 4);
    const m = this.a.m[this.act], u = (this.t - this.at0) * m[2];
    let f = Math.floor(u), dx = 0;
    if (this.act === 'idle' || this.act === 'guard') f = mod(f, m[1]);
    if (this.act === 'attack') { const k = u / m[1]; dx = k < .25 ? -8 * k : k < .45 ? -2 + 60 * (k - .25) : 10 * (1 - Math.min(1, (k - .45) / .55)) ** 2; }
    const x = g[0] + 4 - this.cx, y = g[1] - this.cy + 6;
    shade(c, x, y, 18);
    draw(c, this.d.s, this.act, f, x + (right ? dx : -dx), y, right);
  }
}

/* The four forms of one Starsign on four stones. The last two are only shapes. */
class Signs extends Stage {
  setup() { this.act = 'idle'; this.at0 = 0; this.mark('idle'); this.H = 92; }
  press(act) { this.act = act; this.at0 = this.t; this.mark(act); }
  step() {
    const m = ANIM[`${this.d.s}_1`].m[this.act];
    if (this.act !== 'idle' && this.t - this.at0 > (this.act === 'stall' ? 1.2 : m[1] / m[2] + .1)) { this.act = 'idle'; this.mark('idle'); }
  }
  paint(c) {
    c.fillStyle = '#251a33'; c.fillRect(0, 0, this.W, this.H);
    for (let i = 0; i < 40; i++) { c.fillStyle = i % 3 ? '#4a3a5c' : '#8f7aa8'; c.fillRect(mod(i * 97, this.W), mod(i * 31, 52), 1, 1); }
    c.fillStyle = '#34264a'; c.fillRect(0, 66, this.W, this.H - 66);
    c.fillStyle = '#4a3a63'; c.fillRect(0, 66, this.W, 1);
    const gap = Math.min(70, this.W / 4), x0 = this.W / 2 - gap * 1.5;
    for (let f = 0; f < 4; f++) {
      const n = `${this.d.s}_${f}`, x = Math.round(x0 + gap * f), y = 80;
      c.fillStyle = '#5d5470'; c.beginPath(); c.ellipse(x, y - 2, 21, 8, 0, 0, 7); c.fill();
      c.fillStyle = f < 2 ? '#8d86a0' : '#6d6484'; c.beginPath(); c.ellipse(x, y - 4, 21, 8, 0, 0, 7); c.fill();
      const act = f < 2 ? this.act : 'idle', m = ANIM[n].m[act], k = Math.floor((this.t - (f < 2 ? this.at0 : 0)) * m[2]);
      draw(c, n, act, act === 'idle' || act === 'stall' ? mod(k, m[1]) : k, x, y - 1, false);
    }
  }
}

/* All ten beasts on one road. */
class Parade extends Stage {
  setup() {
    this.go = JSON.parse(this.d.go); this.H = 100; this.r = road(this.d.map); this.p = 0;
    this.canvas.classList.add('tap');
    this.canvas.addEventListener('click', e => {
      const q = this.at(e); let best = 26, hit = '';
      for (const w of this.spots || []) { const d = Math.hypot(w.x - q.x, w.y - 12 - q.y); if (d < best) { best = d; hit = w.s; } }
      if (hit) location.href = this.go[hit];
    });
  }
  step(dt) { this.p += CELL * .9 * dt; }
  paint(c) {
    const step = 46, loop = Math.max(this.W + 60, step * BEASTS.length), y0 = this.r.pos(20).y;
    ground(this, 0, y0 - 2); this.spots = [];
    BEASTS.forEach((s, i) => {
      const a = ANIM[s], m = a.m.walk, d = this.p + (BEASTS.length - i) * step, x = mod(d, loop) - 30;
      const y = y0 - this.cy + 6 + (i % 2 ? 5 : -3), hop = a.gait === 'flap' || a.gait === 'float' ? 4 + Math.sin(this.t * 3 + i) * 1.5 : 0;
      shade(c, x, y, a.cw * .26);
      draw(c, s, 'walk', Math.floor(mod(d / a.stride, 1) * m[1]), x, y - hop, true);
      this.spots.push({ s, x, y });
    });
  }
}

/* The Starsigns sitting by the water under the title. */
class Shore extends Stage {
  setup() {
    this.H = 58; this.scale = 2; this.play = {};
    this.barks = JSON.parse(this.d.barks); this.names = JSON.parse(this.d.names);
    this.say = this.el.querySelector('.bark'); this.canvas.classList.add('tap');
    this.canvas.addEventListener('click', e => {
      const q = this.at(e), i = Math.floor((q.x - this.x0 + this.gap / 2) / this.gap);
      if (i < 0 || i >= this.n) return;
      const k = this.first + i;
      this.play[k] = this.t; this.say.textContent = `${this.names[k]}: ${this.barks[k]}`; this.dirty = true;
    });
  }
  paint(c) {
    this.n = Math.min(12, Math.floor(this.W / 30)); this.first = 0;
    this.gap = Math.min(46, this.W / this.n); this.x0 = this.W / 2 - this.gap * (this.n - 1) / 2;
    c.clearRect(0, 0, this.W, this.H);
    for (let i = 0; i < this.n; i++) {
      const k = this.first + i, s = `b${String(k).padStart(2, '0')}_1`, x = this.x0 + this.gap * i, y = this.H - 3 - (i % 2) * 3;
      const since = this.t - (this.play[k] ?? -9), m = ANIM[s].m.attack, on = since * m[2] < m[1];
      shade(c, x, y, 12);
      draw(c, s, on ? 'attack' : 'idle', on ? Math.floor(since * m[2]) : mod(Math.floor(this.t * 4 + k * 1.7), 4), x, y, x < this.W / 2);
    }
  }
}

/* Black threads drifting. Nothing else is ever drawn here. */
class Threads extends Stage {
  size() {
    const w = Math.ceil(this.canvas.clientWidth / 3), h = Math.ceil(this.canvas.clientHeight / 3);
    if (w && (w !== this.W || h !== this.canvas.height)) { this.W = w; this.H = h; this.canvas.width = w; this.canvas.height = h; }
    this.dirty = true;
  }
  paint(c) {
    c.clearRect(0, 0, this.W, this.H);
    for (let i = 0; i < 9; i++) {
      c.strokeStyle = i % 3 ? 'rgba(10,6,14,.8)' : 'rgba(30,22,40,.7)'; c.lineWidth = i % 4 ? 1 : 2; c.beginPath();
      const y0 = this.H * (.12 + .035 * i), v = .25 + i * .04;
      for (let x = -4; x <= this.W + 4; x += 3) {
        const y = y0 + Math.sin(x * .02 + this.t * v + i) * (7 + i) + Math.sin(x * .051 - this.t * v * .7 + i * 2) * 4;
        x < 0 ? c.moveTo(x, y) : c.lineTo(x, Math.round(y));
      }
      c.stroke();
    }
  }
}

/* A small battlefield: lines fill while the pairs fight, a full line bursts when tapped. */
class Battle extends Stage {
  setup() {
    this.r = road(this.d.map); const s = ROADS[this.d.map].slots;
    this.units = [[2, 0, 'wood'], [11, 2, 'water'], [3, 3, 'wood'], [10, 4, 'fire'], [6, 11, 'fire'], [7, 8, 'earth']]
      .map(([b, i, el], n) => ({ s: `b${String(b).padStart(2, '0')}_1`, x: s[i][0], y: s[i][1], el, cd: n * .2, at0: -9, right: false }));
    this.lines = [[0, 1], [2, 3], [4, 5]].map(([a, b], i) => ({ a: this.units[a], b: this.units[b], k: .55 - i * .2 }));
    this.foes = []; this.shots = []; this.fx = []; this.next = .4; this.n = { held: 0, passed: 0, burst: 0 }; this.turn = 0; this.off = CALM.matches;
    this.btn = this.el.querySelector('[data-act=pause]'); this.label();
    for (let i = 0; i < 4; i++) this.spawn(70 + i * 75);
    this.canvas.classList.add('tap');
    this.canvas.addEventListener('click', e => {
      const q = this.at(e); q.x += this.cx; q.y += this.cy;
      let best = 34, hit = null;
      for (const l of this.lines) if (l.k >= 1) { const my = (l.a.y + l.b.y) / 2, d = Math.hypot(((l.a.x + l.b.x) / 2 - q.x) * .8, Math.max(0, my - 46 - q.y, q.y - my - 6)); if (d < best) { best = d; hit = l; } }
      if (hit) { this.burst(hit); this.dirty = true; }
    });
  }
  label() { this.btn.textContent = this.off ? this.btn.dataset.on : this.btn.dataset.off; }
  press() { this.off = !this.off; this.label(); }
  size() {
    const box = this.canvas.parentElement.clientWidth;
    if (!box) return;
    this.W = box < 620 ? 300 : 480; this.H = 270;
    this.canvas.width = this.W; this.canvas.height = this.H;
    this.canvas.style.width = '100%'; this.canvas.style.height = 'auto'; this.dirty = true;
  }
  spawn(d = 0) {
    const s = BEASTS[this.turn++ % BEASTS.length], hp = { e_skitter: 24, e_ledger_rat: 30, e_anvil_metal: 62 }[s] || 46;
    this.foes.push({ s, a: ANIM[s], d, hp, full: hp, hit: -9, dead: 0 });
  }
  count(k) { this.n[k]++; this.el.querySelector(`[data-n=${k}]`).textContent = this.n[k]; }
  hurt(f, n) {
    if (f.dead) return;
    f.hp -= n; f.hit = this.t;
    if (f.hp <= 0) { f.dead = this.t; this.count('held'); }
  }
  burst(l) {
    l.k = 0; this.count('burst');
    const fx = { wood: 'fx/burst0', fire: 'fx/burst1', water: 'fx/burst4', earth: 'fx/burst1', metal: 'fx/burst0' };
    const mid = { x: (l.a.x + l.b.x) / 2, y: (l.a.y + l.b.y) / 2 };
    [[l.a, l.a.el, 0], [mid, l.b.el, .08], [l.b, l.b.el, .16]].forEach(([p, el, wait]) => this.fx.push({ s: fx[el], x: p.x, y: p.y + 24, t: this.t + wait }));
    for (const f of this.foes) { const q = this.r.pos(f.d); if ([l.a, l.b, mid].some(p => Math.hypot(p.x - q.x, p.y - q.y) < 74)) this.hurt(f, 90); }
  }
  step(dt) {
    if (this.off) { this.t -= dt; return; }
    if ((this.next -= dt) < 0) { this.spawn(); this.next = 1.5 + (this.turn % 4) * .35; }
    for (const f of this.foes) {
      if (!f.dead && this.t - f.hit > .14) f.d += SPEED[f.s] * CELL * .8 * dt;
      if (f.d >= this.r.len) { f.gone = true; this.count('passed'); }
      if (f.dead && this.t - f.dead > .6) f.gone = true;
    }
    this.foes = this.foes.filter(f => !f.gone);
    for (const u of this.units) {
      if ((u.cd -= dt) > 0) continue;
      let best = 84, aim = null;
      for (const f of this.foes) if (!f.dead) { const q = this.r.pos(f.d), d = Math.hypot(q.x - u.x, q.y - u.y); if (d < best) { best = d; aim = f; } }
      if (!aim) continue;
      u.cd = 1.05; u.at0 = this.t; u.right = this.r.pos(aim.d).x > u.x;
      this.shots.push({ u, f: aim, t: this.t + .2 });
      for (const l of this.lines) if (l.a === u || l.b === u) l.k = Math.min(1, l.k + .07);
    }
    for (const s of this.shots) if (this.t - s.t > .16 && !s.done) { s.done = true; this.hurt(s.f, 13); }
    this.shots = this.shots.filter(s => !s.done);
    this.fx = this.fx.filter(f => this.t - f.t < .7);
  }
  paint(c) {
    ground(this, this.W < 480 ? 150 : 240, 135);
    c.save(); c.translate(-this.cx, -this.cy);
    for (const l of this.lines) {
      const a = l.a, b = l.b, k = l.k, full = k >= 1, y = -9;
      c.lineCap = 'butt';
      c.strokeStyle = 'rgba(28,19,34,.7)'; c.lineWidth = 5; c.beginPath(); c.moveTo(a.x, a.y + y); c.lineTo(b.x, b.y + y); c.stroke();
      c.strokeStyle = full ? (Math.sin(this.t * 9) > 0 ? '#fff3c4' : GOLD) : '#9adf8f'; c.lineWidth = full ? 3 : 2;
      c.beginPath(); c.moveTo(a.x, a.y + y); c.lineTo(a.x + (b.x - a.x) * k, a.y + y + (b.y - a.y) * k); c.stroke();
    }
    const all = [];
    for (const u of this.units) all.push([u.y, () => {
      const m = ANIM[u.s].m.attack, f = Math.floor((this.t - u.at0) * m[2]), on = f < m[1];
      shade(c, u.x, u.y + 5, 12);
      draw(c, u.s, on ? 'attack' : 'idle', on ? f : mod(Math.floor(this.t * 4 + u.x), 4), u.x, u.y + 5, u.right);
    }]);
    for (const f of this.foes) {
      const q = this.r.pos(f.d), a = f.a, m = a.m, right = this.r.right(f.d);
      all.push([q.y, () => {
        const y = q.y + 6, hop = a.gait === 'flap' || a.gait === 'float' ? 4 + Math.sin(this.t * 3 + f.d) : 0;
        if (f.dead) { draw(c, f.s, 'death', Math.floor((this.t - f.dead) * m.death[2]), q.x, y, right); return; }
        shade(c, q.x, y, a.cw * .26);
        const hit = Math.floor((this.t - f.hit) * m.hit[2]);
        if (hit < m.hit[1]) draw(c, f.s, 'hit', hit, q.x, y - hop, right);
        else draw(c, f.s, 'walk', Math.floor(mod(f.d / a.stride, 1) * m.walk[1]), q.x, y - hop, right);
        if (f.hp < f.full) { c.fillStyle = '#1c1322'; c.fillRect(Math.round(q.x) - 9, Math.round(y) - a.ch - 5, 18, 4); c.fillStyle = '#d13d2b'; c.fillRect(Math.round(q.x) - 8, Math.round(y) - a.ch - 4, Math.max(1, Math.round(16 * f.hp / f.full)), 2); }
      }]);
    }
    all.sort((p, q) => p[0] - q[0]).forEach(p => p[1]());
    for (const s of this.shots) {
      const k = (this.t - s.t) / .16; if (k < 0) continue;
      const q = this.r.pos(s.f.d); c.fillStyle = EL[s.u.el];
      c.fillRect(Math.round(s.u.x + (q.x - s.u.x) * k) - 2, Math.round(s.u.y - 14 + (q.y - 6 - s.u.y + 14) * k) - 2, 4, 4);
    }
    for (const f of this.fx) { const m = ANIM[f.s].m.play, k = Math.floor((this.t - f.t) * m[2]); if (k >= 0 && k < m[1]) draw(c, f.s, 'play', k, f.x, f.y, false); }
    for (const l of this.lines) if (l.k >= 1) {
      const x = Math.round((l.a.x + l.b.x) / 2), y = Math.max(13, Math.round((l.a.y + l.b.y) / 2) - 44) + Math.round(Math.sin(this.t * 5));
      c.font = '15px Galmuri14, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
      const w = Math.ceil(c.measureText(this.d.full).width) + 12;
      c.fillStyle = '#1c1322'; c.fillRect(x - w / 2 - 1, y - 11, w + 2, 22); c.fillStyle = GOLD; c.fillRect(x - w / 2, y - 10, w, 20);
      c.fillStyle = '#1c1322'; c.fillText(this.d.full, x, y + 1);
    }
    c.restore();
  }
}

/* A small standing sprite on a card. */
class Still extends Stage {
  setup() {
    this.s0 = this.d.still; this.a = ANIM[this.s0]; this.H = Math.max(40, this.a.ch + 6); this.m = this.a.m.idle ? 'idle' : 'walk'; this.at0 = -9;
    if (this.d.play) this.el.addEventListener('click', () => { this.at0 = this.t; this.dirty = true; });
  }
  size() { this.W = this.a.cw + 4; this.canvas.width = this.W; this.canvas.height = this.H; this.canvas.style.width = `${this.W * 2}px`; this.dirty = true; }
  paint(c) {
    c.clearRect(0, 0, this.W, this.H);
    const p = this.d.play && this.a.m[this.d.play], since = (this.t - this.at0) * (p ? p[2] : 0), on = p && since < p[1], m = this.a.m[on ? this.d.play : this.m];
    shade(c, this.a.ax + 2, this.H - 2, this.a.cw * .2);
    draw(c, this.s0, on ? this.d.play : this.m, on ? Math.floor(since) : mod(Math.floor(this.t * m[2] * (this.m === 'walk' ? .6 : 1)), m[1]), this.a.ax + 2, this.H - 2, false);
  }
}

const KINDS = { road: Road, river: River, gate: Gate, signs: Signs, parade: Parade, shore: Shore, threads: Threads, battle: Battle };
const watch = new IntersectionObserver(list => list.forEach(e => { const s = e.target._stage; if (s) { s.seen = e.isIntersecting; if (s.seen) s.size(); } }), { rootMargin: '80px' });
function wake(scope) {
  scope.querySelectorAll('[data-stage],[data-still]').forEach(el => {
    if (el._stage) { el._stage.size(); return; }
    const s = new (el.dataset.still ? Still : KINDS[el.dataset.stage])(el);
    el._stage = s; stages.push(s); s.size(); watch.observe(el);
  });
  scope.querySelectorAll('[data-touch]').forEach(b => {
    if (b._on) return; b._on = true;
    const f = new Fig(b.querySelector('.fig'));
    b.addEventListener('click', () => { f.show(b.dataset.touch); clearTimeout(b._t); b._t = setTimeout(() => f.show('idle'), 800); });
  });
  scope.querySelectorAll('[data-filter]').forEach(b => {
    if (b._on) return; b._on = true;
    b.addEventListener('click', () => {
      b.parentElement.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      const list = b.closest('.list'), g = b.dataset.filter;
      list.querySelectorAll('.card').forEach(c => { c.hidden = !!g && !c.dataset.games.split(' ').includes(g); });
      list.querySelectorAll('section.band').forEach(x => { x.hidden = !x.querySelector('.card:not([hidden])'); });
    });
  });
  scope.querySelectorAll('.picker').forEach(p => {
    if (p._on) return; p._on = true;
    const all = [...p.querySelectorAll('button')], st = document.querySelector(`[data-id="${p.dataset.for}"]`)._stage;
    const pick = b => {
      all.forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      const [s, map] = b.dataset.pick.split('|');
      if (map) { st.set(s, map); st.press('idle'); } else { st.d.s = `b${s.padStart(2, '0')}`; st.press('idle'); }
      st.dirty = true;
    };
    all.forEach(b => b.addEventListener('click', () => pick(b)));
    pick(all[0]);
  });
}
let last = 0;
function loop(now) {
  const dt = Math.min(.05, (now - last) / 1000 || 0); last = now;
  for (const s of stages) {
    if (!s.seen || !s.W) continue;
    if (!CALM.matches || s.dirty || s.touched) { s.dirty = false; s.tick(dt); }
  }
  requestAnimationFrame(loop);
}
addEventListener('resize', () => stages.forEach(s => { if (s.seen) s.size(); }));

/* The preview keeps every page in one file and shows the one the address names. */
if (root.dataset.preview) {
  const views = [...document.querySelectorAll('.view')];
  const show = () => {
    const id = location.hash.slice(1) || 'home', v = document.getElementById(`v-${id}`) || views[0];
    views.forEach(x => { x.hidden = x !== v; });
    document.title = v.dataset.title; root.lang = v.lang; scrollTo(0, 0); wake(v);
  };
  addEventListener('hashchange', show); show();
} else wake(document);
requestAnimationFrame(loop);
if (document.fonts) document.fonts.load('15px Galmuri14').catch(() => {});
}
