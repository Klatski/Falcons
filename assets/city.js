// Первый экран: ноябрь демо-файла как город. Столбик это час: дни идут слева направо, часы вглубь, высота это сумма.
// Числа приходят готовыми из look.city(), здесь только рисунок. Камера чуть поворачивается за мышью, у столбика под курсором открывается карточка. Перетаскивания нет. Свет настроен по снимку static/november.webp:
// он же остаётся на экране, если браузер не умеет WebGL 2.
const DAYS = 30, HOURS = 24, HALF = .34, FOV = Math.tan(21 * Math.PI / 180), ASPECT = 16 / 9;
const EYE = [26.5, 6.2, -12], AIM = [12.6, 6.7, 10];
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const shown = new WeakMap();
let played = false;                                                  // вступление играет один раз за загрузку страницы

const BOTH = `#version 300 es
precision highp float; precision highp sampler3D;
uniform vec3 cp, cr, cu, cf; uniform vec4 fr; uniform float scan, mir;
const float TAN = ${FOV.toFixed(6)}, HF = ${HALF};`;

const BOX_V = `${BOTH}
layout(location=0) in vec3 at; layout(location=1) in vec3 no; layout(location=2) in vec4 cell; layout(location=3) in vec2 live;
out vec3 wp, wn; flat out vec4 box; flat out float glow, on;
void main() {
  float h = max(cell.z * live.x, .001);
  wp = vec3(cell.x + at.x * HF, at.y * h, cell.y + at.z * HF); wn = no;
  box = vec4(cell.xy, h, cell.w); glow = live.y; on = smoothstep(-.4, 1.4, scan - cell.x);
  vec3 d = vec3(wp.x, wp.y * mir, wp.z) - cp;
  float z = dot(d, cf);
  gl_Position = vec4(dot(d, cr) / (TAN * ${ASPECT.toFixed(6)}) * fr.x + z * fr.z, dot(d, cu) / TAN * fr.y + z * fr.w, z * 1.004 - .4, z);
}`;

const LIGHT = `${BOTH}
uniform sampler3D V; uniform sampler2D D; out vec4 o;
const vec3 BG = vec3(.0060, .0065, .0080), RED = vec3(1., .150, .075) * 1.5, AMBER = vec3(1., .46, .11) * .63, UP = vec3(0, 1, 0);
vec3 sky(vec3 d) {                                                   // мягкий холодный свет сзади слева, слабый верхний и тёплый справа
  float k = dot(d, normalize(vec3(-.55, .62, .75)));
  return BG * 1.2 + vec3(.40, .67, 1.) * 1.35 * smoothstep(.60, 1., k) + vec3(.75, .85, 1.) * .10 * smoothstep(.2, 1., d.y)
       + vec3(1., .93, .85) * .55 * smoothstep(.88, .99, dot(d, normalize(vec3(.9, .35, -.3))));
}
vec3 near(vec3 p, vec3 n) {                                          // свет соседних красных и жёлтых столбиков, посчитан заранее
  vec3 q = vec3(p.x / ${DAYS}., p.z / ${HOURS}., clamp(p.y * 12. / 9., .5, 11.5) / 36.);
  vec4 a = texture(V, q), b = texture(V, q + vec3(0, 0, 1. / 3.)), c = texture(V, q + vec3(0, 0, 2. / 3.));
  vec3 w = n * n;
  vec2 s = w.x * (n.x > 0. ? a.xz : a.yw) + w.y * (n.y > 0. ? b.xz : b.yw) + w.z * (n.z > 0. ? c.xz : c.yw);
  return (RED * s.x + AMBER * s.y) * smoothstep(-1., 2., scan - p.x);
}
vec3 beam(vec3 p) { float d = p.x - scan; return vec3(.35, .62, 1.) * exp(-d * d * 5.) * .55 * smoothstep(-1., 1., p.x) * smoothstep(31., 29., p.x); }
vec3 ground(vec3 p, vec3 rd, out float F) {
  F = .05 + .95 * pow(1. - max(0., -rd.y), 5.);
  bool inside = p.x > -1. && p.x < 31. && p.z > -1. && p.z < 25.;
  return vec3(.020, .022, .026) * near(p, UP) * 2.2 + (inside ? beam(p) * .10 : vec3(0));
}
vec3 haze(vec3 c, float t) { return mix(c, BG, 1. - exp(-pow(max(0., t - 17.) / 17., 1.6))); }
void show(vec3 c) {
  vec3 x = max(vec3(0), c - .0002);
  float l = max(x.r, max(x.g, x.b)); x *= (1. - exp(-l * 1.25)) / max(l, 1e-5);
  l = max(x.r, max(x.g, x.b)); x = mix(x, vec3(l), smoothstep(.75, 1., l) * .18);
  x = mix(12.92 * x, 1.055 * pow(max(x, 1e-6), vec3(1. / 2.4)) - .055, step(.0031308, x));
  o = vec4(x + (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - .5) / 255., 1);   // зерно прячет полосы на тёмном
}`;

