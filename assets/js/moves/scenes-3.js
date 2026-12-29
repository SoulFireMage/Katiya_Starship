// Divide, complexify, generalise, bridge, glue, and the star map.
import { THREE, C, PALETTE, TAU, V, clamp, lerp, smooth, stage, mod, col, hue,
  Tube, Sheet, Swarm, Threads, ball, glass, mat, label, floor, pen } from './kit.js';

export const divide = {
  camera: [2.6, 2.2, 8],
  play: { key: 'n', seconds: 14 },
  controls: [
    { key: 'n', label: 'count to', min: 1, max: 60, step: 1, value: 17 },
    { key: 'd', label: 'divide by (beads per lap)', min: 2, max: 12, step: 1, value: 5 },
    { key: 'sq', label: 'forget which lap', min: 0, max: 1, step: 0.01, value: 0 },
  ],
  build({ group }) {
    const R = 1.75, beads = new Swarm(new THREE.SphereGeometry(0.13, 16, 12), 61), M = 700, rope = new Tube(M, { colors: true, sides: 8 }), line = new Tube(2, { color: C.gold, transparent: true, opacity: 0.6 }), zero = label('clean', { color: C.gold });
    group.add(beads, rope, line, zero); let n = 17, d = 5, first = true; const v = V();
    const at = (x, p, o) => { const a = (x / d) * TAU, laps = Math.max(1, n / d), pitch = Math.min(0.62, 4.4 / laps) * (1 - smooth(p.sq)); return o.set(R * Math.sin(a), (x / d - laps / 2) * pitch, R * Math.cos(a)); };
    return {
      update(p, t, dirty) {
        const moving = Math.abs(n - p.n) > 0.01 || Math.abs(d - p.d) > 0.002; if (!dirty && !moving && !first) return;
        n = first || !moving ? p.n : lerp(n, p.n, 0.2); d = first || !moving ? p.d : lerp(d, p.d, 0.14); first = false;
        const whole = Math.floor(p.n / p.d) * p.d, good = col(C.violet), over = col(C.coral);
        rope.shape((i, u, o) => at(u * n, p, o), 0.035, (u, c) => c.copy(u * n <= whole + 1e-6 ? good : over));
        for (let i = 0; i <= 60; i++) beads.put(i, i <= n + 0.01 ? at(i, p, v) : V(), i <= n + 0.01 ? (i === p.n ? 1.9 : i % p.d === 0 ? 1.4 : 1) : 0, i % p.d === 0 ? C.gold : i > whole ? C.coral : C.violet);
        const a = V(), b = V(); at(0, p, a); at(n, p, b); a.set(0, a.y - 0.4, R); b.set(0, b.y + 0.5, R); line.shape((i, u, o) => o.copy(i ? b : a), 0.022); zero.position.set(0, b.y + 0.3, R);
      },
      readout(p) {
        const q = Math.floor(p.n / p.d), r = p.n % p.d;
        return r === 0 ? `<b>${p.n} = ${q} × ${p.d}</b>, clean. The big bead lands on the gold line.` : `<b>${p.n} = ${q} × ${p.d} + ${r}</b><br>The coral tail of ${r} won’t go. ${p.sq > 0.95 ? `Forget the laps and ${r} is <b>all that’s left</b> of ${p.n}.` : ''}`;
      },
      inset(g, p) {
        pen.ring(g, 100, 96, 66, C.dim); const P = (k, r = 66) => [100 + r * Math.sin((k / p.d) * TAU), 96 - r * Math.cos((k / p.d) * TAU)], r = p.n % p.d;
        for (let k = 0; k < p.d; k++) { pen.dot(g, ...P(k), k === r ? 13 : 9, k === r ? (r ? C.coral : C.gold) : C.faint); pen.text(g, k, ...P(k), k === r ? C.bg : C.ink, 12); }
        pen.line(g, [[100, 96], P(r, 46)], r ? C.coral : C.gold, 4); pen.text(g, `the ${p.d}-hour clock`, 100, 188, C.dim, 12);
      },
    };
  },
};

