// Лента переводов: вверх сумма, вниз риск. Окно [a, b] в секундах от начала файла двигают мышь, кнопки, даты и полоска внизу.
// Числа готовит look.timeline(), здесь только показ. Идея полоски с окном: Brush из Evil Charts (MIT), код свой.
const HOUR = 3600, DAY = 86400, R = 8;
const STEPS = [60, 300, 600, 900, 1800, HOUR, 2 * HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 3 * DAY, 7 * DAY, 14 * DAY, 30 * DAY, 91 * DAY, 365 * DAY];
const MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(" ");
const LEVELS = ["низкий", "средний", "высокий"], COLOR = ["#666d78", "#f0b850", "#ff7d6b"];
const font = (n, w = 400) => `${w} ${n}px "Golos Text", "Segoe UI", sans-serif`;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), out = t => 1 - (1 - clamp(t, 0, 1)) ** 4, two = n => String(n).padStart(2, "0");
const group = n => String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, "\u00a0"), money = n => group(n) + "\u00a0₸";
const plural = (n, one, few, many) => `${group(n)} ${n % 10 === 1 && n % 100 !== 11 ? one : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? few : many}`;
const calm = matchMedia("(prefers-reduced-motion: reduce)"), touch = matchMedia("(hover: none)");
const shown = new WeakMap();