const BOX_F = `${LIGHT}
in vec3 wp, wn; flat in vec4 box; flat in float glow, on;
void main() {
  vec3 eye = vec3(cp.x, cp.y * mir, cp.z), d = wp - eye, rd = normalize(d);
  vec3 q = vec3(wp.x - box.x, wp.y - box.z, wp.z - box.y); float b = .035;       // фаска: край ловит свет
  vec3 e = vec3(smoothstep(HF - b, HF, abs(q.x)) * sign(q.x), smoothstep(-b, 0., q.y), smoothstep(HF - b, HF, abs(q.z)) * sign(q.z));
  vec3 n = normalize(wn + e * .9 * (1. - abs(wn))), r = reflect(rd, n);
  float nv = max(0., dot(-rd, n)), p5 = pow(1. - nv, 5.);
  ivec2 side = ivec2(floor(box.xy + wn.xz));
  float wall = wn.y > .5 || side.x < 0 || side.y < 0 || side.x > ${DAYS - 1} || side.y > ${HOURS - 1} ? 0. : texelFetch(D, side, 0).x;
  float open = mix(1., .30, smoothstep(0., .7, wall - wp.y)) * mix(.55, 1., smoothstep(0., .8, wp.y + wn.y));
  float F = .30 + .70 * p5;
  vec3 dark = vec3(.115, .125, .145) * (near(wp + n * .2, n) * 1.5 + .05 * open) + F * (sky(r) * open + near(wp + n * .2, r) * .55);
  vec3 c = dark;
  if (box.w > .5) {
    float f = mix(1.55, .16, pow(clamp(wp.y / box.z, 0., 1.), .75));
    vec3 hot = (box.w > 1.5 ? RED : AMBER) * f * mix(.30, 1.08, nv) * glow + (.07 + .93 * p5) * sky(r) * open;
    c = mix(dark, hot, on);
  } else c *= glow;
  c += beam(wp) * (.25 + .75 * wn.y);
  if (mir < 0.) {                                                    // отражение в полу: чем дальше от основания, тем слабее
    vec3 real = vec3(wp.x, -wp.y, wp.z) - cp, ray = normalize(real), hit = cp + ray * (cp.y / -ray.y);
    float G; vec3 g = ground(hit, ray, G);
    c = g + G * mix(sky(reflect(ray, UP)), c, exp(-wp.y * .42)) * 1.25;
    show(haze(c, distance(cp, hit)));
  } else show(haze(c, length(d)));
}`;

const FAR_V = `#version 300 es
void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2. - 1., 0, 1); }`;
const FAR_F = `${LIGHT}
uniform vec2 size;
void main() {
  vec2 s = (gl_FragCoord.xy / size * 2. - 1. - fr.zw) / fr.xy;
  vec3 rd = normalize(cf + cr * s.x * TAN * ${ASPECT.toFixed(6)} + cu * s.y * TAN);
  if (rd.y > -.001) { show(BG); return; }
  float t = cp.y / -rd.y, F; vec3 c = ground(cp + rd * t, rd, F);
  show(haze(c + F * sky(reflect(rd, UP)), t));
}`;

const sub = (a, b) => a.map((v, i) => v - b[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = a => { const l = Math.hypot(...a); return a.map(v => v / l); };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), out = t => 1 - (1 - clamp(t, 0, 1)) ** 4, both = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };

