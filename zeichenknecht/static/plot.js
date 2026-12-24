"use strict";
/* ---------- 5 Plot ---------- */
/* Layers with the same pen are drawn in one go */
function groups() {
  const pr = S.cur.progress || {}, byPen = new Map();
  for (const l of usable()) {
    const u = look(l);
    if (u.off) continue;
    const pen = penOf(u);
    if (!byPen.has(pen.id)) byPen.set(pen.id, { pen, ls: [] });
    byPen.get(pen.id).ls.push(l);
  }
  const begun = (l) => pr[l.id] && (pr[l.id].path > 0 || pr[l.id].slice > 0),
    sum = (ls) => ls.reduce((a, l) => a + seconds(l), 0);
  return [...byPen.values()].map((g) => {
    g.open = g.ls.filter((l) => !(pr[l.id] && pr[l.id].done));
    g.done = !g.open.length;
    g.seconds = sum(g.ls);
    g.part = g.open.find(begun);
    if (g.part) {
      g.open = [g.part, ...g.open.filter((l) => l !== g.part)];
      const at = secondsAt(g.part, pr[g.part.id].path);
      g.pct = Math.min(99, Math.floor((sum(g.ls.filter((l) => !g.open.includes(l))) + at) / g.seconds * 100));
    }
    return g;
  });
}

const plot = run(async (ls, path = 0, resume = false, last = false) => {
  if (!S.config.config.model) {
    go("settings");
    toast(t("settings.choose_model"), true);
    return;
  }
  if (!S.st.homed) {
    go("setup");
    toast(t("motor.home_first"), true);
    return;
  }
  stopSim();
  const pen = penOf(look(ls[0])).id;
  await api("plot", "POST", {
    file: S.cur.id,
    plan: S.cur.plan,
    layers: ls.map((l) => l.id),
    label: label(ls[0]),
    labels: Object.fromEntries(ls.map((l) => [l.id, label(l)])),
    passes: Object.fromEntries(ls.map((l) => [l.id, passes(l)])),
    pen,
    resume,
    path,
    off: last && $("#off-after").checked,
  });
  S.pen = pen;
  S.swap = null;
  showPen();
  await poll();
});

async function plotGroup(g, only) {
  const gs = groups(),
    started = gs.some((x) => x.done || x.part),
    again = (name) => ask(t("plot.ask_again", { name }), t("plot.again"));
  if (!only && started && gs.length > 1 && (S.st.pen || {}).id !== g.pen.id && S.swap !== g.pen.id && S.st.homed) {
    return swapPen(g.pen.id);
  }
  let ls = only || g.open;
  if (!ls.length) {
    if (!await again(penName(g.pen))) return;
    ls = g.ls;
  } else if (only && (S.cur.progress[only[0].id] || {}).done && !await again(label(only[0]))) return;
  const resume = !!g.part && ls[0] === g.part;
  const last = gs.every((x) => x.pen.id === g.pen.id ? x.open.every((l) => ls.includes(l)) : x.done);
  await plot(ls, 0, resume, last);
}

function swapPen(id) {
  S.swap = id;
  choosePen(id);
  setStep(.1);
  go("plot", true);
}
$("#swap-back").onclick = () => go("plot");
$("#swap-go").onclick = async () => {
  await poll();
  /* moved to the cross but forgot to save it */
  if (zeroPoint().atZero && fromZero().some((v) => Math.abs(v) >= .05)) {
    if (!await ask(t("swap.ask_not_set"), t("swap.set")) || !await cmd("setZero")) return;
  }
  const g = groups().find((g) => g.pen.id === S.swap);
  if (g) plotGroup(g);
};
$("#set-zero").onclick = () => cmd("setZero");
$("#swap-reset").onclick = () => cmd("resetZero");

try {
  $("#off-after").checked = localStorage.offAfter !== "0";
} catch {
  $("#off-after").checked = true;
}
$("#off-after").onchange = (e) => {
  try {
    localStorage.offAfter = e.target.checked ? "1" : "0";
  } catch { /* private window */ }
};
$("#feed").oninput = (e) => $("#feed-n").textContent = e.target.value + " %";
$("#feed").onchange = (e) => {
  cmd("feed", { value: e.target.value / 100 });
  e.target.blur();
};

/* Forget the progress of this sheet and the zero point that was set at its registration mark */
const newSheet = run(async () => {
  if (groups().some((g) => !g.done) && !await ask(t("plot.ask_new_sheet"), t("plot.new_sheet"))) return;
  const d = await api(`files/${S.cur.id}/progress`, "DELETE");
  await poll();
  await accept(d, loadNo);
});

/* Cancel a plot that was stopped: its layers start again from the beginning. Sheet and zero point stay */
const forget = run(async (file, layers) => {
  const d = await api(`files/${file}/forget`, "POST", { layers });
  if (S.cur && S.cur.id === file) await accept(d, loadNo);
});
const discard = async (g) => {
  const text = t("plot.ask_discard", { name: penName(g.pen) });
  if (await ask(text, t("plot.discard_yes"), true, t("plot.discard_no"))) forget(S.cur.id, g.ls.map((l) => l.id));
};

const drawMark = async (pen) => {
  if ((S.st.pen || {}).id !== pen.id) await choosePen(pen.id);
  await cmd("mark");
};

