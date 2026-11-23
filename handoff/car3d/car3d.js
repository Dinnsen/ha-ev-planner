/* EV Planner – a car in 3D (prototype). The car is made from the same measures that draw the cars in the house's
   picture (BODIES: length, width, wheels and a side profile [u from the front, height, inset from the side]); it is
   ray-marched as a smooth clay shape in WebGL2, lit like the clay pictures, on a transparent ground with its own soft
   shadow. Drag to turn it, pinch (or the wheel) to zoom, double-tap to start again. */

export const BODIES = {
  mini: { L: 4.42, Wd: 1.8, wheels: [0.8, 3.53], r: 0.335, cs: 7, rs: 10, re: 11, ce: 14, pillars: [0.52], pts: [[0.1, 0.3, 0.14], [0.02, 0.42, 0.17], [0, 0.55, 0.17], [0.05, 0.66, 0.14], [0.2, 0.75, 0.09], [0.5, 0.82, 0.05], [0.85, 0.87, 0.04], [1.1, 0.9, 0.07], [1.45, 1.1, 0.14], [1.8, 1.3, 0.2], [2.1, 1.41, 0.24], [3.35, 1.43, 0.25], [3.75, 1.36, 0.23], [4.1, 1.16, 0.18], [4.28, 0.98, 0.13], [4.38, 0.94, 0.12], [4.42, 0.8, 0.14], [4.41, 0.55, 0.15], [4.36, 0.4, 0.15], [4.25, 0.3, 0.13]] },
  sedan: { L: 4.72, Wd: 1.85, wheels: [0.97, 3.85], r: 0.345, cs: 7, rs: 10, re: 11, ce: 14, pillars: [0.48], glassRoof: true, pts: [[0.1, 0.28, 0.14], [0.02, 0.4, 0.17], [0, 0.5, 0.18], [0.06, 0.6, 0.15], [0.25, 0.69, 0.1], [0.6, 0.76, 0.06], [1.0, 0.82, 0.05], [1.25, 0.86, 0.07], [1.65, 1.08, 0.14], [2.05, 1.32, 0.21], [2.4, 1.42, 0.24], [3.05, 1.44, 0.25], [3.55, 1.35, 0.23], [3.95, 1.18, 0.19], [4.25, 1.03, 0.14], [4.55, 0.98, 0.1], [4.7, 0.94, 0.13], [4.72, 0.78, 0.15], [4.7, 0.52, 0.16], [4.62, 0.3, 0.14]] },
  suv: { L: 4.68, Wd: 1.84, wheels: [0.98, 3.82], r: 0.37, cs: 7, rs: 10, re: 11, ce: 14, pillars: [0.4, 0.76], cladding: true, rails: true, pts: [[0.08, 0.36, 0.12], [0.02, 0.5, 0.14], [0, 0.68, 0.14], [0.04, 0.84, 0.12], [0.22, 0.96, 0.08], [0.6, 1.02, 0.05], [0.95, 1.06, 0.05], [1.15, 1.08, 0.07], [1.45, 1.32, 0.13], [1.75, 1.58, 0.18], [2.0, 1.66, 0.2], [4.3, 1.68, 0.2], [4.48, 1.62, 0.18], [4.58, 1.45, 0.15], [4.62, 1.22, 0.11], [4.66, 1.12, 0.09], [4.68, 0.95, 0.11], [4.68, 0.62, 0.12], [4.66, 0.45, 0.12], [4.58, 0.36, 0.11]] },
  estate: { L: 4.93, Wd: 1.9, wheels: [1.0, 3.95], r: 0.35, cs: 7, rs: 10, re: 11, ce: 14, pillars: [0.4, 0.78], rails: true, pts: [[0.1, 0.29, 0.14], [0.02, 0.42, 0.17], [0, 0.53, 0.18], [0.06, 0.63, 0.15], [0.25, 0.72, 0.1], [0.62, 0.79, 0.06], [1.05, 0.85, 0.05], [1.3, 0.88, 0.07], [1.7, 1.1, 0.14], [2.1, 1.34, 0.21], [2.45, 1.44, 0.24], [4.25, 1.44, 0.24], [4.55, 1.36, 0.22], [4.78, 1.18, 0.18], [4.88, 1.02, 0.13], [4.92, 0.96, 0.11], [4.93, 0.82, 0.14], [4.92, 0.55, 0.15], [4.88, 0.4, 0.15], [4.8, 0.29, 0.13]] },
  van: { L: 4.71, Wd: 1.98, wheels: [0.88, 3.88], r: 0.385, cs: 7, rs: 10, re: 11, ce: 14, pillars: [0.3, 0.6, 0.86], pts: [[0.06, 0.4, 0.12], [0.01, 0.55, 0.14], [0, 0.75, 0.14], [0.03, 0.95, 0.12], [0.15, 1.07, 0.08], [0.35, 1.12, 0.05], [0.5, 1.14, 0.05], [0.6, 1.16, 0.07], [0.8, 1.42, 0.11], [1.05, 1.76, 0.15], [1.3, 1.9, 0.17], [4.45, 1.94, 0.17], [4.6, 1.88, 0.16], [4.67, 1.7, 0.14], [4.7, 1.45, 0.1], [4.71, 1.25, 0.09], [4.71, 1.0, 0.1], [4.71, 0.65, 0.11], [4.68, 0.48, 0.12], [4.6, 0.4, 0.12]] },
};

