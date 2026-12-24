"use strict";
/* ---------- Tabs and start ---------- */
const TABS = ["drawing", "paper", "layers", "setup", "plot", "settings"];
const NEXT = { drawing: "paper", paper: "layers", layers: "setup", setup: "plot" };

function go(tab, keepSwap) {
  if (!keepSwap) S.swap = null;
  S.tab = tab;
  document.body.dataset.tab = tab;
  try {
    sessionStorage.tab = tab;
  } catch { /* private window */ }
  $$("#rail button").forEach((b) => {
    b.classList.toggle("on", b.dataset.tab === tab);
    b.setAttribute("aria-current", b.dataset.tab === tab ? "step" : "false");
  });
  $$(".tab").forEach((x) => x.classList.toggle("on", x.id === tab));
  const next = NEXT[tab], b = $("#next-step");
  b.hidden = !next || !S.cur;
  if (next) {
    b.textContent = t("next_step", { step: t("tab." + next) });
    b.onclick = () => go(next);
  }
  $("#panel").scrollTop = 0;
  plotPanel();
  ranges();
}
$$("#rail button").forEach((b) => b.onclick = () => go(b.dataset.tab));

/* Ask again until the Pi answers, for example while it is still starting */
async function patiently(f) {
  for (;;) {
    try {
      return await f();
    } catch {
      await new Promise((r) => setTimeout(r, 1500));
    }
  }
}

(async () => {
  const c = await patiently(() => api("config"));
  await patiently(() => loadLanguage(c.config.language));
  buildParts();
  applyTexts();
  playIcon();
  takeConfig(c);
  let tab;
  try {
    tab = sessionStorage.tab;
  } catch { /* private window */ }
  go(TABS.includes(tab) ? tab : "drawing");
  sheet();
  document.body.classList.remove("loading");
  S.pens = await patiently(() => api("pens"));
  await poll();
  S.pen = S.st.pen && S.st.pen.id;
  showPen();
  await files();
  const j = S.st.job;
  if (j) {
    load(j.file);
    go("plot");
  } else if (S.files[0]) load(S.files[0].id);
  else draw(true);
  clock();
})();