export default function ({data, parentElement, setTriggerValue}) {
  const was = shown.get(parentElement);
  if (was) { was.send = setTriggerValue; return was.end; }
  const me = {send: setTriggerValue};
  const $ = s => parentElement.querySelector(s), root = $(".line"), c = $(".main"), g = c.getContext("2d"), map = $(".map"), m = $(".mini"), mg = m.getContext("2d"), pane = $(".pane"), tip = $(".tip");
  const T = data.rows.map(([t, sum, risk, v, id, from, to, n]) => ({t, sum, risk, v, id, from, to, n})), SPAN = data.span, MIN = Math.min(600, SPAN / 4);
  const most = data.most, risky = T.map((d, i) => i).filter(i => T[i].v), loud = [...risky].sort((i, j) => T[j].v - T[i].v || T[j].sum - T[i].sum);
  let a = 0, b = SPAN, W = 0, H = 0, L = 92, now = -1, born = 0, raf = 0, move = null, v = 0, last = 0, grab = null, area = null;
  const fingers = new Map();
  c.setAttribute("aria-label", data.alt);

  // ---------- время словами ----------
  const at = t => new Date((data.start + t) * 1000), clock = d => `${two(d.getUTCHours())}:${two(d.getUTCMinutes())}`;
  const day = (d, year) => `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}${year ? " " + d.getUTCFullYear() : ""}`, iso = d => d.toISOString().slice(0, 10);
  const whole = t => Math.abs((data.start + t) / DAY - Math.round((data.start + t) / DAY)) < 1e-6;
  function words() {
    const p = at(a), q = at(b), e = at(b - 1);
    if (whole(a) && whole(b) || b - a > 3 * DAY) {
      if (iso(p) === iso(e)) return day(p, true);
      const same = p.getUTCMonth() === e.getUTCMonth() && p.getUTCFullYear() === e.getUTCFullYear();
      return same ? `${p.getUTCDate()}–${day(e, true)}` : `${day(p, p.getUTCFullYear() !== e.getUTCFullYear())} – ${day(e, true)}`;
    }
    return iso(p) === iso(e) ? `${day(p)}, ${clock(p)}–${clock(q)}` : `${day(p)}, ${clock(p)} – ${day(q)}, ${clock(q)}`;
  }

  // ---------- рисунок ----------
  const base = () => H - 82, top = 34, px = t => L + (t - a) / (b - a) * (W - L - R), up = s => Math.max(2, Math.sqrt(s / most) * (base() - top));
  const time = x => a + (x - L) / (W - L - R) * (b - a);
  const from = t => { let i = 0, j = T.length; while (i < j) { const k = i + j >> 1; if (T[k].t < t) i = k + 1; else j = k; } return i; };
  function width(i, j) {                                              // толщина по самым тесным местам окна, чтобы соседние столбики не слипались
    if (j - i > 1500) return 2;
    const gaps = [];
    for (let k = i + 1; k < j; k++) gaps.push((T[k].t - T[k - 1].t) / (b - a) * (W - L));
    return gaps.length ? clamp(gaps.sort((x, y) => x - y)[gaps.length >> 2] * .6, 2, 12) : 12;
  }
  function draw(t) {
    const k = devicePixelRatio || 1, i0 = from(a - (b - a) * .01), i1 = from(b + (b - a) * .01), wide = width(i0, i1), grown = !born || t - born > 760;
    g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W, H); g.font = font(13); g.textBaseline = "middle";
    // сетка времени
    const step = STEPS.find(s => s / (b - a) * (W - L) >= (s < DAY ? 62 : 74)) ?? STEPS.at(-1), zero = Math.floor(data.start / DAY) * DAY - data.start;
    g.textAlign = "center";
    for (let q = zero + Math.ceil((a - zero) / step) * step; q <= b; q += step) {
      const x = px(q), d = at(q), midnight = whole(q), text = midnight ? `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()].slice(0, 3)}` : clock(d), w = g.measureText(text).width / 2;
      g.fillStyle = midnight && step < DAY ? "rgba(238,239,241,.22)" : "rgba(238,239,241,.07)"; g.fillRect(Math.round(x), top - 10, 1, H - 34 - top + 10);
      if (x >= L - 1 && x + w <= W) { g.fillStyle = midnight && step < DAY ? "#eeeff1" : "#a0a5ae"; g.fillText(text, x, H - 12); }
    }
    g.textAlign = "right";
    for (const [s, text] of data.sums) { const y = base() - up(s); g.fillStyle = "rgba(238,239,241,.07)"; g.fillRect(L, y, W - L, 1); g.fillStyle = "#a0a5ae"; g.fillText(text, L - 12, y); }
    g.fillStyle = "#a0a5ae"; g.fillText("Риск", L - 12, base() + 26); g.fillStyle = "rgba(238,239,241,.24)"; g.fillRect(L, base(), W - L, 1);
    // переводы: сначала обычные, поверх них рискованные
    g.save(); g.beginPath(); g.rect(L - 6, 0, W - L + 6, H); g.clip();
    const one = now >= 0 ? T[now] : null;
    for (let level = 0; level < 3; level++) for (let i = i0; i < i1; i++) {
      const d = T[i];
      if (d.v !== level) continue;
      const x = px(d.t), h = up(d.sum) * (grown ? 1 : out((t - born - (x - L) / (W - L) * 260) / 480)), s = d.v ? Math.max(3, wide) : wide;
      const on = !one || d === one || one.n && d.n === one.n;
      g.globalAlpha = on ? 1 : .32; g.fillStyle = COLOR[d.v];
      if (s >= 5) { g.beginPath(); g.roundRect(x - s / 2, base() - h, s, h, [Math.min(3, h), Math.min(3, h), 0, 0]); g.fill(); } else g.fillRect(x - s / 2, base() - h, s, h);
      if (d.v) { g.globalAlpha *= .5; g.fillRect(x - s / 2, base() + 5, s, d.risk * .4); }
    }
    g.globalAlpha = 1;
    if (one) { const x = px(one.t), s = Math.max(3, wide) / 2 + 3; g.strokeStyle = "#eeeff1"; g.lineWidth = 1.5; g.beginPath(); g.roundRect(x - s, base() - up(one.sum) - 3, s * 2, up(one.sum) + 3, 4); g.stroke(); }
    if (grown) names(i0, i1);
    if (area) { const x = Math.min(area[0], area[1]), w = Math.abs(area[1] - area[0]); g.fillStyle = "rgba(127,182,230,.16)"; g.fillRect(x, top - 10, w, base() - top + 52); g.fillStyle = "#7fb6e6"; g.fillRect(x, top - 10, 1, base() - top + 52); g.fillRect(x + w, top - 10, 1, base() - top + 52); }
    g.restore();
    return !grown;
  }
  function names(i0, i1) {                                            // подпись ставим, только если ей хватает места
    const used = [], named = new Set(), near = b - a <= 3 * DAY; let tried = 0;
    g.font = font(13, 500); g.textAlign = "center"; g.fillStyle = "#eeeff1";
    for (const i of loud) {
      if (i < i0 || i >= i1) continue;
      if (++tried > 60) break;
      const d = T[i], first = d.n && !named.has(d.n);
      const texts = first ? near ? [`Дело ${d.n}, ${money(d.sum)}`, `Дело ${d.n}`] : [`Дело ${d.n}`] : near ? [money(d.sum)] : [];
      for (const text of texts) {
        const w = g.measureText(text).width / 2, x = clamp(px(d.t), L + w, W - w), y = base() - up(d.sum) - 13, box = [x - w - 7, y - 10, x + w + 7, y + 10];
        if (px(d.t) < L || used.some(u => u[0] < box[2] && box[0] < u[2] && u[1] < box[3] && box[1] < u[3])) continue;
        let busy = false;
        for (let j = from(time(box[0])); j < i1 && T[j].t <= time(box[2]) && !busy; j++) busy = base() - up(T[j].sum) < box[3];
        if (busy) continue;
        g.fillText(text, x, y); used.push(box); if (d.n) named.add(d.n); break;
      }
    }
  }
  function mini() {                                                   // весь файл в миниатюре: рисуем один раз на размер
    const k = devicePixelRatio || 1, w = m.clientWidth, h = m.clientHeight;
    m.width = w * k; m.height = h * k; mg.setTransform(k, 0, 0, k, 0, 0); mg.clearRect(0, 0, w, h);
    for (let level = 0; level < 3; level++) for (const d of T) if (d.v === level) { const y = Math.max(2, Math.sqrt(d.sum / most) * (h - 8)); mg.fillStyle = COLOR[level]; mg.globalAlpha = level ? .95 : .6; mg.fillRect(d.t / SPAN * w - .75, h - 2 - y, level ? 2 : 1.5, y); }
  }

  // ---------- подписи вокруг ленты ----------
  const presets = [...parentElement.querySelectorAll("[data-span]")], dates = [...parentElement.querySelectorAll("input")];
  presets.forEach(p => { p.hidden = +p.dataset.span && +p.dataset.span >= SPAN * .9; });
  $(".dates").hidden = SPAN < 2 * DAY;
  dates.forEach(d => { d.min = iso(at(0)); d.max = iso(at(SPAN - 1)); });
  const full = () => b - a > SPAN * .999;
  function text() {
    let n = 0, high = 0, sum = 0;
    for (let i = from(a), e = b >= SPAN ? T.length : from(b); i < e; i++) { n++; sum += T[i].sum; if (T[i].v === 2) high++; }
    $(".when").textContent = words();
    $(".what").textContent = data.total > T.length ? `На ленте ${plural(T.length, "перевод", "перевода", "переводов")} из ${group(data.total)}: все рискованные и самые крупные. Высокий риск у ${group(high)}`
      : n ? `${plural(n, "перевод", "перевода", "переводов")} на ${money(sum)}, ${high ? "высокий риск у " + group(high) : "высокого риска нет"}` : "Переводов нет";
    $(".how").textContent = touch.matches ? full() ? "Проведите пальцем по ленте, чтобы выбрать период" : "Листайте ленту пальцем, двумя меняйте масштаб"
      : full() ? "Выделите мышью период, чтобы приблизить его. Ctrl и колесо тоже меняют масштаб" : "Тяните ленту мышью, чтобы листать. Ctrl и колесо меняют масштаб";
    presets.forEach(p => p.setAttribute("aria-pressed", +p.dataset.span ? !full() && Math.abs(b - a - p.dataset.span) < 1 : full()));
    dates.forEach((d, i) => { if (!d.matches(":focus")) d.value = iso(at(i ? b - 1 : a)); });
    $(".less").disabled = full(); $(".more").disabled = b - a <= MIN * 1.001;
    pane.style.left = a / SPAN * 100 + "%"; pane.style.right = (1 - b / SPAN) * 100 + "%"; pane.classList.toggle("thin", (b - a) / SPAN * map.clientWidth < 18);
    root.classList.toggle("full", full());
  }

  // ---------- движение окна ----------
  const kick = () => { raf ||= requestAnimationFrame(tick); };
  function set(p, q) {
    const s = clamp(q - p, MIN, SPAN); p = clamp(p + (q - p - s) / 2, 0, SPAN - s);
    a = p; b = p + s; kick();
  }
  function go(p, q, smooth = true) {                                  // кнопки и даты ведут плавно: видно, куда уехало окно
    const s = clamp(q - p, MIN, SPAN); p = clamp(p, 0, SPAN - s); v = 0; hide();
    if (!smooth || calm.matches) { move = null; return set(p, p + s); }
    move = {a, b, p, q: p + s, t: performance.now()}; kick();
  }
  function tick(t) {
    raf = 0;
    if (!c.isConnected || !W) { last = 0; return; }
    const dt = last ? Math.min(t - last, 50) : 16; last = t;
    if (move) {
      const k = out((t - move.t) / 320), s = Math.exp(Math.log(move.b - move.a) * (1 - k) + Math.log(move.q - move.p) * k), e = (move.b - move.a) - (move.q - move.p);
      const f = Math.abs(e) > 1 ? ((move.b - move.a) - s) / e : k;    // край и ширина меняются согласованно, точка интереса не прыгает
      a = move.a + (move.p - move.a) * f; b = a + s;
      if (k >= 1) { a = move.p; b = move.q; move = null; }
    } else if (v && !grab) {
      const p = a; set(a + v * dt, b + v * dt); v *= Math.exp(-dt / 140);
      if (Math.abs(v) * (W - L) / (b - a) < .02 || a === p) v = 0;
    }
    const more = draw(t); text(); if (now >= 0) place();
    if (more || move || v) kick(); else last = 0;
  }
  const zoom = (k, x = null) => { const t = x === null ? (now >= 0 ? T[now].t : (a + b) / 2) : time(clamp(x, L, W - R)), s = clamp((b - a) * k, MIN, SPAN), r = (t - a) / (b - a); return [t - r * s, t - r * s + s]; };

  // ---------- карточка перевода ----------
  function pick(i) {
    if (i === now) return;
    now = i; tip.classList.toggle("on", i >= 0); c.classList.toggle("hot", i >= 0 && !!T[i].n);
    if (i >= 0) {
      const d = T[i], put = (s, x) => { $(s).textContent = x; };
      put(".t-when", `${day(at(d.t))}, ${clock(at(d.t))}`); put(".t-sum", money(d.sum)); put(".t-risk", `Риск ${d.risk}, ${LEVELS[d.v]}`); $(".t-risk").dataset.v = d.v;
      put(".t-who", `${d.from} → ${d.to}`); put(".t-id", d.id + (d.n ? `, дело ${d.n}. ${data.schemes[d.n - 1]}` : "")); put(".t-open", d.n ? `Открыть дело ${d.n}` : "");
    }
    kick();
  }
  const hide = () => pick(-1);
  function place() {
    const x = c.offsetLeft + px(T[now].t), w = tip.offsetWidth, W1 = root.clientWidth;
    tip.style.transform = `translate(${Math.round(clamp(x + 16 + w < W1 - 8 ? x + 16 : x - w - 16, 8, W1 - w - 8))}px, ${c.offsetTop + 8}px)`;
  }
  function under(x) {
    let best = -1, near = 10;
    for (let i = from(time(x - 12)), e = from(time(x + 12)); i < e; i++) { const far = Math.abs(px(T[i].t) - x) - T[i].v * 2; if (far < near) { near = far; best = i; } }
    return best;
  }
  const open = i => { if (i >= 0 && T[i].n) me.send("open", T[i].n); };

  // ---------- мышь и пальцы на ленте ----------
  const spot = e => e.clientX - c.getBoundingClientRect().left;
  c.onpointerdown = e => {
    if (e.button) return;
    const x = spot(e); c.setPointerCapture(e.pointerId); fingers.set(e.pointerId, x); move = null; v = 0;
    if (fingers.size === 2) { const [p, q] = [...fingers.values()]; area = null; hide(); grab = {pinch: Math.max(20, Math.abs(p - q)), s: b - a, t: time((p + q) / 2)}; }
    else grab = {x, t: time(x), at: performance.now(), moved: false, select: full()};
  };
  c.onpointermove = e => {
    const x = spot(e);
    if (fingers.has(e.pointerId)) fingers.set(e.pointerId, x);
    if (!grab) { if (e.pointerType === "mouse") pick(x < L ? -1 : under(x)); return; }
    if (grab.pinch) {
      const [p, q] = [...fingers.values()], s = clamp(grab.s * grab.pinch / Math.max(20, Math.abs(p - q)), MIN, SPAN), r = ((p + q) / 2 - L) / (W - L - R);
      return set(grab.t - r * s, grab.t - r * s + s);
    }
    if (!grab.moved && Math.abs(x - grab.x) < 5) return;
    if (!grab.moved) { grab.moved = true; hide(); root.classList.add("drag"); grab.last = x; grab.at = performance.now(); }
    if (grab.select) { area = [clamp(grab.x, L, W - R), clamp(x, L, W - R)]; return kick(); }
    const t = performance.now(), step = -(x - grab.last) / (W - L - R) * (b - a);
    set(a + step, b + step); v = step / Math.max(8, t - grab.at); grab.last = x; grab.at = t;
  };
  const drop = e => {
    fingers.delete(e.pointerId);
    const g0 = grab; grab = null; root.classList.remove("drag");
    if (!g0 || g0.pinch) return;
    if (e.type === "pointercancel") { area = null; v = 0; return kick(); }
    if (area) { const [p, q] = area.map(time).sort((x, y) => x - y), w = Math.abs(area[1] - area[0]); area = null; return w > 8 ? go(p, q) : kick(); }
    if (g0.moved) { if (performance.now() - g0.at > 60 || calm.matches) v = 0; return kick(); }
    const i = under(spot(e));
    if (e.pointerType !== "mouse" && i !== now) return pick(i);       // палец: первое касание показывает карточку, второе открывает дело
    open(i);
  };
  c.onpointerup = drop; c.onpointercancel = drop;
  c.onpointerleave = () => { if (!grab) hide(); };
  c.ondblclick = e => { if (under(spot(e)) < 0) go(...zoom(.4, spot(e))); };
  c.addEventListener("wheel", e => {                                  // обычное колесо листает страницу, как и на графе
    const side = e.shiftKey && !e.deltaX ? e.deltaY : e.deltaX, unit = e.deltaMode ? 16 : 1;
    if (e.ctrlKey || e.metaKey) { e.preventDefault(); move = null; v = 0; hide(); set(...zoom(Math.exp(clamp(e.deltaY * unit, -120, 120) * (Math.abs(e.deltaY) < 40 ? .012 : .0028)), spot(e))); }
    else if (Math.abs(side) > Math.abs(e.shiftKey ? 0 : e.deltaY) && !full()) { e.preventDefault(); move = null; hide(); const s = side * unit / (W - L - R) * (b - a); set(a + s, b + s); }
  }, {passive: false});
  c.onkeydown = e => {                                                // клавиатура: без плавности, чтобы не ждать
    const at0 = risky.indexOf(now);
    if (e.key === "Escape") hide();
    else if (e.key === "Enter" && now >= 0) open(now);
    else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && risky.length) {
      const d = e.key === "ArrowRight" ? 1 : -1, seen = risky.findIndex(i => T[i].t >= a);
      const i = risky[at0 < 0 ? Math.max(0, seen) : (at0 + d + risky.length) % risky.length], s = b - a;
      if (T[i].t < a + s * .04 || T[i].t > b - s * .04) set(T[i].t - s / 2, T[i].t + s / 2);
      pick(i);
    } else if (e.key === "+" || e.key === "=") set(...zoom(.6)); else if (e.key === "-") set(...zoom(1 / .6)); else if (e.key === "0") set(0, SPAN); else return;
    e.preventDefault();
  };
  c.onblur = hide;

  // ---------- кнопки, даты и полоска внизу ----------
  $(".more").onclick = () => go(...zoom(.5)); $(".less").onclick = () => go(...zoom(2));
  presets.forEach(p => p.onclick = () => {
    const s = +p.dataset.span;
    if (!s) return go(0, SPAN);
    const i = b - a > s ? loud.find(i => T[i].t >= a && T[i].t <= b) : undefined, mid = i === undefined ? (a + b) / 2 : T[i].t;      // приближаемся к самому крупному рискованному
    const unit = s >= DAY ? DAY : 600, zero = Math.floor(data.start / DAY) * DAY - data.start;
    go(...(p => [p, p + s])(s === DAY ? zero + Math.floor((mid - zero) / DAY) * DAY : zero + Math.round((mid - s / 2 - zero) / unit) * unit));
  });
  dates.forEach(d => d.onchange = () => {
    const [p, q] = dates.map(x => x.value ? Date.parse(x.value + "T00:00Z") / 1000 - data.start : NaN);
    if (Number.isNaN(p) || Number.isNaN(q)) return text();
    const lo = Math.max(0, Math.min(p, q)), hi = Math.min(SPAN, Math.max(p, q) + DAY);
    if (hi - lo >= MIN) go(lo, hi); else { d.blur(); text(); }
  });
  let hold = null;
  const mark = e => { const r = map.getBoundingClientRect(); return clamp((e.clientX - r.left) / r.width, 0, 1) * SPAN; };
  const side = (e, t) => { const w = map.clientWidth, reach = e.pointerType === "mouse" ? 8 : 18, l = Math.abs(t - a) / SPAN * w, r = Math.abs(t - b) / SPAN * w; if (l + r < reach * 3 && !full()) return Math.min(l, r) <= reach || t > a && t < b ? "pane" : "new"; return Math.min(l, r) <= reach ? l < r ? "a" : "b" : t > a && t < b && !full() ? "pane" : "new"; };
  map.onpointerdown = e => { if (e.button) return; const t = mark(e); map.setPointerCapture(e.pointerId); move = null; v = 0; hide(); hold = {kind: side(e, t), t, a, b, moved: false, x: e.clientX}; };
  map.onpointermove = e => {
    const t = mark(e);
    if (!hold) { map.dataset.at = side(e, t); return; }
    if (!hold.moved && Math.abs(e.clientX - hold.x) < 3) return;
    hold.moved = true;
    if (hold.kind === "pane") { const p = clamp(hold.a + t - hold.t, 0, SPAN - (hold.b - hold.a)); a = p; b = p + hold.b - hold.a; }
    else { const fix = hold.kind === "a" ? hold.b : hold.kind === "b" ? hold.a : hold.t, p = Math.min(fix, t), q = Math.max(fix, t); if (q - p >= MIN) { a = p; b = q; } }
    kick();
  };
  map.onpointerup = e => { const h = hold; hold = null; if (h && !h.moved && h.kind === "new" && !full()) { const s = b - a; go(h.t - s / 2, h.t + s / 2); } };
  map.onpointercancel = () => { hold = null; };

  const watch = new ResizeObserver(() => {
    W = c.clientWidth; H = c.clientHeight;
    if (!W || !H) return;
    const k = devicePixelRatio || 1; L = W < 560 ? 84 : 92; root.style.setProperty("--left", L + "px"); c.width = W * k; c.height = H * k;
    if (!born && !calm.matches) born = performance.now();
    mini(); kick();
  });
  text();
  document.fonts.load(font(13), "Ая0₸№→").finally(() => watch.observe(c));
  me.end = () => { shown.delete(parentElement); watch.disconnect(); cancelAnimationFrame(raf); };
  shown.set(parentElement, me);
  return me.end;
}
