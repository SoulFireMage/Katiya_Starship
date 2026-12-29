// Fold, restrict, invert, transform, relate, cycle.
import { THREE, C, PALETTE, TAU, V, clamp, lerp, smooth, stage, gcd, mod, col, hue,
  Tube, Sheet, Swarm, Threads, gridTexture, ball, glass, label, floor, pen } from './kit.js';

export const fold = {
  camera: [4.2, 4.6, 6.2],
  play: { key: 'f', seconds: 8 },
  controls: [
    { key: 'kind', label: 'fold into', type: 'choice', value: 'torus', options: { torus: 'Doughnut', klein: 'Klein bottle' } },
    { key: 'f', label: 'fold', min: 0, max: 1, step: 0.005, value: 0 },
  ],
  build({ group }) {
    const r = 0.8, R = 2.1, W = TAU * r;
    const skin = new Sheet(120, 48, { map: gridTexture('#5b3f97', '#a985ea', 8, '#7150b8'), transparent: true });
    const N = 121, A = [new Tube(N, { color: C.gold }), new Tube(N, { color: C.gold })], B = [new Tube(N, { color: C.teal }), new Tube(N, { color: C.teal })];
    const bug = ball(0.17, C.coral); group.add(skin, ...A, ...B, bug);
    let kind = 'torus', f = 0;
    const at = (u, v, o) => { // u, v in -1..1
      const a = stage(f, 0, 0.48), b = stage(f, 0.48, 1); let y, z;
      if (kind === 'torus') {
        const k = Math.max(a, 1e-4), q = r / k, an = v * Math.PI * k; y = q * Math.sin(an); z = q * (Math.cos(an) - 1) + r * k;
      } else { y = lerp(r * v * Math.PI, 1.05 * Math.sin(v * Math.PI), a); z = a * 0.6 * Math.sin(2 * v * Math.PI); }
      const L = lerp(W, TAU * R, b);
      if (kind === 'klein') { const h = u * (Math.PI / 2) * b, c = Math.cos(h), s = Math.sin(h);[y, z] = [y * c - z * s, y * s + z * c]; }
      // now bend the long way: the tube's cross-section is (y, z), its length is u
      if (b < 1e-3) return o.set((u * L) / 2, z, y);
      const q = L / (TAU * b), an = u * Math.PI * b, rr = q + y;
      return o.set(rr * Math.sin(an), z, rr * Math.cos(an) - q + q * (1 - Math.sin(Math.PI * b) / (Math.PI * b)));
    };
    const P = { u: -0.4, v: 0.1, du: 0.42, dv: 0.27, trail: [] }; let last = null;
    return {
      update(p, t, dirty) {
        if (p.kind !== kind) P.trail = [];
        kind = p.kind; f = p.f;
        if (dirty) {
          skin.material.opacity = kind === 'klein' ? 0.72 : 1; skin.material.depthWrite = kind !== 'klein';
          skin.shape((u, v, o) => at(u * 2 - 1, v * 2 - 1, o));
          A.forEach((e, i) => e.shape((k, s, o) => at(s * 2 - 1, i * 2 - 1, o), 0.045)); B.forEach((e, i) => e.shape((k, s, o) => at(i * 2 - 1, s * 2 - 1, o), 0.045));
        }
        const dt = last === null ? 0 : Math.min(0.05, t - last); last = t;
        P.u += P.du * dt; P.v += P.dv * dt; let jump = false;
        if (P.u > 1) { P.u -= 2; jump = true; if (kind === 'klein') { P.v *= -1; P.dv *= -1; } }
        if (P.v > 1) { P.v -= 2; jump = true; } if (P.v < -1) { P.v += 2; jump = true; }
        P.trail.push([P.u, P.v, jump]); if (P.trail.length > 420) P.trail.shift();
        at(P.u, P.v, bug.position);
      },
      live: true,
      readout(p) {
        const end = p.kind === 'torus' ? '<b>A doughnut.</b> Both pairs of edges have vanished, but the bug’s flat map still works perfectly.'
          : '<b>A Klein bottle.</b> The teal edges join in opposite directions, so the bug comes back mirror-flipped.';
        return p.f < 0.02 ? '<b>Flat, but already folded in rules.</b> The bug leaves one edge and appears at the opposite one.' : p.f < 0.5 ? 'Gold meets gold: a tube.' : p.f < 0.98 ? 'Teal meets teal…' : end;
      },
      inset(g, p) {
        const X = (u, v) => [100 + u * 78, 100 - v * 78];
        pen.line(g, [X(-1, 1), X(1, 1)], C.gold, 4); pen.line(g, [X(-1, -1), X(1, -1)], C.gold, 4);
        pen.line(g, [X(-1, -1), X(-1, 1)], C.teal, 4); pen.line(g, [X(1, -1), X(1, 1)], C.teal, 4);
        const ar = (x, d) => pen.line(g, [[x - 7, 100 + 5 * d], [x, 100 - 7 * d], [x + 7, 100 + 5 * d]], C.teal, 3);
        ar(22, 1); ar(178, p.kind === 'klein' ? -1 : 1);
        let run = []; for (const [u, v, j] of P.trail) { if (j) { pen.line(g, run, C.coral, 1.5); run = []; } run.push(X(u, v)); }
        if (run.length) pen.line(g, run, C.coral, 1.5); pen.dot(g, ...X(P.u, P.v), 6, C.coral);
      },
    };
  },
};

