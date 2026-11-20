const $ = (id) => document.getElementById(id);
let token = sessionStorage.getItem("mos_admin") || "";
let pool = [];

function authHeaders() {
  return { "Content-Type": "application/json", "X-Admin-Token": token };
}

async function afterLogin() {
  $("login-box").classList.add("hidden");
  $("admin-box").classList.remove("hidden");
  const res = await fetch("/api/admin/pool", { headers: authHeaders() });
  if (!res.ok) {
    token = "";
    sessionStorage.removeItem("mos_admin");
    $("login-box").classList.remove("hidden");
    $("admin-box").classList.add("hidden");
    return;
  }
  const data = await res.json();
  pool = data.slugs;
  const rt = data.runtime;
  const host = $("slugs");
  host.innerHTML = "";
  const byCat = {};
  for (const s of pool) {
    (byCat[s.category] ||= []).push(s);
  }
  const chosen = new Set(rt.slugs || pool.map((s) => s.slug));
  for (const [cat, items] of Object.entries(byCat)) {
    const h = document.createElement("h3");
    h.textContent = cat;
    host.appendChild(h);
    const grid = document.createElement("div");
    grid.className = "slug-grid";
    for (const s of items) {
      const lab = document.createElement("label");
      lab.innerHTML = `<input type="checkbox" value="${s.slug}" ${chosen.has(s.slug) ? "checked" : ""}> ${s.slug} <small>(${s.on_disk}/${s.n_pairs} на диске)</small>`;
      grid.appendChild(lab);
    }
    host.appendChild(grid);
  }
  $("mode").value = rt.presentation_mode;
  $("n_pairs").value = rt.n_pairs;
  $("seed").value = rt.seed ?? "";
  document.querySelectorAll("#methods input").forEach((el) => {
    el.checked = (rt.methods || []).includes(el.value);
  });
  document.querySelectorAll("#levels input").forEach((el) => {
    el.checked = (rt.levels || []).map(Number).includes(Number(el.value));
  });
}

$("login-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("login-err").textContent = "";
  const res = await fetch("/api/admin/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password: $("password").value }),
  });
  if (!res.ok) {
    $("login-err").textContent = "неверный пароль";
    return;
  }
  const data = await res.json();
  token = data.token;
  sessionStorage.setItem("mos_admin", token);
  afterLogin();
});

$("save").addEventListener("click", async () => {
  $("save-msg").textContent = "";
  const slugs = [...document.querySelectorAll("#slugs input:checked")].map((el) => el.value);
  const methods = [...document.querySelectorAll("#methods input:checked")].map((el) => el.value);
  const levels = [...document.querySelectorAll("#levels input:checked")].map((el) => Number(el.value));
  const seedRaw = $("seed").value.trim();
  const body = {
    presentation_mode: $("mode").value,
    n_pairs: Number($("n_pairs").value),
    seed: seedRaw === "" ? null : Number(seedRaw),
    slugs,
    methods,
    levels,
  };
  const res = await fetch("/api/admin/runtime", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    $("save-msg").textContent = await res.text();
    return;
  }
  $("save-msg").textContent = "сохранено. Респондент открывает /";
});

if (token) afterLogin();
