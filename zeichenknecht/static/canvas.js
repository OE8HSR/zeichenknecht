"use strict";
/* ---------- Drawing area ---------- */
/* "base" holds the pale lines that are still to come, "ink" the finished ones, "cv" shows both */
const cv = $("#cv"), cx = cv.getContext("2d"), base = document.createElement("canvas"), ink = document.createElement("canvas");

/* How many quarter turns clockwise the drawing is rotated on the paper, 0 to 3 */
const quarters = (s) => (Math.round(s.rotate / 90) % 4 + 4) % 4;

/* Size of the paper as it is shown: [width, height] */
function paper() {
  const s = S.cur.settings, m = S.cur.meta, [short, long] = [...s.paper].sort((a, b) => a - b);
  /* "auto" follows the drawing. While a turned one is still being computed, the paper is turned already */
  const odd = m && (quarters(s) - quarters(m.settings)) % 2 !== 0;
  const wide = s.orient === "landscape" || s.orient === "auto" && m && m.settings.paper[0] > m.settings.paper[1] !== odd;
  return wide ? [long, short] : [short, long];
}

/* Fit the whole paper between the text above and the bar below */
function fit() {
  const [w, h] = S.cur ? paper() : [297, 420], W = cv.clientWidth, H = cv.clientHeight, info = $("#info"), dock = $("#dock");
  const small = H < 460, gap = small ? 7 : 16;
  const top = info.offsetHeight ? info.offsetTop + info.offsetHeight + gap : 12;
  const low = (dock.offsetHeight ? H - dock.offsetTop : 0) + gap;
  const k = Math.max(.05, Math.min((W - (small ? 24 : 72)) / w, (H - top - low) / h));
  S.view = { k, x: (W - w * k) / 2, y: top + (H - top - low - h * k) / 2, auto: true };
}

function strokes(c, L, from, to, col, alpha) {
  const v = S.view, r = devicePixelRatio, { off, p } = L;
  c.setTransform(v.k * r, 0, 0, v.k * r, v.x * r, v.y * r);
  c.strokeStyle = col;
  c.globalAlpha = alpha;
  c.lineWidth = Math.max(.3, .8 / v.k);
  c.lineJoin = c.lineCap = "round";
  for (let i = from; i < to;) {
    c.beginPath();
    for (const e = Math.min(to, i + 400); i < e; i++) {
      let a = off[i];
      const b = off[i + 1];
      c.moveTo(p[2 * a], p[2 * a + 1]);
      for (a++; a < b; a++) c.lineTo(p[2 * a], p[2 * a + 1]);
    }
    c.stroke();
  }
  c.globalAlpha = 1;
}

/* How many lines of each layer are drawn already, in the simulation or on the real plotter?
   With several passes this is the current round */
function progress() {
  const layers = usable().filter((l) => !look(l).off && S.data[l.id]), j = S.st.job;
  if (S.sim.on) {
    let left = S.sim.t;
    return layers.map((l) => {
      const L = S.data[l.id], r = { l, L, n: 0 }, t = left % l.seconds;
      if (left >= seconds(l)) r.n = L.n;
      else if (left > 0) {
        r.round = Math.floor(left / l.seconds);
        let a = 0, b = L.n;
        while (a < b) {
          const m = a + b >> 1;
          if (L.t[m] + L.w[m] <= t) a = m + 1;
          else b = m;
        }
        r.n = a;
        if (a < L.n) {
          r.part = Math.min(1, Math.max(0, (t - L.t[a]) / Math.max(L.w[a], .001)));
          r.head = t >= L.t[a];
        }
        r.t = t;
      }
      left -= seconds(l);
      return r;
    });
  }
  if (j && j.file === S.cur.id && j.plan === S.shown) {
    return layers.map((l) => {
      const L = S.data[l.id], done = (S.cur.progress[l.id] || {}).done;
      if (l.id === j.layer) return { l, L, n: j.path < j.paths ? j.path % L.n : L.n, part: j.way };
      return { l, L, n: done ? L.n : 0 };
    });
  }
  return layers.map((l) => ({ l, L: S.data[l.id], n: S.data[l.id].n }));
}