export const PAINT = { white: [0.93, 0.93, 0.92], black: [0.085, 0.088, 0.096] };

const N = 80; // the profile's points once smoothed

const VS = `#version 300 es
in vec2 aPos;
void main() { gl_Position = vec4(aPos, 0.0, 1.0); }`;

const FS = `#version 300 es
precision highp float;
out vec4 outColor;
uniform vec2 uRes;
uniform vec3 uEye, uFwd, uRight, uUp;
uniform float uFocal;
uniform vec2 uP[${N}];
uniform float uL, uW, uR, uTop;
uniform vec2 uWheels;
uniform vec4 uGlassA;   // u at the windscreen's foot, belt there, u at the rear glass's foot, belt there
uniform vec3 uRoofU;    // the roof from, to, and the glass roof (1) or not
uniform vec3 uPillars;  // where the pillars stand along the side windows (0: none)
uniform vec3 uPaint;
uniform vec4 uInset;    // low body, high body, belt height, roof height
uniform vec2 uLamps;    // the height of the front light strip and of the rear one
uniform float uClad;

const float R = 0.075;

float sdPoly(vec2 p) {
  vec2 v0 = uP[0];
  float d = dot(p - v0, p - v0);
  float s = 1.0;
  vec2 vj = uP[${N - 1}];
  for (int i = 0; i < ${N}; i++) {
    vec2 vi = uP[i];
    vec2 e = vj - vi, w = p - vi;
    vec2 b = w - e * clamp(dot(w, e) / dot(e, e), 0.0, 1.0);
    d = min(d, dot(b, b));
    bvec3 c = bvec3(p.y >= vi.y, p.y < vj.y, e.x * w.y > e.y * w.x);
    if (all(c) || all(not(c))) s = -s;
    vj = vi;
  }
  return s * sqrt(d);
}

// Half the body's width at a height and a place along it: narrower to the roof, rounded at the ends seen from above.
float halfW(vec2 q) {
  float k = smoothstep(uInset.z - 0.05, uInset.w, q.y);
  float hw = uW * 0.5 - mix(uInset.x, uInset.y, k);
  // the corners seen from above: a gentle curve whose slope stays small, so the distance stays honest
  float rp = 0.75, e = min(q.x, uL - q.x);
  float k2 = clamp(1.0 - e / rp, 0.0, 1.0);
  return hw - 0.3 * k2 * k2;
}

float sdBody(vec3 p, out float d2) {
  vec2 q = p.xy;
  d2 = sdPoly(q);
  float hw = halfW(q);
  vec2 w = vec2(d2 + R, abs(p.z) - hw + R);
  float d = min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - R;
  // the wheel arches
  for (int i = 0; i < 2; i++) {
    vec2 c = vec2(uWheels[i], uR);
    float a = max(length(q - c) - (uR + 0.06), (uW * 0.5 - 0.34) - abs(p.z));
    d = max(d, -a);
  }
  return d;
}

float sdWheel(vec3 p) {
  float zc = uW * 0.5 - uInset.x - 0.1;
  float best = 1e9;
  for (int i = 0; i < 2; i++) {
    vec3 c = vec3(uWheels[i], uR, zc * sign(p.z));
    vec3 o = p - c;
    vec2 w = vec2(length(o.xy) - uR + 0.05, abs(o.z) - 0.11 + 0.05);
    best = min(best, min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.05);
  }
  return best;
}

float sdMirror(vec3 p) {
  vec3 c = vec3(uGlassA.x + 0.12, uGlassA.y + 0.06, (uW * 0.5 - uInset.x + 0.04) * sign(p.z));
  vec3 o = abs(p - c) - vec3(0.035, 0.03, 0.07);
  return length(max(o, 0.0)) + min(max(o.x, max(o.y, o.z)), 0.0) - 0.025;
}

// The distance to the car, and what is there: 1 the body, 2 a wheel, 3 a mirror.
vec2 map(vec3 p) {
  float d2;
  float b = sdBody(p, d2);
  float w = sdWheel(p);
  float m = sdMirror(p);
  vec2 r = vec2(b, 1.0);
  if (w < r.x) r = vec2(w, 2.0);
  if (m < r.x) r = vec2(m, 3.0);
  return r;
}

vec3 normalAt(vec3 p) {
  const vec2 k = vec2(1.0, -1.0);
  const float h = 0.012;
  return normalize(k.xyy * map(p + k.xyy * h).x + k.yyx * map(p + k.yyx * h).x + k.yxy * map(p + k.yxy * h).x + k.xxx * map(p + k.xxx * h).x);
}

bool box(vec3 ro, vec3 rd, vec3 lo, vec3 hi, out float t0, out float t1) {
  vec3 inv = 1.0 / rd;
  vec3 a = (lo - ro) * inv, b = (hi - ro) * inv;
  vec3 mn = min(a, b), mx = max(a, b);
  t0 = max(max(mn.x, mn.y), mn.z);
  t1 = min(min(mx.x, mx.y), mx.z);
  return t1 > max(t0, 0.0);
}

float shadow(vec3 ro, vec3 rd) {
  float t0, t1;
  vec3 lo = vec3(-0.1, 0.0, -uW * 0.5 - 0.2), hi = vec3(uL + 0.1, uTop + 0.05, uW * 0.5 + 0.2);
  if (!box(ro, rd, lo, hi, t0, t1)) return 1.0;
  float res = 1.0, t = max(t0, 0.02);
  for (int i = 0; i < 40; i++) {
    if (t > t1) break;
    float h = map(ro + rd * t).x;
    res = min(res, 9.0 * h / t);
    if (res < 0.01) break;
    t += clamp(h, 0.02, 0.25);
  }
  return clamp(res, 0.0, 1.0);
}

float occlusion(vec3 p, vec3 n) {
  float o = 0.0, s = 1.0;
  for (int i = 1; i <= 5; i++) {
    float h = 0.03 + 0.09 * float(i);
    o += (h - map(p + n * h).x) * s;
    s *= 0.7;
  }
  return clamp(1.0 - 1.6 * o, 0.0, 1.0);
}

vec3 sky(vec3 r) {
  return mix(vec3(0.78, 0.76, 0.73), vec3(1.0, 0.99, 0.97), smoothstep(-0.15, 0.5, r.y));
}

void main() {
  vec2 uv = (gl_FragCoord.xy - 0.5 * uRes) / min(uRes.x, uRes.y);
  vec3 rd = normalize(uFwd * uFocal + uRight * uv.x + uUp * uv.y);
  // the car's own space: from its front (x = 0) to its rear, the ground at y = 0, its middle at z = 0
  vec3 ro = uEye + vec3(uL * 0.5, 0.0, 0.0);
  vec3 key = normalize(vec3(-0.55, 0.85, 0.5));
  float t0, t1;
  vec3 lo = vec3(-0.12, 0.0, -uW * 0.5 - 0.22), hi = vec3(uL + 0.12, uTop + 0.06, uW * 0.5 + 0.22);
  float t = -1.0;
  vec2 hit = vec2(0.0);
  if (box(ro, rd, lo, hi, t0, t1)) {
    float s = max(t0, 0.0);
    for (int i = 0; i < 120; i++) {
      hit = map(ro + rd * s);
      if (hit.x < 0.0008 * s) { t = s; break; }
      s += hit.x * 0.7;
      if (s > t1) break;
    }
  }
  if (t < 0.0) {
    // the ground: only the car's shadow on it, the page shows through
    float tg = -ro.y / rd.y;
    if (rd.y >= 0.0 || tg < 0.0) { outColor = vec4(0.0); return; }
    vec3 p = ro + rd * tg;
    float sh = shadow(p + vec3(0.0, 0.002, 0.0), key);
    float ao = occlusion(p, vec3(0.0, 1.0, 0.0));
    vec2 c = vec2(p.x - uL * 0.5, p.z);
    float near = exp(-dot(c / vec2(uL * 0.6, uW * 0.8), c / vec2(uL * 0.6, uW * 0.8)));
    float a = (1.0 - sh) * 0.42 + (1.0 - ao) * 0.6 + near * 0.07;
    outColor = vec4(vec3(0.12, 0.1, 0.08) * a, a);
    return;
  }
  vec3 p = ro + rd * t;
  vec3 n = normalAt(p);
  vec3 base = uPaint;
  float gloss = uPaint.r < 0.3 ? 0.6 : 0.35, emit = 0.0;
  vec3 glow = vec3(0.0);
  float d2 = sdPoly(p.xy);
  if (hit.y > 1.5 && hit.y < 2.5) {
    // a wheel: the tyre, and the rim on its outer face with five spokes
    vec2 c = vec2(abs(p.x - uWheels.x) < abs(p.x - uWheels.y) ? uWheels.x : uWheels.y, uR);
    float rr = length(p.xy - c) / uR;
    base = vec3(0.05);
    gloss = 0.05;
    if (rr < 0.66 && abs(n.z) > 0.6) {
      float a = atan(p.y - c.y, p.x - c.x);
      float spoke = smoothstep(0.55, 0.75, cos(a * 5.0));
      base = mix(vec3(0.09, 0.095, 0.1), vec3(0.22, 0.23, 0.24), spoke * step(0.18, rr));
      gloss = 0.4;
    }
  } else if (hit.y > 2.5) {
    base = vec3(0.04);
    gloss = 0.3;
  } else {
    float x = p.x, h = p.y;
    float belt = mix(uGlassA.y, uGlassA.w, clamp((x - uGlassA.x) / (uGlassA.z - uGlassA.x), 0.0, 1.0));
    bool inGreen = x > uGlassA.x - 0.02 && x < uGlassA.z + 0.02 && h > belt + 0.015;
    bool glass = false;
    if (inGreen) {
      bool roof = n.y > 0.8 && x > uRoofU.x - 0.05 && x < uRoofU.y + 0.05;
      bool side = abs(n.z) > 0.55;
      if (side) {
        float span = uGlassA.z - uGlassA.x;
        bool pillar = false;
        for (int i = 0; i < 3; i++) if (uPillars[i] > 0.0 && abs(x - (uGlassA.x + uPillars[i] * span)) < 0.055) pillar = true;
        glass = !pillar && -d2 > 0.06 && h > belt + 0.03;
      } else glass = !roof || uRoofU.z > 0.5;
    }
    if (glass) { base = vec3(0.012, 0.014, 0.018); gloss = uPaint.r < 0.3 ? 0.55 : 0.9; }
    // the light strip at the front, red at the rear, a dark grille, dark cladding low down on an SUV
    if (x < 0.5 && n.x < -0.1 && abs(h - uLamps.x) < 0.02 && abs(p.z) < uW * 0.5 - 0.12) { glow = vec3(1.0, 0.98, 0.94); emit = 1.0; }
    if (x > uL - 0.4 && n.x > 0.55 && abs(h - uLamps.y) < 0.03 && abs(p.z) < uW * 0.5 - 0.2) { glow = vec3(0.75, 0.06, 0.05); emit = 0.85; }
    if (x < 0.3 && n.x < -0.5 && h > 0.3 && h < 0.42 && abs(p.z) < 0.42) { base = vec3(0.06); gloss = 0.15; }
    if (uClad > 0.5 && h < 0.5 && !glass) { base = vec3(0.07); gloss = 0.1; }
  }
  float sh = shadow(p + n * 0.004, key);
  float ao = occlusion(p, n);
  float dif = clamp(dot(n, key), 0.0, 1.0) * sh;
  float hemi = 0.5 + 0.5 * n.y;
  float bounce = clamp(-n.y, 0.0, 1.0);
  vec3 lin = vec3(0.62, 0.62, 0.64) * hemi * ao + vec3(0.78, 0.74, 0.68) * dif + vec3(0.18, 0.16, 0.14) * bounce * ao;
  vec3 col = base * lin;
  vec3 r = reflect(rd, n);
  float fre = 0.04 + 0.96 * pow(1.0 - clamp(dot(n, -rd), 0.0, 1.0), 5.0);
  col += sky(r) * fre * gloss * ao * mix(0.35, 1.0, sh);
  col += vec3(1.0, 0.97, 0.92) * pow(clamp(dot(r, key), 0.0, 1.0), 40.0) * gloss * 0.6 * sh;
  col = mix(col, glow, emit);
  col = pow(col, vec3(1.0 / 2.2));
  outColor = vec4(col, 1.0);
}`;

