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
uniform float uTime, uNight, uLights, uClim, uPlug, uSoc, uClimT;
uniform vec3 uPort, uPost;
// a picture for Husets billede and the wheels: an isometric camera (parallel rays), and the light that stays put in
// the world while the car turns
uniform float uOrtho, uBeams;
uniform vec3 uO0, uOX, uOY, uOF, uKey;
uniform vec3 uCable[10];
uniform vec3 uBoxLo, uBoxHi;

const float R = 0.075;
// plugged in: charging (1), full (2), or waiting for its hours (3: the cable in, no light running)
#define FULL (uPlug > 1.5 && uPlug < 2.5)
#define WAIT (uPlug > 2.5)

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

float sdSeg(vec3 p, vec3 a, vec3 b, out float h) {
  vec3 pa = p - a, ba = b - a;
  h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
  return length(pa - ba * h);
}

// The charger: a post with its box, and the cable to the car's port (only while plugged in).
float sdPost(vec3 p) {
  vec3 o = p - vec3(uPost.x, 0.62, uPost.z);
  vec3 q = abs(o) - vec3(0.09, 0.6, 0.06);
  float post = length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - 0.03;
  vec3 hb = abs(p - vec3(uPost.x, 1.0, uPost.z + 0.02)) - vec3(0.15, 0.2, 0.07);
  float head = length(max(hb, 0.0)) + min(max(hb.x, max(hb.y, hb.z)), 0.0) - 0.05;
  return min(post, head);
}
float sdCable(vec3 p, out float along) {
  float best = 1e9, h;
  along = 0.0;
  for (int i = 0; i < 9; i++) {
    float d = sdSeg(p, uCable[i], uCable[i + 1], h);
    if (d < best) { best = d; along = (float(i) + h) / 9.0; }
  }
  return best - 0.028;
}

// The distance to the car, and what is there: 1 the body, 2 a wheel, 3 a mirror, 4 the charger, 5 the cable.
vec2 map(vec3 p) {
  float d2;
  float b = sdBody(p, d2);
  float w = sdWheel(p);
  float m = sdMirror(p);
  vec2 r = vec2(b, 1.0);
  if (w < r.x) r = vec2(w, 2.0);
  if (m < r.x) r = vec2(m, 3.0);
  if (uPlug > 0.5) {
    float a;
    float c = sdPost(p);
    if (c < r.x) r = vec2(c, 4.0);
    float k = sdCable(p, a);
    if (k < r.x) r = vec2(k, 5.0);
  }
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
  if (!box(ro, rd, uBoxLo, uBoxHi, t0, t1)) return 1.0;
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
  vec3 day = mix(vec3(0.78, 0.76, 0.73), vec3(1.0, 0.99, 0.97), smoothstep(-0.15, 0.5, r.y));
  vec3 night = mix(vec3(0.05, 0.06, 0.09), vec3(0.16, 0.2, 0.32), smoothstep(-0.15, 0.6, r.y));
  return mix(day, night, uNight);
}

float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float fbm(vec3 p) { return 0.55 * noise(p) + 0.3 * noise(p * 2.03 + 7.1) + 0.15 * noise(p * 4.1 + 3.7); }
// Ice on glass: feathery ridges (the crystals' ferns) over a patchy layer.
float frostPat(vec3 p) {
  float r1 = 1.0 - abs(noise(p * 8.0) * 2.0 - 1.0);
  float r2 = 1.0 - abs(noise(p * 19.0 + 3.1) * 2.0 - 1.0);
  return clamp(0.5 * r1 * r1 * r1 + 0.25 * r2 * r2 * r2 * r2 + 0.45 * fbm(p * 3.5), 0.0, 1.0);
}

// The headlights' beams: how much light at a point in front of the car.
float beam(vec3 p) {
  float sum = 0.0;
  for (int i = 0; i < 2; i++) {
    vec3 l = vec3(0.05, uLamps.x, (i == 0 ? 1.0 : -1.0) * (uW * 0.5 - 0.38));
    vec3 v = p - l;
    float along = -v.x;
    if (along <= 0.0) continue;
    float off = length(vec2(v.y + along * 0.13, v.z * 0.8)) / (0.12 + along * 0.26);
    sum += exp(-off * off * 2.6) * exp(-along * 0.32) * smoothstep(0.0, 0.5, along) * (1.0 - smoothstep(4.0, 7.0, along));
  }
  return sum;
}

