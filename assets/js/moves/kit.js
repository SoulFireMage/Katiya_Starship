// Shared drawing kit for the Math Moves scenes.
import * as THREE from '../vendor/three/three.module.js';
export { THREE };

export const C = {
  bg: '#17121f', ink: '#f3ecff', dim: '#8d80a6', faint: '#3b3150',
  violet: '#b98cff', gold: '#ffd166', teal: '#4fd6c4', coral: '#ff7a6b',
  blue: '#6db3ff', green: '#a5e075', pink: '#ff9ed2',
};
export const PALETTE = [C.violet, C.gold, C.teal, C.coral, C.blue, C.green, C.pink];

export const TAU = Math.PI * 2;
export const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const smooth = (t) => { t = clamp(t); return t * t * (3 - 2 * t); };
export const stage = (t, a, b) => smooth((t - a) / (b - a));
export const gcd = (a, b) => { while (b) [a, b] = [b, a % b]; return Math.abs(a); };
export const mod = (a, n) => ((a % n) + n) % n;
export const col = (c) => new THREE.Color(c);
export const hue = (h, s = 0.75, l = 0.66) => new THREE.Color().setHSL(mod(h, 1), s, l);
export function primeFactors(n) {
  const out = [];
  for (let p = 2; p * p <= n; p++) while (n % p === 0) { out.push(p); n /= p; }
  if (n > 1) out.push(n);
  return out;
}

export function mat(color = C.violet, o = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.42, metalness: 0.05, ...o });
}
export const glass = (color, opacity = 0.14, o = {}) =>
  mat(color, { transparent: true, opacity, depthWrite: false, side: THREE.DoubleSide, ...o });

/** A tube through a list of points that can be reshaped every frame. */
export class Tube extends THREE.Mesh {
  constructor(count, { color = C.violet, sides = 10, colors = false, ...m } = {}) {
    const g = new THREE.BufferGeometry();
    const n = count * sides;
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    g.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    if (colors) g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    const idx = [];
    for (let i = 0; i < count - 1; i++) for (let j = 0; j < sides; j++) {
      const a = i * sides + j, b = i * sides + ((j + 1) % sides), c = a + sides, d = b + sides;
      idx.push(a, b, c, b, d, c);
    }
    g.setIndex(idx);
    super(g, mat(colors ? '#ffffff' : color, { vertexColors: colors, ...m }));
    this.count = count; this.sides = sides; this.frustumCulled = false;
  }
  /** at(i, t, out) writes point i. closed: the last point repeats the first. */
  shape(at, radius = 0.06, colorAt = null) {
    const { count: N, sides: S } = this, g = this.geometry;
    const p = g.attributes.position.array, q = g.attributes.normal.array, k = g.attributes.color?.array;
    const pts = (this._pts ??= Array.from({ length: N }, () => V()));
    for (let i = 0; i < N; i++) at(i, i / (N - 1), pts[i]);
    const closed = pts[0].distanceToSquared(pts[N - 1]) < 1e-8;
    const T = V(), U = V(), W = V(), c = new THREE.Color();
    for (let i = 0; i < N; i++) {
      const a = i > 0 ? pts[i - 1] : closed ? pts[N - 2] : pts[0];
      const b = i < N - 1 ? pts[i + 1] : closed ? pts[1] : pts[N - 1];
      T.subVectors(b, a); if (T.lengthSq() < 1e-14) T.set(1, 0, 0); T.normalize();
      if (i === 0) { U.set(0, 0, 1); if (Math.abs(T.z) > 0.9) U.set(0, 1, 0); }
      U.addScaledVector(T, -U.dot(T));
      if (U.lengthSq() < 1e-8) U.set(T.y, T.z, -T.x).addScaledVector(T, -U.dot(T));
      U.normalize(); W.crossVectors(T, U);
      const r = typeof radius === 'function' ? radius(i / (N - 1)) : radius;
      if (k) colorAt(i / (N - 1), c, i);
      for (let j = 0; j < S; j++) {
        const an = (j / S) * TAU, cs = Math.cos(an), sn = Math.sin(an), o = (i * S + j) * 3;
        const nx = U.x * cs + W.x * sn, ny = U.y * cs + W.y * sn, nz = U.z * cs + W.z * sn;
        q[o] = nx; q[o + 1] = ny; q[o + 2] = nz;
        p[o] = pts[i].x + nx * r; p[o + 1] = pts[i].y + ny * r; p[o + 2] = pts[i].z + nz * r;
        if (k) { k[o] = c.r; k[o + 1] = c.g; k[o + 2] = c.b; }
      }
    }
    g.attributes.position.needsUpdate = g.attributes.normal.needsUpdate = true;
    if (k) g.attributes.color.needsUpdate = true;
    return this;
  }
}

