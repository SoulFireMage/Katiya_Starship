// Compose, twist, knot, braid, fibre twist, sieve.
import { THREE, C, PALETTE, TAU, V, clamp, lerp, smooth, stage, gcd, mod, col, hue, primeFactors,
  Tube, Sheet, Swarm, Threads, gridTexture, ball, glass, label, floor, pen } from './kit.js';

export const compose = {
  camera: [5.2, 4, 7],
  play: { key: 'split', seconds: 5 },
  controls: [
    { key: 'n', label: 'number', min: 2, max: 60, step: 1, value: 30 },
    { key: 'split', label: 'pull apart', min: 0, max: 1, step: 0.01, value: 0 },
  ],
  build({ group }) {
    const cubes = new Swarm(new THREE.BoxGeometry(0.93, 0.93, 0.93), 60);
    group.add(cubes);
    return {
      update(p, t, dirty) {
        if (!dirty) return;
        const f = primeFactors(p.n).reverse(), s = smooth(p.split);
        const stride = [], ext = [1, 1, 1];
        f.forEach((q, i) => {
          const ax = i % 3, pad = s * (i < 3 ? 0.9 : 2.2);
          stride[i] = ext[ax] + pad; ext[ax] += stride[i] * (q - 1);
        });
        const k = Math.min(1, 5.6 / Math.hypot(...ext));
        for (let i = 0; i < 60; i++) {
          if (i >= p.n) { cubes.put(i, V(), 0); continue; }
          const pos = [0, 0, 0]; let m = i, tint = 0;
          f.forEach((q, a) => { const d = m % q; m = (m - d) / q; pos[a % 3] += d * stride[a]; if (a === f.length - 1) tint = d; });
          cubes.put(i, V(...pos.map((x, a) => (x - (ext[a] - 1) / 2) * k)), k, PALETTE[tint % 7]);
        }
      },
      readout(p) {
        const f = primeFactors(p.n);
        return f.length === 1
          ? `<b>${p.n}</b> is prime. One stick, and no way to stack it into a block.`
          : `<b>${p.n} = ${f.join(' × ')}</b><br>${f.length} factors, so ${f.length} independent ways to slice it.`;
      },
      inset(g, p) {
        let n = p.n, x = 100, y = 26; const f = primeFactors(n);
        const step = Math.min(38, 150 / Math.max(1, f.length - 1));
        f.slice(0, -1).forEach((q) => {
          pen.line(g, [[x, y], [x - 30, y + step]], C.dim); pen.line(g, [[x, y], [x + 22, y + step]], C.dim);
          pen.dot(g, x - 30, y + step, 12, C.violet); pen.text(g, q, x - 30, y + step, C.bg, 14);
          pen.dot(g, x, y, 13, C.faint); pen.text(g, n, x, y, C.ink, 14);
          n /= q; x += 22; y += step;
        });
        pen.dot(g, x, y, 13, f.length > 1 ? C.violet : C.gold); pen.text(g, n, x, y, C.bg, 14);
      },
    };
  },
};