let want = false, redo = false;
function draw(full) {
  redo = redo || !!full;
  if (want) return;
  want = true;
  requestAnimationFrame(() => {
    want = false;
    const f = redo;
    redo = false;
    paint(f);
  });
}

function paint(full) {
  const r = devicePixelRatio, W = Math.round(cv.clientWidth * r), H = Math.round(cv.clientHeight * r);
  if (!W) return;
  if (cv.width !== W || cv.height !== H) {
    cv.width = W;
    cv.height = H;
    full = true;
    if (S.view && S.view.auto) S.view = null;
  }
  if (!S.view) {
    fit();
    full = true;
  } else if (S.view.auto) {
    const o = S.view;
    fit();
    if (Math.abs(o.k - S.view.k) > 1e-6 || Math.abs(o.x - S.view.x) > .01) full = true;
  }
  const v = S.view, ps = S.cur && S.cur.meta && S.pens ? progress() : [], sum = ps.map((p) => p.l.id + look(p.l).color).join();
  if (full || !S.ink || S.ink.sum !== sum) {
    for (const c of [base, ink]) {
      c.width = W;
      c.height = H;
    }
    const b = base.getContext("2d"), all = ps.every((p) => p.n === p.L.n);
    if (!all) ps.forEach((p) => strokes(b, p.L, 0, p.L.n, look(p.l).color, .16));
    S.ink = { sum, all, n: {}, k: v.k, x: v.x, y: v.y };
  }
  if (ps.some((p) => p.n < (S.ink.n[p.l.id] || 0)) || S.ink.all && ps.some((p) => p.n < p.L.n)) {
    S.ink = null;
    return paint(true);
  }
  const ic = ink.getContext("2d");
  for (const p of ps) {
    const a = S.ink.n[p.l.id] || 0;
    if (p.n > a) {
      strokes(ic, p.L, a, p.n, look(p.l).color, 1);
      S.ink.n[p.l.id] = p.n;
    }
  }

  cx.setTransform(1, 0, 0, 1, 0, 0);
  cx.clearRect(0, 0, W, H);
  if (!S.cur) {
    cx.font = `${16 * r}px -apple-system,system-ui,sans-serif`;
    cx.fillStyle = "#8a8a90";
    cx.textAlign = "center";
    cx.fillText(S.pens ? t("canvas.empty") : "", W / 2, H / 2);
    $("#info").textContent = "";
    return;
  }

  /* paper with the margin */
  const [w, h] = paper(), m = S.cur.settings.margin;
  cx.setTransform(v.k * r, 0, 0, v.k * r, v.x * r, v.y * r);
  cx.shadowColor = "#00000026";
  cx.shadowBlur = 26 * r;
  cx.shadowOffsetY = 6 * r;
  cx.fillStyle = "#fff";
  cx.fillRect(0, 0, w, h);
  cx.shadowColor = "transparent";
  cx.lineWidth = 1 / v.k;
  cx.strokeStyle = "#a9cdf5";
  cx.setLineDash([5 / v.k, 4 / v.k]);
  if (m > 0 && 2 * m < Math.min(w, h)) cx.strokeRect(m, m, w - 2 * m, h - 2 * m);
  cx.setLineDash([]);

  /* the prepared lines, moved along while zooming */
  const q = v.k / S.ink.k;
  cx.globalAlpha = S.cur.stale ? .35 : 1;
  cx.setTransform(q, 0, 0, q, (v.x - S.ink.x * q) * r, (v.y - S.ink.y * q) * r);
  cx.drawImage(base, 0, 0);
  cx.drawImage(ink, 0, 0);
  cx.globalAlpha = 1;

  /* the pen */
  cx.setTransform(v.k * r, 0, 0, v.k * r, v.x * r, v.y * r);
  let head = null;
  const cur = S.sim.on && ps.find((p) => p.t !== undefined && p.n < p.L.n);
  if (cur) head = simulatedPen(cur, v, w);
  else if (!S.sim.on && S.st.homed && S.st.pos) {
    ps.filter((p) => p.part > 0 && p.n < p.L.n).forEach((p) => partOfLine(p, v));
    const [x, y] = onPaper();
    head = S.cur.meta && S.cur.meta.turned ? [w - y, x] : [x, y];
  }
  if (head) {
    cx.beginPath();
    cx.arc(...head, 5 / v.k, 0, 7);
    cx.fillStyle = "#ff3b30";
    cx.fill();
    cx.lineWidth = 2 / v.k;
    cx.strokeStyle = "#fff";
    cx.stroke();
  }
  if (S.lasso && S.lasso.length > 1) {
    cx.beginPath();
    S.lasso.forEach((q, i) => cx[i ? "lineTo" : "moveTo"](...q));
    cx.closePath();
    cx.fillStyle = "#0071e322";
    cx.fill();
    cx.lineWidth = 2 / v.k;
    cx.strokeStyle = "#0071e3";
    cx.stroke();
  }
  const wideWindow = cv.clientWidth > 560, meta = S.cur.meta, info = [t("canvas.paper", { width: w, height: h })];
  if (meta && wideWindow) info.push(t("canvas.scale", { percent: Math.round(meta.scale) }));
  if (meta && meta.turned && wideWindow) info.push(t("canvas.turned"));
  if (meta && topSide()) info.push(t(SIDES[topSide()][2]));
  $("#info").textContent = info.join(", ");
}

