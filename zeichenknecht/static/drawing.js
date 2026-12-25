"use strict";
/* ---------- 1 Drawing: files ---------- */
const files = run(async () => {
  S.files = await api("files");
  listFiles();
});
const fileSize = (n) => n > 1e6 ? nf(n / 1e6, 1) + " MB" : nf(Math.ceil(n / 1e3)) + " KB";

function listFiles() {
  $("#no-files").hidden = S.files.length > 0;
  $("#files").replaceChildren(...S.files.map((f) => {
    const cur = S.cur && S.cur.id === f.id, thumb = cur && S.cur.meta && !S.cur.stale ? S.cur.plan : f.thumb;
    const pic = el("span", { className: "pic" }), noPicture = () => pic.innerHTML = svg(ICON.file);
    if (thumb) pic.append(el("img", { src: `/api/files/${f.id}/plans/${thumb}/thumb.png`, alt: "", onerror: noPicture }));
    else noPicture();
    const when = new Date(f.added * 1000);
    const about = el(
      "span",
      {},
      el("b", { textContent: f.name.replace(/\.svg$/i, "") }),
      el("small", { textContent: `${fileSize(f.size)}, ${dayOf(when)} ${timeOfDay(when)}` }),
    );
    return el(
      "li",
      { className: cur ? "on" : "" },
      el("button", { className: "open", title: f.name, onclick: () => load(f.id) }, pic, about),
      iconBtn("trash", t("drawing.delete_file", { name: f.name }), run(() => removeFile(f))),
    );
  }));
}

async function removeFile(f) {
  if (!await ask(t("drawing.ask_delete", { name: f.name }), t("delete"), true)) return;
  await api("files/" + f.id, "DELETE");
  if (S.cur && S.cur.id === f.id) {
    S.cur = null;
    S.data = {};
    S.view = null;
    loadNo++;
    clearTimeout(waitTimer);
    stopSim();
    showLayers();
    plotPanel();
    $("#warn").hidden = $("#busy").hidden = true;
    go("drawing");
    draw(true);
  }
  files();
}

function upload(list) {
  const queue = [...list],
    next = () => {
      const f = queue.shift();
      if (!f) {
        $("#up").hidden = true;
        return;
      }
      const x = new XMLHttpRequest(), bar = $("#up progress"), failed = (why) => toast(`${f.name}: ${why}`, true);
      $("#up").hidden = false;
      bar.value = 0;
      go("drawing");
      x.open("POST", "/api/files?name=" + encodeURIComponent(f.name));
      x.setRequestHeader("X-Zeichenknecht", "1");
      x.upload.onprogress = (e) => bar.value = e.loaded / e.total * 100;
      x.onload = () => {
        let r = {};
        try {
          r = JSON.parse(x.responseText);
        } catch { /* no answer we understand */ }
        if (r.ok) {
          files();
          load(r.id);
        } else failed(tm(r.error) || t("drawing.upload_failed"));
        next();
      };
      x.onerror = () => {
        failed(t("drawing.upload_interrupted"));
        next();
      };
      x.send(f);
    };
  next();
}
$("#file").onchange = (e) => {
  upload(e.target.files);
  e.target.value = "";
};
for (const type of ["dragover", "dragleave", "drop"]) {
  addEventListener(type, (e) => {
    e.preventDefault();
    $("#drop").classList.toggle("over", type === "dragover");
    if (type === "drop") upload(e.dataTransfer.files);
  });
}

/* ---------- Open a drawing and wait for its plan ---------- */
let loadNo = 0, waitTimer; /* only the latest request counts */
const load = run(async (id) => {
  const no = ++loadNo;
  clearTimeout(waitTimer);
  const d = await api("files/" + id);
  if (no === loadNo) await accept(d, no);
});