export const twist = {
  camera: [0, 4.4, 6.6],
  play: { key: 'lap', seconds: 7 },
  controls: [
    { key: 'k', label: 'half-twists', min: 0, max: 5, step: 1, value: 1 },
    { key: 'lap', label: 'carry the arrow', min: 0, max: 2, step: 0.005, value: 0.3, fmt: (v) => v.toFixed(2) + ' laps' },
  ],
  build({ group }) {
    const R = 2.3, W = 0.72, N = 220;
    const band = new Sheet(N, 6, { map: gridTexture('#5b3f97', '#a985ea', 4, '#6a4bab') });
    band.material.map.repeat.set(12, 1);
    const e1 = new Tube(N + 1, { color: C.gold }), e2 = new Tube(N + 1, { color: C.gold });
    const arrow = (color) => {
      const a = new THREE.Group(), stem = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.8, 12), glass(color, 1, { depthWrite: true }));
      const tip = new THREE.Mesh(new THREE.ConeGeometry(0.15, 0.34, 16), stem.material);
      stem.material.emissive = col(color); stem.material.emissiveIntensity = 0.35;
      stem.position.y = 0.4; tip.position.y = 0.95; a.add(stem, tip); return a;
    };
    const ghost = arrow(C.dim), live = arrow(C.teal);
    group.add(band, e1, e2, ghost, live);
    let k = 1, first = true;
    const at = (u, v, o) => { // u in turns, v in -1..1
      const th = u * TAU + Math.PI / 2, a = k * u * Math.PI, r = R + v * W * Math.cos(a);
      return o.set(Math.cos(th) * r, v * W * Math.sin(a), Math.sin(th) * r);
    };
    const pose = (o, u) => {
      const th = u * TAU + Math.PI / 2, a = k * u * Math.PI;
      at(u, 0, o.position);
      o.quaternion.setFromUnitVectors(V(0, 1, 0), V(-Math.sin(a) * Math.cos(th), Math.cos(a), -Math.sin(a) * Math.sin(th)));
    };
    return {
      update(p, t, dirty) {
        const moving = Math.abs(k - p.k) > 1e-3;
        if (moving) k = first ? p.k : lerp(k, p.k, 0.08); else k = p.k;
        if (dirty || moving || first) {
          band.shape((u, v, o) => at(u, v * 2 - 1, o));
          e1.shape((i, u, o) => at(u, 1, o), 0.05); e2.shape((i, u, o) => at(u, -1, o), 0.05);
          e2.material.color.set(p.k % 2 ? C.gold : C.coral);
          pose(ghost, 0); pose(live, p.lap);
        }
        first = false;
      },
      readout(p) {
        const odd = p.k % 2;
        const deg = Math.round(mod(p.k * 180 * Math.floor(p.lap + 1e-6), 360));
        const lap = Math.floor(p.lap + 1e-6);
        return `<b>${odd ? 'One side, one edge' : 'Two sides, two edges'}</b><br>` +
          (lap ? `After ${lap} full lap${lap > 1 ? 's' : ''} the arrow comes home ${deg ? '<b>upside down</b>' : 'upright'}.` : 'Take the arrow all the way round to the grey one.');
      },
      inset(g, p) {
        // the arrow's angle against distance travelled
        pen.line(g, [[24, 100], [186, 100]], C.faint); pen.line(g, [[24, 20], [24, 180]], C.faint);
        for (const l of [1, 2]) { pen.line(g, [[24 + l * 78, 20], [24 + l * 78, 180]], C.faint, 1); pen.text(g, `lap ${l}`, 14 + l * 78, 192, C.dim, 11); }
        const pts = []; for (let i = 0; i <= 200; i++) { const u = (i / 100); pts.push([24 + u * 78, 100 - 70 * Math.cos(p.k * Math.PI * u)]); }
        pen.line(g, pts, C.violet); pen.dot(g, 24 + p.lap * 78, 100 - 70 * Math.cos(p.k * Math.PI * p.lap), 6, C.teal);
        pen.text(g, 'up', 12, 26, C.dim, 11); pen.text(g, 'down', 26, 192, C.dim, 11);
      },
    };
  },
};