/* What the plotter knows about the zero point belongs to one drawing. Without a cross it is the paper corner */
const zeroPoint = () => {
  const id = S.cur && S.cur.id, { shift = [0, 0], cross = false } = (S.st.sheets || {})[id] || {};
  return { shift, cross, origin: cross ? S.st.mark : [0, 0], atZero: !!S.st.atZero && S.st.sheet === id };
};
/* Position of the real pen, counted from the paper corner */
const onPaper = () => [0, 1].map((i) => S.st.pos[i] - S.st.zero[i] - zeroPoint().shift[i]);
/* The same, counted from the zero point: 0 / 0 means exactly there */
const fromZero = () => onPaper().map((v, i) => v - zeroPoint().origin[i]);

/* Draw the line the simulation is working on and return where its pen is */
function simulatedPen(cur, v, w) {
  const { L, n } = cur, P = L.p, a = L.off[n], at = (i) => [P[2 * i], P[2 * i + 1]];
  if (!cur.head) {
    /* still travelling to the next line */
    const s = n ? at(a - 1) : cur.round ? at(L.off[L.n] - 1) : [S.cur.meta.turned ? w : 0, 0],
      e = at(a),
      t0 = n ? L.t[n - 1] + L.w[n - 1] : 0;
    const f = Math.min(1, Math.max(0, (cur.t - t0) / Math.max(.001, L.t[n] - t0)));
    return [s[0] + (e[0] - s[0]) * f, s[1] + (e[1] - s[1]) * f];
  }
  return partOfLine(cur, v);
}

/* Draw the beginning of a line that is not finished yet and return where it ends */
function partOfLine(cur, v) {
  const { L, n } = cur, P = L.p, a = L.off[n], b = L.off[n + 1], at = (i) => [P[2 * i], P[2 * i + 1]];
  let len = 0;
  for (let i = a + 1; i < b; i++) len += Math.hypot(P[2 * i] - P[2 * i - 2], P[2 * i + 1] - P[2 * i - 1]);
  let rest = len * cur.part, head = at(a);
  cx.beginPath();
  cx.strokeStyle = look(cur.l).color;
  cx.lineWidth = Math.max(.3, .8 / v.k);
  cx.moveTo(...head);
  for (let i = a + 1; i < b; i++) {
    const [x0, y0] = at(i - 1), [x1, y1] = at(i), d = Math.hypot(x1 - x0, y1 - y0);
    if (d >= rest) {
      const f = d ? rest / d : 1;
      head = [x0 + (x1 - x0) * f, y0 + (y1 - y0) * f];
      cx.lineTo(...head);
      break;
    }
    rest -= d;
    head = [x1, y1];
    cx.lineTo(x1, y1);
  }
  cx.stroke();
  return head;
}

