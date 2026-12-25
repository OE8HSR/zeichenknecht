"use strict";
/* ---------- Status of the plotter, header, messages ---------- */
const STATE_COLOR = { disconnected: "bad", ready: "good", moving: "run", drawing: "run", stopping: "run", paused: "warn" };
const isBusy = () => ["drawing", "stopping"].includes(S.st.state);
let lastMessage = null, polling = false;

async function poll() {
  if (polling) return;
  polling = true;
  try {
    S.st = await api("status");
    S.off = false;
  } catch {
    S.off = true;
    S.st = { state: "disconnected" };
  }
  polling = false;
  status();
}
setInterval(() => {
  if (!document.hidden && !S.gone) poll();
}, 700);
document.addEventListener("visibilitychange", () => document.hidden || S.gone || poll());

/* Banner above the drawing. Buttons are [text, function, primary] */
function notice(key, kind, text, ...buttons) {
  const b = $("#banner");
  if (b.dataset.key === key) return;
  b.dataset.key = key;
  b.hidden = !key;
  b.className = kind || "";
  b.replaceChildren(
    ...(key
      ? [
        el("span", { textContent: text }),
        ...buttons.map(([label, onclick, primary]) =>
          el("button", { textContent: label, className: primary ? "primary" : "", onclick })
        ),
      ]
      : []),
  );
  $("#info").style.opacity = key ? 0 : 1;
}

/* Numbers of the running plot. Layers of the same pen are counted together */
function jobInfo(j) {
  const mine = S.cur && S.cur.id === j.file && S.cur.plan === j.plan && S.cur.meta;
  const ls = mine ? j.layers.map((i) => mine.layers.find((l) => l.id === i)).filter(Boolean) : [];
  const round = roundText(Math.floor(j.path / j.paths * j.passes + 1e-9) + 1, j.passes);
  if (!ls.length) return { pct: (j.path + (j.part || 0)) / j.paths * 100, rest: null, round };
  let all = 0, done = 0, past = true;
  for (const l of ls) {
    all += seconds(l);
    if (l.id === j.layer) {
      past = false;
      done += secondsAt(l, j);
    } else if (past) done += seconds(l);
  }
  return { pct: Math.min(100, done / all * 100), rest: (all - done) / (S.st.feed || 1), ls, round };
}

function status() {
  if (S.gone || !S.config) return;
  const s = S.st, j = s.job;
  showHeader(s, j);
  document.title = j ? showJob(s, j) : "Zeichenknecht";
  showNotice(s, j);
  if (lastMessage !== null && s.msg && tm(s.msg) !== lastMessage) toast(tm(s.msg));
  if (s.msg !== undefined) lastMessage = tm(s.msg);
  showMachine(s, j);
  /* another layer has begun or the plot has ended: fetch the progress */
  const key = j ? j.file + j.layer : "";
  if (S.live !== null && key !== S.live) {
    if (S.cur) load(S.cur.id);
    if (j && !S.live) go("plot");
  }
  S.live = key;
  if (j && !S.cur) load(j.file);
  plotPanel();
  ranges();
  draw();
}

function showHeader(s, j) {
  const saxi = s.saxi === "on" || s.saxi === "starting";
  let text = t("state." + s.state), color = STATE_COLOR[s.state] || "";
  if (S.off) [text, color] = [t("state.offline"), "bad"];
  else if (saxi) [text, color] = [t("state.saxi_" + s.saxi), "run"];
  else if (s.state === "ready" && !s.homed) [text, color] = [t("state.no_home"), "warn"];
  $("#state").textContent = text;
  $("#state").className = "chip " + color;
  $("#motors").checked = !!s.motors;
  $$(".turn").forEach((b) => b.disabled = !!j);
  $("#motors").disabled = $("#stop").disabled = !s.connected;
  $("#saxi").hidden = !S.config.saxi;
  $("#saxi").disabled = !!j || saxi || S.off;
  const paused = s.state === "paused";
  $("#sim").hidden = !!j;
  $("#job").hidden = !j;
  $("#resume").hidden = !paused;
  $("#pause").hidden = paused;
  $("#pause").disabled = s.state !== "drawing";
  $("#live-pause").hidden = !paused;
  for (const b of $$("#rail button")) {
    const tab = b.dataset.tab;
    b.classList.toggle("todo", tab === "setup" && !!s.connected && !s.homed || tab === "settings" && !S.config.config.model);
    b.classList.toggle("live", tab === "plot" && !!j);
  }
}

