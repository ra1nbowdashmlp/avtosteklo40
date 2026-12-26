import base64, os, sys, json, sqlite3, threading, time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import webview

RES = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
DATA = Path(os.getenv("APPDATA", Path.home())) / "Avtosteklo40"
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / "data.db"
COLS = "plate brand model vtype works date time phone total prepaid prepay method status".split()

@contextmanager
def db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()

def settings():
    with db() as c:
        return {r["key"]: json.loads(r["value"]) for r in c.execute("SELECT * FROM settings")}

def toast(title, msg):
    s = settings()
    if not s.get("notify", True):
        return
    try:
        from winotify import Notification
        Notification(app_id="Avtosteklo40", title=title, msg=msg, icon=str(RES / "ui" / "icon.png")).show()
        if s.get("sound", True):
            import winsound
            winsound.MessageBeep()
    except Exception as e:
        (DATA / "error.log").write_text(str(e), encoding="utf-8")

def remind():
    head = {"ru": "Скоро запись", "en": "Upcoming booking", "es": "Cita próxima"}
    while True:
        with db() as c:
            rows = c.execute("SELECT * FROM orders WHERE notified=0 AND status IN('new','work')").fetchall()
        for r in rows:
            try:
                left = (datetime.fromisoformat(f"{r['date']} {r['time']}") - datetime.now()).total_seconds()
            except ValueError:
                continue
            if 0 <= left <= 1800 and settings().get("notify", True):
                toast(head[settings().get("lang", "ru")], f"{r['time']}  {r['plate']}  {r['brand']} {r['model']}  {r['phone']}")
                with db() as c:
                    c.execute("UPDATE orders SET notified=1 WHERE id=?", (r["id"],))
        time.sleep(30)

class Api:
    _win = None

    def load(self):
        with db() as c:
            rows = [dict(r) for r in c.execute("SELECT * FROM orders ORDER BY date DESC, time DESC")]
        for r in rows:
            r["works"] = json.loads(r["works"] or "[]")
        return {"orders": rows, "settings": settings()}

    def save(self, o):
        o["works"] = json.dumps(o["works"])
        vals = [o.get(k) for k in COLS]
        with db() as c:
            if o.get("id"):
                old = c.execute("SELECT date,time,notified FROM orders WHERE id=?", (o["id"],)).fetchone()
                flag = old["notified"] if (old["date"], old["time"]) == (o["date"], o["time"]) else 0
                c.execute(f"UPDATE orders SET {','.join(k+'=?' for k in COLS)},notified=? WHERE id=?", vals + [flag, o["id"]])
            else:
                c.execute(f"INSERT INTO orders({','.join(COLS)}) VALUES({','.join('?'*len(COLS))})", vals)

    def delete(self, i):
        with db() as c:
            c.execute("DELETE FROM orders WHERE id=?", (i,))

    def set(self, k, v):
        with db() as c:
            c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, json.dumps(v)))

    def notify(self, title, msg):
        toast(title, msg)

    def _ask(self, name):
        p = self._win.create_file_dialog(webview.SAVE_DIALOG, save_filename=name)
        return p if not p or isinstance(p, str) else p[0]

    def export(self, name, text):
        p = self._ask(name)
        if p:
            Path(p).write_text(text, encoding="utf-8", newline="")
        return bool(p)

    def backup(self):
        p = self._ask(f"avtosteklo40-{datetime.now():%Y%m%d-%H%M}.db")
        if not p or Path(p).resolve() == DB.resolve():
            return False
        src, dst = sqlite3.connect(DB), sqlite3.connect(p)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        return True

if __name__ == "__main__":
    with db() as c:
        c.executescript((RES / "schema.sql").read_text(encoding="utf-8"))
    api = Api()
    page = (RES / "ui" / "index.html").read_text(encoding="utf-8")
    icon = base64.b64encode((RES / "ui" / "icon.png").read_bytes()).decode()
    page = page.replace('src="icon.png"', f'src="data:image/png;base64,{icon}"')
    api._win = webview.create_window("Автостекло40", html=page, js_api=api,
                                     width=1280, height=820, min_size=(900, 600))
    threading.Thread(target=remind, daemon=True).start()
    webview.start()