// Knot: a torus knot, and an unknotting that never cuts the rope because it borrows a fourth coordinate.
export function knotPoint(p, q, j, t, o) {
  const g = gcd(p, q), a = (p / g) * t, b = (q / g) * t + (TAU * j) / p, r = 2 + 0.85 * Math.cos(b);
  return o.set(r * Math.cos(a), r * Math.sin(a), 0.85 * Math.sin(b));
}
export function unknotted(p, q, j, t, o) {
  const g = gcd(p, q);
  return o.set(2.3 * Math.cos(t), 2.3 * Math.sin(t), (j - (g - 1) / 2) * 0.75);
}
export function fourth(j, t, f1, f2) { return Math.cos(t + f1) + 0.6 * Math.cos(2 * t + f2) + 3.2 * j; }
/** Choose the 4th coordinate so that strands which meet in 3D are far apart in 4D. */
export function chooseLift(p, q) {
  const N = 72, g = gcd(p, q), a = V(), b = V(), near = [];
  const pt = (j, i, s, o) => { const t = (i / N) * TAU; knotPoint(p, q, j, t, o); unknotted(p, q, j, t, b); return o.lerp(b, s); };
  for (let k = 0; k <= 60; k++) {
    const P = []; for (let j = 0; j < g; j++) for (let i = 0; i < N; i++) P.push([j, i, pt(j, i, k / 60, V())]);
    for (let x = 0; x < P.length; x++) for (let y = x + 1; y < P.length; y++) {
      const d = Math.abs(P[x][1] - P[y][1]);
      if (P[x][0] === P[y][0] && Math.min(d, N - d) < 6) continue;
      const e = P[x][2].distanceToSquared(P[y][2]); if (e < 0.09) near.push([P[x], P[y], e]);
    }
  }
  let best = { f1: 0, f2: 0, gap: -1 };
  for (let m = 0; m < 12; m++) for (let n = 0; n < 12; n++) {
    const f1 = (m / 12) * TAU, f2 = (n / 12) * TAU; let gap = 9;
    for (const [x, y, e] of near) {
      const dw = fourth(x[0], (x[1] / N) * TAU, f1, f2) - fourth(y[0], (y[1] / N) * TAU, f1, f2);
      gap = Math.min(gap, e + dw * dw); if (gap < best.gap) break;
    }
    if (gap > best.gap) best = { f1, f2, gap };
  }
  best.gap = Math.sqrt(best.gap); return best;
}

export const knot = {
  camera: [0, 1.5, 8],
  play: { key: 'lift', seconds: 8 },
  controls: [
    { key: 'p', label: 'times round', min: 2, max: 5, step: 1, value: 2 },
    { key: 'q', label: 'times through', min: 1, max: 7, step: 1, value: 3 },
    { key: 'lift', label: 'borrow a 4th dimension', min: 0, max: 1, step: 0.005, value: 0 },
  ],
  build({ group }) {
    const N = 361, a = V(), b = V();
    const ropes = Array.from({ length: 5 }, () => new Tube(N, { colors: true, sides: 14 }));
    group.add(...ropes);
    let key = '', lift = null; const cache = {};
    const point = (p, j, t, s, o) => { knotPoint(p.p, p.q, j, t, o); unknotted(p.p, p.q, j, t, b); return o.lerp(b, s); };
    return {
      update(p, t, dirty) {
        if (!dirty) return;
        const g = gcd(p.p, p.q), k = p.p + ',' + p.q;
        if (k !== key) { key = k; lift = cache[k] ??= chooseLift(p.p, p.q); }
        const s = stage(p.lift, 0.22, 0.8), w = stage(p.lift, 0, 0.2) * (1 - stage(p.lift, 0.82, 1));
        const lo = col(C.blue), hi = col(C.gold), span = 1.6 + (g - 1) * 1.6;
        ropes.forEach((r, j) => {
          r.visible = j < g; if (!r.visible) return;
          const base = col(PALETTE[j]);
          r.shape((i, u, o) => point(p, j, (u === 1 ? 0 : u) * TAU, s, o), 0.17, (u, c) => {
            const x = clamp((fourth(j, u * TAU, lift.f1, lift.f2) + 1.6) / (2 * span));
            c.copy(lo).lerp(hi, x).lerp(base, 1 - w);
          });
        });
      },
      readout(p) {
        const g = gcd(p.p, p.q), un = Math.min(p.p, p.q) === 1;
        const cr = un ? 0 : Math.min(p.p * (p.q - 1), p.q * (p.p - 1));
        const names = { '2,3': 'the trefoil', '3,2': 'the trefoil', '2,5': 'the cinquefoil', '5,2': 'the cinquefoil', '2,2': 'the Hopf link' };
        const name = un ? 'Not a knot at all, just a coiled loop' : names[p.p + ',' + p.q] ?? (g > 1 ? `${g} linked ropes` : 'a torus knot');
        const now = p.lift < 0.02 ? 'No untangling it in 3D.' : p.lift < 0.24 ? 'Colour is now depth in the 4th direction.'
          : p.lift < 0.8 ? 'Strands pass where their <b>colours differ</b>: they miss each other in 4D.' : 'Undone, with no cuts.';
        return `<b>${name[0].toUpperCase() + name.slice(1)}</b> · at least ${cr} crossings<br>${un && p.lift < 0.02 ? 'This one would come undone in 3D too.' : now}`;
      },
      inset(g2, p) {
        const g = gcd(p.p, p.q), s = stage(p.lift, 0.22, 0.8), M = 260, rope = [], seg = [];
        for (let j = 0; j < g; j++) { rope[j] = []; for (let i = 0; i < M; i++) { rope[j].push(point(p, j, (i / M) * TAU, s, V())); seg.push([i, j]); } }
        seg.sort((x, y) => rope[x[1]][x[0]].z - rope[y[1]][y[0]].z);
        const X = (v) => [100 + v.x * 30, 100 - v.y * 30];
        // draw low strands first, each with a gap around it, like a knot diagram
        const path = (j, i) => X(rope[j][mod(i, M)]);
        for (const [i, j] of seg) {
          pen.line(g2, [path(j, i), path(j, i + 1)], C.bg, 11);
          pen.line(g2, [-3, -2, -1, 0, 1, 2, 3, 4].map((k) => path(j, i + k)), PALETTE[j], 3.5);
        }
      },
    };
  },
};