/** Graph-paper texture, so you can see a surface stretch. */
export function gridTexture(base = '#6d4bb0', line = '#d9c5ff', cells = 8, alt = null) {
  const s = 512, c = document.createElement('canvas'); c.width = c.height = s;
  const g = c.getContext('2d'), w = s / cells;
  for (let i = 0; i < cells; i++) for (let j = 0; j < cells; j++) {
    g.fillStyle = alt && (i + j) % 2 ? alt : base; g.fillRect(i * w, j * w, w + 1, w + 1);
  }
  g.strokeStyle = line; g.lineWidth = 5;
  for (let i = 0; i <= cells; i++) { g.beginPath(); g.moveTo(i * w, 0); g.lineTo(i * w, s); g.moveTo(0, i * w); g.lineTo(s, i * w); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  t.wrapS = t.wrapT = THREE.RepeatWrapping; return t;
}

/** A rubber sheet: at(u, v, out) with u, v in 0..1. */
export class Sheet extends THREE.Mesh {
  constructor(nu, nv, { colors = false, ...m } = {}) {
    const g = new THREE.PlaneGeometry(1, 1, nu, nv);
    if (colors) g.setAttribute('color', new THREE.BufferAttribute(new Float32Array((nu + 1) * (nv + 1) * 3), 3));
    super(g, mat('#ffffff', { side: THREE.DoubleSide, vertexColors: colors, ...m }));
    this.nu = nu; this.nv = nv; this.frustumCulled = false;
  }
  shape(at, colorAt = null) {
    const { nu, nv, geometry: g } = this, p = g.attributes.position.array, k = g.attributes.color?.array;
    const o = V(), c = new THREE.Color();
    for (let j = 0, i = 0; j <= nv; j++) for (let a = 0; a <= nu; a++, i += 3) {
      const u = a / nu, v = j / nv;
      at(u, v, o); p[i] = o.x; p[i + 1] = o.y; p[i + 2] = o.z;
      if (k) { colorAt(u, v, c, o); k[i] = c.r; k[i + 1] = c.g; k[i + 2] = c.b; }
    }
    g.attributes.position.needsUpdate = true; if (k) g.attributes.color.needsUpdate = true;
    g.computeVertexNormals(); return this;
  }
}

/** Many copies of one shape. put(i, position, scale, color) */
export class Swarm extends THREE.InstancedMesh {
  constructor(geometry, n, m = {}) {
    super(geometry, mat('#ffffff', m), n);
    this.frustumCulled = false; this._o = new THREE.Object3D(); this._c = new THREE.Color();
    for (let i = 0; i < n; i++) { this.put(i, V(), 0, '#ffffff'); }
  }
  put(i, pos, scale = 1, color) {
    this._o.position.copy(pos); this._o.scale.setScalar(Math.max(scale, 1e-6)); this._o.updateMatrix();
    this.setMatrixAt(i, this._o.matrix); this.instanceMatrix.needsUpdate = true;
    if (color !== undefined) { this.setColorAt(i, this._c.set(color)); this.instanceColor.needsUpdate = true; }
  }
}
export const ball = (r = 0.1, color = C.gold, o = {}) =>
  new THREE.Mesh(new THREE.SphereGeometry(r, 24, 16), mat(color, { emissive: color, emissiveIntensity: 0.25, ...o }));

/** Thin line segments; set(i, a, b, colorA, colorB) */
export class Threads extends THREE.LineSegments {
  constructor(n, o = {}) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 6), 3));
    g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(n * 6), 3));
    super(g, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.85, ...o }));
    this.frustumCulled = false; this.n = n;
  }
  set(i, a, b, ca, cb = ca) {
    const p = this.geometry.attributes.position.array, c = this.geometry.attributes.color.array, o = i * 6;
    a.toArray(p, o); b.toArray(p, o + 3); ca.toArray(c, o); cb.toArray(c, o + 3);
  }
  done(used = this.n) {
    this.geometry.setDrawRange(0, used * 2);
    this.geometry.attributes.position.needsUpdate = this.geometry.attributes.color.needsUpdate = true;
  }
}

export function label(text, { size = 0.32, color = C.ink } = {}) {
  const c = document.createElement('canvas'), g = c.getContext('2d'), px = 56;
  const font = `italic ${px}px "Latin Modern Roman", Georgia, serif`;
  g.font = font; c.width = Math.ceil(g.measureText(text).width) + 24; c.height = px * 1.5;
  g.font = font; g.textBaseline = 'middle'; g.lineJoin = 'round';
  g.strokeStyle = C.bg; g.lineWidth = 10; g.strokeText(text, 12, c.height / 2);
  g.fillStyle = color; g.fillText(text, 12, c.height / 2);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthTest: false }));
  s.scale.set((size * c.width) / c.height * 1.5, size * 1.5, 1); s.renderOrder = 10; return s;
}

export function floor(size = 7, y = -2.4, divisions = 14) {
  const g = new THREE.GridHelper(size, divisions, C.faint, C.faint); g.position.y = y;
  g.material.transparent = true; g.material.opacity = 0.55; return g;
}

// ---- 2D inset helpers. Insets are drawn in a 200 x 200 box.
export const pen = {
  line(g, pts, color = C.violet, w = 2) {
    g.strokeStyle = color; g.lineWidth = w; g.lineJoin = g.lineCap = 'round'; g.beginPath();
    pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke();
  },
  dot(g, x, y, r = 3, color = C.gold) { g.fillStyle = color; g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill(); },
  ring(g, x, y, r, color = C.dim, w = 1.5) { g.strokeStyle = color; g.lineWidth = w; g.beginPath(); g.arc(x, y, r, 0, TAU); g.stroke(); },
  text(g, s, x, y, color = C.ink, size = 13, align = 'center') {
    if (size < 16) size *= 1.4; // the 200-unit box is shown at about 136px
    g.fillStyle = color; g.font = `${size}px "Latin Modern Roman", Georgia, serif`; g.textAlign = align; g.textBaseline = 'middle'; g.fillText(s, x, y);
  },
};