export const restrict = {
  camera: [4.6, 3, 6.4],
  play: { key: 'rules', seconds: 9 },
  controls: [
    { key: 'rules', label: 'rules switched on', min: 0, max: 3, step: 1, value: 1 },
    { key: 'd', label: 'slide the first plane', min: -2.6, max: 2.6, step: 0.02, value: 0.7, fmt: (v) => v.toFixed(1) },
    { key: 'tilt', label: 'tilt it', min: 0, max: 90, step: 1, value: 25, fmt: (v) => v + '°' },
  ],
  build({ group }) {
    const N = 2600, R = 2, E = 0.5, g = new THREE.BufferGeometry(), home = [], now = [];
    for (let i = 0; i < N; i++) { const v = V(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5).multiplyScalar(5); home.push(v); now.push(v.clone()); }
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(N * 3), 3));
    const dust = new THREE.Points(g, new THREE.PointsMaterial({ color: C.gold, size: 0.055, transparent: true, opacity: 0.9 })); dust.frustumCulled = false;
    const shell = new THREE.Mesh(new THREE.SphereGeometry(R, 48, 32), glass(C.violet, 0.16));
    const pl1 = new THREE.Mesh(new THREE.PlaneGeometry(5, 5), glass(C.teal, 0.18)), pl2 = new THREE.Mesh(new THREE.PlaneGeometry(5, 5), glass(C.blue, 0.18)); pl2.position.z = E;
    const ring = new Tube(129, { color: C.teal, emissive: C.teal, emissiveIntensity: 0.4 }), dots = [ball(0.16, C.coral), ball(0.16, C.coral)];
    group.add(dust, shell, pl1, pl2, ring, ...dots);
    const n = V(), e1 = V(), e2 = V(0, 0, 1), q = V();
    const solve = (p) => { const a = (p.tilt * Math.PI) / 180; n.set(Math.sin(a), Math.cos(a), 0); e1.set(Math.cos(a), -Math.sin(a), 0); const z = (v) => (Math.abs(v) < 1e-9 ? 0 : v); return { r2: z(R * R - p.d * p.d), s2: z(R * R - p.d * p.d - E * E) }; };
    const sols = (p) => { const { r2, s2 } = solve(p); return p.rules < 2 || (p.rules === 2 ? r2 : s2) >= 0; };
    // the last plane only just touches: the answer collapses to a single point
    const kiss = (p) => { const { r2, s2 } = solve(p); return p.rules > 1 && (p.rules === 2 ? r2 : s2) === 0; };
    return {
      update(p) {
        const { r2, s2 } = solve(p), ok = sols(p), one = kiss(p);
        shell.visible = p.rules > 0; pl1.visible = p.rules > 1; pl2.visible = p.rules > 2;
        pl1.position.copy(n).multiplyScalar(p.d); pl1.quaternion.setFromUnitVectors(V(0, 0, 1), n);
        ring.visible = p.rules === 2 && ok && !one; dots.forEach((b, i) => (b.visible = one ? !i : p.rules === 3 && ok));
        if (p.rules === 2 && one) dots[0].position.copy(n).multiplyScalar(p.d);
        if (ring.visible) { const r = Math.sqrt(r2); ring.shape((i, u, o) => { const a = (u === 1 ? 0 : u) * TAU; o.copy(n).multiplyScalar(p.d).addScaledVector(e1, r * Math.cos(a)).addScaledVector(e2, r * Math.sin(a)); }, 0.045); }
        if (p.rules === 3 && ok) dots.forEach((b, i) => b.position.copy(n).multiplyScalar(p.d).addScaledVector(e2, E).addScaledVector(e1, (i ? 1 : -1) * Math.sqrt(s2)));
        const a = g.attributes.position.array;
        for (let i = 0; i < N; i++) {
          const h = home[i];
          if (p.rules === 0 || !ok) q.copy(h);
          else if (p.rules === 1) q.copy(h).normalize().multiplyScalar(R);
          else if (p.rules === 2) { q.copy(h).addScaledVector(n, -h.dot(n)).normalize().multiplyScalar(Math.sqrt(r2)).addScaledVector(n, p.d); }
          else q.copy(dots[h.dot(e1) > 0 ? 1 : 0].position);
          now[i].lerp(q, 0.09); now[i].toArray(a, i * 3);
        }
        dust.material.opacity = ok ? 0.9 : 0.18; g.attributes.position.needsUpdate = true;
      },
      readout(p) {
        if (!sols(p)) return '<b>No solutions.</b> The rules contradict each other here, at least in real numbers. (<a href="#complexify">Complexify</a> gets them back.)';
        if (kiss(p)) return '<b>Just touching: 1 point.</b><br>' + (p.rules === 2 ? 'Two rules should leave a curve, but the plane only grazes the ball, so the circle has shrunk to a dot.' : 'The two points have met and become one.');
        return ['<b>No rules: 3 freedoms.</b> A point can be anywhere.', '<b>x² + y² + z² = 4</b><br>One rule, 2 freedoms left: a surface.',
          '<b>…and it lies on the teal plane.</b><br>Two rules, 1 freedom left: a curve.', '<b>…and on the blue plane too.</b><br>Three rules, 0 freedoms: just 2 points.'][p.rules];
      },
      inset(g2, p) {
        const ok = sols(p), free = kiss(p) ? 0 : 3 - p.rules; pen.text(g2, 'freedoms left', 100, 26, C.dim, 14); pen.text(g2, ok ? free : '✕', 100, 88, ok ? C.gold : C.coral, 70);
        for (let i = 0; i < 3; i++) { pen.dot(g2, 60 + i * 40, 150, 12, i < free ? C.gold : C.faint); if (i >= free) pen.line(g2, [[52 + i * 40, 158], [68 + i * 40, 142]], C.coral, 3); }
      },
    };
  },
};

