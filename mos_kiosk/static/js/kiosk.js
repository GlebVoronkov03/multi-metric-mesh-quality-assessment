import { DualViewer } from "./viewer.js?v=3";

const $ = (id) => document.getElementById(id);
const screens = {
  intro: $("screen-intro"),
  trial: $("screen-trial"),
  done: $("screen-done"),
};

let session = null;
let viewer = null;
let trialIndex = -1;
let isPractice = false;
let rating = null;
let trialStarted = 0;
let pub = null;
let scaleVisible = false; /* Req 1+5: шкала скрыта до события */

function show(name) {
  Object.entries(screens).forEach(([key, el]) => {
    el.classList.toggle("hidden", key !== name);
  });
}

function setStatus(text) {
  $("st-left").textContent = text;
  $("st-right").textContent = text;
}

/* Req 1+5: показ/скрытие пластинки для оценки */
function setScaleVisible(v) {
  scaleVisible = v;
  const scale = document.querySelector(".scale");
  const labels = document.querySelector(".scale-labels");
  const nextBtn = $("next-btn");
  if (scale) scale.classList.toggle("hidden", !v);
  if (labels) labels.classList.toggle("hidden", !v);
  if (!v) {
    rating = null;
    document.querySelectorAll(".scale button").forEach((b) => b.classList.remove("sel"));
    if (nextBtn) nextBtn.disabled = true;
  } else {
    if (nextBtn) nextBtn.disabled = !rating;
  }
}

/* Req 1: обратный вызов после завершения 12-секундной анимации */
function onOrbitComplete() {
  if (scaleVisible) return;
  setScaleVisible(true);
  $("hint").textContent = "Анимация завершена. Оцените сходство. Клавиши 1–5.";
}

/* Req 5: обратный вызов после просмотра 50% модели (3 из 6 секторов) */
function onViewCoverageReached() {
  if (scaleVisible) return;
  setScaleVisible(true);
  $("hint").textContent = "Достаточно ракурсов просмотрено. Оцените сходство. Клавиши 1–5.";
}

async function loadPublic() {
  pub = await (await fetch("/api/public-config")).json();
  $("mode-hint").textContent =
    pub.presentation_mode === "auto"
      ? "Режим A: автоповорот 360° за 12 с (30°/с), обе модели синхронно."
      : "Режим B: вращение и масштаб мышью, камеры связаны.";
}

$("form-intro").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("intro-err").textContent = "";
  const body = {
    age: $("age").value ? Number($("age").value) : null,
    sex: $("sex").value,
    experience_3d: $("exp").value,
  };
  try {
    const res = await fetch("/api/session/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(await res.text());
    session = await res.json();
    $("hdr-meta").textContent = `${session.session_id} · ${session.presentation_mode}`;
    startPracticeOrTrials();
  } catch (err) {
    $("intro-err").textContent = err.message || String(err);
  }
});

function startPracticeOrTrials() {
  if (session.practice) {
    isPractice = true;
    trialIndex = -1;
    openTrial(session.practice, true);
  } else {
    isPractice = false;
    trialIndex = 0;
    openTrial(session.trials[0], false);
  }
}

async function openTrial(pair, practice) {
  show("trial");
  rating = null;
  scaleVisible = false;
  setScaleVisible(false);
  trialStarted = performance.now();
  $("progress").textContent = practice
    ? "Демо-пара (не записывается в MOS)"
    : `Пара ${trialIndex + 1} из ${session.trials.length}`;
  if (viewer) {
    viewer.dispose();
    viewer = null;
  }
  $("view-left").innerHTML = '<div class="status" id="st-left"></div>';
  $("view-right").innerHTML = '<div class="status" id="st-right"></div>';
  viewer = new DualViewer($("view-left"), $("view-right"), {
    mode: session.presentation_mode,
    orbitSeconds: session.orbit_seconds,
    elevationDeg: session.camera_elevation_deg,
    /* Req 1: callback после завершения анимации */
    onOrbitComplete: session.presentation_mode === "auto" ? onOrbitComplete : null,
    /* Req 5: callback после просмотра 50% */
    onViewCoverageReached:
      session.presentation_mode === "interactive" ? onViewCoverageReached : null,
  });
  viewer.start();
  /* Req 1+5: подсказка ожидания */
  $("hint").textContent =
    session.presentation_mode === "auto"
      ? "Идёт автоматический обзор модели (12 сек). Шкала появится после оборота."
      : "Вращайте мышью. Шкала появится после просмотра ≥50% модели (3 из 6 ракурсов).";
  try {
    await viewer.showPair(pair.ref_url, pair.dist_url, setStatus);
  } catch {
    setStatus("ошибка загрузки");
  }
}

function selectRating(n) {
  if (!scaleVisible) return; /* Req 1+5: оценка только после появления шкалы */
  rating = n;
  document.querySelectorAll(".scale button").forEach((b) => {
    b.classList.toggle("sel", Number(b.dataset.r) === n);
  });
  $("next-btn").disabled = false;
}

document.querySelectorAll(".scale button").forEach((b) => {
  b.addEventListener("click", () => selectRating(Number(b.dataset.r)));
});

window.addEventListener("keydown", (ev) => {
  if (screens.trial.classList.contains("hidden")) return;
  if (!scaleVisible) return; /* Req 1+5: клавиши 1–5 только после показа шкалы */
  if (ev.key >= "1" && ev.key <= "5") selectRating(Number(ev.key));
  if (ev.key === "Enter" && !$("next-btn").disabled) $("next-btn").click();
});

$("next-btn").addEventListener("click", async () => {
  if (!rating) return;
  const rt = Math.round(performance.now() - trialStarted);
  const pair = isPractice ? session.practice : session.trials[trialIndex];
  const payload = {
    trial_index: isPractice ? 0 : trialIndex,
    pair_id: pair.pair_id,
    rating,
    rt_ms: rt,
    first_orbit_done: Boolean(viewer && viewer.firstOrbitDone),
    /* Req 2: траектория вращения (interactive mode) */
    trajectory: viewer ? viewer.getTrajectory() : [],
    /* Req 5: информация о покрытии секторов */
    view_coverage: viewer ? viewer.getViewCoverageInfo() : null,
    practice: isPractice,
  };
  const res = await fetch(`/api/session/${session.session_id}/rating`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    $("hint").textContent = "не удалось сохранить оценку";
    return;
  }
  if (isPractice) {
    isPractice = false;
    trialIndex = 0;
    openTrial(session.trials[0], false);
    return;
  }
  trialIndex += 1;
  if (trialIndex >= session.trials.length) {
    finish();
    return;
  }
  openTrial(session.trials[trialIndex], false);
});

async function finish() {
  const res = await fetch(`/api/session/${session.session_id}/finish`, { method: "POST" });
  const data = await res.json();
  if (viewer) {
    viewer.dispose();
    viewer = null;
  }
  show("done");
  $("done-code").textContent = data.session_id;
  $("done-obs").textContent = data.observer_id;
  $("done-n").textContent = String(data.n_rated);
}

$("scale-caption").textContent = "клавиши 1–5";
loadPublic();