async function accept(d, no) {
  const fresh = !S.cur || S.cur.id !== d.id, same = !fresh && S.cur.plan === d.plan && S.shown === d.plan;
  if (fresh) {
    S.data = {};
    S.shown = S.view = S.swap = null;
    if (S.lasso) lasso(false);
  }
  const oldMeta = !fresh && S.cur.meta;
  S.cur = d;
  if (fresh) stopSim();
  if (!d.meta && oldMeta) {
    d.meta = oldMeta;
    d.stale = true;
  } /* keep showing the old lines meanwhile */
  showSettings();
  $("#next-step").hidden = !NEXT[S.tab];
  const p = d.planner,
    box = $("#busy"),
    refresh = () => {
      showLayers();
      plotPanel();
      draw(true);
    };
  box.hidden = p.state === "done" || p.state === "error";
  if (p.state === "error") {
    if (fresh || !oldMeta) d.meta = null;
    if (!d.meta) S.data = {};
    $("#warn").hidden = false;
    $("#warn").textContent = tm(p.error);
    listFiles();
    return refresh();
  }
  if (p.state !== "done") {
    box.querySelector("span").textContent = t(p.stage || "stage.start");
    box.querySelector("progress").value = p.pct || 0;
    $("#warn").hidden = true;
    if (fresh) listFiles();
    refresh();
    waitTimer = setTimeout(() => no === loadNo && load(d.id), 500);
    return;
  }
  $("#warn").hidden = !d.meta.warnings.length;
  $("#warn").textContent = d.meta.warnings.map(tm).join("\n");
  if (!same) {
    const data = {};
    await Promise.all(d.meta.layers.filter((l) => l.paths).map(async (l) => data[l.id] = await layerData(d, l)));
    if (no !== loadNo) return;
    S.data = data;
    S.shown = d.plan;
    S.ink = null;
    S.sim.t = 0;
    stopSim();
  }
  listFiles();
  refresh();
  clock();
}

/* The lines of a layer: n lines, off = first point of each line, t = start time, w = drawing time, p = points */
async function layerData(d, l) {
  const r = await fetch(`/api/files/${d.id}/plans/${d.plan}/l${l.id}.bin`);
  if (!r.ok) throw new Error(t("drawing.no_preview"));
  const buffer = await r.arrayBuffer(), [n, points] = new Uint32Array(buffer, 0, 2);
  let at = 8;
  const take = (Type, count) => {
    const a = new Type(buffer, at, count);
    at += 4 * count;
    return a;
  };
  const off = take(Uint32Array, n + 1),
    t = take(Float32Array, n),
    w = take(Float32Array, n),
    p = take(Float32Array, points * 2);
  return { n, off, t, w, p };
}

/* ---------- 2 Paper and all other settings of a drawing ---------- */
const FORMATS = [
  ["A1", 594, 841],
  ["A2", 420, 594],
  ["A3", 297, 420],
  ["A4", 210, 297],
  ["A5", 148, 210],
  ["A6", 105, 148],
  ["B6", 125, 176],
  ["Letter", 215.9, 279.4],
  ["Tabloid", 279.4, 431.8],
  ["30 × 40", 300, 400],
  ["24 × 30", 240, 300],
  ["20 × 20", 200, 200],
  ["10 × 15", 100, 150],
];
const PRESETS = [
  { speed: 30, accel: 150, travelSpeed: 120, travelAccel: 300, liftMs: 200, dropMs: 200 },
  { speed: 50, accel: 200, travelSpeed: 150, travelAccel: 400, liftMs: 150, dropMs: 150 },
  { speed: 80, accel: 400, travelSpeed: 200, travelAccel: 600, liftMs: 110, dropMs: 110 },
];
const needFile = () => {
  toast(t("drawing.choose_first"));
  go("drawing");
};

/* Does the paper lie sideways in the machine? null = it does not fit at all. Same rule as sideways() in planner.py */
function sideways(w, h) {
  const [mw, mh] = S.machine;
  for (const spare of [.5, 3]) {
    if (w <= mw + spare && h <= mh + spare) return false;
    if (h <= mw + spare && w <= mh + spare) return true;
  }
  return null;
}

const liesSideways = (w, h) => sideways(w, h) ?? h > S.machine[1];

/* Where the top edge of the drawing lies in the plotter: 0 back, 1 right, 2 front, 3 left */
const SIDES = [
  ["sheet.top_back", "sheet.picture_back", "canvas.top_back"],
  ["sheet.top_right", "sheet.picture_right", "canvas.top_right"],
  ["sheet.top_front", "sheet.picture_front", "canvas.top_front"],
  ["sheet.top_left", "sheet.picture_left", "canvas.top_left"],
];
const topSide = () => S.cur ? (quarters(S.cur.settings) + (liesSideways(...paper()) ? 3 : 0)) % 4 : 0;