export const invert = {
  camera: [4.2, 3.2, 6.6],
  play: { key: 's', seconds: 8 },
  controls: [
    { key: 'what', label: 'turn inside out', type: 'choice', value: 'torus', options: { torus: 'Doughnut', wall: 'Flat wall', lattice: 'Lattice' } },
    { key: 's', label: 'invert', min: 0, max: 2, step: 0.005, value: 0, fmt: (v) => v.toFixed(2) + '×' },
    { key: 'dist', label: 'distance from centre', min: 1, max: 2.4, step: 0.01, value: 1.9 },
  ],
  build({ group }) {
    const A = 1.5;
    const torus = new Sheet(110, 44, { map: gridTexture('#5b3f97', '#b18df0', 8, '#7a56c4') }); torus.material.map.repeat.set(3, 1);
    const wall = new Sheet(90, 90, { map: gridTexture('#1f7f76', '#8ff0e3', 8, '#2a988d') }); wall.material.map.repeat.set(2, 2);
    const G = [-3, -1.8, -0.6, 0.6, 1.8, 3], K = 40, lat = new Threads(3 * 36 * K, { opacity: 0.8 });
    const mirror = new THREE.Mesh(new THREE.SphereGeometry(A, 48, 32), glass(C.gold, 0.13)), centre = ball(0.06, C.gold);
    group.add(torus, wall, lat, mirror, centre);
    const flip = (o, e) => { const l = Math.max(o.length(), 1e-3); return o.multiplyScalar(Math.pow(l / A, e - 1)); };
    const a = V(), b = V();
    return {
      update(p, t, dirty) {
        if (!dirty) return;
        const e = p.s <= 1 ? 1 - 2 * smooth(p.s) : -1 + 2 * smooth(p.s - 1);
        torus.visible = p.what === 'torus'; wall.visible = p.what === 'wall'; lat.visible = p.what === 'lattice';
        if (torus.visible) torus.shape((u, v, o) => { const f = u * TAU, h = v * TAU, r = 0.8 + 0.36 * Math.cos(h); flip(o.set(p.dist + r * Math.cos(f), 0.36 * Math.sin(h), r * Math.sin(f)), e); });
        if (wall.visible) wall.shape((u, v, o) => flip(o.set((u - 0.5) * 9, (v - 0.5) * 9, -p.dist * 0.75), e));
        if (lat.visible) {
          let i = 0; const near = col(C.gold), far = col(C.violet), sc = p.dist / 1.9, tint = (v) => near.clone().lerp(far, clamp(v.length() / 4));
          for (let ax = 0; ax < 3; ax++) for (const x of G) for (const y of G) for (let k = 0; k < K; k++) {
            const s0 = lerp(-3, 3, k / K), s1 = lerp(-3, 3, (k + 1) / K);
            const mk = (s, o) => (ax === 0 ? o.set(s, x, y) : ax === 1 ? o.set(x, s, y) : o.set(x, y, s)).multiplyScalar(sc);
            mk(s0, a); mk(s1, b); const c0 = tint(a), c1 = tint(b); flip(a, e); flip(b, e); lat.set(i++, a, b, c0, c1);
          }
          lat.done();
        }
      },
      readout(p) {
        const w = { torus: 'Still a surface with one hole, now lopsided (a <i>Dupin cyclide</i>).', wall: 'An endless flat wall becomes a <b>sphere</b> through the centre. Its far edges end up beside the centre point.', lattice: 'Far away is now near: the outermost lines crowd in around the centre.' }[p.what];
        return p.s < 0.02 ? 'Near stays near, far stays far. Now flip that.' : p.s > 1.98 ? '<b>Inverted twice: exactly back home.</b> The move undoes itself.'
          : Math.abs(p.s - 0.5) < 0.06 || Math.abs(p.s - 1.5) < 0.06 ? 'Halfway, everything is squashed onto the mirror sphere.' : Math.abs(p.s - 1) < 0.08 ? `<b>Inside out.</b> ${w}` : 'Distance r is heading for 1/r…';
      },
      inset(g, p) {
        const e = p.s <= 1 ? 1 - 2 * smooth(p.s) : -1 + 2 * smooth(p.s - 1), X = (r) => 24 + r * 54, Y = (r) => 178 - r * 54;
        pen.line(g, [[24, 16], [24, 178], [190, 178]], C.faint); const pts = [];
        for (let r = 0.05; r <= 3; r += 0.03) { const o = Math.pow(r, e); if (o < 3) pts.push([X(r), Y(o)]); } pen.line(g, pts, C.violet, 3);
        pen.dot(g, X(1), Y(1), 5, C.gold); pen.text(g, 'distance in', 110, 192, C.dim, 12); pen.text(g, 'out', 44, 16, C.dim, 12);
      },
    };
  },
};

