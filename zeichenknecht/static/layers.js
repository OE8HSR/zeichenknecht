"use strict";
/* ---------- 3 Layers ---------- */
const usable = () => S.cur && S.cur.meta ? S.cur.meta.layers.filter((l) => l.paths) : [];

/* Pens without a name of their own are called "Pen 1", "Pen 2" ... in the language of the page */
const penName = (p) => p.name || t("pens.n", { n: S.pens.pens.indexOf(p) + 1 });
const penOf = (u) => S.pens.pens.find((p) => p.id === u.pen) || S.pens.pens[0];

/* Which pen draws a layer at first? "2-gold" gets the second pen, otherwise one after the other */
function firstPen(l, i) {
  const ps = S.pens.pens, m = !l.own && S.cur.meta.layerMode === "group" && /^\s*(\d+)/.exec(l.name), n = m ? +m[1] : 0;
  return (n >= 1 && n <= ps.length ? ps[n - 1] : ps[i % ps.length]).id;
}

/* If the layer is named after a colour ("2-gold"), it is shown in that colour */
const COLOR_WORDS = [
  ["dunkelblau|dark ?blue|navy", "#14286b"],
  ["hellblau|light ?blue", "#5aa9e6"],
  ["schwarz|black", "#1d1d1f"],
  ["gold", "#b88a1b"],
  ["silber|silver", "#9298a1"],
  ["blau|blue", "#1d4fd7"],
  ["rot|red", "#d9362b"],
  ["gr(ü|ue)n|green", "#1f8a4c"],
  ["gelb|yellow", "#e6b800"],
  ["orange", "#ee7a00"],
  ["violett|lila|purple|violet", "#7d3cd6"],
  ["rosa|pink", "#e2559a"],
  ["türkis|tuerkis|cyan|turquoise", "#0f9aa8"],
  ["braun|brown", "#80522d"],
  ["grau|gr[ae]y", "#808388"],
  ["weiß|weiss|white", "#9aa5aa"],
];
const TWINS = ["#1d3fbb", "#d9362b", "#1f8a4c", "#e08a00", "#8a3ffc", "#00838f"]; /* for layers that share a colour in the file */
const colorByName = (n) => (COLOR_WORDS.find(([w]) => new RegExp(`(^|[^a-zäöüß])(${w})([^a-zäöüß]|$)`, "i").test(n)) || [])[1];
const visible = (c) => c.toLowerCase() === "#ffffff" ? "#9aa5aa" : c;

/* How a layer is shown and plotted: {color, pen, off, name}. Belongs to the file and is stored on the Pi */
function look(l) {
  const all = S.cur.ui || (S.cur.ui = {}), { layerMode, layers } = S.cur.meta, key = layerMode + ":" + l.name;
  if (!all[key]) {
    const i = layers.indexOf(l), shared = !l.own && layers.filter((x) => x.color === l.color).length > 1;
    const color = layerMode === "group" && colorByName(l.name) || (shared ? TWINS[i % TWINS.length] : visible(l.color));
    all[key] = { color, pen: firstPen(l, i), off: false };
  }
  return all[key];
}

/* How often the whole layer is drawn. The progress counts its lines through all rounds */
const passes = (l) => look(l).passes || 1;
const seconds = (l) => l.seconds * passes(l);
/* part: how much of the current line is drawn already, 0 to 1 */
function secondsAt(l, { path, part = 0 }) {
  const L = S.data[l.id], i = L && L.n ? path % L.n : 0;
  const at = L && L.n
    ? Math.floor(path / L.n) * l.seconds + L.t[i] + L.w[i] * part
    : l.seconds * (path + part) / l.paths;
  return Math.min(seconds(l), at);
}
const roundText = (round, all) => all > 1 ? t("live.round", { round: Math.min(all, round), all }) : "";
const saveLook = run(() => api(`files/${S.cur.id}/ui`, "PUT", S.cur.ui));