/* The running plot in the bar at the bottom and on the plot tab. Returns the window title */
function showJob(s, j) {
  const i = jobInfo(j), paused = s.state === "paused", pct = Math.floor(i.pct) + " %";
  const rest = i.rest === null ? "" : t("live.rest", { time: dur(i.rest) });
  const pen = S.pens && S.pens.pens.find((p) => p.id === (s.pen || {}).id);
  $("#job-name").textContent = paused ? t("live.paused_name", { name: j.layerName }) : j.layerName;
  $("#job-rest").replaceChildren(
    pct,
    el("span", { className: "round", textContent: i.round ? ", " + i.round : "" }), // hidden where there is no room
    rest ? ", " + rest : "",
  );
  $("#job-bar").value = $("#live-bar").value = i.pct;
  $("#live-title").textContent = paused || s.state === "stopping"
    ? t("state." + s.state)
    : pen
    ? t("live.pen_draws", { pen: penName(pen) })
    : t("state.drawing");
  $("#live-pct").textContent = pct;
  $("#live-facts").replaceChildren(
    el("span", { textContent: rest || j.name }),
    el("span", {
      textContent: i.rest === null || paused ? "" : t("live.done_at", { time: timeOfDay(new Date(Date.now() + i.rest * 1000)) }),
    }),
  );
  const list = $("#live-steps"), key = JSON.stringify([j.layer, j.layers, j.file, j.plan, i.round, !!i.ls]);
  if (list.dataset.key !== key) {
    list.dataset.key = key;
    list.hidden = !i.ls;
    let past = true;
    list.replaceChildren(...(i.ls || []).map((l) => {
      const now = l.id === j.layer;
      if (now) past = false;
      return el(
        "li",
        {},
        el("i", { className: "dot", style: `background:${look(l).color}` }),
        el("b", { textContent: label(l) }),
        el("span", { textContent: now ? i.round || t("live.running") : past ? t("live.finished") : dur(seconds(l)) }),
      );
    }));
  }
  return t(paused ? "live.title_paused" : "live.title", { percent: pct });
}

/* Only one banner at a time, the most important one first */
function showNotice(s, j) {
  const half = !j && s.state === "ready" && s.motors && S.cur && S.cur.meta && S.pens && groups().find((g) => g.part);
  if (S.off) notice("offline", "bad", t("notice.offline"));
  else if (s.saxi === "on") {
    notice("saxi", "", t("notice.saxi"), [
      t("saxi.open"),
      () => window.open(`http://${location.hostname}:${s.saxiPort}`, "saxi"),
      true,
    ], [t("saxi.stop"), saxiOff]);
  } else if (s.saxi === "starting") notice("saxi-starting", "", t("notice.saxi_starting"), [t("cancel"), saxiOff]);
  else if (s.err) notice("err" + tm(s.err), "bad", tm(s.err));
  else if (!s.connected) notice("disconnected", "bad", s.error ? tm(s.error) : t("notice.disconnected"));
  else if (s.system && s.system.lowVolt) notice("pi-power", "bad", t("notice.pi_power"));
  else if (s.volt < 6) notice("plotter-power", "bad", t("notice.plotter_power"));
  else if (!S.config.config.model) {
    notice("model", "warn", t("notice.model"), [t("notice.choose_model"), () => go("settings"), true]);
  } else if (half) {
    notice(`half${S.cur.id}${half.pen.id}${half.pct}`, "warn", t("notice.half", { percent: half.pct }), [
      t("plot.continue"),
      () => plotGroup(half),
      true,
    ], [t("plot.discard"), () => discard(half)]);
  } else notice("");
}

/* no “-0.0” */
const tidy = (v) => Math.abs(v) < .05 ? 0 : v;