export const complexify = {
  camera: [3.6, 3.9, 5.8],
  play: { key: 'open', seconds: 7 },
  controls: [
    { key: 'open', label: 'open the hidden direction', min: 0, max: 1, step: 0.005, value: 0 },
    { key: 'c', label: 'c in x² + c', min: -1.5, max: 1.5, step: 0.01, value: 0.8, fmt: (v) => v.toFixed(2) },
  ],
  build({ group }) {
    const X = 1.85, S = 1.45, H = 0.85, Y = -1.5, sheet = new Sheet(90, 90, { colors: true, roughness: 0.6 }), real = new Tube(161, { color: C.gold, emissive: C.gold, emissiveIntensity: 0.3 });
    const roots = [ball(0.14, C.coral), ball(0.14, C.coral)], ax = new Tube(2, { color: C.ink }), ay = new Tube(2, { color: C.teal });
    ax.shape((i, u, o) => o.set((u * 2 - 1) * 3.1, Y - 0.03, 0), 0.02);
    const lx = label('ordinary numbers', { size: 0.26 }), ly = label('imaginary', { size: 0.28, color: C.teal }); lx.position.set(2.2, Y - 0.35, 0.35); ly.position.set(0, Y - 0.2, 3.3);
    group.add(sheet, real, ...roots, ax, ay, lx, ly, floor(6.4, Y - 0.05, 12));
    const f = (x, y, c) => [x * x - y * y + c, 2 * x * y];
    return {
      update(p, t, dirty) {
        if (!dirty) return; const w = smooth(p.open);
        sheet.visible = w > 0.004; ay.visible = ly.visible = w > 0.05;
        const lift = (m) => Y + Math.min(m, 4.4) * H;
        if (sheet.visible) sheet.shape((u, v, o) => { const x = (u * 2 - 1) * X, y = (v * 2 - 1) * X * w, [a, b] = f(x, y, p.c); return o.set(x * S, lift(Math.hypot(a, b)), y * S); },
          (u, v, c) => { const [a, b] = f((u * 2 - 1) * X, (v * 2 - 1) * X * w, p.c); const m = Math.hypot(a, b); c.setHSL(mod(Math.atan2(b, a) / TAU + 0.75, 1), 0.62, 0.36 + 0.2 * clamp(m / 3)); });
        ay.shape((i, u, o) => o.set(0, Y - 0.03, (u * 2 - 1) * 3.1 * Math.max(w, 0.01)), 0.02);
        real.shape((i, u, o) => { const x = (u * 2 - 1) * X; return o.set(x * S, lift(Math.abs(x * x + p.c)) + 0.01, 0); }, 0.045);
        const r = Math.sqrt(Math.abs(p.c)); roots.forEach((b, i) => { const s = i ? 1 : -1; b.position.set(p.c <= 0 ? s * r * S : 0, Y + 0.02, p.c > 0 ? s * r * S : 0); b.visible = p.c <= 0 || r <= X * w; });
      },
      readout(p) {
        const r = Math.sqrt(Math.abs(p.c)).toFixed(2), eq = `x² ${p.c < 0 ? '−' : '+'} ${Math.abs(p.c).toFixed(2)} = 0`;
        if (p.c <= 0) return `<b>${eq}</b><br>Solved at x = ±${r}. Push c above zero and watch them leave the line.`;
        return p.open < 0.35 ? `<b>${eq}</b><br>The gold curve never touches the ground: no solutions… along this line.` : `<b>${eq}</b><br>Touches down at x = ±${r}<i>i</i>. The solutions were there, off to the side.`;
      },
      inset(g, p) {
        pen.line(g, [[10, 130], [190, 130]], C.faint); pen.line(g, [[100, 10], [100, 180]], C.faint); const pts = [];
        for (let x = -2; x <= 2; x += 0.05) { const y = 130 - (x * x + p.c) * 32; if (y > 8) pts.push([100 + x * 44, y]); } pen.line(g, pts, C.gold, 3);
        if (p.c <= 0) for (const s of [-1, 1]) pen.dot(g, 100 + s * Math.sqrt(-p.c) * 44, 130, 6, C.coral); pen.text(g, p.c > 0 ? 'school graph: no roots' : 'school graph', 100, 192, C.dim, 12);
      },
    };
  },
};

