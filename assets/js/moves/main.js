// Math Moves lab: one 3D stage, one scene at a time.
import { THREE, C, V, clamp } from './kit.js';
import { OrbitControls } from '../vendor/three/OrbitControls.js';
import * as s1 from './scenes-1.js';
import * as s2 from './scenes-2.js';
import * as s3 from './scenes-3.js';

const scenes = { ...s1, ...s2, ...s3 };
const $ = (id) => document.getElementById(id);
const sections = [...document.querySelectorAll('[data-move]')];
const order = sections.map((s) => s.dataset.move);
const moves = sections.slice(1).map((s) => ({ id: s.dataset.move, short: s.dataset.short, kind: s.dataset.kind, near: s.dataset.near.split(' ') }));
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const lab = document.querySelector('.ml-lab'), stageEl = $('ml-stage'), canvas = $('ml-canvas'), msg = $('ml-msg'), inset = $('ml-inset'), pen2d = inset.getContext('2d');

let renderer;
try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true }); } catch { msg.textContent = 'This browser can’t show 3D here. The words below still work.'; }
if (renderer) start();

function start() {
  lab.classList.add('ml-on');
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.setClearColor(C.bg);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(42, 1, 0.1, 80);
  scene.add(new THREE.HemisphereLight('#f4ecff', '#3a2d55', 1.9));
  const sun = new THREE.DirectionalLight('#ffffff', 2.2); sun.position.set(4, 7, 6); scene.add(sun);
  const orbit = new OrbitControls(camera, canvas); orbit.enableDamping = true; orbit.enablePan = false; orbit.minDistance = 3; orbit.maxDistance = 22;

  let id = null, def = null, live = null, group = null, params = {}, rows = [], dirty = true, playing = false, clock = 0, last = 0, shown = '', insetAt = 0, playDir = 1, playPos = 0, zoom = 1;

  function fit() {
    const w = stageEl.clientWidth, h = stageEl.clientHeight; if (!w || !h) return;
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
    // scenes are framed for a squarish window; back off when it is narrower
    const z = Math.max(1, 1.12 / camera.aspect); camera.position.multiplyScalar(z / zoom); zoom = z;
  }
  new ResizeObserver(fit).observe(stageEl);

  function setCamera(x, y, z) { camera.position.set(x, y, z).multiplyScalar(zoom); orbit.target.set(0, 0, 0); orbit.update(); }

  function dispose(g) {
    g.traverse((o) => { o.geometry?.dispose(); if (o.isInstancedMesh) o.dispose(); for (const m of [o.material].flat()) if (m) { m.map?.dispose(); m.dispose(); } });
    scene.remove(g);
  }

  function open(next, focus) {
    if (!scenes[next]) next = 'map';
    if (focus) scrollTo({ top: lab.getBoundingClientRect().top + scrollY - 8 });
    if (next === id) return;
    if (group) dispose(group);
    id = next; def = scenes[id]; group = new THREE.Group(); scene.add(group);
    params = {}; for (const c of def.controls) params[c.key] = Array.isArray(c.value) ? [...c.value] : c.value;
    orbit.enabled = true; setCamera(...def.camera);
    live = def.build({ group, setCamera, moves, go });
    dirty = true; shown = ''; clock = 0; playDir = 1;
    sections.forEach((s) => s.classList.toggle('is-on', s.dataset.move === id));
    $('ml-pick').value = id; $('ml-panel').hidden = !def.controls.length; $('ml-panel').querySelector('.ml-look').classList.remove('solo');
    controls(); setPlay(!!def.play && !calm.matches);
  }
  function go(next) { if (location.hash.slice(1) === next) open(next, true); else location.hash = next; }
  function step(d) { go(order[(order.indexOf(id) + d + order.length) % order.length]); }

  // ---- controls
  const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
  function controls() {
    const box = $('ml-controls'); box.replaceChildren(); rows = [];
    for (const c of def.controls) {
      const row = make('div', 'ml-row'), sync = [];
      if (c.type === 'choice' || c.type === 'buttons') {
        const seg = make('div', 'ml-seg'); seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', c.label); row.append(make('span', '', c.label), seg);
        for (const [k, v] of Object.entries(c.type === 'choice' ? c.options : c.buttons)) {
          const b = make('button', '', c.type === 'choice' ? v : k); b.type = 'button'; seg.append(b);
          if (k === '⌫') b.setAttribute('aria-label', 'Remove the last crossing');
          b.onclick = () => { if (c.type === 'choice') { params[c.key] = k; c.apply?.(params); } else { v(params); setPlay(false); } changed(); };
          if (c.type === 'choice') sync.push(() => b.setAttribute('aria-pressed', params[c.key] === k));
        }
      } else {
        const lab = make('label', '', c.label), out = make('output'), wrap = make('div', 'ml-slide'), r = make('input');
        Object.assign(r, { type: 'range', min: c.min, max: c.max, step: c.step, id: 'c-' + c.key }); lab.htmlFor = out.htmlFor = r.id;
        r.oninput = () => { params[c.key] = +r.value; if (def.play?.key === c.key) setPlay(false); changed(); };
        if (def.play?.key === c.key) { const b = make('button', 'ml-play'); b.type = 'button'; b.onclick = () => setPlay(!playing); sync.push(() => { b.textContent = playing ? '❚❚' : '▶'; b.setAttribute('aria-label', playing ? 'Pause' : 'Play'); }); wrap.append(b); r.addEventListener('pointerdown', () => setPlay(false)); }
        wrap.append(r); row.append(lab, out, wrap);
        sync.push(() => { if (+r.value !== params[c.key]) r.value = params[c.key]; out.textContent = c.fmt ? c.fmt(params[c.key]) : c.step < 1 ? Math.round(((params[c.key] - c.min) / (c.max - c.min)) * 100) + '%' : params[c.key]; });
      }
      sync.push(() => (row.hidden = c.when ? !c.when(params) : false));
      rows.push(...sync); box.append(row);
    }
    changed();
  }
  function changed() { dirty = true; rows.forEach((f) => f()); }
  function setPlay(on) {
    playing = on; const c = def.controls.find((k) => k.key === def.play?.key);
    if (on && c) playPos = (params[c.key] - c.min) / (c.max - c.min);
    rows.forEach((f) => f());
  }
  let hold = 0;
  function autoplay(dt) {
    const c = def.controls.find((k) => k.key === def.play.key);
    if (c.when && !c.when(params)) return;
    if ((hold -= dt) > 0) return;
    playPos += (playDir * dt) / def.play.seconds;
    if (playPos >= 1 || playPos <= 0) { playPos = clamp(playPos); playDir *= -1; hold = 1.2; }
    const v = clamp(c.min + Math.round((playPos * (c.max - c.min)) / c.step) * c.step, c.min, c.max), nice = +v.toFixed(4);
    if (nice !== params[c.key]) { params[c.key] = nice; changed(); }
  }

  // ---- drawing
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    if (playing || !calm.matches) clock += dt; // reduced motion: scenes hold still until you press play
    if (playing) autoplay(dt);
    const d = dirty; dirty = false;
    live.update(params, clock, d);
    orbit.update(); if (stageSeen) renderer.render(scene, camera);
    if (live.readout && d) { const h = live.readout(params); if (h !== shown) $('ml-readout').innerHTML = shown = h; }
    if (live.inset && (d || (live.live && now - insetAt > 40))) { insetAt = now; pen2d.setTransform(2, 0, 0, 2, 0, 0); pen2d.clearRect(0, 0, 200, 200); live.inset(pen2d, params, clock); }
    if (msg && !msg.hidden) msg.hidden = true;
  }
  // the sliders can be on screen when the stage is not, so the lab keeps things ticking and the stage only decides whether to draw
  let labSeen = true, stageSeen = true;
  const wake = () => { last = performance.now(); renderer.setAnimationLoop(labSeen && !document.hidden ? frame : null); };
  const eye = new IntersectionObserver((es) => { for (const e of es) if (e.target === lab) labSeen = e.isIntersecting; else stageSeen = e.isIntersecting; wake(); });
  eye.observe(lab); eye.observe(stageEl);
  calm.addEventListener('change', () => { if (calm.matches) setPlay(false); });
  document.addEventListener('visibilitychange', wake);

  // the same camera moves from the keyboard, while the picture has focus
  const turn = 0.12, keys = {
    ArrowLeft: () => orbit.rotateLeft(turn), ArrowRight: () => orbit.rotateLeft(-turn), ArrowUp: () => orbit.rotateUp(turn), ArrowDown: () => orbit.rotateUp(-turn),
    '+': () => orbit.dollyIn(1.1), '=': () => orbit.dollyIn(1.1), '-': () => orbit.dollyOut(1.1), '_': () => orbit.dollyOut(1.1),
  };
  canvas.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || !Object.hasOwn(keys, e.key)) return;
    e.preventDefault(); keys[e.key]();
  });

  // tap a star
  let down = null; const ray = new THREE.Raycaster();
  canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
  canvas.addEventListener('pointerup', (e) => {
    if (!live.picks || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 8) return;
    const b = canvas.getBoundingClientRect(); ray.setFromCamera({ x: ((e.clientX - b.left) / b.width) * 2 - 1, y: 1 - ((e.clientY - b.top) / b.height) * 2 }, camera);
    const hit = ray.intersectObjects(live.picks)[0]; if (hit) live.pick(hit.object);
  });

  $('ml-prev').onclick = () => step(-1); $('ml-next').onclick = () => step(1); $('ml-pick').onchange = (e) => go(e.target.value);
  addEventListener('hashchange', () => open(location.hash.slice(1) || 'map', true));
  fit(); open(location.hash.slice(1) || 'map', !!location.hash);
  if (location.hash) addEventListener('load', () => scrollTo({ top: lab.getBoundingClientRect().top + scrollY - 8 }), { once: true });
}