/* Name for a colour such as #b88a1b */
function colorName(c) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(c.substr(i, 2), 16)), max = Math.max(r, g, b), d = max - Math.min(r, g, b);
  if (d < 28) return t(max < 60 ? "color.black" : max > 225 ? "color.white" : "color.gray");
  const h = ((max === r ? (g - b) / d : max === g ? 2 + (b - r) / d : 4 + (r - g) / d) * 60 + 360) % 360;
  const names = ["red", "orange", "yellow", "green", "turquoise", "blue", "purple", "pink", "red"];
  const name = t("color." + names[[15, 42, 68, 165, 200, 255, 290, 342, 361].findIndex((x) => h < x)]);
  return max < 120 ? t("color.dark", { color: name.toLowerCase() }) : name;
}

function autoName(l) {
  if (l.own) return l.name;
  if (l.name === "#all") return t("layers.all");
  if (l.name === "#ungrouped") return t("layers.ungrouped");
  if (S.cur.meta.layerMode !== "color") return /^\d+$/.test(l.name) ? t("layers.n", { n: l.name }) : l.name;
  const n = colorName(l.name), twins = usable().filter((x) => !x.own && x.name[0] === "#" && colorName(x.name) === n).length > 1;
  return twins ? `${n} (${l.name})` : n;
}
const label = (l) => look(l).name || autoName(l);

function showLayers() {
  const box = $("#layer-list"), ls = S.pens ? usable() : [], active = document.activeElement;
  $("#no-layers").hidden = ls.length > 0;
  $("#no-layers").textContent = t(S.cur ? "layers.after_planning" : "drawing.choose_first");
  $("#lasso").hidden = $("#lasso-hint").hidden = $("#passes-hint").hidden = !ls.length;
  if (box.contains(active) && active.classList.contains("name")) return; /* somebody is typing */
  box.replaceChildren(...ls.map(layerCard));
}

function layerCard(l) {
  const u = look(l),
    update = () => {
      saveLook();
      showLayers();
      plotPanel();
      draw(true);
      clock();
    };
  const color = el("input", {
    type: "color",
    value: u.color,
    title: t("layers.color"),
    oninput: (e) => {
      u.color = e.target.value;
      draw(true);
    },
    onchange: update,
  });
  const name = el("input", {
    type: "text",
    className: "name",
    value: label(l),
    maxLength: 40,
    title: t("layers.rename"),
    onchange: (e) => {
      const v = e.target.value.trim();
      u.name = v === autoName(l) ? "" : v;
      e.target.blur();
      update();
    },
    onkeydown: (e) => {
      if (e.key === "Enter") e.target.blur();
    },
  });
  const eye = iconBtn(u.off ? "hidden" : "eye", t(u.off ? "layers.show" : "layers.hide"), () => {
    u.off = !u.off;
    S.sim.t = 0;
    update();
  });
  const pen = el("select", {
    title: t("layers.pen"),
    ariaLabel: t("layers.pen"),
    onchange: (e) => {
      u.pen = e.target.value;
      update();
    },
  }, ...S.pens.pens.map((p) => el("option", { value: p.id, textContent: penName(p), selected: p === penOf(u) })));
  const repeat = el(
    "select",
    {
      className: "passes",
      title: t("layers.passes"),
      ariaLabel: t("layers.passes"),
      onchange: (e) => {
        if (S.st.job) {
          e.target.value = passes(l);
          return toast(t("motor.locked"), true);
        }
        u.passes = +e.target.value;
        S.sim.t = 0;
        update();
      },
    },
    ...[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => el("option", { value: n, textContent: n + "×", selected: n === passes(l) })),
  );
  const dissolve = l.own
    ? iconBtn(
      "trash",
      t("layers.dissolve"),
      run(async () => {
        if (!await ask(t("layers.ask_dissolve", { name: label(l) }) + lossHint(), t("layers.dissolve_yes"))) return;
        S.cur.settings.areas = (S.cur.settings.areas || []).filter((a) => a.to !== l.name);
        changed();
      }),
    )
    : null;
  const facts = u.off ? t("layers.not_plotted") : `${t("layers.lines", { count: l.paths })}, ${dur(seconds(l))}`;
  return el(
    "li",
    { className: u.off ? "off" : "" },
    el("div", { className: "top" }, color, name, dissolve, eye),
    el(
      "div",
      { className: "foot" },
      el("span", { className: "meta", textContent: facts }),
      el("span", { className: "controls" }, repeat, pen),
    ),
  );
}