export const generalise = {
  camera: [3.4, 2.6, 5.6],
  play: { key: 'dim', seconds: 12 },
  controls: [
    { key: 'mode', label: 'generalise', type: 'choice', value: 'ladder', options: { ladder: 'Add dimensions', dial: 'Add a dial' } },
    { key: 'dim', label: 'dimensions', min: 0, max: 4, step: 0.01, value: 3, fmt: (v) => v.toFixed(2), when: (p) => p.mode === 'ladder' },
    { key: 'p', label: 'power p', min: 0.6, max: 12, step: 0.1, value: 2, fmt: (v) => v.toFixed(1), when: (p) => p.mode === 'dial' },
  ],
  build({ group }) {
    const edges = new THREE.InstancedMesh(new THREE.CylinderGeometry(1, 1, 1, 10), mat('#ffffff'), 32), pts = new Swarm(new THREE.SphereGeometry(0.1, 16, 12), 16); edges.frustumCulled = false;
    const skin = new Sheet(128, 80, { colors: true }); group.add(edges, pts, skin);
    const E = []; for (let a = 0; a < 16; a++) for (let b = 0; b < 4; b++) if (!(a & (1 << b))) E.push([a, a | (1 << b), b]);
    E.forEach(([, , b], i) => edges.setColorAt(i, col([C.violet, C.teal, C.gold, C.coral][b])));
    const o = new THREE.Object3D(), up = V(0, 1, 0), P = Array.from({ length: 16 }, () => V());
    return {
      update(p, t, dirty) {
        const L = p.mode === 'ladder'; edges.visible = pts.visible = L; skin.visible = !L; group.rotation.y = t * 0.15;
        if (L) {
          const e = [0, 1, 2, 3].map((i) => clamp(p.dim - i)), a = t * 0.45 * e[3];
          P.forEach((v, k) => { let [x, y, z, w] = e.map((s, i) => ((k >> i) & 1 ? 1 : -1) * s); [x, w] = [x * Math.cos(a) - w * Math.sin(a), x * Math.sin(a) + w * Math.cos(a)]; const s = (3.6 / (3 - w)) * lerp(1.15, 0.72, e[3]); v.set(x * s, y * s, z * s); pts.put(k, v, 1, C.ink); });
          E.forEach(([i, j, b], k) => { const d = V().subVectors(P[j], P[i]), l = d.length(); o.position.addVectors(P[i], P[j]).multiplyScalar(0.5); o.quaternion.setFromUnitVectors(up, l > 1e-6 ? d.normalize() : up); const r = e[b] > 0.001 ? 0.045 : 1e-6; o.scale.set(r, Math.max(l, 1e-6), r); o.updateMatrix(); edges.setMatrixAt(k, o.matrix); }); edges.instanceMatrix.needsUpdate = true;
        } else if (dirty) skin.shape((u, v, q) => { const a = u * TAU, b = v * Math.PI; q.set(Math.sin(b) * Math.cos(a), Math.cos(b), Math.sin(b) * Math.sin(a)); const n = Math.pow(Math.abs(q.x) ** p.p + Math.abs(q.y) ** p.p + Math.abs(q.z) ** p.p, 1 / p.p); return q.multiplyScalar(1.9 / n); }, (u, v, c, q) => c.copy(hue(0.68 + 0.12 * q.length() / 1.9 + (Math.floor(u * 16) + Math.floor(v * 10)) % 2 * 0.03, 0.65, 0.6)));
      },
      live: true,
      readout(p) {
        if (p.mode === 'dial') return `<b>|x|<sup>p</sup> + |y|<sup>p</sup> + |z|<sup>p</sup> = 1</b><br>` + (Math.abs(p.p - 1) < 0.06 ? 'p = 1: an <b>octahedron</b>.' : Math.abs(p.p - 2) < 0.06 ? 'p = 2: the ordinary <b>sphere</b>.' : p.p > 9 ? 'Large p: practically a <b>cube</b>.' : p.p < 1 ? 'Below 1 the sides cave in.' : 'One of the infinitely many in-betweens. Try 1, 2 and 12.');
        const n = Math.round(p.dim), nm = ['a point', 'a line', 'a square', 'a cube', 'a tesseract'][n];
        return Math.abs(p.dim - n) < 0.03 ? `<b>${n} dimension${n === 1 ? '' : 's'}: ${nm}.</b><br>${2 ** n} corner${n ? 's' : ''}, ${n ? n * 2 ** (n - 1) : 0} edge${n === 1 ? '' : 's'}. Same recipe every time.` : 'Copy it, drag the copy a new way, join the corners.';
      },
      inset(g, p) {
        if (p.mode === 'dial') { pen.line(g, [[10, 100], [190, 100]], C.faint); pen.line(g, [[100, 10], [100, 190]], C.faint); for (const [q, c, w] of [[1, C.faint, 2], [2, C.faint, 2], [p.p, C.gold, 3.5]]) { const pts = []; for (let i = 0; i <= 200; i++) { const a = (i / 200) * TAU, x = Math.cos(a), y = Math.sin(a), n = Math.pow(Math.abs(x) ** q + Math.abs(y) ** q, 1 / q); pts.push([100 + (x / n) * 72, 100 - (y / n) * 72]); } pen.line(g, pts, c, w); } return; }
        const n = Math.round(p.dim); pen.text(g, 'dim', 40, 24, C.dim); pen.text(g, 'corners', 98, 24, C.dim); pen.text(g, 'edges', 162, 24, C.dim);
        for (let i = 0; i < 5; i++) { const y = 54 + i * 30, c = i === n ? C.gold : C.dim; pen.text(g, i, 40, y, c, 18); pen.text(g, 2 ** i, 98, y, c, 18); pen.text(g, i ? i * 2 ** (i - 1) : 0, 162, y, c, 18); }
      },
    };
  },
};

