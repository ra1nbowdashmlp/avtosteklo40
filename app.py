import json
import os
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import webview

APP_NAME = "Автостекло40"
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA = Path(os.getenv("APPDATA", Path.home())) / "Avtosteklo40"
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / "data.db"
ERROR_LOG = DATA / "error.log"

COLS = (
    "plate",
    "brand",
    "model",
    "vtype",
    "works",
    "date",
    "time",
    "phone",
    "total",
    "prepaid",
    "prepay",
    "method",
    "status",
)

DEFAULT_SETTINGS = {
    "lang": "ru",
    "theme": "graphite",
    "snow": True,
    "santa": True,
    "notify": True,
    "sound": True,
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plate TEXT DEFAULT '',
    brand TEXT DEFAULT '',
    model TEXT DEFAULT '',
    vtype TEXT DEFAULT 'car',
    works TEXT DEFAULT '[]',
    date TEXT DEFAULT '',
    time TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    total REAL DEFAULT 0,
    prepaid INTEGER DEFAULT 0,
    prepay REAL DEFAULT 0,
    method TEXT DEFAULT 'cash',
    status TEXT DEFAULT 'new',
    notified INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

FALLBACK_HTML = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Автостекло40</title>
<style>
  :root {
    --bg: #0f141d; --panel: rgba(24, 32, 46, 0.88); --border: rgba(255,255,255,0.1);
    --text: #eef3fb; --muted: #95a4b8; --accent: #38bdf8; --accent2: #f59e0b;
  }
  [data-theme="frost"] {
    --bg: #091826; --panel: rgba(14, 37, 58, 0.88); --border: rgba(125,211,252,0.2);
    --text: #f0f9ff; --muted: #93c5fd; --accent: #7dd3fc; --accent2: #fbbf24;
  }
  [data-theme="light"] {
    --bg: #eef2f7; --panel: rgba(255, 255, 255, 0.92); --border: rgba(15,23,42,0.12);
    --text: #0f172a; --muted: #475569; --accent: #0284c7; --accent2: #d97706;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: Segoe UI, system-ui, sans-serif;
    background: var(--bg); color: var(--text); min-height: 100vh; overflow-x: hidden;
  }
  #fx { position: fixed; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 1; }
  .app { position: relative; z-index: 2; max-width: 1180px; margin: 0 auto; padding: 24px; }
  .top { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; margin-bottom: 20px; }
  .brand h1 { margin: 0; font-size: 22px; }
  .brand small { color: var(--muted); }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; }
  select, input, button {
    background: var(--panel); color: var(--text); border: 1px solid var(--border);
    border-radius: 10px; padding: 9px 12px; font-size: 13px;
  }
  button { cursor: pointer; font-weight: 600; }
  button.primary { background: var(--accent); color: #06131e; border: none; }
  .grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 18px; }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; padding: 14px; backdrop-filter: blur(10px); }
  .kpi-val { font-size: 22px; font-weight: 700; margin-top: 6px; }
  .form-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { padding: 10px 8px; border-bottom: 1px solid var(--border); text-align: left; }
  .footer { margin-top: 24px; color: var(--muted); font-size: 12px; display: flex; justify-content: space-between; }
  @media (max-width: 900px) { .grid, .form-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
</head>
<body>
<canvas id="fx"></canvas>
<div class="app">
  <div class="top">
    <div class="brand">
      <h1 id="t_title">Автостекло40</h1>
      <small>г. Калуга, ул. Зерновая, 22, стр. 4 • +7 (953) 465-53-63</small>
    </div>
    <div class="controls">
      <select id="lang" onchange="setPref('lang', this.value)">
        <option value="ru">RU</option><option value="en">EN</option><option value="es">ES</option>
      </select>
      <select id="theme" onchange="setPref('theme', this.value)">
        <option value="graphite">Graphite</option><option value="frost">Frost</option><option value="light">Light</option>
      </select>
      <button onclick="togglePref('snow')" id="btn_snow">Snow</button>
      <button onclick="togglePref('santa')" id="btn_santa">Santa</button>
      <button onclick="py().backup()" id="btn_backup">Backup</button>
    </div>
  </div>

  <div class="grid">
    <div class="card"><div id="k_cnt_l">Заявок</div><div class="kpi-val" id="k_cnt">0</div></div>
    <div class="card"><div id="k_sum_l">Сумма</div><div class="kpi-val" id="k_sum">0 ₽</div></div>
    <div class="card"><div id="k_pre_l">Предоплаты</div><div class="kpi-val" id="k_pre">0 ₽</div></div>
    <div class="card"><div id="k_done_l">Готово</div><div class="kpi-val" id="k_done">0</div></div>
  </div>

  <div class="card" style="margin-bottom: 18px;">
    <div class="form-grid">
      <input id="plate" placeholder="Госномер (С 529 НХ 40)">
      <input id="brand" placeholder="Марка">
      <input id="model" placeholder="Модель">
      <select id="vtype">
        <option value="car">Легковой</option><option value="suv">Кроссовер</option>
        <option value="van">Фургон</option><option value="truck">Грузовой</option>
      </select>
      <input id="works" placeholder="Стекло (лобовое, боковое...)">
      <input id="date" type="date">
      <input id="time" type="time">
      <input id="phone" placeholder="Телефон">
      <input id="total" type="number" placeholder="Стоимость ₽">
      <input id="prepay" type="number" placeholder="Предоплата ₽">
      <select id="method">
        <option value="cash">Наличные</option><option value="transfer">Перевод</option><option value="card">Карта</option>
      </select>
      <button class="primary" onclick="addOrder()" id="btn_add">Добавить запись</button>
    </div>
  </div>

  <div class="card">
    <table>
      <thead>
        <tr><th>Дата/Время</th><th>Номер</th><th>Авто</th><th>Работы</th><th>Сумма</th><th>Предоплата</th><th>Статус</th><th></th></tr>
      </thead>
      <tbody id="rows"></tbody>
    </table>
  </div>

  <div class="footer">
    <span>Offline SQLite • Автостекло40</span>
    <span>Developed by Ryan Developer</span>
  </div>
</div>

<script>
const I18N = {
  ru: { title: "Автостекло40", cnt: "Заявок", sum: "Сумма", pre: "Предоплаты", done: "Готово", add: "Добавить запись", backup: "Бэкап" },
  en: { title: "Avtosteklo40", cnt: "Orders", sum: "Total", pre: "Prepaid", done: "Done", add: "Add order", backup: "Backup" },
  es: { title: "Avtosteklo40", cnt: "Órdenes", sum: "Total", pre: "Anticipo", done: "Listo", add: "Añadir", backup: "Respaldo" },
};
let STATE = { orders: [], settings: { lang: "ru", theme: "graphite", snow: true, santa: true } };
const py = () => window.pywebview && window.pywebview.api;

function applyI18n() {
  const l = I18N[STATE.settings.lang] || I18N.ru;
  t_title.textContent = l.title; k_cnt_l.textContent = l.cnt; k_sum_l.textContent = l.sum;
  k_pre_l.textContent = l.pre; k_done_l.textContent = l.done; btn_add.textContent = l.add; btn_backup.textContent = l.backup;
  document.documentElement.dataset.theme = STATE.settings.theme || "graphite";
  lang.value = STATE.settings.lang || "ru";
  theme.value = STATE.settings.theme || "graphite";
  btn_snow.textContent = "Snow: " + (STATE.settings.snow ? "ON" : "OFF");
  btn_santa.textContent = "Santa: " + (STATE.settings.santa ? "ON" : "OFF");
}

function render() {
  applyI18n();
  const orders = STATE.orders || [];
  k_cnt.textContent = orders.length;
  k_sum.textContent = orders.reduce((a, b) => a + (+b.total || 0), 0) + " ₽";
  k_pre.textContent = orders.reduce((a, b) => a + (+b.prepay || 0), 0) + " ₽";
  k_done.textContent = orders.filter(x => x.status === "done").length;
  rows.innerHTML = orders.map(o => `
    <tr>
      <td>${o.date || ""} ${o.time || ""}</td>
      <td><b>${(o.plate || "").toUpperCase()}</b></td>
      <td>${o.brand || ""} ${o.model || ""}</td>
      <td>${Array.isArray(o.works) ? o.works.join(", ") : (o.works || "")}</td>
      <td>${o.total || 0} ₽</td>
      <td>${o.prepay || 0} ₽</td>
      <td>
        <select onchange="updStatus(${o.id}, this.value)">
          <option value="new" ${o.status==="new"?"selected":""}>new</option>
          <option value="work" ${o.status==="work"?"selected":""}>work</option>
          <option value="done" ${o.status==="done"?"selected":""}>done</option>
        </select>
      </td>
      <td><button onclick="delOrder(${o.id})">✕</button></td>
    </tr>`).join("");
}

async function setPref(k, v) { STATE.settings[k] = v; applyI18n(); if (py()) await py().set(k, v); }
async function togglePref(k) { await setPref(k, !STATE.settings[k]); }
async function addOrder() {
  const prepay = +prepay_inp.value || 0;
  const o = {
    plate: plate.value.trim().toUpperCase(), brand: brand.value.trim(), model: model.value.trim(),
    vtype: vtype.value, works: works.value.split(",").map(s => s.trim()).filter(Boolean),
    date: date.value, time: time.value, phone: phone.value.trim(),
    total: +total.value || 0, prepaid: prepay > 0 ? 1 : 0, prepay, method: method.value, status: "new"
  };
  if (py()) { await py().save(o); STATE = await py().load(); render(); }
}
async function updStatus(id, status) {
  const cur = STATE.orders.find(x => x.id === id);
  if (!cur || !py()) return;
  await py().save({ ...cur, status });
  STATE = await py().load(); render();
}
async function delOrder(id) { if (!py()) return; await py().delete(id); STATE = await py().load(); render(); }

const prepay_inp = document.getElementById("prepay");
const canvas = document.getElementById("fx"), ctx = canvas.getContext("2d");
const flakes = Array.from({ length: 90 }, () => ({
  x: Math.random() * 1600, y: Math.random() * 900, r: 1 + Math.random() * 2.6,
  v: 0.4 + Math.random() * 1.1, drift: Math.random() * Math.PI * 2
}));
let santaX = -260;
function loop() {
  canvas.width = innerWidth; canvas.height = innerHeight;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (STATE.settings.snow) {
    ctx.fillStyle = "rgba(255,255,255,0.75)";
    for (const f of flakes) {
      f.y += f.v; f.drift += 0.015; f.x += Math.sin(f.drift) * 0.45;
      if (f.y > canvas.height) { f.y = -6; f.x = Math.random() * canvas.width; }
      ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2); ctx.fill();
    }
  }
  if (STATE.settings.santa) {
    santaX += 0.7;
    if (santaX > canvas.width + 260) santaX = -260;
    const sy = 64 + Math.sin(santaX * 0.008) * 14;
    ctx.save(); ctx.translate(santaX, sy);
    ctx.strokeStyle = "rgba(251,191,36,0.7)"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(-90, 12); ctx.lineTo(95, 4); ctx.stroke();
    ctx.fillStyle = "#dc2626"; ctx.fillRect(-70, -6, 46, 18);
    ctx.fillStyle = "#fef08a"; ctx.beginPath(); ctx.arc(-47, -11, 6, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#fde68a";
    for (const dx of [25, 62, 95]) { ctx.fillRect(dx, -4, 16, 10); ctx.fillRect(dx + 12, -11, 6, 8); }
    ctx.restore();
  }
  requestAnimationFrame(loop);
}
loop();
window.addEventListener("pywebviewready", async () => { STATE = await py().load(); render(); });
</script>
</body>
</html>
"""


@contextmanager
def db():
    conn = sqlite3.connect(DB, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=15000;")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    schema_file = RES / "schema.sql"
    with db() as conn:
        if schema_file.exists():
            conn.executescript(schema_file.read_text(encoding="utf-8"))
        conn.executescript(SCHEMA_SQL)
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)",
                (k, json.dumps(v, ensure_ascii=False)),
            )


def settings():
    merged = dict(DEFAULT_SETTINGS)
    try:
        with db() as conn:
            for r in conn.execute("SELECT key, value FROM settings"):
                merged[r["key"]] = json.loads(r["value"])
    except Exception as exc:
        log_error(exc)
    return merged


def log_error(exc):
    try:
        ERROR_LOG.write_text(f"{datetime.now().isoformat()} {exc}\n", encoding="utf-8")
    except OSError:
        pass


def resolve_icon():
    for candidate in (RES / "ui" / "icon.png", RES / "icon.ico"):
        if candidate.exists():
            return str(candidate)
    return None


def toast(title, msg):
    s = settings()
    if not s.get("notify", True):
        return
    try:
        from winotify import Notification

        icon = resolve_icon()
        notif = Notification(app_id=APP_NAME, title=title, msg=msg, icon=icon or "")
        notif.show()
        if s.get("sound", True):
            import winsound

            winsound.MessageBeep()
    except Exception as exc:
        log_error(exc)


def remind():
    heads = {"ru": "Скоро запись", "en": "Upcoming booking", "es": "Cita próxima"}
    while True:
        try:
            s = settings()
            if s.get("notify", True):
                with db() as conn:
                    rows = conn.execute(
                        "SELECT * FROM orders WHERE notified=0 AND status IN('new','work')"
                    ).fetchall()
                now = datetime.now()
                for r in rows:
                    try:
                        dt = datetime.fromisoformat(f"{r['date']} {r['time']}")
                    except ValueError:
                        continue
                    left = (dt - now).total_seconds()
                    if 0 <= left <= 1800:
                        title = heads.get(s.get("lang", "ru"), heads["ru"])
                        body = f"{r['time']}  {r['plate']}  {r['brand']} {r['model']}  {r['phone']}"
                        toast(title, body)
                        with db() as conn:
                            conn.execute("UPDATE orders SET notified=1 WHERE id=?", (r["id"],))
        except Exception as exc:
            log_error(exc)
        time.sleep(30)


class Api:
    _win = None

    def load(self):
        with db() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM orders ORDER BY date DESC, time DESC, id DESC")]
        for r in rows:
            try:
                r["works"] = json.loads(r["works"] or "[]")
            except json.JSONDecodeError:
                r["works"] = []
        return {"orders": rows, "settings": settings()}

    def save(self, o):
        payload = dict(o or {})
        works = payload.get("works", [])
        payload["works"] = json.dumps(works if isinstance(works, list) else [works], ensure_ascii=False)
        vals = [payload.get(k) for k in COLS]
        with db() as conn:
            if payload.get("id"):
                old = conn.execute(
                    "SELECT date, time, notified FROM orders WHERE id=?",
                    (payload["id"],),
                ).fetchone()
                if old is not None:
                    same_slot = (old["date"], old["time"]) == (payload.get("date"), payload.get("time"))
                    flag = old["notified"] if same_slot else 0
                    assignments = ", ".join(f"{k}=?" for k in COLS)
                    conn.execute(
                        f"UPDATE orders SET {assignments}, notified=? WHERE id=?",
                        vals + [flag, payload["id"]],
                    )
                    return
            placeholders = ", ".join("?" * len(COLS))
            conn.execute(f"INSERT INTO orders({', '.join(COLS)}) VALUES({placeholders})", vals)

    def delete(self, order_id):
        with db() as conn:
            conn.execute("DELETE FROM orders WHERE id=?", (order_id,))

    def set(self, key, value):
        with db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO settings(key, value) VALUES(?, ?)",
                (key, json.dumps(value, ensure_ascii=False)),
            )

    def notify(self, title, msg):
        toast(title, msg)

    def _ask(self, name):
        if self._win is None:
            return None
        path = self._win.create_file_dialog(webview.SAVE_DIALOG, save_filename=name)
        if not path:
            return None
        return path if isinstance(path, str) else path[0]

    def export(self, name, text):
        path = self._ask(name)
        if path:
            Path(path).write_text(text, encoding="utf-8", newline="")
            return True
        return False

    def backup(self):
        path = self._ask(f"avtosteklo40-{datetime.now():%Y%m%d-%H%M}.db")
        if not path or Path(path).resolve() == DB.resolve():
            return False
        src = sqlite3.connect(DB)
        dst = sqlite3.connect(path)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        return True


def resolve_ui_url():
    ui_index = RES / "ui" / "index.html"
    if ui_index.exists():
        return ui_index.as_uri()
    return "data:text/html;charset=utf-8," + quote(FALLBACK_HTML)


if __name__ == "__main__":
    init_db()
    api = Api()
    api._win = webview.create_window(
        APP_NAME,
        resolve_ui_url(),
        js_api=api,
        width=1280,
        height=820,
        min_size=(900, 600),
    )
    threading.Thread(target=remind, daemon=True).start()
    webview.start()