const PRESETS = { plait: [1, -2, 1, -2, 1, -2], eight: [1, -2, 1, -2], trefoil: [1, 1, 1], swap: [1, 2, 1] };
/** Where strand s sits after each crossing: +i is a sigma_i crossing, -i its mirror image. */
export function trackBraid(word, n = 3) {
  const at = Array.from({ length: n }, (_, i) => i), rows = [[...at]], bumps = [];
  for (const w of word) {
    const i = Math.abs(w) - 1, a = at.indexOf(i), b = at.indexOf(i + 1), z = Array(n).fill(0);
    at[a] = i + 1; at[b] = i; z[a] = Math.sign(w); z[b] = -Math.sign(w); rows.push([...at]); bumps.push(z);
  }
  const comp = Array(n).fill(-1); let c = 0;
  for (let i = 0; i < n; i++) if (comp[i] < 0) { for (let j = i; comp[j] < 0; j = at[j]) comp[j] = c; c++; }
  return { rows, bumps, comp, loops: c };
}
export const braid = {
  camera: [0, -2.4, 9],
  play: { key: 'close', seconds: 6 },
  controls: [
    { key: 'preset', label: 'start from', type: 'choice', value: 'plait', options: { plait: 'Hair plait', eight: 'Shorter plait', trefoil: 'Two strands', swap: 'Full reverse' },
      apply: (p) => { p.word = [...PRESETS[p.preset]]; } },
    { key: 'word', label: 'add a crossing', type: 'buttons', value: [...PRESETS.plait], buttons: {
      'σ₁': (p) => p.word.length < 12 && p.word.push(1), 'σ₁⁻¹': (p) => p.word.length < 12 && p.word.push(-1),
      'σ₂': (p) => p.word.length < 12 && p.word.push(2), 'σ₂⁻¹': (p) => p.word.length < 12 && p.word.push(-2), '⌫': (p) => p.word.pop() } },
    { key: 'close', label: 'join the ends', min: 0, max: 1, step: 0.005, value: 0 },
  ],
  build({ group }) {
    const N = 420, tubes = [0, 1, 2].map(() => new Tube(N, { colors: true, sides: 12 }));
    group.add(...tubes);
    return {
      update(p, t, dirty) {
        if (!dirty) return;
        const { rows, bumps, comp } = trackBraid(p.word), n = p.word.length, L = Math.max(9.5, n * 1.5), b = smooth(p.close);
        const scale = lerp(7.4 / L, Math.min(1, 9.5 / L) * 1.15, b);
        tubes.forEach((tube, s) => {
          const c0 = col(PALETTE[s]), c1 = col(PALETTE[comp[s]]);
          tube.shape((i, u, o) => {
            const x = u * n, k = Math.min(n - 1, Math.floor(x)), f = n ? x - k : 0;
            const y = n ? lerp(rows[k][s], rows[k + 1][s], smooth(f)) - 1 : s - 1, z = n ? bumps[k][s] * 0.34 * Math.sin(Math.PI * f) : 0;
            const sp = 0.78, w = (u - 0.5) * L;
            if (b < 1e-3) o.set(w, y * sp, z);
            else { const r = L / (TAU * b), a = w / r; o.set((r + y * sp) * Math.sin(a), (r + y * sp) * Math.cos(a) - r + r * (1 - Math.sin(Math.PI * b) / (Math.PI * b)), z); }
            o.multiplyScalar(scale);
          }, 0.17 * scale, (u, c) => c.copy(c0).lerp(c1, stage(p.close, 0.6, 1)));
        });
      },
      readout(p) {
        const { loops, rows } = trackBraid(p.word), w = p.word.join();
        const end = rows.at(-1), order = [0, 1, 2].map((i) => 'ABC'[end.indexOf(i)]).join('');
        const known = { '1,-2,1,-2,1,-2': 'the <b>Borromean rings</b>: 3 loops, no two of them linked, yet inseparable', '1,-2,1,-2': 'the <b>figure-eight knot</b>', '1,1,1': 'a <b>trefoil</b>, with the unused strand floating free' }[w];
        const word = p.word.map((x) => (Math.abs(x) === 1 ? 'σ₁' : 'σ₂') + (x < 0 ? '⁻¹' : '')).join(' ') || 'no crossings';
        return `<span class="ml-word">${word}</span><br>Order ABC → <b>${order}</b>. Closes into ${known ?? `<b>${loops}</b> loop${loops > 1 ? 's' : ''}`}.`;
      },
      inset(g, p) {
        const { rows, bumps } = trackBraid(p.word), n = p.word.length || 1, h = 170 / n;
        const X = (r) => 50 + r * 50;
        if (!p.word.length) { [0, 1, 2].forEach((s) => pen.line(g, [[X(s), 15], [X(s), 185]], PALETTE[s], 4)); return; }
        p.word.forEach((_, k) => {
          [0, 1, 2].sort((a, b) => bumps[k][a] - bumps[k][b]).forEach((s) => {
            const pts = []; for (let i = 0; i <= 12; i++) pts.push([X(lerp(rows[k][s], rows[k + 1][s], smooth(i / 12))), 15 + (k + i / 12) * h]);
            if (bumps[k][s] > 0) pen.line(g, pts.slice(3, 10), C.bg, 12); pen.line(g, pts, PALETTE[s], 4);
          });
        });
      },
    };
  },
};