/* Turn the paper together with the drawing by a quarter, so that the picture stays at its place on the paper */
function quarterTurn(s) {
  const [, h] = paper(), odd = quarters(s) % 2, page = S.cur.meta && S.cur.meta.page;
  const free = !s.fit && !s.center && page ? h - page[odd ? 0 : 1] * s.scale / 100 : 0;
  [s.dx, s.dy] = [+(free - s.dy).toFixed(3), s.dx];
  s.rotate = (quarters(s) + 1) % 4 * 90;
  if (s.orient !== "auto") s.orient = s.orient === "portrait" ? "landscape" : "portrait";
}

/* Next way to put the paper in. Paper that fits only one way has two of them, all other paper has four */
const turnPaper = run(async () => {
  if (!S.cur) return needFile();
  const { id, progress } = S.cur, begun = Object.keys(progress || {}).length > 0;
  if (begun && usable().some((l) => !(progress[l.id] || {}).done) && !await ask(t("paper.ask_turn"), t("paper.turn"))) return;
  /* the paper is put in again: nothing is drawn on it, and an old correction of the zero point would be wrong */
  if (begun || (S.st.sheets || {})[id]) await api(`files/${id}/progress`, "DELETE");
  if (!S.cur || S.cur.id !== id) return;
  S.cur.progress = {};
  const before = topSide();
  do quarterTurn(S.cur.settings); while (topSide() === before);
  S.view = null;
  changed();
});
$$(".turn").forEach((b) => b.onclick = turnPaper);

let formats = [];
function buildFormats() {
  formats = FORMATS.filter(([, w, h]) => sideways(w, h) !== null);
  const k = 38 / Math.max(...formats.map(([, , h]) => h));
  const button = (name, w, h, onclick) => {
    const box = w
      ? `width:${Math.max(9, w * k)}px;height:${Math.max(12, h * k)}px`
      : "width:27px;height:38px;border-style:dashed";
    const b = el(
      "button",
      { onclick: () => S.cur ? onclick() : needFile() },
      el("i", { style: box }),
      el("span", { textContent: name }),
    );
    b.dataset.f = `${w},${h}`;
    return b;
  };
  $("#formats").replaceChildren(
    ...formats.map(([name, w, h]) =>
      button(name, w, h, () => {
        S.cur.settings.paper = [w, h];
        S.own = false;
        changed();
      })
    ),
    button(t("paper.custom"), 0, 0, () => {
      S.own = true;
      showSettings();
      $("#own input").focus();
    }),
  );
}

function showSettings() {
  sheet();
  if (!S.cur) return;
  const s = S.cur.settings, count = S.cur.meta && S.cur.meta.count;
  for (const i of $$("[data-s]")) {
    if (i === document.activeElement && i.type !== "checkbox") continue;
    const v = s[i.dataset.s];
    if (i.type === "checkbox") i.checked = v;
    else i.value = +(+v).toFixed(3);
  }
  for (const g of $$("[data-seg]")) {
    for (const b of g.children) {
      const on = b.dataset.v === String(s[g.dataset.seg]);
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on);
    }
  }
  const p = [...s.paper].sort((a, b) => a - b);
  if (!formats.some(([, w, h]) => w === p[0] && h === p[1])) S.own = true;
  $$("#formats button").forEach((b) => b.classList.toggle("on", b.dataset.f === (S.own ? "0,0" : p.join(","))));
  $("#own").hidden = !S.own;
  $$("#own input").forEach((i) => {
    if (i !== document.activeElement) i.value = p[i.dataset.p];
  });
  $$(".nofit").forEach((e) => e.hidden = s.fit);
  $$("#preset button").forEach((b) =>
    b.classList.toggle("on", Object.entries(PRESETS[b.dataset.v]).every(([k, v]) => +s[k] === v))
  );
  if (count) {
    $("[data-count=group]").textContent = t("layers.file_layers", { count: count.group });
    $("[data-count=color]").textContent = t("layers.file_colors", { count: count.color });
  }
  ranges();
}

let saveTimer;
function changed() {
  showSettings();
  draw(true);
  clearTimeout(saveTimer);
  clearTimeout(waitTimer);
  loadNo++; // an answer that is still on its way has the old settings
  const id = S.cur.id, s = S.cur.settings;
  saveTimer = setTimeout(
    run(async () => {
      const no = ++loadNo;
      clearTimeout(waitTimer);
      const d = await api(`files/${id}/settings`, "PUT", s);
      if (no === loadNo && S.cur && S.cur.id === id) await accept(d, no);
    }),
    450,
  );
}

