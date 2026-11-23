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
uniform vec3 uPort, uPost, uDrip;
uniform vec3 uCable[10];
uniform vec3 uBoxLo, uBoxHi;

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
  float T = uTime;
  // warming: how far the ice has melted (0 iced over, 1 clear), and the warm air's shimmer over the bonnet and roof
  float melt = clamp(uClimT / 20.0, 0.0, 1.0);
  if (uClim > 0.5) {
    float a0, a1;
    if (box(ro, rd, vec3(uGlassA.x - 1.1, uGlassA.y - 0.1, -uW * 0.5), vec3(uGlassA.z + 0.2, uTop + 0.8, uW * 0.5), a0, a1)) {
      vec3 q = ro + rd * (0.5 * (max(a0, 0.0) + a1));
      vec2 o = vec2(noise(q * 7.0 + vec3(0.0, -T * 2.4, 0.0)), noise(q * 7.0 + vec3(5.2, -T * 2.4, 1.3))) - 0.5;
      rd = normalize(rd + (uRight * o.x + uUp * o.y) * 0.0045 * smoothstep(0.1, 0.6, melt));
    }
  }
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
      vec3 add = vec3(1.0, 0.93, 0.8) * min(beam(p) * uLights * mix(0.8, 2.4, uNight), 0.7);
      // cooling: the air conditioning's condensate drips under the car into a small puddle, rippling at each drop
      if (uClim < -0.5) {
        vec2 dp = p.xz - uDrip.xz;
        float pr = 0.1 + 0.26 * smoothstep(0.0, 45.0, uClimT);
        float wet = smoothstep(pr, pr * 0.65, length(dp * vec2(0.8, 1.0)) + (noise(vec3(p.xz * 9.0, 0.0)) - 0.5) * 0.08) * smoothstep(0.0, 3.0, uClimT);
        float ph = fract(T / 1.7);
        float ring = exp(-pow((length(dp) - ph * 0.22) / 0.01, 2.0)) * (1.0 - ph) * wet;
        vec3 rf = reflect(rd, vec3(0.0, 1.0, 0.0));
        float fr = 0.04 + 0.96 * pow(1.0 - clamp(-rd.y, 0.0, 1.0), 5.0);
        res.a = clamp(res.a + wet * 0.18, 0.0, 1.0);
        add += sky(rf) * fr * wet * 0.55 * (0.5 + 0.5 * ao) + vec3(0.9, 0.95, 1.0) * ring * 0.5;
      }
      if (uPlug > 0.5) {
        vec2 pc = vec2(p.x - uPort.x, (p.z - uPort.z) * 1.3);
        float g = exp(-dot(pc, pc) * 3.0) * (uPlug > 1.5 ? 0.55 + 0.15 * sin(T * 1.5) : 0.45 + 0.3 * sin(T * 5.0));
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
      if (o.z > 0.05 && abs(length(o.xy) - 0.08) < 0.018) { glow = green; emit = uPlug > 1.5 ? 0.9 : 0.5 + 0.5 * sin(T * 5.0); }
    } else if (hit.y > 4.5) {
      // the cable: light running along it to the car while it charges, a slow breath when full
      float along;
      sdCable(p, along);
      base = vec3(0.06);
      gloss = 0.3;
      float run = uPlug > 1.5 ? 0.35 + 0.15 * sin(T * 1.5) : smoothstep(0.65, 1.0, sin((along * 9.0 - T * 4.0) * 3.14159) * 0.5 + 0.5);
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
        // warming in winter: the panes start iced over. The windscreen clears from the defroster at its foot, the
        // rear window along its heating wires, the side windows from the front; water runs down behind the melt.
        if (uClim > 0.5) {
          float nz = noise(p * 9.0) - 0.5;
          float front;
          if (ends && n.x < 0.0) front = melt * 1.6 - rel - 0.35 * pow(abs(p.z) / (uW * 0.5), 2.0) + nz * 0.3;
          else if (ends) front = melt * 1.45 - abs(fract((h - belt) / 0.05) - 0.5) * 2.2 + nz * 0.2;
          else if (abs(n.z) > 0.55) front = melt * 1.7 - clamp((x - uGlassA.x) / (uGlassA.z - uGlassA.x), 0.0, 1.0) * 1.1 - (1.0 - rel) * 0.3 + nz * 0.3;
          else front = melt * 1.3 - 0.75 + nz * 0.4;
          float clear = smoothstep(0.0, 0.06, front);
          float pat = frostPat(p);
          float ice = (1.0 - clear) * (0.78 + 0.22 * smoothstep(0.25, 0.75, pat));
          // thin at the melting edge, where the glass shows through
          ice *= 0.55 + 0.45 * smoothstep(-0.25, -0.02, -front - 0.0) ;
          base = mix(base, vec3(0.8, 0.85, 0.9) * (0.86 + 0.14 * pat), ice);
          gloss = mix(gloss, 0.1, ice);
          float wet = smoothstep(0.0, 0.03, front) * (1.0 - smoothstep(0.03, 0.12, front));
          float run = clear * smoothstep(0.8, 0.95, noise(vec3((ends ? p.z : p.x) * 30.0, h * 2.0 + T * 0.3, 1.7))) * (1.0 - 0.8 * melt);
          base += vec3(0.05, 0.055, 0.06) * wet;
          gloss += wet * 0.4 + run * 0.35;
          glint += step(0.996, hash(floor(p * 90.0))) * ice * 0.8;
          // behind the clear glass, the cabin is warm: the faintest amber
          glow = vec3(1.0, 0.6, 0.3); emit = clear * 0.05 * smoothstep(0.4, 1.0, melt);
        }
        // cooling in summer: the cold glass mists over on the outside and beads with dew; now and then a drop runs
        if (uClim < -0.5) {
          float grow = smoothstep(0.0, 14.0, uClimT);
          vec2 s2 = abs(n.z) > 0.55 ? vec2(p.x, h) : (ends ? vec2(p.z, h) : p.xz);
          vec2 g = s2 * 15.0, id = floor(g), f = fract(g);
          float aa = max(fwidth(g.x) + fwidth(g.y), 0.02);
          float dd = 1e9;
          vec2 dv = vec2(0.0);
          for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
            vec2 c = vec2(float(i), float(j));
            float h1 = hash(vec3(id + c, 3.1)), h2 = hash(vec3(id + c, 7.7)), h3 = hash(vec3(id + c, 1.3));
            vec2 o = c + vec2(h1, h2) * 0.8 + 0.1 - f;
            float rr = (h3 > 0.55 ? 0.1 + 0.3 * (h3 - 0.55) / 0.45 : 0.0) * grow;
            float d = length(o) - rr;
            if (d < dd) { dd = d; dv = -o / max(rr, 1e-3); }
          }
          float drop = smoothstep(aa, -aa, dd) * smoothstep(0.6, 0.2, aa);
          float track = 0.0, head = 0.0;
          if (abs(n.y) < 0.6) {
            float col = floor(s2.x * 9.0), ch = hash(vec3(col, 2.0, 9.0));
            if (ch > 0.7) {
              float cx = (col + 0.5) / 9.0 + 0.004 * sin(s2.y * 40.0 + ch * 9.0);
              float yh = uTop - fract(T * 0.06 + ch * 13.0) * (uTop - belt) * 1.4;
              float ax = abs(s2.x - cx);
              track = smoothstep(0.007, 0.003, ax) * step(yh, s2.y) * grow;
              head = smoothstep(0.014, 0.004, length(vec2(ax, (s2.y - yh) * 0.7))) * grow;
            }
          }
          drop = max(drop * (1.0 - track), head);
          float mist = 0.55 * grow * (1.0 - drop) * (1.0 - track);
          base = mix(base, vec3(0.6, 0.65, 0.7), mist);
          gloss = mix(gloss, 0.22, mist);
          // a drop is a small lens: clear in the middle, a thin dark rim, a bright point on top and the light it
          // gathers in a crescent at its foot
          float ld = length(dv);
          base = mix(base, vec3(0.02, 0.025, 0.03), drop * (0.35 + 0.45 * smoothstep(0.7, 1.0, ld)));
          float spec = smoothstep(0.32, 0.05, length(dv - vec2(-0.25, 0.42)));
          float caustic = smoothstep(0.5, 0.85, ld) * smoothstep(1.0, 0.85, ld) * smoothstep(0.1, -0.6, dv.y);
          glow = vec3(0.97, 0.99, 1.0); emit = max(emit, drop * (spec * 0.75 + caustic * 0.35) + head * 0.5);
          glint += drop * spec * 0.5;
        }
      }
      // warming in winter: rime on the bonnet and roof, melting more slowly than the glass
      if (uClim > 0.5 && !glass && n.y > 0.45 && h > 0.55) {
        float m2 = clamp((uClimT - 3.0) / 45.0, 0.0, 1.0);
        float rime = smoothstep(0.22 + m2 * 0.8, 0.5 + m2 * 0.8, fbm(p * 4.0) * 0.75 + noise(p * 38.0) * 0.25) * smoothstep(0.45, 0.8, n.y);
        base = mix(base, vec3(0.84, 0.88, 0.93), rime * (0.5 + 0.3 * noise(p * 70.0)));
        gloss = mix(gloss, 0.08, rime);
        glint += step(0.993, hash(floor(p * 170.0))) * rime;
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
        float lvl = uPlug > 1.5 ? 1.0 : uSoc;
        if (f < lvl) {
          float wave = uPlug > 1.5 ? 0.75 + 0.25 * sin(T * 1.5) : 0.55 + 0.45 * smoothstep(0.7, 1.0, sin((f * 6.0 + T * 2.5) * 3.14159) * 0.5 + 0.5);
          glow = green; emit = wave;
        } else { glow = vec3(0.3); emit = 0.25; }
      }
      // the port's ring
      if (uPlug > 0.5 && length(p - uPort) < 0.09 && abs(n.z) > 0.5) { glow = green; emit = uPlug > 1.5 ? 0.95 : 0.5 + 0.5 * sin(T * 5.0); }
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
    if (box(ro, rd, vec3(-7.0, 0.0, -3.0), vec3(0.2, 1.4, 3.0), tb0, tb1)) {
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
  // warming: while the ice melts, a faint steam lifts off the windscreen, bonnet and roof, then thins out
  if (uClim > 0.5) {
    float vap = smoothstep(0.05, 0.25, melt) * (1.0 - 0.8 * smoothstep(0.85, 1.0, melt));
    float tb0, tb1;
    if (vap > 0.0 && box(ro, rd, vec3(uGlassA.x - 1.1, uGlassA.y - 0.15, -uW * 0.5 + 0.05), vec3(uGlassA.z + 0.25, uTop + 0.9, uW * 0.5 - 0.05), tb0, tb1)) {
      float a = max(tb0, 0.0), b = min(tb1, tEnd);
      float dt = (b - a) / 14.0;
      vec3 vc = mix(vec3(0.95, 0.95, 0.96), vec3(0.3, 0.33, 0.4), uNight);
      for (int i = 0; i < 14; i++) {
        if (a >= b) break;
        vec3 q = ro + rd * (a + dt * (float(i) + 0.5));
        float above = sdPoly(q.xy);
        float n1 = fbm(vec3(q.x * 4.5 + sin(q.y * 5.0 - T * 0.6) * 0.35, q.y * 2.2 - T * 0.45, q.z * 4.5));
        float dens = smoothstep(0.45, 0.8, n1) * smoothstep(0.0, 0.05, above) * (1.0 - smoothstep(0.05, 0.5, above));
        dens *= smoothstep(0.0, 0.3, uW * 0.5 - 0.05 - abs(q.z)) * dt * 0.9 * vap;
        fx += vc * dens;
        fa += dens * 0.12;
      }
    }
  }
  // cooling: cold air is heavy. It spills from the sills, falls down the sides and pools on the ground around the car,
  // drifting outwards; drops of condensate fall under the car
  if (uClim < -0.5) {
    float grow = smoothstep(2.0, 16.0, uClimT);
    float tb0, tb1;
    if (box(ro, rd, vec3(-0.9, 0.0, -uW * 0.5 - 1.0), vec3(uL + 0.9, uGlassA.y, uW * 0.5 + 1.0), tb0, tb1)) {
      float a = max(tb0, 0.0), b = min(tb1, tEnd);
      float dt = (b - a) / 18.0;
      vec3 mc = mix(vec3(0.8, 0.89, 0.98), vec3(0.3, 0.38, 0.52), uNight);
      for (int i = 0; i < 18; i++) {
        if (a >= b) break;
        vec3 q = ro + rd * (a + dt * (float(i) + 0.5));
        float dx = max(abs(q.x - uL * 0.5) - uL * 0.5 + 0.2, 0.0), dz = max(abs(q.z) - uW * 0.5 + 0.12, 0.0);
        float rr = length(vec2(dx, dz));
        float pool = exp(-q.y / 0.06) * exp(-rr * rr / 0.45);
        float curtain = exp(-dz * dz / 0.012) * step(dx, 0.05) * (1.0 - smoothstep(0.2, uGlassA.y - 0.05, q.y)) * step(0.001, dz + 0.001);
        float n1 = fbm(vec3(q.x * 1.6, q.y * 4.0 + T * 0.3, q.z * 1.6) - rr * 1.3 + T * 0.11);
        float dens = smoothstep(0.42, 0.85, n1) * (pool * 0.8 + curtain * 0.4) * dt * 1.5 * grow;
        fx += mc * dens;
        fa += dens * 0.12;
      }
    }
    float ph = fract(T / 1.7);
    vec3 dpos = vec3(uDrip.x, 0.2 * (1.0 - ph * ph), uDrip.z);
    fx += vec3(0.85, 0.93, 1.0) * halo(ro, rd, dpos, tEnd, 9000.0) * 0.6 * smoothstep(0.0, 3.0, uClimT);
  }
  // the port's and the charger's glow in the air
  if (uPlug > 0.5) {
    float g = uPlug > 1.5 ? 0.5 + 0.1 * sin(T * 1.5) : 0.35 + 0.3 * sin(T * 5.0);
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
    // where the air conditioning's condensate drips: behind the front wheel, under the left sill
    gl.uniform3fv(u.uDrip, [B.wheels[0] + 0.5, 0.2, -(B.Wd / 2 - 0.3)]);
    gl.uniform3fv(u.uCable, new Float32Array(cable));
    this.B = B;
    this.state(this.st || {});
  }

  /* What the car is doing: night or day, its lights, its climate (1 warming, -1 cooling, 0 off), plugged in and
     charging (1) or full (2), and its battery (0–1). climAge is how many seconds the climate has already run: the
     ice melts in about 20 s, the dew and the cold pool build up over 15 s. Setting clim again starts it over.
     Animated while anything moves. */
  state(st) {
    if (this.failed) return;
    const gl = this.gl, u = this.u, B = this.B;
    if ("clim" in st || "climAge" in st) this.climStart = performance.now() - (st.climAge || 0) * 1000;
    this.st = { night: 0, lights: 0, clim: 0, plug: 0, soc: 0.6, ...this.st, ...st };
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
    this.animated = !!(S.clim || S.plug);
    this.draw();
  }

  draw() {
    if (this.failed || this._raf) return;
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
  }
}

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