export const transform = {
  camera: [4.7, 1.6, 8.1],
  play: { key: 'walk', seconds: 8 },
  controls: [
    { key: 'walk', label: 'walk round it', min: 0, max: 90, step: 0.5, value: 30, fmt: (v) => Math.round(v) + '°' },
    { key: 'a1', label: 'slow wave', min: 0, max: 1, step: 0.01, value: 1 },
    { key: 'a2', label: 'medium wave', min: 0, max: 1, step: 0.01, value: 0.33 },
    { key: 'a3', label: 'fast wave', min: 0, max: 1, step: 0.01, value: 0.2 },
  ],
  build({ group, setCamera }) {
    const F = [1, 3, 5], K = [C.violet, C.teal, C.coral], Z = [0.6, -0.6, -1.8], N = 260, L = 5.4;
    const waves = K.map((color) => new Tube(N, { color })), sum = new Tube(N, { color: C.gold }), bars = K.map((color) => new THREE.Mesh(new THREE.BoxGeometry(0.34, 1, 0.34), glass(color, 1, { depthWrite: true })));
    const fl = floor(6, -1.7, 12); group.add(...waves, sum, ...bars, fl);
    const l1 = label('time', { color: C.dim }), l2 = label('frequency', { color: C.dim }); l1.position.set(-1.6, -2, 2.6); l2.position.set(2.5, -2.15, -0.6); group.add(l1, l2);
    let walk = null, amps = [0, 0, 0];
    const y = (i, u, t) => amps[i] * Math.sin(TAU * F[i] * (u * 2 - t * 0.12));
    return {
      update(p, t) {
        amps = [p.a1, p.a2, p.a3];
        waves.forEach((w, i) => { w.shape((k, u, o) => o.set((u - 0.5) * L, y(i, u, t), Z[i]), 0.045); bars[i].position.set(L / 2 + 0.4, -1.7 + amps[i] * 1.3, Z[i]); bars[i].scale.y = Math.max(0.01, amps[i] * 2.6); });
        sum.shape((k, u, o) => o.set((u - 0.5) * L, y(0, u, t) + y(1, u, t) + y(2, u, t), 2), 0.07);
        if (walk !== p.walk) { walk = p.walk; const a = (walk * Math.PI) / 180; setCamera(9.4 * Math.sin(a), 1.6, 9.4 * Math.cos(a)); }
      },
      live: true,
      readout(p) {
        return p.walk < 20 ? '<b>The time side.</b> One gold wiggle, made of three waves you can’t easily pick out.'
          : p.walk > 70 ? `<b>The frequency side.</b> The wiggle has gone and three heights remain: ${[p.a1, p.a2, p.a3].map((x) => x.toFixed(2)).join(', ')}. Same information.`
            : 'Same object the whole way round. Only where you stand has changed.';
      },
      inset(g, p, t) {
        // epicycles: the three waves as three nested wheels
        let x = 86, y0 = 100; const s = 40;
        F.forEach((f, i) => { pen.ring(g, x, y0, Math.max(1, amps[i] * s), C.faint); const an = -TAU * f * t * 0.12, nx = x + amps[i] * s * Math.cos(an), ny = y0 - amps[i] * s * Math.sin(an); pen.line(g, [[x, y0], [nx, ny]], K[i], 3); x = nx; y0 = ny; });
        pen.dot(g, x, y0, 5, C.gold); pen.line(g, [[x, y0], [180, y0]], C.faint, 1); pen.dot(g, 180, y0, 4, C.gold); pen.text(g, 'three wheels', 100, 191, C.dim, 12);
      },
    };
  },
};