// The profile smoothed (Chaikin, twice): 20 points become 80, so the car is round, not faceted.
function smooth(pts) {
  let ring = pts.map(([u, h]) => [u, h]);
  for (let k = 0; k < 2; k++) {
    const out = [];
    for (let i = 0; i < ring.length; i++) {
      const a = ring[i], b = ring[(i + 1) % ring.length];
      out.push([a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25], [a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75]);
    }
    ring = out;
  }
  return ring;
}

function compile(gl, type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}

export class Car3D {
  constructor(canvas, { kind = "sedan", paint = "white", onFail = null } = {}) {
    this.canvas = canvas;
    const gl = canvas.getContext("webgl2", { premultipliedAlpha: true, alpha: true, antialias: false });
    if (!gl) { onFail?.(); this.failed = true; return; }
    this.gl = gl;
    const prog = gl.createProgram();
    gl.attachShader(prog, compile(gl, gl.VERTEX_SHADER, VS));
    gl.attachShader(prog, compile(gl, gl.FRAGMENT_SHADER, FS));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
    this.prog = prog;
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "aPos");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.u = new Proxy({}, { get: (c, k) => (c[k] ??= gl.getUniformLocation(prog, k)) });
    this.view = { yaw: -0.78, pitch: 0.5, dist: 9.5 };
    this.home = { ...this.view };
    this.scale = Math.min(1.5, devicePixelRatio || 1);
    this.set(kind, paint);
    this._wire();
    this._ro = new ResizeObserver(() => this.draw());
    this._ro.observe(canvas);
  }

  set(kind, paint) {
    if (this.failed) return;
    const gl = this.gl, B = BODIES[kind] || BODIES.sedan, u = this.u;
    this.kind = kind;
    this.paint = paint;
    gl.uniform2fv(u.uP, new Float32Array(smooth(B.pts).flat()));
    const top = Math.max(...B.pts.map((p) => p[1]));
    const belt = (B.pts[B.cs][1] + B.pts[B.ce][1]) / 2;
    const low = B.pts.filter((p) => p[1] < belt).map((p) => p[2]);
    gl.uniform1f(u.uL, B.L);
    gl.uniform1f(u.uW, B.Wd);
    gl.uniform1f(u.uR, B.r);
    gl.uniform1f(u.uTop, top);
    gl.uniform2f(u.uWheels, B.wheels[0], B.wheels[1]);
    gl.uniform4f(u.uGlassA, B.pts[B.cs][0], B.pts[B.cs][1], B.pts[B.ce][0], B.pts[B.ce][1]);
    gl.uniform3f(u.uRoofU, B.pts[B.rs][0], B.pts[B.re][0], B.glassRoof ? 1 : 0);
    const pl = [...(B.pillars || []), 0, 0, 0].slice(0, 3);
    gl.uniform3f(u.uPillars, pl[0], pl[1], pl[2]);
    gl.uniform3fv(u.uPaint, PAINT[paint] || PAINT.white);
    gl.uniform4f(u.uInset, low.reduce((a, b) => a + b, 0) / low.length, Math.max(...B.pts.map((p) => p[2])), belt, top);
    gl.uniform2f(u.uLamps, (B.pts[3][1] + B.pts[4][1]) / 2, B.pts[15][1] - 0.04);
    gl.uniform1f(u.uClad, B.cladding ? 1 : 0);
    this.top = top;
    this.draw();
  }

  draw() {
    if (this.failed || this._raf) return;
    this._raf = requestAnimationFrame(() => { this._raf = 0; this._paint(); });
  }

  _paint() {
    const gl = this.gl, cv = this.canvas, u = this.u;
    const s = this.moving || this._spinFrame ? Math.min(1, this.scale) : this.scale;
    const w = Math.max(1, Math.round(cv.clientWidth * s)), h = Math.max(1, Math.round(cv.clientHeight * s));
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    gl.viewport(0, 0, w, h);
    const { yaw, pitch, dist } = this.view;
    const target = [0, this.top * 0.42, 0];
    const eye = [target[0] + dist * Math.cos(pitch) * Math.sin(yaw), target[1] + dist * Math.sin(pitch), target[2] + dist * Math.cos(pitch) * Math.cos(yaw)];
    const f = norm(sub(target, eye)), r = norm(cross(f, [0, 1, 0])), up = cross(r, f);
    gl.uniform2f(u.uRes, w, h);
    gl.uniform3fv(u.uEye, eye);
    gl.uniform3fv(u.uFwd, f);
    gl.uniform3fv(u.uRight, r);
    gl.uniform3fv(u.uUp, up);
    gl.uniform1f(u.uFocal, 0.5 / Math.tan((34 * Math.PI) / 360));
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  // Turning, zooming and starting again; a slow turn of its own while nobody touches it.
  _wire() {
    const cv = this.canvas, pts = new Map();
    let last = null, pinch = null, tap = 0;
    cv.style.touchAction = "none";
    cv.addEventListener("pointerdown", (e) => {
      cv.setPointerCapture(e.pointerId);
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      this.moving = true;
      this.idle = performance.now();
      if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), dist: this.view.dist }; }
      last = [e.clientX, e.clientY];
      const now = performance.now();
      if (now - tap < 300) { this.view = { ...this.home }; this.draw(); }
      tap = now;
    });
    cv.addEventListener("pointermove", (e) => {
      if (!pts.has(e.pointerId)) return;
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (pts.size === 2 && pinch) {
        const [a, b] = [...pts.values()];
        this.view.dist = clamp(pinch.dist * pinch.d / Math.max(20, Math.hypot(a[0] - b[0], a[1] - b[1])), 5.5, 16);
      } else if (last) {
        this.view.yaw -= (e.clientX - last[0]) * 0.012;
        this.view.pitch = clamp(this.view.pitch + (e.clientY - last[1]) * 0.006, 0.08, 1.25);
        last = [e.clientX, e.clientY];
      }
      this.draw();
    });
    const up = (e) => {
      pts.delete(e.pointerId);
      if (pts.size < 2) pinch = null;
      if (!pts.size) { this.moving = false; last = null; this.idle = performance.now(); this.draw(); }
    };
    cv.addEventListener("pointerup", up);
    cv.addEventListener("pointercancel", up);
    cv.addEventListener("wheel", (e) => { e.preventDefault(); this.view.dist = clamp(this.view.dist * Math.exp(e.deltaY * 0.001), 5.5, 16); this.draw(); }, { passive: false });
    const still = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.idle = performance.now();
    const spin = (t) => {
      if (this.spinning && !this.moving && !still && t - this.idle > 2500) { this.view.yaw += 0.0035; this._spinFrame = true; this._paint(); this._spinFrame = false; }
      this._spin = requestAnimationFrame(spin);
    };
    this._spin = requestAnimationFrame(spin);
  }

  destroy() {
    cancelAnimationFrame(this._spin);
    this._ro?.disconnect();
  }
}

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