/** The rotation "spin about the vertical, then tilt", as the algebra side sees it: w -> (a w + b) / (-b* w + a*). */
export function mobius(tilt, spin) { const c = Math.cos(tilt / 2), s = Math.sin(tilt / 2), h = spin / 2; return { a: [c * Math.cos(h), -c * Math.sin(h)], b: [s * Math.sin(h), -s * Math.cos(h)] }; }
export function applyMobius({ a, b }, [x, y]) { const nx = a[0] * x - a[1] * y + b[0], ny = a[0] * y + a[1] * x + b[1], dx = -(b[0] * x + b[1] * y) + a[0], dy = -(b[0] * y - b[1] * x) - a[1], m = dx * dx + dy * dy; return [(nx * dx + ny * dy) / m, (ny * dx - nx * dy) / m]; }
export const bridge = {
  camera: [4.8, 3.6, 7],
  play: { key: 'tilt', seconds: 10 },
  controls: [
    { key: 'tilt', label: 'tilt the ball', min: 0, max: 180, step: 0.5, value: 0, fmt: (v) => Math.round(v) + '°' },
    { key: 'spin', label: 'spin the ball', min: 0, max: 360, step: 1, value: 0, fmt: (v) => v + '°' },
  ],
  build({ group }) {
    const S = 1.15, Y0 = -1.9, inv = { value: new THREE.Matrix3() };
    const pattern = `vec3 paint(vec3 d){ float la=asin(clamp(d.y,-1.,1.))/3.14159265*180., lo=atan(d.z,d.x)/3.14159265*180.;
      float ck=mod(floor(la/15.)+floor(lo/30.),2.); float h=lo/360.+.72; vec3 k=clamp(abs(mod(h*6.+vec3(0.,4.,2.),6.)-3.)-1.,0.,1.);
      vec3 c=mix(vec3(.9),k,.62); return mix(c*.85,c*.42,ck); }`;
    const sh = (vs, body) => new THREE.ShaderMaterial({ uniforms: { inv }, side: THREE.DoubleSide, transparent: true, vertexShader: vs, fragmentShader: `uniform mat3 inv; varying vec3 q; ${pattern}\n void main(){ ${body} \n #include <colorspace_fragment>\n }` });
    const sphere = new THREE.Mesh(new THREE.SphereGeometry(S, 64, 48), sh('varying vec3 q; void main(){ q=normalize(position); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }', 'gl_FragColor=vec4(paint(inv*normalize(q)),.93);'));
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(14, 14).rotateX(-Math.PI / 2), sh('varying vec3 q; void main(){ q=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      `vec2 w=q.xz/${(2 * S).toFixed(3)}; float r=dot(w,w); vec3 d=vec3(2.*w.x,r-1.,2.*w.y)/(r+1.); gl_FragColor=vec4(paint(inv*d)*.8, 1.-smoothstep(4.5,7.,length(q.xz)));`));
    sphere.position.y = Y0 + S; plane.position.y = Y0; const light = ball(0.1, '#ffffff', { emissiveIntensity: 1 }); light.position.y = Y0 + 2 * S;
    const D = [], k = [C.gold, C.coral, C.teal, C.violet, C.green, C.pink]; for (let i = 0; i < 6; i++) D.push(V(Math.cos((i / 6) * TAU) * 0.866, -0.5, Math.sin((i / 6) * TAU) * 0.866));
    const on = D.map((_, i) => ball(0.07, k[i])), below = D.map((_, i) => ball(0.1, k[i])), rays = new Threads(6, { opacity: 0.9 }); group.add(plane, sphere, light, ...on, ...below, rays);
    const R = new THREE.Matrix4(), R2 = new THREE.Matrix4(), start = D.map((d) => [d.x / (1 - d.y), d.z / (1 - d.y)]);
    const rad = (p) => [(p.tilt * Math.PI) / 180, (p.spin * Math.PI) / 180];
    return {
      update(p, t, dirty) {
        if (!dirty) return; const [ti, sp] = rad(p); R.makeRotationX(ti).multiply(R2.makeRotationY(sp)); inv.value.setFromMatrix4(R).transpose();
        D.forEach((d, i) => { const q = d.clone().applyMatrix4(R), s = 1 / Math.max(1 - q.y, 1e-3), far = Math.hypot(q.x, q.z) * s * 2 * S > 7; on[i].position.set(q.x * S, Y0 + S + q.y * S, q.z * S); below[i].position.set(q.x * s * 2 * S, Y0 + 0.03, q.z * s * 2 * S); below[i].visible = !far; rays.set(i, light.position, far ? on[i].position : below[i].position, col('#ffffff'), col(k[i])); }); rays.done();
      },
      readout(p) {
        const { a, b } = mobius(...rad(p)), f = ([x, y]) => `${x.toFixed(2)}${y < 0 ? '−' : '+'}${Math.abs(y).toFixed(2)}i`;
        return `<b>Ball:</b> turn it ${Math.round(p.tilt)}° and ${p.spin}°.<br><b>Floor:</b> w → (a·w + b) / (−b̄·w + ā), with a = ${f(a)}, b = ${f(b)}.<br>Two descriptions of one move.`;
      },
      inset(g, p) {
        pen.line(g, [[8, 100], [192, 100]], C.faint); pen.line(g, [[100, 8], [100, 180]], C.faint); pen.ring(g, 100, 100, 30, C.faint); const m = mobius(...rad(p));
        start.forEach((w, i) => { const [x, y] = applyMobius(m, w); pen.ring(g, 100 + w[0] * 30, 100 + w[1] * 30, 4, k[i]); const X = 100 + x * 30, Yy = 100 + y * 30; if (X > 0 && X < 200 && Yy > 0 && Yy < 182) pen.dot(g, X, Yy, 6, k[i]); });
        pen.text(g, 'from the formula alone', 100, 191, C.dim, 12);
      },
    };
  },
};

export const glue = {
  camera: [4.4, 3.2, 6.8],
  play: { key: 'g', seconds: 7 },
  controls: [
    { key: 'g', label: 'bring them together', min: 0, max: 1, step: 0.005, value: 0 },
    { key: 'bad', label: 'disagreement', min: 0, max: 1, step: 0.01, value: 0, fmt: (v) => Math.round(v * 100) + '%' },
  ],
  build({ group }) {
    const F = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]].map((n) => { const N = V(...n), U = Math.abs(n[1]) ? V(1, 0, 0) : V(0, 1, 0); return [N, U, V().crossVectors(N, U)]; });
    const shift = [0, 0.33, -0.28, 0.45, -0.4, 0.2], B = 1.13, g = { value: 0 }, bad = { value: 0 };
    // Each patch paints itself from one shared function of position, plus its own private error.
    F.forEach(([n, u, w], i) => {
      const m = new THREE.ShaderMaterial({
        side: THREE.DoubleSide, uniforms: { g, bad, n: { value: n }, u: { value: u }, w: { value: w }, i: { value: i }, off: { value: shift[i] } },
        vertexShader: `uniform vec3 n,u,w; uniform float g,i; varying vec2 ab;
          void main(){ ab=position.xy*${(2 * B).toFixed(3)}; vec3 d=normalize(n+u*tan(ab.x*.7853982)+w*tan(ab.y*.7853982));
          vec3 p=mix(n*2.35+(u*ab.x+w*ab.y)*.95, d*(1.95+.012*i), g); gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.); }`,
        fragmentShader: `uniform vec3 n,u,w; uniform float bad,off; varying vec2 ab;
          vec3 hue(float h){ return clamp(abs(mod(h*6.+vec3(0.,4.,2.),6.)-3.)-1.,0.,1.); }
          void main(){ vec3 d=normalize(n+u*tan(ab.x*.7853982)+w*tan(ab.y*.7853982));
          float h=.5+.24*sin(3.2*d.x+1.5*d.y)+.24*cos(3.6*d.z-2.*d.y)+bad*off;
          vec3 c=mix(vec3(.82),hue(.44+.32*h),.62)*(.72+.22*d.y+.12*d.z);
          float k=h*9., line=abs(fract(k-.5)-.5)/fwidth(k); c=mix(vec3(.05,.03,.09),c,smoothstep(.8,2.,line));
          float e=max(abs(ab.x),abs(ab.y)); if(e>${(2 - B).toFixed(3)}) c=mix(c,bad>.04?vec3(1.,.2,.14):vec3(.38,.74,.18),.42);
          gl_FragColor=vec4(c,1.);
          #include <colorspace_fragment>
          }`,
      });
      const patch = new THREE.Mesh(new THREE.PlaneGeometry(1, 1, 36, 36), m); patch.frustumCulled = false; group.add(patch);
    });
    return {
      update(p, t) { group.rotation.y = t * 0.1; g.value = smooth(p.g); bad.value = p.bad; },
      live: true,
      readout(p) {
        return p.g < 0.9 ? 'Six flat maps. The coloured borders are where neighbours overlap.' : p.bad <= 0.04 ? '<b>Glued.</b> Every overlap agrees, so six local maps make one global thing, and only one.' : '<b>Won’t glue.</b> Each patch is fine by itself, but the contour lines break at the seams.';
      },
      inset(g, p) {
        const f = (x) => 95 - 42 * Math.sin(x / 26), bad = p.bad * 46, gap = (1 - smooth(p.g)) * 26, L = [], R = []; g.fillStyle = p.bad > 0.04 ? 'rgba(255,122,107,.22)' : 'rgba(165,224,117,.2)'; g.fillRect(80 - gap / 2, 16, 40 + gap, 150);
        for (let x = 12; x <= 120; x += 2) L.push([x - gap / 2, f(x)]); for (let x = 80; x <= 188; x += 2) R.push([x + gap / 2, f(x) - bad]); pen.line(g, L, C.violet, 6); pen.line(g, R, C.gold, 3); pen.text(g, p.bad > 0.04 ? 'overlap disagrees' : 'overlap agrees', 100, 188, C.dim, 12);
      },
    };
  },
};