export const relate = {
  camera: [3.2, 4.4, 5.6],
  play: { key: 'k', seconds: 16 },
  controls: [
    { key: 'rule', label: 'join a to b when', type: 'choice', value: 'times', options: { times: 'b = k × a', divides: 'a divides b', same: 'same remainder' } },
    { key: 'k', label: 'k', min: 1, max: 9, step: 0.01, value: 2, fmt: (v) => v.toFixed(2) },
    { key: 'h', label: 'gap between the worlds', min: 0, max: 1, step: 0.01, value: 0.7 },
  ],
  build({ group }) {
    const M = 200, n = 48, max = 1400, lines = new Threads(max), R = 2.4;
    const top = new Swarm(new THREE.SphereGeometry(0.035, 8, 6), M), bot = new Swarm(new THREE.SphereGeometry(0.035, 8, 6), M); group.add(lines, top, bot);
    const at = (a, m, y, o) => { const an = -(a / m) * TAU + Math.PI / 2; return o.set(R * Math.cos(an), y, -R * Math.sin(an)); };
    const pairs = (p) => { const out = [], k = Math.max(2, Math.round(p.k)); for (let a = 1; a <= n; a++) for (let b = 1; b <= n; b++) if (p.rule === 'divides' ? b % a === 0 : (a - b) % k === 0) out.push([a, b]); return out; };
    const A = V(), B = V();
    return {
      update(p, t, dirty) {
        if (!dirty) return; const y = p.h * 1.9, m = p.rule === 'times' ? M : n; let i = 0;
        for (let a = 0; a < M; a++) { const s = a < m ? (m === n ? 1.8 : 1) : 0; top.put(a, at(a, m, y, A), s, C.gold); bot.put(a, at(a, m, -y, B), s, C.teal); }
        if (p.rule === 'times') for (let a = 0; a < M; a++) lines.set(i++, at(a, M, y, A), at(a * p.k, M, -y, B), hue(0.72 + 0.5 * Math.abs(a / M - 0.5)));
        else for (const [a, b] of pairs(p)) { if (i >= max) break; lines.set(i++, at(a, n, y, A), at(b, n, -y, B), hue(p.rule === 'same' ? (a % Math.max(2, Math.round(p.k))) / Math.max(2, Math.round(p.k)) : 0.72 + a / n)); }
        lines.material.opacity = p.rule === 'times' ? 0.7 : 0.55; lines.done(i);
      },
      readout(p) {
        const k = Math.round(p.k);
        if (p.rule === 'divides') return `<b>${pairs(p).length} threads.</b> One a can reach many b’s, so it’s a relation but not a function. It has a direction: 3 divides 12, not the reverse.`;
        if (p.rule === 'same') return `<b>Same remainder on dividing by ${Math.max(2, k)}.</b> The dots fall into ${Math.max(2, k)} separate clans, which is exactly what <a href="#fold">fold</a> needs.`;
        const near = Math.abs(p.k - k) < 0.03;
        return `<b>One thread per gold dot: a function.</b> ` + (p.h < 0.1 && near && k > 1 ? `Flattened, the threads outline a curve with ${k - 1} cusp${k > 2 ? 's' : ''}. Nobody drew it.` : near && k === 1 ? 'k = 1 joins like to like.' : 'Close the gap to 0 and see what curve appears.');
      },
      inset(g, p) {
        pen.line(g, [[18, 8], [18, 182], [192, 182]], C.faint); pen.text(g, 'a →', 105, 193, C.dim, 12); pen.text(g, 'b', 8, 95, C.dim, 12);
        const X = (a) => 20 + (a / n) * 170, Y = (b) => 180 - (b / n) * 170;
        if (p.rule === 'times') for (let a = 0; a < 160; a++) pen.dot(g, 20 + (a / 160) * 170, 180 - mod((a / 160) * p.k, 1) * 170, 1.5, C.violet);
        else for (const [a, b] of pairs(p)) pen.dot(g, X(a), Y(b), 1.7, C.violet);
      },
    };
  },
};