new ResizeObserver(() => draw(true)).observe($("#stage"));

/* ---------- Zoom and move ---------- */
let sharpTimer;
const moved = () => {
  draw();
  clearTimeout(sharpTimer);
  sharpTimer = setTimeout(() => draw(true), 130);
};
function zoom(f, x, y) {
  const v = S.view;
  if (!v) return;
  const k = Math.min(80, Math.max(.2, v.k * f));
  S.view = { k, x: x - (x - v.x) * k / v.k, y: y - (y - v.y) * k / v.k };
  moved();
}
const at = (e) => {
  const r = cv.getBoundingClientRect();
  return [e.clientX - r.left, e.clientY - r.top];
};
cv.addEventListener("wheel", (e) => {
  e.preventDefault();
  zoom(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0018)), ...at(e));
}, { passive: false });
$$("[data-z]").forEach((b) =>
  b.onclick = () => {
    if (+b.dataset.z) zoom(+b.dataset.z, cv.clientWidth / 2, cv.clientHeight / 2);
    else {
      S.view = null;
      draw(true);
    }
  }
);

const fingers = new Map();
cv.onpointerdown = (e) => {
  try {
    cv.setPointerCapture(e.pointerId);
  } catch { /* not supported for this pointer */ }
  if (S.lasso) S.lasso = fingers.size ? [] : [spot(e)];
  fingers.set(e.pointerId, at(e));
};
cv.onpointermove = (e) => {
  const o = fingers.get(e.pointerId);
  if (!o || !S.view) return;
  const n = at(e);
  if (S.lasso && fingers.size === 1) {
    if (S.lasso.length && Math.hypot(n[0] - o[0], n[1] - o[1]) > 3) {
      S.lasso.push(spot(e));
      fingers.set(e.pointerId, n);
      draw();
    }
    return;
  }
  if (fingers.size === 2) {
    const q = [...fingers].find(([i]) => i !== e.pointerId)[1];
    zoom(Math.hypot(n[0] - q[0], n[1] - q[1]) / Math.max(1, Math.hypot(o[0] - q[0], o[1] - q[1])), q[0], q[1]);
  } else {
    S.view = { k: S.view.k, x: S.view.x + n[0] - o[0], y: S.view.y + n[1] - o[1] };
    moved();
  }
  fingers.set(e.pointerId, n);
};
cv.onpointerup = (e) => {
  fingers.delete(e.pointerId);
  if (S.lasso && !fingers.size) enclose();
};
cv.onpointercancel = (e) => fingers.delete(e.pointerId);

/* ---------- Circle lines to make a layer ---------- */
const spot = (e) => {
  if (!S.view) fit();
  const [x, y] = at(e);
  return [(x - S.view.x) / S.view.k, (y - S.view.y) / S.view.k];
};
const lossHint = () => Object.keys(S.cur.progress || {}).length ? " " + t("layers.progress_lost") : "";
function lasso(on) {
  S.lasso = on ? [] : null;
  $("#stage").classList.toggle("lasso", on);
  document.body.classList.toggle("lasso", on);
  $("#lasso-bar").hidden = !on;
  $("#info").style.visibility = on ? "hidden" : "";
  draw();
}
$("#lasso").onclick = () => {
  if (S.cur.stale) return toast(t("layers.wait_for_preview"));
  stopSim();
  lasso(true);
};
$("#lasso-end").onclick = () => lasso(false);

const within = (x, y, q) => {
  let r = false;
  for (let i = 0, j = q.length - 1; i < q.length; j = i++) {
    if ((q[i][1] > y) !== (q[j][1] > y) && x < (q[j][0] - q[i][0]) * (y - q[i][1]) / (q[j][1] - q[i][1]) + q[i][0]) r = !r;
  }
  return r;
};