/** The map: every move as a star, joined to the moves it borrows from. */
export const map = {
  camera: [0, 1.2, 9.2],
  controls: [],
  build({ group, moves, go }) {
    const n = moves.length, at = {}, picks = [];
    moves.forEach((m, i) => {
      const y = 1 - (2 * (i + 0.5)) / n, r = Math.sqrt(1 - y * y), a = i * 2.39996; at[m.id] = V(r * Math.cos(a) * 3, y * 2.5, r * Math.sin(a) * 3);
      const star = ball(0.15, PALETTE[{ values: 1, paths: 2, structures: 0 }[m.kind]], { emissiveIntensity: 0.6 }), hit = new THREE.Mesh(new THREE.SphereGeometry(0.5, 8, 6), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false })), l = label(m.short, { size: 0.3 });
      star.position.copy(at[m.id]); hit.position.copy(at[m.id]); l.position.copy(at[m.id]).add(V(0, -0.38, 0)); hit.userData.id = m.id; picks.push(hit); group.add(star, hit, l);
    });
    const E = moves.flatMap((m) => m.near.map((k) => [m.id, k])), lines = new Threads(E.length, { opacity: 0.6 }); E.forEach(([a, b], i) => lines.set(i, at[a], at[b], col(C.violet), col(C.teal))); lines.done(); group.add(lines);
    const N = 500, s = new Float32Array(N * 3); for (let i = 0; i < N; i++) V().randomDirection().multiplyScalar(14 + Math.random() * 16).toArray(s, i * 3);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(s, 3)); group.add(new THREE.Points(g, new THREE.PointsMaterial({ color: C.dim, size: 0.09 })));
    return { live: true, picks, pick: (o) => go(o.userData.id), update(p, t) { group.rotation.y = t * 0.09; } };
  },
};
