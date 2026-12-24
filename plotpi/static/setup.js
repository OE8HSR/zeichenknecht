"use strict";
/* ---------- 4 Setup: pens, moving by hand, zero point ---------- */
const activePen = () => S.pens.pens.find((p) => p.id === S.pen) || S.pens.pens[0];

function showPen() {
  const p = activePen();
  S.pen = p.id;
  $("#pen").replaceChildren(...S.pens.pens.map((x) => el("option", { value: x.id, textContent: penName(x), selected: x === p })));
  $$("[data-h]").forEach((i) => {
    if (i !== document.activeElement) i.value = p[i.dataset.h];
  });
  $("#pen-name").value = penName(p);
  $("#pen-feed").value = Math.round(p.feed * 100);
  $("#pen-delete").disabled = S.pens.pens.length < 2;
  ranges();
}
const savePens = run(async () => {
  S.pens = await api("pens", "PUT", S.pens);
});
const choosePen = run(async (id) => {
  S.pen = id;
  showPen();
  await api("pen", "POST", { id });
  poll();
});
const pensChanged = () => {
  showPen();
  showLayers();
  plotPanel();
};

$("#pen").onchange = (e) => choosePen(e.target.value);
$("#pen-name").onchange = async (e) => {
  activePen().name = e.target.value.trim();
  await savePens();
  pensChanged();
};
$("#pen-feed").onchange = (e) => {
  if (e.target.checkValidity()) {
    activePen().feed = e.target.value / 100;
    savePens();
  }
};
$("#pen-add").onclick = async () => {
  let n = S.pens.pens.length + 1;
  while (S.pens.pens.some((p) => penName(p) === t("pens.n", { n }))) n++;
  const p = { ...activePen(), id: Date.now().toString(36), name: t("pens.n", { n }) };
  S.pens.pens.push(p);
  await savePens();
  await choosePen(p.id);
  pensChanged();
};
$("#pen-delete").onclick = async () => {
  const p = activePen();
  if (!await ask(t("pens.ask_delete", { name: penName(p) }), t("delete"), true)) return;
  S.pens.pens.forEach((x) => x.name = penName(x)); /* the others keep the number they are known by */
  S.pens.pens = S.pens.pens.filter((x) => x.id !== p.id);
  await savePens();
  await choosePen(S.pens.pens[0].id);
  pensChanged();
};

/* Heights: save shortly after the last change and let the pen show the new height */
let heightTimer;
const listenHeights = () =>
  $$("[data-h]").forEach((i) =>
    i.oninput = () => {
      if (!i.checkValidity() || i.value === "") return;
      const which = i.dataset.h;
      activePen()[which] = +i.value;
      $$(`[data-h=${which}]`).forEach((x) => {
        if (x !== i) x.value = i.value;
      });
      clearTimeout(heightTimer);
      heightTimer = setTimeout(
        run(async () => {
          const id = S.pen;
          await savePens();
          await api("pen", "POST", { id, show: S.st.motors && !isBusy() ? which : "" });
          poll();
        }),
        200,
      );
    }
  );

const setStep = (v) => {
  S.step = v;
  $$(".step button").forEach((b) => b.classList.toggle("on", +b.dataset.v === v));
};
let jogging = false;
async function jog(x, y) {
  if (jogging) return;
  jogging = true;
  await cmd("jog", { dx: x * S.step, dy: y * S.step });
  jogging = false;
}

/* The arrows and the pen heights appear several times on the page */
function buildParts() {
  $$(".jogpad").forEach((d) => d.append($("#t-jog").content.cloneNode(true)));
  $$(".heights").forEach((d) => d.append($("#t-heights").content.cloneNode(true)));
  listenHeights();
  $$(".updown button").forEach((b) => b.onclick = () => cmd("pen", { down: b.dataset.down === "1" }));
  $$(".step button").forEach((b) => {
    b.textContent = nf(+b.dataset.v, b.dataset.v < 1 ? 1 : 0) + (b.dataset.v < 1 ? " mm" : "");
    b.onclick = () => setStep(+b.dataset.v);
  });
  $$("[data-j]").forEach((b) => b.onclick = () => jog(...b.dataset.j.split(",").map(Number)));
  setStep(1);
}

$$("[data-cmd]").forEach((b) =>
  b.onclick = async () => {
    const { cmd: name, to, scope } = b.dataset;
    if (name === "home" && S.st.homed && !await ask(t("setup.ask_home"), t("setup.home_again"))) return;
    if (name === "resetZero" && !await ask(t("setup.ask_reset"), t("setup.reset_yes"))) return;
    cmd(name, { ...(to && { to }), ...(scope && { scope }) });
  }
);
$("#zero-corner").onclick = () => cmd("setZero", { scope: "paper" });
$("#frame").onclick = () => {
  const boxes = usable().filter((l) => !look(l).off).map((l) => l.bbox);
  if (!boxes.length) return needFile();
  cmd("frame", { bbox: [0, 1, 2, 3].map((i) => Math[i < 2 ? "min" : "max"](...boxes.map((b) => b[i]))) });
};

addEventListener("keydown", (e) => {
  const dialog = $("dialog[open]");
  if (e.key === "Escape") {
    if (!$("#menu").hidden) return menu(false);
    if (S.lasso) return lasso(false);
    if (S.st.connected && S.st.state !== "ready" && !dialog) return cmd("stop");
  }
  if (/INPUT|SELECT/.test(e.target.tagName) || dialog || isBusy()) return;
  if (S.tab !== "setup" && !(S.tab === "plot" && S.swap)) return;
  const k = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[e.key];
  if (k) {
    e.preventDefault();
    jog(...k);
  }
});

/* ---------- 6 Settings of the machine ---------- */
function takeConfig(c) {
  S.config = c;
  S.machine = c.machine;
  buildFormats();
  showConfig();
}

function showConfig() {
  const { config, models, languages, penLifts, idleMinutes } = S.config;
  const fill = (id, value, list) =>
    $(id).replaceChildren(...list.map(([v, text]) => el("option", { value: v, textContent: text, selected: v === value })));
  fill("#set-language", config.language, languages.map((l) => [l, t("language." + l)]));
  fill("#set-model", config.model, [
    ...(config.model ? [] : [["", t("settings.please_choose")]]),
    ...Object.entries(models).map(([id, m]) => [id, m.name]),
  ]);
  fill("#set-lift", config.penLift, penLifts.map((l) => [l, t("lift." + l)]));
  fill("#set-idle", config.idleOff, idleMinutes.map((m) => [m, t("settings.minutes", { count: m })]));
  const [w, h] = S.config.machine;
  $("#model-hint").textContent = config.model ? t("settings.travel", { width: w, height: h }) : t("settings.why_model");
}

const saveConfig = async (change) => {
  try {
    takeConfig(await api("config", "PUT", change));
  } catch (e) {
    showConfig();
    throw e;
  } /* show the values that are still valid */
};
$("#set-language").onchange = run(async (e) => {
  await saveConfig({ language: e.target.value });
  location.reload();
});
$("#set-model").onchange = run(async (e) => {
  await saveConfig({ model: e.target.value });
  S.own = false;
  if (S.cur) await load(S.cur.id);
  sheet();
  poll();
  toast(t("settings.saved"));
});
$("#set-lift").onchange = run(async (e) => {
  await saveConfig({ penLift: e.target.value });
  await choosePen(S.pen);
  toast(t("settings.saved"));
});
$("#set-idle").onchange = run(async (e) => {
  await saveConfig({ idleOff: +e.target.value });
  toast(t("settings.saved"));
});