/** Сколько света дают соседи в каждой точке города, отдельно по шести направлениям. Считаем один раз. */
function lightmap(cells) {
  const X = 60, Z = 48, Y = 12, v = new Float32Array(X * Z * Y * 3 * 4), lamps = [];
  for (const c of cells) if (c.kind) for (let j = 0; j < 3; j++) {
    const t = (j + .5) / 3; lamps.push([c.x, t * c.h, c.z, (1.55 - 1.39 * t ** .75) * .26 * c.h / Math.PI, c.kind === 2 ? 0 : 2]);
  }
  for (let y = 0; y < Y; y++) for (let z = 0; z < Z; z++) for (let x = 0; x < X; x++) {
    const px = (x + .5) / 2, py = (y + .5) * .75, pz = (z + .5) / 2, i = (z * X + x) * 4;
    for (const [lx, ly, lz, power, k] of lamps) {
      const a = lx - px, b = ly - py, c = lz - pz, r = a * a + b * b + c * c + .25;
      if (r > 90) continue;
      const w = power / (r * Math.sqrt(r));
      v[y * X * Z * 4 + i + k + (a > 0 ? 0 : 1)] += Math.abs(a) * w;
      v[(y + Y) * X * Z * 4 + i + k + (b > 0 ? 0 : 1)] += Math.abs(b) * w;
      v[(y + 2 * Y) * X * Z * 4 + i + k + (c > 0 ? 0 : 1)] += Math.abs(c) * w;
    }
  }
  return {X, Z, Y: Y * 3, v};
}

