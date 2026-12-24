"use strict";
/* Shared helpers: elements, language, requests, dialogs */
const $ = (s) => document.querySelector(s), $$ = (s) => [...document.querySelectorAll(s)];

/* Everything the page knows. cur = open drawing, st = last status of the plotter */
const S = {
  st: {},
  files: [],
  cur: null,
  data: {},
  pens: null,
  config: null,
  info: null,
  machine: [430, 297],
  sim: { t: 0, on: false, playing: false },
  live: null,
  step: 1,
  view: null,
};

/* ---------- Language ---------- */
const texts = { now: {}, english: {}, lang: "en" };
const LANGUAGE_TAG = { en: "en-GB", de: "de-DE" };

async function loadLanguage(choice) {
  const wanted = choice === "auto" ? (navigator.languages || [navigator.language]).map((l) => l.slice(0, 2)) : [choice];
  texts.lang = wanted.find((l) => l in LANGUAGE_TAG) || "en";
  const read = async (l) => (await fetch(`locales/${l}.json`)).json();
  texts.english = await read("en");
  texts.now = texts.lang === "en" ? texts.english : await read(texts.lang);
  document.documentElement.lang = texts.lang;
}

/* Text for a key. {name} is filled from args, "key.one" is used when args.count is 1 */
function t(key, args = {}) {
  const find = (k) => texts.now[k] ?? texts.english[k];
  const s = (args.count === 1 ? find(key + ".one") : undefined) ?? find(key) ?? key;
  const show = (v) => typeof v === "number" ? nf(v, Number.isInteger(v) ? 0 : 1) : tm(v);
  return s.replace(/\{(\w+)\}/g, (all, k) => k in args ? show(args[k]) : all);
}
/* Text for a message from the server: {key, args}. Plain strings stay as they are */
const tm = (m) => m == null ? "" : typeof m === "object" ? t(m.key, m.args) : String(m);

function applyTexts() {
  $$("[data-t]").forEach((e) => e.textContent = t(e.dataset.t));
  $$("[data-t-title]").forEach((e) => {
    e.title = t(e.dataset.tTitle);
    e.setAttribute("aria-label", e.title);
  });
  $$("[data-t-aria]").forEach((e) => e.setAttribute("aria-label", t(e.dataset.tAria)));
}

const nf = (n, d = 0) => n.toLocaleString(LANGUAGE_TAG[texts.lang], { minimumFractionDigits: d, maximumFractionDigits: d });
const timeOfDay = (d) => d.toLocaleTimeString(LANGUAGE_TAG[texts.lang], { hour: "2-digit", minute: "2-digit" });
const dayOf = (d) => d.toLocaleDateString(LANGUAGE_TAG[texts.lang], { day: "numeric", month: "short" });
function dur(s) {
  s = Math.max(0, Math.round(s));
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, two = (n) => String(n).padStart(2, "0");
  return (h ? `${h} h ${two(m)} min` : m ? `${m} min ${two(s % 60)} s` : `${s} s`).replaceAll(" ", "\u00a0");
}

/* ---------- Elements ---------- */
const ICON = {
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
  hidden:
    "M4 4l16 16M9.500 5.400A10 10 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3 3.700M6 7.300A17 17 0 0 0 2 12s4 7 10 7a10 10 0 0 0 4-.9",
  play: "M8 5l11 7-11 7z",
  pause: "M7 5h3.500v14H7zM13.500 5H17v14h-3.500z",
  file: "M6 3h8l4 4v14H6zM14 3v4h4",
};
const svg = (d) => `<svg viewBox="0 0 24 24"><path d="${d}"/></svg>`;
const el = (tag, props = {}, ...children) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...children.filter((x) => x != null));
  return e;
};
function iconBtn(icon, title, onclick) {
  const b = el("button", { className: "x", title, innerHTML: svg(ICON[icon]), onclick });
  b.setAttribute("aria-label", title);
  return b;
}
const ranges = () =>
  $$("input[type=range]").forEach((i) => i.style.setProperty("--v", (i.value - i.min) / (i.max - i.min) * 100 + "%"));
document.addEventListener("input", ranges);

/* ---------- Requests ---------- */
async function api(path, method = "GET", body) {
  const c = new AbortController(), timer = setTimeout(() => c.abort(), 12000);
  try {
    const r = await fetch("/api/" + path, {
      method,
      signal: c.signal,
      headers: method === "GET" ? {} : { "X-Zeichenknecht": "1", "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const j = await r.json();
    if (!r.ok || j.ok === false) throw Object.assign(new Error(tm(j.error) || t("error.unknown")), { code: r.status });
    return j;
  } catch (e) {
    throw e.name === "AbortError" || e instanceof TypeError ? new Error(t("error.no_answer")) : e;
  } finally {
    clearTimeout(timer);
  }
}

let toastTimer;
function toast(message, bad) {
  const e = $("#toast");
  e.textContent = message;
  e.className = bad ? "bad" : "";
  e.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => e.hidden = true, bad ? 7000 : 3000);
}
/* Wrap a function so that errors show up as a toast */
const run = (f) => async (...a) => {
  try {
    return await f(...a);
  } catch (e) {
    toast(e.message, true);
  }
};
const cmd = run(async (c, k = {}) => {
  const r = await api("cmd", "POST", { cmd: c, ...(S.cur && { file: S.cur.id }), ...k });
  poll();
  return r;
});

/* ---------- Dialogs ---------- */
let asked = null;
function ask(text, yes, danger, no = t("cancel")) {
  const d = $("#dlg"), b = d.querySelector("[value=yes]");
  d.querySelector("p").textContent = text;
  b.textContent = yes;
  d.querySelector("[value=no]").textContent = no;
  b.className = danger ? "danger" : "primary";
  /* The answer comes straight from the click. The "close" event arrives late under load and would then answer the next question. */
  if (asked) asked(false);
  d.showModal();
  return new Promise((done) => {
    const end = asked = (v) => {
      asked = null;
      if (d.open) d.close();
      done(v);
    };
    b.onclick = () => end(true);
    d.querySelector("[value=no]").onclick = d.oncancel = () => end(false);
  });
}
/* Pick one of several answers: list = [[text, value], ...] */
function choose(text, list) {
  const d = $("#pick");
  d.querySelector("p").textContent = text;
  return new Promise((done) => {
    const end = (v) => {
      if (d.open) d.close();
      done(v);
    };
    d.oncancel = () => end(null);
    d.querySelector(".col").replaceChildren(
      ...list.map(([label, v], i) => el("button", { textContent: label, className: i ? "" : "primary", onclick: () => end(v) })),
    );
    d.showModal();
  });
}