async function enclose() {
  let q = S.lasso;
  if (q.length < 3) {
    S.lasso = [];
    draw();
    return;
  }
  while (q.length > 180) q = q.filter((_, i) => i % 2 === 0);
  let n = 0;
  for (const l of usable()) {
    const L = S.data[l.id];
    if (!L) continue;
    for (let i = 0; i < L.n; i++) {
      let all = 0, hit = 0;
      for (let k = L.off[i]; k < L.off[i + 1]; k++) {
        all++;
        hit += within(L.p[2 * k], L.p[2 * k + 1], q);
      }
      n += hit > all / 2;
    }
  }
  if (!n) {
    S.lasso = [];
    draw();
    return toast(t("layers.nothing_circled"), true);
  }
  const own = S.cur.meta.layers.filter((l) => l.own && l.paths).map((l) => l.name);
  let k = usable().length + 1;
  while (S.cur.meta.layers.some((l) => l.name === t("layers.n", { n: k }))) k++;
  const fresh = t("layers.n", { n: k });
  const to = await choose(t("layers.circled", { count: n }) + lossHint(), [
    [t("layers.to_new", { name: fresh }), fresh],
    ...own.map((name) => [t("layers.to_existing", { name }), name]),
    ...(own.length ? [[t("layers.to_original"), ""]] : []),
    [t("cancel"), null],
  ]);
  if (to !== null) {
    /* back from paper to file coordinates, so that the layer survives other paper settings */
    const [a, b, c, d, e, f] = S.cur.meta.xf, D = a * e - b * d;
    const poly = q.map(([x, y]) => [(e * (x - c) - b * (y - f)) / D, (a * (y - f) - d * (x - c)) / D]);
    S.cur.settings.areas = [...(S.cur.settings.areas || []), { to, poly }];
    changed();
  }
  lasso(false);
}

/* ---------- Simulation ---------- */
const total = () => usable().filter((l) => !look(l).off).reduce((a, l) => a + seconds(l), 0);
function clock() {
  const T = S.cur && S.cur.meta && S.pens ? total() : 0;
  $("#clock").textContent = !T
    ? ""
    : S.sim.on
    ? t("sim.clock", { now: dur(S.sim.t), all: dur(T) })
    : t("sim.duration", { all: dur(T) });
  $("#time").value = S.sim.on && T ? S.sim.t / T * 1000 : 1000;
  $("#from").hidden = !S.sim.on || S.sim.playing || !!S.st.job;
  $("#play").disabled = $("#time").disabled = !T;
  ranges();
}
function playIcon() {
  const p = S.sim.playing, b = $("#play");
  b.innerHTML = svg(ICON[p ? "pause" : "play"]);
  b.title = t(p ? "sim.pause" : "sim.play");
  b.setAttribute("aria-label", b.title);
}
function stopSim() {
  S.sim.playing = false;
  S.sim.on = false;
  playIcon();
  clock();
}

let lastFrame = 0;
function tick(now) {
  if (!S.sim.playing) return;
  S.sim.t += Math.min(.1, (now - lastFrame) / 1000) * +$("#rate").value;
  lastFrame = now;
  if (S.sim.t >= total()) {
    stopSim();
    draw();
    return;
  }
  clock();
  draw();
  requestAnimationFrame(tick);
}
$("#play").onclick = () => {
  const s = S.sim;
  if (s.playing) {
    s.playing = false;
    playIcon();
    clock();
    return;
  }
  if (!s.on) s.t = 0;
  s.on = s.playing = true;
  playIcon();
  lastFrame = performance.now();
  requestAnimationFrame(tick);
  clock();
};
$("#time").oninput = (e) => {
  const v = +e.target.value;
  if (v >= 1000) {
    stopSim();
    draw();
    return;
  }
  S.sim.on = true;
  S.sim.playing = false;
  S.sim.t = v / 1000 * total();
  playIcon();
  clock();
  draw();
};
$("#from").onclick = async () => {
  const p = progress().find((p) => p.t !== undefined && p.n < p.L.n);
  if (!p) return;
  const round = roundText(p.round + 1, passes(p.l)), name = label(p.l) + (round ? `, ${round}` : "");
  if (await ask(t("sim.ask_from_here", { layer: name, line: p.n + 1, lines: p.L.n }), t("sim.from_here"))) {
    plot([p.l], p.round * p.L.n + p.n);
  }
};