function build(canvas, card, cells, open, weak) {
  const g = canvas.getContext("webgl2", {antialias: true, alpha: false, powerPreference: "high-performance"});
  if (!g) throw new Error("WebGL 2 недоступен");
  const program = (vs, fs) => {
    const p = g.createProgram();
    for (const [type, text] of [[g.VERTEX_SHADER, vs], [g.FRAGMENT_SHADER, fs]]) {
      const s = g.createShader(type); g.shaderSource(s, text); g.compileShader(s);
      if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(s));
      g.attachShader(p, s);
    }
    g.linkProgram(p);
    if (!g.getProgramParameter(p, g.LINK_STATUS)) throw new Error(g.getProgramInfoLog(p));
    const at = {}; return {p, u: n => at[n] ??= g.getUniformLocation(p, n)};
  };
  const boxes = program(BOX_V, BOX_F), far = program(FAR_V, FAR_F);

  // пять граней коробки без дна
  const verts = [], face = (n, a, b) => { for (const [s, t] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) { const p = n.map((v, i) => v + a[i] * s + b[i] * t); verts.push(p[0], (p[1] + 1) / 2, p[2], ...n); } };
  face([1, 0, 0], [0, 0, 1], [0, 1, 0]); face([-1, 0, 0], [0, 0, 1], [0, 1, 0]); face([0, 0, 1], [1, 0, 0], [0, 1, 0]); face([0, 0, -1], [1, 0, 0], [0, 1, 0]); face([0, 1, 0], [1, 0, 0], [0, 0, 1]);
  const attr = (i, size, stride, offset, each) => { g.enableVertexAttribArray(i); g.vertexAttribPointer(i, size, g.FLOAT, false, stride, offset); g.vertexAttribDivisor(i, each); };
  g.bindVertexArray(g.createVertexArray());
  g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array(verts), g.STATIC_DRAW); attr(0, 3, 24, 0, 0); attr(1, 3, 24, 12, 0);
  g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array(cells.flatMap(c => [c.x, c.z, c.h, c.kind])), g.STATIC_DRAW); attr(2, 4, 16, 0, 1);
  const live = new Float32Array(cells.length * 2), liveBuffer = g.createBuffer();
  g.bindBuffer(g.ARRAY_BUFFER, liveBuffer); g.bufferData(g.ARRAY_BUFFER, live, g.DYNAMIC_DRAW); attr(3, 2, 8, 0, 1);

  const smooth = (t, f) => { for (const k of [g.TEXTURE_MIN_FILTER, g.TEXTURE_MAG_FILTER]) g.texParameteri(t, k, f); for (const k of [g.TEXTURE_WRAP_S, g.TEXTURE_WRAP_T]) g.texParameteri(t, k, g.CLAMP_TO_EDGE); };
  const map = lightmap(cells), tall = new Float32Array(DAYS * HOURS);
  for (const c of cells) tall[Math.floor(c.z) * DAYS + Math.floor(c.x)] = c.h;
  g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_3D, g.createTexture());
  g.texImage3D(g.TEXTURE_3D, 0, g.RGBA16F, map.X, map.Z, map.Y, 0, g.RGBA, g.FLOAT, map.v); smooth(g.TEXTURE_3D, g.LINEAR); g.texParameteri(g.TEXTURE_3D, g.TEXTURE_WRAP_R, g.CLAMP_TO_EDGE);
  g.activeTexture(g.TEXTURE1); g.bindTexture(g.TEXTURE_2D, g.createTexture());
  g.texImage2D(g.TEXTURE_2D, 0, g.R32F, DAYS, HOURS, 0, g.RED, g.FLOAT, tall); smooth(g.TEXTURE_2D, g.NEAREST);

  // ---------- камера ----------
  let W = 0, H = 0, sharp = Math.min(devicePixelRatio || 1, 1.75), time = calm.matches || played ? 99 : 0, last = 0, raf = 0, slow = 0, frames = 0;
  let cam = {}, fr = [1, 1, 0, 0], hover = -1;
  const look = {x: 0, y: 0, tx: 0, ty: 0}, focus = cells.map(() => 1);
  function resize() {
    W = canvas.clientWidth; H = canvas.clientHeight;
    if (!W || !H) return;
    canvas.width = Math.round(W * sharp); canvas.height = Math.round(H * sharp);
    const s = W <= 640 ? .56 * H / 9 : Math.max(W / 16, H / 9), w = 16 * s, h = 9 * s, down = H <= 760 && W > 640 ? 96 : 0;
    fr = [w / W, h / H, (2 * (W - w) * .62 + w) / W - 1, h / H - 1 - 2 * down / H];
    if (time > 90 && !timer) rest(1200);                              // вернулись с другой вкладки
    kick();
  }
  function aim() {
    const far = 1 - out(time / 3), side = look.x * 1.5 - far * 3, up = look.y * .7 + far * 1.6;
    const f0 = unit(sub(AIM, EYE)), r0 = unit(cross([0, 1, 0], f0));
    const eye = [EYE[0] + r0[0] * side - f0[0] * far * 3, EYE[1] + up, EYE[2] + r0[2] * side - f0[2] * far * 3];
    const f = unit(sub(AIM, eye)), r = unit(cross([0, 1, 0], f));
    cam = {eye, f, r, u: cross(f, r)};
  }
  const spot = p => { const d = sub(p, cam.eye), z = dot(d, cam.f); return [((dot(d, cam.r) / (FOV * ASPECT) * fr[0] / z + fr[2]) + 1) / 2 * W, (1 - (dot(d, cam.u) / FOV * fr[1] / z + fr[3])) / 2 * H]; };
  function under(x, y) {                                              // какой столбик под курсором
    const s = [((x / W) * 2 - 1 - fr[2]) / fr[0] * FOV * ASPECT, (1 - (y / H) * 2 - fr[3]) / fr[1] * FOV];
    const d = cam.f.map((v, i) => v + cam.r[i] * s[0] + cam.u[i] * s[1]), e = cam.eye;
    let best = -1, near = 1e9;
    cells.forEach((c, i) => {
      const pad = HALF + .08, lo = [c.x - pad, 0, c.z - pad], hi = [c.x + pad, c.h, c.z + pad];
      let a = 0, b = 1e9;
      for (let k = 0; k < 3; k++) { const p = (lo[k] - e[k]) / d[k], q = (hi[k] - e[k]) / d[k]; a = Math.max(a, Math.min(p, q)); b = Math.min(b, Math.max(p, q)); }
      if (a < b && a < near) { near = a; best = i; }
    });
    return best;
  }

  // ---------- карточка у столбика ----------
  const [when, sum, risk, scheme, more, hint] = ["when", "sum", "risk", "scheme", "more", "hint"].map(n => card.querySelector("." + n));
  function select(i, self = false) {                                 // self: карточку открыл показ, а не человек
    if (i === hover) return;
    hover = i;
    card.classList.toggle("self", self);
    card.classList.toggle("on", i >= 0);
    canvas.style.cursor = i >= 0 && cells[i].caseNo ? "pointer" : "";
    if (i >= 0) {
      const c = cells[i];
      when.textContent = c.when; sum.textContent = c.sum; risk.textContent = `Риск ${c.risk}, ${c.level}`; risk.dataset.kind = c.kind;
      scheme.textContent = c.caseNo ? `Дело ${c.caseNo}. ${c.scheme}` : ""; more.textContent = c.more; hint.hidden = !c.caseNo;
    }
    kick();
  }
  function place() {
    if (hover < 0) return;
    const c = cells[hover], [x, y] = spot([c.x, c.h, c.z]), w = card.offsetWidth, h = card.offsetHeight;
    let left = x - w / 2, top = y - h - 14;
    if (top < 72) { top = clamp(y, 72, H - h - 12); left = x + (x + w + 40 < W ? 28 : -w - 28); }      // высокий столбик: карточка сбоку
    card.style.transform = `translate(${Math.round(clamp(left, 12, W - w - 12))}px, ${Math.round(clamp(top, 12, H - h - 12))}px)`;
  }

  // ---------- кадр ----------
  function draw() {
    const scan = time > 90 ? 99 : -3 + 38 * both((time - 1) / 1.7);
    aim();
    cells.forEach((c, i) => { live[i * 2] = time > 90 ? 1 : out((time - c.x * .028 - c.z * .008) / .9); live[i * 2 + 1] = focus[i]; });
    g.bindBuffer(g.ARRAY_BUFFER, liveBuffer); g.bufferSubData(g.ARRAY_BUFFER, 0, live);
    g.viewport(0, 0, canvas.width, canvas.height);
    const set = (p, mirror) => {
      g.useProgram(p.p); g.uniform1i(p.u("V"), 0); g.uniform1i(p.u("D"), 1); g.uniform1f(p.u("scan"), scan); g.uniform1f(p.u("mir"), mirror); g.uniform4f(p.u("fr"), ...fr);
      g.uniform3f(p.u("cp"), ...cam.eye); g.uniform3f(p.u("cr"), ...cam.r); g.uniform3f(p.u("cu"), ...cam.u); g.uniform3f(p.u("cf"), ...cam.f);
    };
    g.disable(g.DEPTH_TEST); set(far, 1); g.uniform2f(far.u("size"), canvas.width, canvas.height); g.drawArrays(g.TRIANGLES, 0, 3);
    g.enable(g.DEPTH_TEST);
    for (const mirror of [-1, 1]) { g.clear(g.DEPTH_BUFFER_BIT); set(boxes, mirror); g.drawArraysInstanced(g.TRIANGLES, 0, 30, cells.length); }
    place();
  }
  function tick(now) {
    raf = 0;
    if (!canvas.isConnected || !W || !H) return;
    const dt = Math.min((now - (last || now - 16)) / 1000, .05), wait = now - last;
    if (last && wait < 500 && ++frames <= 24) {                       // слабая видеокарта: меньше точек, а если не помогло, снимок
      slow += wait;
      if (frames === 12 && slow / 12 > 34 && sharp > 1) { sharp = 1; frames = 0; slow = 0; resize(); }
      if (frames === 24 && slow / 24 > 110) return weak();
    }
    last = now;
    let moving = false;
    if (time < 3.2) { time += dt; moving = true; } else if (time < 90) { time = 99; played = true; rest(300); }
    const k = 1 - Math.exp(-dt * 5);
    for (const a of ["x", "y"]) { const d = look["t" + a] - look[a]; if (Math.abs(d) > .0008) { look[a] += d * k; moving = true; } }
    const mine = hover >= 0 ? cells[hover] : null;
    focus.forEach((v, i) => {
      const c = cells[i], to = !mine ? 1 : i === hover ? (c.kind ? 1.3 : 2.4) : mine.caseNo && c.caseNo === mine.caseNo ? 1.15 : mine.kind && c.kind ? .6 : 1;
      if (Math.abs(to - v) > .004) { focus[i] = v + (to - v) * (1 - Math.exp(-dt * 14)); moving = true; } else focus[i] = to;
    });
    draw();
    if (moving) kick(); else last = 0;
  }
  const kick = () => { raf ||= requestAnimationFrame(tick); };

  // ---------- показ: пока мышь не трогают, карточки дел открываются сами, по одной ----------
  let timer = 0, turns = calm.matches ? 1 : 8, turn = 0;
  const rest = ms => { if (W <= 640) return; clearTimeout(timer); timer = turns > 0 ? setTimeout(guide, ms) : 0; };
  function guide() {
    timer = 0;
    if (!W || document.hidden) return rest(2000);
    const best = new Map();                                          // самый высокий столбик каждого дела, которому на экране хватает места
    cells.forEach((c, i) => { const [x, y] = spot([c.x, c.h, c.z]); if (c.caseNo && c.h > 1.2 && x > W * (W > 900 ? .56 : .24) && x < W * (W > 900 ? .86 : .76) && y > H * .25 && y < H * .9 && !(cells[best.get(c.caseNo)]?.h >= c.h)) best.set(c.caseNo, i); });
    const list = [...best.values()].sort((a, b) => cells[a].caseNo - cells[b].caseNo);
    if (!list.length) return;
    select(-1);
    timer = setTimeout(() => {
      const next = list[turn++ % list.length];
      turns--;
      if (!calm.matches) { look.tx = clamp((cells[next].x - 17) / 12, -.7, .7); look.ty = turn % 2 ? .25 : -.1; }
      select(next, true); rest(4600);
    }, 260);
  }
  card.onpointerenter = () => { clearTimeout(timer); timer = 0; };
  card.onpointerleave = () => rest(6000);
  card.onclick = () => { if (hover >= 0 && cells[hover].caseNo) open(cells[hover].caseNo); };

  // ---------- мышь и палец ----------
  const local = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const onMove = e => {                                              // камера слушает всю страницу, чтобы не обрываться над текстом
    if (e.pointerType !== "mouse" || calm.matches || !W) return;
    look.tx = clamp(e.clientX / innerWidth * 2 - 1, -1, 1); look.ty = clamp(1 - e.clientY / innerHeight * 2, -1, 1); kick();
  };
  addEventListener("pointermove", onMove, {passive: true});
  canvas.onpointermove = e => {
    if (time < 2.6 || e.pointerType !== "mouse") return;
    clearTimeout(timer); timer = 0; aim();
    const i = under(...local(e));
    if (i >= 0 || !card.classList.contains("self")) select(i);        // к карточке из показа можно дойти мышью
  };
  canvas.onclick = e => {
    if (W <= 640 || time < 2.6) return;                               // на телефоне карточка закрыла бы загрузку файла
    clearTimeout(timer); timer = 0; aim();
    const i = under(...local(e));
    if (e.pointerType !== "mouse" && i !== hover) return select(i);   // первое касание показывает карточку, второе открывает дело
    if (i >= 0 && cells[i].caseNo) open(cells[i].caseNo);
  };
  canvas.onpointerleave = () => { if (time < 90) return; if (!card.classList.contains("self")) select(-1); rest(6000); };

  const watch = new ResizeObserver(resize); watch.observe(canvas);
  return () => { clearTimeout(timer); turns = 0; watch.disconnect(); removeEventListener("pointermove", onMove); cancelAnimationFrame(raf); g.getExtension("WEBGL_lose_context")?.loseContext(); };
}

export default function ({data, parentElement, setTriggerValue}) {
  const was = shown.get(parentElement);
  if (was) return was;
  const root = parentElement.querySelector(".city"), canvas = root.querySelector("canvas");
  const photo = () => { root.classList.add("photo"); };
  canvas.setAttribute("aria-label", data.alt);
  let stop = () => {};
  try {
    const cells = data.cells.map(([x, z, amount, risk, level, kind, when, sum, caseNo, more]) => ({x: x + .5, z: z + .5, h: Math.min(8.2, .12 + Math.sqrt(amount / 9e5) * 7), risk, level, kind, when, sum, caseNo, more, scheme: data.schemes[caseNo - 1]}));
    stop = build(canvas, root.querySelector(".card"), cells, n => setTriggerValue("open", n), () => { photo(); stop(); });
    canvas.addEventListener("webglcontextlost", () => { if (canvas.isConnected) photo(); });
  } catch (e) { console.warn("Первый экран: показываю снимок.", e.message); photo(); }
  const end = () => { shown.delete(parentElement); stop(); };
  shown.set(parentElement, end);
  return end;
}