// A bright point and its soft halo, where the ray passes near it before what it hits.
float halo(vec3 ro, vec3 rd, vec3 c, float tEnd, float k) {
  float tc = dot(c - ro, rd);
  if (tc < 0.0 || tc > tEnd + 0.12) return 0.0;
  float d = length(ro + rd * tc - c);
  return exp(-d * d * k) + 0.25 * exp(-d * sqrt(k) * 0.9);
}

void main() {
  vec2 uv = (gl_FragCoord.xy - 0.5 * uRes) / min(uRes.x, uRes.y);
  vec3 rd = normalize(uFwd * uFocal + uRight * uv.x + uUp * uv.y);
  // the car's own space: from its front (x = 0) to its rear, the ground at y = 0, its middle at z = 0
  vec3 ro = uEye + vec3(uL * 0.5, 0.0, 0.0);
  vec3 key = normalize(vec3(-0.55, 0.85, 0.5));
  if (uOrtho > 0.5) {
    vec2 px = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y);
    ro = uO0 + uOX * px.x + uOY * px.y;
    rd = uOF;
    key = uKey;
  }
  float T = uTime;
  // the climate fades in over a few seconds when it is turned on; it never touches the shadow on the ground
  float climIn = smoothstep(0.0, 4.0, uClimT);
  vec3 green = vec3(0.12, 0.95, 0.6);
  float t0, t1;
  float t = -1.0;
  vec2 hit = vec2(0.0);
  if (box(ro, rd, uBoxLo, uBoxHi, t0, t1)) {
    float s = max(t0, 0.0);
    for (int i = 0; i < 120; i++) {
      hit = map(ro + rd * s);
      if (hit.x < 0.0008 * s) { t = s; break; }
      s += hit.x * 0.7;
      if (s > t1) break;
    }
  }
  vec4 res = vec4(0.0);  // premultiplied
  float tEnd = 1e4;
  if (t < 0.0) {
    // the ground: only the car's shadow and its lights on it, the page shows through
    float tg = -ro.y / rd.y;
    if (rd.y < 0.0 && tg > 0.0) {
      tEnd = tg;
      vec3 p = ro + rd * tg;
      float sh = shadow(p + vec3(0.0, 0.002, 0.0), key);
      float ao = occlusion(p, vec3(0.0, 1.0, 0.0));
      vec2 c = vec2(p.x - uL * 0.5, p.z);
      float near = exp(-dot(c / vec2(uL * 0.6, uW * 0.8), c / vec2(uL * 0.6, uW * 0.8)));
      float a = ((1.0 - sh) * 0.42 * (1.0 - 0.6 * uNight) + (1.0 - ao) * 0.6 + near * 0.07) ;
      res = vec4(vec3(0.0), clamp(a, 0.0, 1.0));
      // light thrown on the ground: the headlights, the climate's glow under the car, the charging port's glow
      vec3 add = vec3(1.0, 0.93, 0.8) * min(beam(p) * uLights * uBeams * mix(0.8, 2.4, uNight), 0.7);
      // the charging port's glow on the ground
      if (uPlug > 0.5 && !WAIT) {
        vec2 pc = vec2(p.x - uPort.x, (p.z - uPort.z) * 1.3);
        float g = exp(-dot(pc, pc) * 3.0) * (FULL ? 0.55 + 0.15 * sin(T * 1.5) : 0.45 + 0.3 * sin(T * 5.0));
        add += green * g * 0.6;
      }
      add *= ao * (0.6 + 0.4 * sh);
      res.rgb += add;
      res.a = clamp(res.a + max(add.r, max(add.g, add.b)) * 0.8, 0.0, 1.0);
    }
  } else {
    tEnd = t;
    vec3 p = ro + rd * t;
    vec3 n = normalAt(p);
    vec3 base = uPaint;
    float gloss = uPaint.r < 0.3 ? 0.6 : 0.35, emit = 0.0;
    vec3 glow = vec3(0.0);
    float d2 = sdPoly(p.xy);
    bool glass = false;
    float glint = 0.0;
    if (hit.y > 1.5 && hit.y < 2.5) {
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
    } else if (hit.y > 2.5 && hit.y < 3.5) {
      base = vec3(0.04);
      gloss = 0.3;
    } else if (hit.y > 3.5 && hit.y < 4.5) {
      // the charger: dark, its light ring green while it charges, solid when the car is full
      base = vec3(0.16, 0.17, 0.19);
      gloss = 0.4;
      vec3 o = p - vec3(uPost.x, 1.0, uPost.z);
      if (o.z > 0.05 && abs(length(o.xy) - 0.08) < 0.018) { glow = green; emit = WAIT ? 0.3 : FULL ? 0.9 : 0.5 + 0.5 * sin(T * 5.0); }
    } else if (hit.y > 4.5) {
      // the cable: light running along it to the car while it charges, a slow breath when full
      float along;
      sdCable(p, along);
      base = vec3(0.06);
      gloss = 0.3;
      float run = WAIT ? 0.0 : FULL ? 0.35 + 0.15 * sin(T * 1.5) : smoothstep(0.65, 1.0, sin((along * 9.0 - T * 4.0) * 3.14159) * 0.5 + 0.5);
      glow = green;
      emit = run * 0.9;
    } else {
      float x = p.x, h = p.y;
      float belt = mix(uGlassA.y, uGlassA.w, clamp((x - uGlassA.x) / (uGlassA.z - uGlassA.x), 0.0, 1.0));
      bool inGreen = x > uGlassA.x - 0.02 && x < uGlassA.z + 0.02 && h > belt + 0.015;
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
      if (glass) {
        base = vec3(0.012, 0.014, 0.018);
        gloss = uPaint.r < 0.3 ? 0.55 : 0.9;
        float rel = clamp((h - belt) / max(uTop - belt, 0.1), 0.0, 1.0);
        bool ends = abs(n.x) > 0.35 && abs(n.z) < 0.55;
        // warm: the windows warm up, a red-orange glow growing behind the glass, strongest low down
        if (uClim > 0.5) {
          gloss *= 1.0 - 0.5 * climIn;
          glow = vec3(1.0, 0.36, 0.16);
          emit = (0.38 + 0.14 * (1.0 - rel) + 0.05 * sin(T * 1.6 + x)) * climIn;
        }
        // cold: the glass turns a cool blue
        if (uClim < -0.5) {
          glow = vec3(0.45, 0.75, 1.0);
          emit = (0.18 + 0.03 * sin(T * 1.6 + x)) * climIn;
        }
      }
      // the light strip at the front (brighter with the lights on), red at the rear, a dark grille, cladding on an SUV
      if (x < 0.5 && n.x < -0.1 && abs(h - uLamps.x) < 0.02 && abs(p.z) < uW * 0.5 - 0.12) { glow = vec3(1.0, 0.98, 0.94); emit = 1.0; }
      if (x > uL - 0.4 && n.x > 0.55 && abs(h - uLamps.y) < 0.03 && abs(p.z) < uW * 0.5 - 0.2) { glow = vec3(1.0, 0.08, 0.05) * mix(0.75, 1.25, uLights); emit = 0.9; }
      if (x < 0.3 && n.x < -0.5 && h > 0.3 && h < 0.42 && abs(p.z) < 0.42) { base = vec3(0.06); gloss = 0.15; }
      if (uClad > 0.5 && h < 0.5 && !glass) { base = vec3(0.07); gloss = 0.1; }
      // the charge on the car's side: a band along the sill, filled to the battery's level; light runs to the
      // front while it charges, the whole band breathes green when it is full
      if (uPlug > 0.5 && abs(n.z) > 0.6 && abs(h - 0.47) < 0.018 && x > 0.55 && x < uL - 0.55) {
        float f = 1.0 - (x - 0.55) / (uL - 1.1);
        float lvl = FULL ? 1.0 : uSoc;
        if (f < lvl) {
          float wave = WAIT ? 0.45 : FULL ? 0.75 + 0.25 * sin(T * 1.5) : 0.55 + 0.45 * smoothstep(0.7, 1.0, sin((f * 6.0 + T * 2.5) * 3.14159) * 0.5 + 0.5);
          glow = green; emit = wave;
        } else { glow = vec3(0.3); emit = 0.25; }
      }
      // the port's ring
      if (uPlug > 0.5 && length(p - uPort) < 0.09 && abs(n.z) > 0.5) { glow = green; emit = WAIT ? 0.35 : FULL ? 0.95 : 0.5 + 0.5 * sin(T * 5.0); }
    }
    float sh = shadow(p + n * 0.004, key);
    float ao = occlusion(p, n);
    float dif = clamp(dot(n, key), 0.0, 1.0) * sh;
    float hemi = 0.5 + 0.5 * n.y;
    float bounce = clamp(-n.y, 0.0, 1.0);
    vec3 amb = mix(vec3(0.62, 0.62, 0.64), vec3(0.16, 0.19, 0.27), uNight);
    vec3 sun = mix(vec3(0.78, 0.74, 0.68), vec3(0.16, 0.18, 0.26), uNight);
    vec3 lin = amb * hemi * ao + sun * dif + vec3(0.18, 0.16, 0.14) * bounce * ao * (1.0 - 0.7 * uNight);
    vec3 col = base * lin;
    vec3 r = reflect(rd, n);
    float fre = 0.04 + 0.96 * pow(1.0 - clamp(dot(n, -rd), 0.0, 1.0), 5.0);
    col += sky(r) * fre * gloss * ao * mix(0.35, 1.0, sh);
    col += mix(vec3(1.0, 0.97, 0.92), vec3(0.6, 0.7, 1.0), uNight) * pow(clamp(dot(r, key), 0.0, 1.0), 40.0) * gloss * mix(0.6, 0.25, uNight) * sh;
    // ice crystals and water drops catching the light
    col += vec3(0.95, 0.98, 1.0) * glint * (0.35 + 0.65 * sh) * mix(1.0, 0.45, uNight) * (0.4 + 0.6 * pow(clamp(dot(r, key), 0.0, 1.0), 3.0));
    col = mix(col, glow, emit);
    res = vec4(col, 1.0);
  }

  // in front of what was hit: the air
  vec3 fx = vec3(0.0);
  float fa = 0.0;
  // the headlights' beams in the air and their glare
  if (uLights > 0.5) {
    float tb0, tb1;
    if (uBeams > 0.5 && box(ro, rd, vec3(-7.0, 0.0, -3.0), vec3(0.2, 1.4, 3.0), tb0, tb1)) {
      float a = max(tb0, 0.0), b = min(tb1, tEnd);
      float dt = (b - a) / 14.0;
      for (int i = 0; i < 14; i++) {
        if (a >= b) break;
        vec3 q = ro + rd * (a + dt * (float(i) + 0.5));
        float k = beam(q) * dt * mix(0.03, 0.09, uNight);
        fx += vec3(1.0, 0.94, 0.82) * k;
        fa += k * 0.3;
      }
      fx = min(fx, vec3(0.35));
    }
    for (int i = 0; i < 2; i++) {
      float zs = (i == 0 ? 1.0 : -1.0);
      fx += vec3(1.0, 0.95, 0.85) * halo(ro, rd, vec3(-0.02, uLamps.x, zs * (uW * 0.5 - 0.38)), tEnd, 900.0) * mix(0.5, 1.0, uNight) * clamp(rd.x * 2.0 + 0.3, 0.0, 1.0);
      fx += vec3(1.0, 0.1, 0.05) * halo(ro, rd, vec3(uL + 0.02, uLamps.y, zs * (uW * 0.5 - 0.35)), tEnd, 1400.0) * 0.6 * clamp(-rd.x * 2.0 + 0.3, 0.0, 1.0);
    }
  }
  // warm: a reddish steam rising off the roof and the windows
  if (uClim > 0.5) {
    float tb0, tb1;
    if (box(ro, rd, vec3(uGlassA.x - 0.6, uGlassA.y - 0.1, -uW * 0.5 + 0.05), vec3(uGlassA.z + 0.25, uTop + 0.9, uW * 0.5 - 0.05), tb0, tb1)) {
      float a = max(tb0, 0.0), b = min(tb1, tEnd);
      float dt = (b - a) / 16.0;
      for (int i = 0; i < 16; i++) {
        if (a >= b) break;
        vec3 q = ro + rd * (a + dt * (float(i) + 0.5));
        float above = sdPoly(q.xy);
        float n1 = fbm(vec3(q.x * 3.6 + sin(q.y * 4.0 - T * 0.9) * 0.4, q.y * 1.9 - T * 0.75, q.z * 3.6));
        float dens = smoothstep(0.52, 0.86, n1) * smoothstep(0.0, 0.06, above) * (1.0 - smoothstep(0.1, 0.75, above));
        dens *= smoothstep(0.0, 0.3, uW * 0.5 - 0.05 - abs(q.z)) * dt * 1.6 * climIn;
        fx += mix(vec3(0.95, 0.26, 0.16), vec3(1.0, 0.5, 0.38), smoothstep(0.05, 0.6, above)) * dens;
        fa += dens * 0.55;
      }
    }
  }
  // cold: a cold stream flowing over the car from the front to the rear, hugging the bonnet, the glass and the roof
  if (uClim < -0.5) {
    float tb0, tb1;
    if (box(ro, rd, vec3(-0.3, uGlassA.y - 0.2, -uW * 0.5 - 0.05), vec3(uL + 0.6, uTop + 0.45, uW * 0.5 + 0.05), tb0, tb1)) {
      float a = max(tb0, 0.0), b = min(tb1, tEnd);
      float dt = (b - a) / 18.0;
      vec3 mc = mix(vec3(0.62, 0.84, 1.0), vec3(0.35, 0.55, 0.85), uNight);
      for (int i = 0; i < 18; i++) {
        if (a >= b) break;
        vec3 q = ro + rd * (a + dt * (float(i) + 0.5));
        float above = sdPoly(q.xy);
        // streaks drawn out along the car and carried backwards
        float n1 = fbm(vec3((q.x - T * 0.9) * 1.4, above * 9.0 + sin(q.x * 2.0 - T) * 0.3, q.z * 5.0));
        float band = smoothstep(0.0, 0.04, above) * (1.0 - smoothstep(0.08, 0.36, above));
        float dens = smoothstep(0.48, 0.8, n1) * band * smoothstep(0.0, 0.25, uW * 0.5 + 0.05 - abs(q.z)) * smoothstep(uGlassA.y - 0.2, uGlassA.y, q.y);
        dens *= smoothstep(-0.3, 0.4, q.x) * (1.0 - smoothstep(uL - 0.2, uL + 0.6, q.x)) * dt * 2.3 * climIn;
        fx += mc * dens;
        fa += dens * 0.3;
      }
    }
  }
  // the port's and the charger's glow in the air
  if (uPlug > 0.5) {
    float g = WAIT ? 0.12 : FULL ? 0.5 + 0.1 * sin(T * 1.5) : 0.35 + 0.3 * sin(T * 5.0);
    fx += green * halo(ro, rd, uPort + vec3(0.0, 0.0, -0.02), tEnd, 700.0) * g;
    fx += green * halo(ro, rd, vec3(uPost.x, 1.0, uPost.z + 0.13), tEnd, 900.0) * g * 0.8;
  }
  res.rgb = res.rgb * (1.0 - clamp(fa, 0.0, 1.0)) + fx;
  res.a = clamp(res.a + max(fx.r, max(fx.g, fx.b)) * 0.9 + fa, 0.0, 1.0);
  res.rgb = pow(max(res.rgb, 0.0), vec3(1.0 / 2.2));
  // premultiplied: the colour's own gamma first, then held to its alpha
  res.rgb = min(res.rgb, vec3(res.a));
  outColor = res;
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
  constructor(canvas, { kind = "sedan", paint = "white", onFail = null, touch = "none", view = null, offscreen = false } = {}) {
    this.touch = touch;
    // offscreen: a canvas that is never on the page, only drawn into by frame() and copied by its user (the wheels).
    this.offscreen = offscreen;
    this.canvas = canvas;
    const gl = canvas.getContext("webgl2", { premultipliedAlpha: true, alpha: true, antialias: false, preserveDrawingBuffer: offscreen });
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
    this.view = { yaw: -0.78, pitch: 0.5, dist: 9.5, ...(view || {}) };
    this.home = { ...this.view };
    this.scale = Math.min(1.5, devicePixelRatio || 1);
    this.set(kind, paint);
    if (offscreen) return;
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
    // The charger stands by the car's left rear corner, its cable sagging to the port on the left side.
    const lowIn = low.reduce((a, b) => a + b, 0) / low.length;
    const port = [B.L - 0.95, belt - 0.14, -(B.Wd / 2 - lowIn) - 0.004];
    const post = [B.L - 0.3, 0, -(B.Wd / 2 + 0.85)];
    const p0 = [post[0], 0.92, post[2] + 0.13], p2 = [port[0], port[1], port[2] - 0.03];
    const p1 = [(p0[0] + p2[0]) / 2, 0.02, (p0[2] + p2[2]) / 2];
    const cable = [];
    for (let i = 0; i < 10; i++) {
      const k = i / 9, a = (1 - k) * (1 - k), b = 2 * (1 - k) * k, c = k * k;
      cable.push(a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1], a * p0[2] + b * p1[2] + c * p2[2]);
    }
    gl.uniform3fv(u.uPort, port);
    gl.uniform3fv(u.uPost, post);
    gl.uniform3fv(u.uCable, new Float32Array(cable));
    this.B = B;
    this.state(this.st || {});
  }

  /* What the car is doing: night or day, its lights, its climate (1 warming, -1 cooling, 0 off), plugged in and
     charging (1), full (2) or waiting for its hours (3), and its battery (0–1). climAge is how many seconds the climate has already run (it
     fades in over the first 4 s).
     Animated while anything moves. */
  state(st) {
    if (this.failed) return;
    const gl = this.gl, u = this.u, B = this.B;
    if ("clim" in st || "climAge" in st) this.climStart = performance.now() - (st.climAge || 0) * 1000;
    this.st = { night: 0, lights: 0, clim: 0, plug: 0, soc: 0.6, ...this.st, ...st };
    if (this._beamsSet !== true) { gl.uniform1f(u.uBeams, 1); this._beamsSet = true; }
    const S = this.st;
    gl.uniform1f(u.uNight, S.night);
    gl.uniform1f(u.uLights, S.lights);
    gl.uniform1f(u.uClim, S.clim);
    gl.uniform1f(u.uPlug, S.plug);
    gl.uniform1f(u.uSoc, S.soc);
    const lo = [-0.12, 0, -B.Wd / 2 - 0.22], hi = [B.L + 0.12, this.top + 0.06, B.Wd / 2 + 0.22];
    if (S.plug) { lo[2] = -(B.Wd / 2 + 0.85) - 0.3; hi[1] = Math.max(hi[1], 1.32); }
    gl.uniform3fv(u.uBoxLo, lo);
    gl.uniform3fv(u.uBoxHi, hi);
    this.animated = !!(S.clim || (S.plug && S.plug !== 3));
    this.draw();
  }

  /* A still picture of the car as Husets billede and the wheels draw it (2.5.0b71): the isometric view of the clay
     world, ppm pixels a metre, the middle of the car's footprint at (gx, gy), the car turned by phi in the world
     (0: its front down to the left, as the pictures always were; a quarter turn more turns it to the left), in the
     daylight. Returns the pixels, not premultiplied, top row first. */
  sprite({ kind = this.kind, paint = this.paint, phi = 0, w = 570, h = 480, ppm = 75, gx = 290.7, gy = 297.3 } = {}) {
    if (this.failed) return null;
    const gl = this.gl;
    this._ortho({ kind, paint, phi, w, h, ppm, gx, gy, night: 0, lights: 0, clim: 0, time: 0, climT: 0 });
    const px = new Uint8Array(w * h * 4);
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
    gl.uniform1f(this.u.uOrtho, 0);
    const out = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = ((h - 1 - y) * w + x) * 4, o = (y * w + x) * 4, a = px[i + 3];
        out[o] = a ? Math.min(255, (px[i] * 255) / a) : 0;
        out[o + 1] = a ? Math.min(255, (px[i + 1] * 255) / a) : 0;
        out[o + 2] = a ? Math.min(255, (px[i + 2] * 255) / a) : 0;
        out[o + 3] = a;
      }
    }
    return out;
  }

  /* The car drawn live in the same view (2.5.0b74, the wheels): into this canvas, at exactly the way it faces, with
     its night, lights and climate; the canvas is returned for the caller to copy before the next frame. */
  frame({ kind = this.kind, paint = this.paint, phi = 0, w = 380, h = 320, ppm = 50, gx = 193.8, gy = 198.2, night = 0, lights = 0, beams = 1, clim = 0, time = 0, climT = 10 } = {}) {
    if (this.failed) return null;
    // beams 0: the lights without their cones on the ground (they would be cut at the canvas' edge)
    this.gl.uniform1f(this.u.uBeams, beams);
    this._ortho({ kind, paint, phi, w, h, ppm, gx, gy, night, lights, clim, time, climT });
    return this.canvas;
  }

  _ortho({ kind, paint, phi, w, h, ppm, gx, gy, night, lights, clim, time, climT }) {
    const gl = this.gl, u = this.u, cv = this.canvas;
    if (kind !== this.kind || paint !== this.paint) this.set(kind, paint);
    const S = this.st || {};
    if (S.night !== night || S.lights !== lights || S.clim !== clim || S.plug !== 0) this.state({ night, lights, clim, plug: 0 });
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    gl.viewport(0, 0, w, h);
    const C30 = Math.cos(Math.PI / 6), c = Math.cos(phi), sn = Math.sin(phi);
    // car (x from the front, y up, z across) -> the world (X, Y on the ground, Z up), turned by phi
    const world = ([x, y, z]) => { const X = z, Y = -x; return [X * c - Y * sn, X * sn + Y * c, y]; };
    const screen = (v) => { const [X, Y, Z] = world(v); return [C30 * (X - Y), 0.5 * (X + Y) - Z]; };
    const E = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(screen);
    const R = E.map((e) => e[0]), D = E.map((e) => e[1]);
    const n2 = (v) => v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
    let F = norm(cross(R, D));
    if (F[1] > 0) F = F.map((v) => -v);
    const C = [this.B.L / 2, 0, 0];
    const kx = R.map((v) => v / n2(R) / ppm), ky = D.map((v) => v / n2(D) / ppm);
    const o0 = C.map((v, i) => v - gx * kx[i] - gy * ky[i] - F[i] * 30);
    // the light as on the car's page at phi = 0, kept still in the world
    const k0 = norm([-0.55, 0.85, 0.5]);
    const W0 = [k0[2], -k0[0], k0[1]];
    const Wk = [W0[0] * Math.cos(-phi) - W0[1] * Math.sin(-phi), W0[0] * Math.sin(-phi) + W0[1] * Math.cos(-phi), W0[2]];
    const kc = [-Wk[1], Wk[2], Wk[0]];
    gl.uniform1f(u.uOrtho, 1);
    gl.uniform3fv(u.uO0, o0);
    gl.uniform3fv(u.uOX, kx);
    gl.uniform3fv(u.uOY, ky);
    gl.uniform3fv(u.uOF, F);
    gl.uniform3fv(u.uKey, kc);
    gl.uniform2f(u.uRes, w, h);
    gl.uniform1f(u.uTime, time);
    gl.uniform1f(u.uClimT, climT);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (!this.offscreen) gl.uniform1f(u.uOrtho, 0);
  }

  draw() {
    if (this.failed || this._raf || this.offscreen) return;
    this._raf = requestAnimationFrame(() => { this._raf = 0; this._paint(); });
  }

  _paint() {
    const gl = this.gl, cv = this.canvas, u = this.u;
    const s = this.moving || this._spinFrame ? Math.min(1.25, this.scale) : this.scale;
    const w = Math.max(1, Math.round(cv.clientWidth * s)), h = Math.max(1, Math.round(cv.clientHeight * s));
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    gl.viewport(0, 0, w, h);
    const { yaw, pitch, dist } = this.view;
    const target = [0, this.top * 0.42, 0];
    const eye = [target[0] + dist * Math.cos(pitch) * Math.sin(yaw), target[1] + dist * Math.sin(pitch), target[2] + dist * Math.cos(pitch) * Math.cos(yaw)];
    const f = norm(sub(target, eye)), r = norm(cross(f, [0, 1, 0])), up = cross(r, f);
    gl.uniform2f(u.uRes, w, h);
    gl.uniform1f(u.uTime, this.time ?? performance.now() / 1000);
    gl.uniform1f(u.uClimT, this.climT ?? (performance.now() - (this.climStart ?? 0)) / 1000);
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
    // In a page that scrolls ("pan-y"), a finger up or down scrolls the page and sideways turns the car.
    cv.style.touchAction = this.touch;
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
      // Not on the page (another page is shown): nothing is drawn until it is back.
      if (!cv.isConnected) { this._spin = requestAnimationFrame(spin); return; }
      const turn = this.spinning && !this.moving && !still && t - this.idle > 2500;
      if (turn) this.view.yaw += 0.0035;
      if (turn || (this.animated && !still && !this.moving)) { this._spinFrame = true; this._paint(); this._spinFrame = false; }
      this._spin = requestAnimationFrame(spin);
    };
    this._spin = requestAnimationFrame(spin);
  }

  destroy() {
    cancelAnimationFrame(this._spin);
    this._ro?.disconnect();
    this.gl?.getExtension("WEBGL_lose_context")?.loseContext();
    this.failed = true;
  }
}

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