$$("[data-s]").forEach((i) =>
  i.addEventListener("input", () => {
    if (!S.cur) return needFile();
    if (!i.checkValidity() || i.type !== "checkbox" && i.value === "") return;
    const k = i.dataset.s, v = i.type === "checkbox" ? i.checked : +i.value;
    S.cur.settings[k] = v;
    $$(`[data-s=${k}]`).forEach((x) => {
      if (x !== i) x.value = v;
    });
    changed();
  })
);
$$("[data-seg]").forEach((g) =>
  [...g.children].forEach((b) =>
    b.onclick = () => {
      if (!S.cur) return needFile();
      const v = b.dataset.v;
      S.cur.settings[g.dataset.seg] = v === "true" ? true : v === "false" ? false : isNaN(v) ? v : +v;
      changed();
    }
  )
);
$$("#own input").forEach((i) =>
  i.oninput = () => {
    if (!S.cur || !i.checkValidity() || !i.value) return;
    const p = [...S.cur.settings.paper].sort((a, b) => a - b);
    p[i.dataset.p] = +i.value;
    S.cur.settings.paper = p;
    changed();
  }
);
$$("#preset button").forEach((b) =>
  b.onclick = () => {
    if (!S.cur) return needFile();
    Object.assign(S.cur.settings, PRESETS[b.dataset.v]);
    changed();
  }
);

/* Picture of the machine from above with the paper in it. The carriage stands in the home corner: rail at the back,
   the arm sticks out to the back, the pen is above the corner of the paper. All sizes are scaled to a width of 430. */
function sheet() {
  const [mw, mh] = S.machine, u = 430 / mw, x = 62, y = 128, depth = mh * u;
  const [w, h] = S.cur ? paper() : (S.config ? S.config.models[S.config.config.model || "v3"].paper : [297, 420]);
  const turned = liesSideways(w, h), side = topSide();
  const a = Math.min(turned ? h : w, mw * 1.03) * u, b = Math.min(turned ? w : h, mh * 1.03) * u;
  const image = S.cur && S.cur.meta && !S.cur.stale
    ? `<image href="/api/files/${S.cur.id}/plans/${S.cur.plan}/thumb.png" width="${w * u}" height="${
      h * u
    }" preserveAspectRatio="none" transform="${turned ? `matrix(0 -1 1 0 ${x} ${y + w * u})` : `translate(${x} ${y})`}"/>`
    : "";
  /* the arrow points to the edge of the paper where the top of the drawing is */
  const edge = [[a / 2, 0], [a, b / 2], [a / 2, b], [0, b / 2]][side], tip = "M0 64V16M-11 28l11-12 11 12";
  const arrow = `<g transform="translate(${x + edge[0]} ${y + edge[1]}) rotate(${side * 90})">
    <path d="${tip}" stroke="#fff" stroke-width="9"/><path d="${tip}" stroke="var(--blue)" stroke-width="4"/></g>`;
  const motor = (cx) =>
    `<rect class="ax" x="${cx - 27}" y="38" width="54" height="54" rx="9"/><circle class="ax2" cx="${cx}" cy="65" r="14"/>`;
  const machine = `<rect class="ax" x="36" y="46" width="488" height="38" rx="6"/><path class="slot" d="M66 58H494M66 72H494"/>${
    motor(36)
  }${motor(524)}
    <rect class="ax" x="${x + 14}" y="-10" width="30" height="120" rx="5"/><rect class="ax2" x="${
    x + 2
  }" y="36" width="54" height="58" rx="8"/>
    <rect class="ax" x="${x - 13}" y="98" width="60" height="22" rx="6"/><circle class="pen" cx="${x}" cy="${y}" r="9"/>`;
  const picture = `<svg viewBox="0 0 560 ${y + depth + 41}" role="img" aria-label="${
    t(SIDES[side][1])
  }">
    <rect x="${x}" y="${y}" width="430" height="${depth}" rx="6" stroke="var(--faint)" stroke-dasharray="6 6"/>
    <rect x="${x}" y="${y}" width="${a}" height="${b}" rx="3" fill="#fff"/>${image}
    <rect x="${x}" y="${y}" width="${a}" height="${b}" rx="3" stroke="var(--blue)" stroke-width="2.5"/>${arrow}${machine}
    <text x="280" y="26">${t("sheet.back")}</text><text x="280" y="${y + depth + 30}">${t("sheet.front")}</text></svg>`;
  $$(".sheet").forEach((e) => e.innerHTML = picture);
  $$(".sheet-text").forEach((e) => e.textContent = t(SIDES[side][0]) + " " + t("sheet.corner"));
}