/* Everything on the setup tab that follows the plotter */
function showMachine(s, j) {
  const busy = isBusy(), homed = !!s.homed;
  $("#home-tag").textContent = t(homed ? "setup.home_set" : "setup.home_missing");
  $("#home-tag").className = "tag " + (homed ? "good" : "warn");
  $("#home p").hidden = homed;
  $("#home-off").hidden = homed || !s.motors;
  const set = $("[data-cmd=home]");
  set.classList.toggle("primary", !homed);
  set.textContent = t(homed ? "setup.home_again" : "setup.home_here");
  $$(".mv").forEach((b) => b.disabled = busy || !s.connected);
  $$(".hm").forEach((b) => b.disabled = busy || !s.connected || !homed);
  $$("[data-h]").forEach((i) => i.disabled = !!j && s.state !== "paused" && !busy);
  $$(".updown button").forEach((b) => b.classList.toggle("on", !!s.motors && !!s.down === (b.dataset.down === "1")));
  const pos = s.zero && (S.tab === "plot" ? fromZero() : onPaper());
  $$(".pos").forEach((p) => p.textContent = pos ? `${nf(tidy(pos[0]), 1)}\n${nf(tidy(pos[1]), 1)} mm` : "");
  if (s.zero) $("#zero").textContent = t("setup.zero_saved", { x: nf(s.zero[0], 2), y: nf(s.zero[1], 2) });
  if (s.zero) {
    const { shift, cross } = zeroPoint();
    $("#swap-reset").hidden = !shift[0] && !shift[1];
    $("#swap-reset").textContent = t("swap.reset", { x: nf(shift[0], 1), y: nf(shift[1], 1) });
    $("#go-zero-how").textContent = t(cross ? "swap.go_zero_how" : "swap.go_zero_corner");
  }
  if (s.feed && document.activeElement !== $("#feed")) {
    $("#feed").value = s.feed * 100;
    $("#feed-n").textContent = Math.round(s.feed * 100) + " %";
  }
  $$("#settings select").forEach((e) => e.disabled = !!j);
  $("#settings-locked").hidden = !j;
  const y = s.system || {},
    rows = [
      ["settings.version", S.config.version],
      ["settings.firmware", s.firmware || "–"],
      ["settings.voltage", s.connected ? nf(s.volt, 1) + " V" : "–"],
      ["settings.temperature", y.temp ? nf(y.temp) + " °C" : "–"],
      ["settings.storage", y.free ? nf(y.free / 1e9, 1) + " GB" : "–"],
    ],
    info = $("#about"),
    text = JSON.stringify(rows);
  if (info.dataset.key !== text) {
    info.dataset.key = text;
    info.replaceChildren(
      ...rows.map(([key, value]) =>
        el("div", { className: "cell" }, el("span", { textContent: t(key) }), el("output", { textContent: value }))
      ),
    );
  }
}

/* ---------- Header buttons ---------- */
$("#pause").onclick = () => cmd("pause");
$("#resume").onclick = () => cmd("resume");
$("#stop").onclick = () => cmd("stop");
$("#cancel").onclick = async () => {
  const j = S.st.job,
    how = j && await choose(t("live.ask_cancel"), [
      [t("live.cancel_keep"), "keep"],
      [t("live.cancel_discard"), "discard"],
      [t("live.cancel_no"), null],
    ]);
  if (!how || !await cmd("cancel") || how === "keep") return;
  /* forget the progress as soon as the carriage is back in the corner */
  const g = S.cur && S.cur.id === j.file && groups().find((g) => g.ls.some((l) => l.id === j.layer));
  for (let i = 0; i < 300 && S.st.job; i++) {
    await new Promise((done) => setTimeout(done, 400));
    await poll();
  }
  if (!S.st.job) await forget(j.file, g ? g.ls.map((l) => l.id) : j.layers);
};
$("#motors").onclick = run(async (e) => {
  e.preventDefault();
  const s = S.st;
  if (!s.motors) return cmd("motorsOn");
  if (s.job && !await ask(t("motors.ask_during_plot"), t("motors.abort_and_off"), true)) return;
  if (!s.job && s.homed && !await ask(t("motors.ask"), t("motors_off"))) return;
  await cmd("motorsOff", { force: true });
});

const menu = (on) => {
  $("#menu").hidden = !on;
  $("#more").setAttribute("aria-expanded", on);
};
$("#more").onclick = (e) => {
  e.stopPropagation();
  menu($("#menu").hidden);
};
document.addEventListener("click", () => menu(false));

const saxiOff = run(async () => {
  try {
    await api("saxi", "POST", { action: "off" });
  } catch (e) {
    if (e.code !== 409) throw e;
    if (!await ask(t("saxi.ask_force"), t("saxi.stop"), true)) return;
    await api("saxi", "POST", { action: "off", force: true });
  }
  toast(t("saxi.back"));
  poll();
});
$("#saxi").onclick = run(async () => {
  if (!await ask(t("saxi.ask"), t("saxi.switch"))) return;
  await api("saxi", "POST", { action: "on" });
  poll();
});

const power = (action) =>
  run(async () => {
    const job = !!S.st.job,
      before = job ? t("system.stops_plot") + "\n\n" : S.st.saxi === "on" ? t("system.stops_saxi") + "\n\n" : "";
    if (!await ask(before + t("system.ask_" + action), t("system." + action), job)) return;
    await api("system", "POST", { action, force: job });
    if (action === "reboot") return toast(t("system.rebooting"));
    S.gone = true;
    document.body.replaceChildren(
      el("div", { className: "bye" }, el("h1", { textContent: t("system.bye") }), el("p", { textContent: t("system.bye_more") })),
    );
  });
$("#poweroff").onclick = power("poweroff");
$("#reboot").onclick = power("reboot");