export const fibre = {
  camera: [3.4, 4.6, 6.2],
  play: { key: 'tw', seconds: 7 },
  controls: [
    { key: 'tw', label: 'twist', min: 0, max: 1, step: 0.005, value: 1 },
    { key: 'eta', label: 'which ring of base points', min: 0.35, max: 1.12, step: 0.01, value: 0.8, fmt: (v) => Math.round((v / Math.PI) * 360) + '°' },
    { key: 'count', label: 'fibres', min: 2, max: 30, step: 1, value: 18 },
  ],
  build({ group }) {
    const N = 129, tubes = Array.from({ length: 30 }, (_, i) => new Tube(N, { sides: 8 }));
    group.add(...tubes);
    return {
      update(p, t, dirty) {
        if (dirty) tubes.forEach((tube, i) => {
          tube.visible = i < p.count; if (!tube.visible) return;
          const f = (i / p.count) * TAU, ce = Math.cos(p.eta), se = Math.sin(p.eta);
          tube.material.color.copy(hue(i / p.count));
          tube.shape((k, u, o) => { const s = u * TAU, a = f + p.tw * s, d = 1 - se * Math.sin(s); o.set((ce * Math.cos(a)) / d, (se * Math.cos(s)) / d, (ce * Math.sin(a)) / d); o.multiplyScalar(1.25); }, p.count < 5 ? 0.09 : 0.06);
        });
        group.rotation.y = t * 0.12;
      },
      readout(p) {
        return p.tw < 0.01 ? '<b>No twist.</b> Every fibre is its own separate hoop. Nothing is linked.'
          : p.tw > 0.99 ? '<b>One full twist: the Hopf fibration.</b> Every fibre is linked once with <b>every</b> other fibre.'
            : 'In between, the fibres don’t close up. Only <b>whole-number</b> twists are allowed.';
      },
      inset(g, p) {
        pen.ring(g, 100, 100, 72, C.dim); const n = p.count, th = p.eta * 2, y = -Math.cos(th), r = Math.sin(th);
        for (let i = 0; i < n; i++) { const a = (i / n) * TAU; const front = Math.sin(a) > 0; pen.dot(g, 100 + 72 * r * Math.cos(a), 100 + 72 * (y * 0.94 + 0.34 * r * Math.sin(a)), front ? 5 : 3, '#' + hue(i / n).getHexString()); }
        pen.text(g, 'one dot, one fibre', 100, 190, C.dim, 12);
      },
    };
  },
};