let shownPanel = "";
function plotPanel() {
  const s = S.st, j = s.job, ready = S.cur && S.cur.meta && S.pens, gs = ready ? groups() : [];
  const swap = !j && S.swap && gs.find((g) => g.pen.id === S.swap);
  $("#p-live").hidden = !j;
  $("#p-swap").hidden = !swap;
  document.body.classList.toggle("swap", !!swap);
  $("#p-idle").hidden = !!j || !!swap;
  if (swap) {
    $("#swap-title").textContent = t("swap.title", { pen: penName(swap.pen) });
    $("#swap-go").textContent = swap.part
      ? t("plot.continue_at", { percent: swap.pct })
      : t("swap.go", { pen: penName(swap.pen) });
    $("#swap-go").disabled = s.state !== "ready" || !s.homed || !!S.cur.stale;
  }
  /* rebuild only when something has changed, so that no click gets lost */
  const key = JSON.stringify([
    S.cur && [S.cur.id, S.cur.plan, S.cur.stale, S.cur.progress, S.cur.ui],
    S.pens && S.pens.pens.map((p) => [p.id, p.name]),
    s.state,
    s.homed,
    (s.pen || {}).id,
    zeroPoint().cross,
    zeroPoint().shift,
    s.connected,
    !!j,
    Object.keys(S.data).length,
  ]);
  if (key === shownPanel) return;
  shownPanel = key;
  if (!gs.length) {
    const why = !S.cur ? "drawing.choose_first" : ready && usable().length ? "plot.all_hidden" : "plot.still_computing";
    $("#queue").replaceChildren(el("p", { className: "empty", textContent: t(why) }));
    return;
  }
  const can = s.state === "ready" && s.connected && !S.cur.stale,
    next = gs.find((g) => !g.done),
    begun = gs.some((g) => g.done || g.part);
  const out = [];
  if (!next) out.push(hint(true, "plot.finished", t("plot.finished_more"), t("plot.new_sheet"), newSheet));
  else if (s.connected && !s.homed) {
    out.push(hint(false, "state.no_home", t("plot.no_home_more"), t("tab.setup"), () => go("setup")));
  }
  if (gs.length > 1 && s.homed && !begun) {
    out.push(
      zeroPoint().cross
        ? hint(true, "plot.mark_done", t("plot.mark_done_more"), t("plot.redraw_mark"), () => drawMark(gs[0].pen), !can)
        : hint(
          false,
          "plot.mark_first",
          t("plot.mark_first_more", { pen: penName(gs[0].pen) }),
          t("plot.draw_mark"),
          () => drawMark(gs[0].pen),
          !can,
        ),
    );
  }
  gs.forEach((g) => out.push(groupCard(g, gs, g === next, begun, can)));
  const [x, y] = zeroPoint().shift;
  if (x || y) out.push(el("p", { className: "hint", textContent: t("plot.corrected", { x: nf(x, 1), y: nf(y, 1) }) }));
  if (next && begun) {
    out.push(el("button", { className: "link mid", disabled: !can, textContent: t("plot.start_over"), onclick: newSheet }));
  }
  $("#queue").replaceChildren(...out);
}

const hint = (good, title, more, button, onclick, disabled = false) =>
  el(
    "div",
    { className: "todo" + (good ? " ok" : "") },
    el("span", {}, el("b", { textContent: t(title) }), more),
    button ? el("button", { textContent: button, onclick, disabled }) : null,
  );

function groupCard(g, gs, isNext, begun, can) {
  const pr = S.cur.progress, name = penName(g.pen);
  const partly = !g.done && (g.part || g.open.length < g.ls.length);
  const change = isNext && gs.length > 1 && begun && S.st.pen && S.st.pen.id !== g.pen.id;
  const rows = g.ls.map((l) => {
    const p = pr[l.id] || {}, part = !p.done && (p.path > 0 || p.slice > 0);
    const state = p.done
      ? t("live.finished")
      : part
      ? Math.min(99, Math.floor(secondsAt(l, p.path) / seconds(l) * 100)) + " %"
      : dur(seconds(l));
    const only = g.ls.length > 1 ? iconBtn("play", t("plot.only", { name: label(l) }), () => plotGroup(g, [l])) : null;
    if (only) only.disabled = !can;
    return el(
      "li",
      {},
      el("i", { className: "dot", style: `background:${look(l).color}` }),
      el("b", { textContent: label(l) + (passes(l) > 1 ? `, ${passes(l)}×` : ""), title: label(l) }),
      el("span", { textContent: state }),
      only,
    );
  });
  const main = g.done
    ? t("plot.again")
    : change
    ? t("plot.change_pen")
    : g.part
    ? t("plot.continue_at", { percent: g.pct })
    : t("tab.plot");
  const buttons = [
    el("button", {
      className: "go" + (isNext ? " primary" : ""),
      disabled: !can,
      textContent: main,
      onclick: () => plotGroup(g),
    }),
  ];
  if (change) {
    buttons.push(el("button", {
      disabled: !can || !S.st.homed,
      textContent: t("plot.without_aligning"),
      onclick: () => {
        S.swap = g.pen.id;
        plotGroup(g);
      },
    }));
  } else if (partly) {
    buttons.push(el("button", {
      disabled: !can,
      textContent: t("plot.from_start"),
      onclick: async () => {
        if (await ask(t("plot.ask_from_start", { name }), t("plot.from_start"))) {
          plot(
            g.ls,
            0,
            false,
            gs.every((x) => x === g || x.done),
          );
        }
      },
    }));
  }
  if (partly) buttons.push(el("button", { disabled: !can, textContent: t("plot.discard"), onclick: () => discard(g) }));
  const tag = g.done ? t("plot.done") : g.part ? t("plot.at", { percent: g.pct }) : dur(g.seconds);
  return el(
    "div",
    { className: "pg" + (isNext ? " next" : "") },
    el(
      "div",
      { className: "hd" },
      el("h4", { textContent: name }),
      el("span", { className: "tag" + (g.done ? " good" : g.part ? " warn" : ""), textContent: tag }),
    ),
    el("ul", {}, ...rows),
    el("div", { className: "row" }, ...buttons),
  );
}
