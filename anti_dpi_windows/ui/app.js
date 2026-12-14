const $ = id => document.getElementById(id);
let api, busy = false, revision = 0, error = "";
const failures = {tls:"Ошибка TLS", dns:"Ошибка DNS", timeout:"Тайм-аут", connection:"Нет связи"};
const root = document.documentElement;
try { root.dataset.theme = localStorage.getItem("pozorof-anti-dpi-theme") || "dark"; } catch {}
$("theme").onclick = () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("pozorof-anti-dpi-theme", root.dataset.theme); } catch {}
};
function render(s) {
  $("power").disabled = false;
  $("power").setAttribute("aria-checked", String(s.active));
  $("state").textContent = s.active ? "Фильтр включён" : "Фильтр выключен";
  const list = $("profile");
  if (!list.options.length) {
    const pairs = document.createElement("optgroup");
    pairs.label = "YouTube / Discord";
    for (const mode of s.modes) {
      (mode.includes(" / ") ? pairs : list).append(new Option(mode, mode));
    }
    list.append(pairs);
  }
  list.title = "В паре первый режим для YouTube, второй для Discord";
  if (list.value !== s.mode) list.value = s.mode;
  list.disabled = false;
  $("current").textContent = s.active && s.mode === "Авто" ? s.profile : "";
  $("check").disabled = !!s.progress;
  for (const id of ["youtube","discord"]) {
    const value = s.progress ? null : s.report[id];
    $(id+"-ms").textContent = value?.ms != null ? value.ms+" мс" : "";
    const ok = value?.code >= 200 && value.code < 400;
    $(id).textContent = !value ? "—" : ok ? "Доступен" : failures[value.error] || "HTTP "+value.code;
    if (value) $(id).dataset.ok = String(ok);
    else delete $(id).dataset.ok;
  }
  $("info").textContent = s.progress || (s.mode === "Авто" ? "Проверка каждые 15 минут · смена только при сбое" : "Ручной выбор · проверка по HTTPS");
  $("notice").textContent = error || (s.log.failed ? "Ошибка записи лога" : s.message) ||
    (s.interrupted && !s.progress ? "Фильтр остановился" : s.system_proxy ? "В Windows включён системный прокси" : "");
  $("record").disabled = false;
  $("record").setAttribute("aria-pressed", String(s.log.recording));
  $("record").querySelector("span").textContent = s.log.recording ? "Остановить запись" : "Записать лог";
  $("logs").disabled = !s.log.available;
}
async function refresh() {
  const request = ++revision;
  try {
    const s = await api.status();
    if (request === revision) render(s);
  } catch { $("notice").textContent = "Нет связи с приложением"; }
}
async function run(action) {
  if (busy) return;
  busy = true;
  revision++;
  error = "";
  try { await action(); }
  catch { error = "Не удалось выполнить действие"; }
  finally { await refresh(); busy = false; }
}
window.addEventListener("pywebviewready", () => {
  api = window.pywebview.api;
  document.querySelectorAll("[data-action]").forEach(b => b.onclick = () => api.window_action(b.dataset.action));
  $("power").onclick = () => run(() => api.toggle());
  $("profile").onchange = () => run(() => api.select_mode($("profile").value));
  $("check").onclick = () => run(() => api.diagnose());
  $("record").onclick = () => run(() => api.set_recording($("record").getAttribute("aria-pressed") !== "true"));
  $("logs").onclick = () => run(async () => { if (!await api.open_log()) error = "Не удалось открыть папку логов"; });
  refresh();
  setInterval(() => { if (!busy) refresh(); }, 1200);
}, {once:true});