export const cycle = {
  camera: [4.4, 3.4, 6.6],
  play: { key: 'r', seconds: 10 },
  controls: [
    { key: 'r', label: 'shrink per step', min: 0.85, max: 1.06, step: 0.005, value: 0.95, fmt: (v) => '×' + v.toFixed(3) },
    { key: 'a', label: 'turn per step', min: 0, max: 180, step: 1, value: 24, fmt: (v) => v + '°' },
  ],
  build({ group }) {
    const N = 80, H = 2.3, rope = new Tube(N, { color: C.violet, roughness: 0.5 }), shadow = new Tube(N, { color: C.dim }), beads = new Swarm(new THREE.SphereGeometry(0.075, 12, 8), N), run = ball(0.17, C.coral);
    const axis = new Tube(2, { color: C.faint }); axis.shape((i, u, o) => o.set(0, lerp(-H, H, u), 0), 0.02);
    group.add(rope, shadow, beads, run, axis, floor(6, -H - 0.12, 12));
    const at = (p, n, o) => { const r = (2.5 / Math.max(1, Math.pow(p.r, N - 1))) * Math.pow(p.r, n), an = (p.a * n * Math.PI) / 180; return o.set(r * Math.cos(an), lerp(H, -H, n / (N - 1)), r * Math.sin(an)); };
    const v = V();
    return {
      update(p, t, dirty) {
        if (dirty) { rope.shape((i, u, o) => at(p, i, o), 0.028); shadow.shape((i, u, o) => { at(p, i, o); o.y = -H - 0.08; }, 0.018); for (let i = 0; i < N; i++) beads.put(i, at(p, i, v), 1, hue(0.72 + (0.5 * i) / N)); }
        const s = (t * 7) % N, i = Math.floor(s); at(p, i, run.position); if (i < N - 1) run.position.lerp(at(p, i + 1, v), smooth(s - i));
      },
      live: true,
      readout(p) {
        if (p.a === 0 && p.r === 1) return '<b>Nothing moves.</b> Every point is a fixed point.';
        if (p.r < 1) return `<b>Spirals to a limit.</b> Each lap of the same rule lands closer to the one point the rule leaves alone.`;
        if (p.r > 1) return '<b>Runs away.</b> The still point is there, but everything flees it.';
        const n = 360 / gcd(360, p.a); return `<b>A perfect cycle.</b> Back to the start after ${n} steps. It never settles and never escapes.`;
      },
      inset(g, p) {
        const pts = [], o = V(); for (let i = 0; i < N; i++) { at(p, i, o); pts.push([100 + o.x * 33, 100 + o.z * 33]); }
        pen.line(g, pts, C.violet, 1); pts.forEach((q, i) => pen.dot(g, ...q, 2.4, '#' + hue(0.72 + (0.5 * i) / N).getHexString())); pen.dot(g, 100, 100, 4, C.gold); pen.text(g, 'from above', 100, 192, C.dim, 12);
      },
    };
  },
};