export const sieve = {
  camera: [7.6, 4, 9.6],
  play: { key: 'drop', seconds: 7 },
  controls: [
    { key: 'drop', label: 'let them fall', min: 0, max: 1, step: 0.005, value: 0 },
    { key: 'w', label: 'numbers per row', min: 5, max: 24, step: 1, value: 13 },
  ],
  build({ group }) {
    const N = 168, P = [2, 3, 5, 7, 11], Y = [2, 1.15, 0.3, -0.55, -1.4], F = -2.5, S = 5.6;
    const balls = new Swarm(new THREE.SphereGeometry(0.5, 14, 10), N);
    group.add(balls, floor(6, F - 0.12, 12));
    P.forEach((q, i) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), glass(PALETTE[i + 2], 0.13)); m.rotation.x = -Math.PI / 2; m.position.y = Y[i] - 0.1;
      const l = label(`×${q}`, { color: PALETTE[i + 2] }); l.position.set(3.35, Y[i], 3); group.add(m, l);
    });
    const info = Array.from({ length: N }, (_, i) => { const n = i + 1, k = n === 1 ? 0 : P.findIndex((q) => n % q === 0 && n > q); return { n, k, prime: n > 1 && k < 0 }; });
    const pos = info.map(() => null), goal = V();
    return {
      update(p) {
        const rows = Math.ceil(N / p.w), s = S / Math.max(p.w, rows);
        info.forEach(({ n, k, prime }, i) => {
          const r = Math.floor(i / p.w), c = i % p.w;
          const end = n === 1 ? 3 : prime ? F + s * 0.35 : Y[k];
          goal.set((c - (p.w - 1) / 2) * s, Math.max(end, lerp(3, F, p.drop * 1.02)), (r - (rows - 1) / 2) * s);
          if (!pos[i]) pos[i] = goal.clone(); else pos[i].lerp(goal, 0.16);
          const landed = goal.y <= end + 1e-6 && n > 1;
          balls.put(i, pos[i], s * (landed && !prime ? 0.62 : 0.82), n === 1 ? C.dim : !landed ? C.ink : prime ? C.gold : PALETTE[k + 2]);
        });
      },
      readout(p) {
        if (p.drop < 0.99) return 'Each sheet catches the multiples of its prime. The prime itself slips through.';
        const h = { 6: ' At <b>6 wide</b>, every prime after 3 sits in just two columns.', 12: ' At <b>12 wide</b>, they keep to four columns.', 7: ' At <b>7 wide</b>, a whole column empties after the 7.' }[p.w];
        return `<b>39 primes</b> up to 168 reach the floor.${h ?? ' Now change the row width, and watch columns or diagonals clear. Try 6.'}`;
      },
      inset(g, p) {
        const rows = Math.ceil(N / p.w), s = 184 / Math.max(p.w, rows), ox = 100 - (p.w * s) / 2, oy = 100 - (rows * s) / 2;
        const y = lerp(3, F, p.drop * 1.02);
        info.forEach(({ n, k, prime }, i) => {
          const gone = n > 1 && !prime && y <= Y[k];
          pen.dot(g, ox + ((i % p.w) + 0.5) * s, oy + (Math.floor(i / p.w) + 0.5) * s, s * (gone ? 0.12 : 0.36), n === 1 ? C.faint : gone ? C.faint : prime && p.drop > 0.97 ? C.gold : C.dim);
        });
      },
    };
  },
};
