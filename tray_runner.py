# tray_runner.py
# ==============================================================
# AuthenTricker: โปรแกรมทำงานเบื้องหลัง (System Tray) คอยตรวจการสั่งยาใน HOSxP
# ว่าผู้ป่วยเคยได้รับยานี้ภายในช่วงเวลาที่กำหนด (ตามสิทธิ) หรือสั่งเกินจำนวนหรือไม่
# ถ้าผิดเงื่อนไข เด้ง popup แจ้งเตือน (ผู้ใช้ไปแก้ในโปรแกรมหลักเอง)
#
# โครงสร้างเธรด:
#   - เธรดหลัก: Tk (popup / หน้าตั้งค่า) ทุกอย่างที่แตะ UI ต้องผ่าน self.q แล้วทำในเธรดนี้
#   - เธรด checker: ดึงข้อมูลจากฐานข้อมูลทุก N วินาที (checker.DrugChecker)
#   - เธรด tray: ไอคอน pystray
# ==============================================================

import collections
import logging
import logging.handlers
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import simpledialog

from PIL import Image, ImageOps
from pystray import Icon, Menu, MenuItem

import autostart
import config
import ui_theme as T
import updater
from app_paths import DATA_DIR, HISTORY_FILE, LOG_FILE, ensure_data_dir, resource
from checker import DrugChecker, Problem, Violation

APP_VERSION = "v1.0.0"
ADMIN_PIN_ENABLED = False  # ยังไม่ใช้ PIN ผู้ดูแล (เปิดทีหลังได้: ตั้งเป็น True และเอาช่อง PIN ในแท็บทั่วไปกลับมา)
APP_TITLE = "AuthenTricker"

log = logging.getLogger("tricker")


def setup_logging():
    ensure_data_dir()
    log.setLevel(logging.INFO)
    h = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    if not getattr(sys, "frozen", False):
        log.addHandler(logging.StreamHandler())


def single_instance():
    """กันเปิดซ้ำ 2 ตัว (popup จะเด้งซ้ำ) คืน handle ไว้ถือจนปิดโปรแกรม หรือ None ถ้ามีตัวอื่นเปิดอยู่"""
    try:
        import win32api
        import win32event
        import winerror
        h = win32event.CreateMutex(None, False, "Local\\AuthenTricker_single_instance")
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            return None
        return h
    except Exception:  # noqa: BLE001
        return True


class App:
    def __init__(self):
        self.version = APP_VERSION
        self.cfg = config.load_config()
        self.q = queue.Queue()
        self.alerts = collections.deque()
        self.popup = None
        self.settings = None
        self.status = (True, "กำลังเริ่ม...")
        self.update_info = None      # ผลตรวจเวอร์ชันล่าสุด (updater.UpdateInfo)
        self.update_checked = ""     # เวลาที่ตรวจล่าสุด
        self.update_dialog = None

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(APP_TITLE)
        self.set_icon(self.root)
        T.init(self.root)

        self.checker = DrugChecker(self.cfg, rules_from_db=True,
                                   on_violation=lambda v: self.q.put(("violation", v)),
                                   on_status=lambda ok, text: self.q.put(("status", ok, text)))

        try:
            self.img_ok = Image.open(resource("app.png"))
        except OSError:
            self.img_ok = Image.new("RGBA", (64, 64), (29, 78, 216, 255))
        self.img_err = ImageOps.grayscale(self.img_ok.convert("RGBA")).convert("RGBA")
        self.img_err.putalpha(self.img_ok.convert("RGBA").getchannel("A"))
        self.icon = None

    # ---------------- utils ----------------
    def set_icon(self, win):
        try:
            win.iconbitmap(resource("app.ico"))
        except tk.TclError:
            pass

    def run_bg(self, func, callback):
        """รัน func ในเธรดแยก (งานฐานข้อมูล) แล้วเรียก callback(result, error) ในเธรด UI"""
        def work():
            try:
                res, err = func(), None
            except Exception as e:  # noqa: BLE001
                res, err = None, e
            self.q.put(("call", callback, res, err))
        threading.Thread(target=work, daemon=True).start()

    def call_ui(self, func, *args):
        self.q.put(("call_ui", func, args))

    def pump(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                try:
                    if kind == "violation":
                        self.add_alert(item[1])
                    elif kind == "status":
                        self.set_status(item[1], item[2])
                    elif kind == "call":
                        item[1](item[2], item[3])
                    elif kind == "call_ui":
                        item[1](*item[2])
                except Exception:  # noqa: BLE001
                    log.exception("UI error")
        except queue.Empty:
            pass
        self.root.after(150, self.pump)

    def notify(self, text):
        try:
            if self.icon is not None:
                self.icon.notify(text, APP_TITLE)
        except Exception:  # noqa: BLE001
            pass

    # ---------------- popup ----------------
    def add_alert(self, v):
        # visit เดียวกับ popup ที่เปิดอยู่ → รวมเข้า popup เดิม (ไม่เด้งใหม่)
        if self.popup is not None and self.popup.accepts(v):
            self.popup.add(v)
            return
        self.alerts.append(v)
        if self.popup is not None:
            self.popup.set_remaining(self.pending_visits())
        self.show_next_alert()

    def pending_visits(self):
        from ui_popup import visit_key
        return len({visit_key(v) for v in self.alerts})

    def show_next_alert(self):
        if self.popup is not None or not self.alerts:
            return
        from ui_popup import AlertPopup, visit_key
        key = visit_key(self.alerts[0])
        group = [v for v in self.alerts if visit_key(v) == key]   # visit เดียวกัน → popup เดียว
        self.alerts = collections.deque(v for v in self.alerts if visit_key(v) != key)
        self.popup = AlertPopup(self, group, remaining=self.pending_visits())

    def popup_closed(self, toast):
        self.popup = None
        if toast:
            self.notify(toast)
        self.root.after(300, self.show_next_alert)

    def show_sample_popup(self):
        if self.popup is not None:
            return
        from ui_popup import AlertPopup
        rule = config.normalize_rule({"name": "ครีมไพล", "icodes": ["1600001"], "interval_days": 30, "max_qty": 1,
                                      "units": "หลอด"})
        v = Violation(key="sample", item={"hn": "000123", "vn": "691230080512", "icode": "1600001", "qty": 2,
                                          "pttype": "10", "staff": "doctor1"},
                      patient="นายสมชาย ใจดี", drug="ครีมไพล 25 g หลอด", pttype_name="บัตรทอง", problems=[
                          Problem("interval", rule, "เคยได้รับยานี้เมื่อ 20/12/2569 (10 วันก่อน) จำนวน 1 หลอด\n"
                                                    "กำหนดจ่ายได้ 1 ครั้งทุก 30 วัน จ่ายครั้งถัดไปได้ตั้งแต่ 19/01/2570"),
                          Problem("qty", rule, "จ่ายครั้งนี้ 2 หลอด เกินกำหนด (จ่ายได้ครั้งละไม่เกิน 1 หลอด)", suggest=1),
                      ])
        rule2 = config.normalize_rule({"name": "Paracetamol", "icodes": ["1000001"], "min_qty": 10, "units": "เม็ด"})
        v2 = Violation(key="sample2", item=dict(v.item, icode="1000001", qty=4), patient=v.patient,
                       drug="Paracetamol 500 mg เม็ด", pttype_name="บัตรทอง", problems=[
                           Problem("qty", rule2, "จ่ายครั้งนี้ 4 เม็ด น้อยกว่ากำหนด (ต้องจ่ายครั้งละอย่างน้อย 10 เม็ด)",
                                   suggest=10)])
        self.popup = AlertPopup(self, [v, v2], preview=True)

    # ---------------- status / tray ----------------
    def set_status(self, ok, text):
        self.status = (ok, text)
        if self.icon is not None:
            try:
                self.icon.icon = self.img_ok if ok else self.img_err
                self.icon.title = f"{APP_TITLE} {APP_VERSION}\n{text}"[:127]
                self.icon.update_menu()
            except Exception:  # noqa: BLE001
                pass

    def start_tray(self):
        def act(name):
            return lambda icon_, item: self.call_ui(getattr(self, name))

        self.icon = Icon(APP_TITLE, self.img_ok, f"{APP_TITLE} {APP_VERSION}", menu=Menu(
            MenuItem(lambda item: ("🟢 " if self.status[0] else "🔴 ") + self.status[1][:60], None, enabled=False),
            Menu.SEPARATOR,
            MenuItem("⚙️ ตั้งค่ายาที่ตรวจ", act("open_settings"), default=True),
            MenuItem("🔎 ตรวจทันที", act("check_now")),
            MenuItem("⏸️ หยุดตรวจชั่วคราว", act("toggle_pause"), checked=lambda item: bool(self.cfg.get("paused"))),
            MenuItem("📜 ประวัติการแจ้งเตือน", act("open_history")),
            MenuItem(lambda item: (f"⬆️ อัปเดตเป็น {self.update_info.latest}"
                                   if self.update_info and self.update_info.has_update else "⬆️ ตรวจสอบเวอร์ชัน"),
                     act("check_update")),
            MenuItem("❌ ออก", act("quit")),
        ))
        threading.Thread(target=self.icon.run, daemon=True).start()

    # ---------------- PIN ----------------
    def ask_pin(self, why):
        pin = (self.cfg.get("admin_pin") or "").strip() if ADMIN_PIN_ENABLED else ""
        if not pin:
            return True
        ans = simpledialog.askstring(APP_TITLE, f"ใส่ PIN ผู้ดูแลเพื่อ{why}", show="*", parent=self.root)
        if ans is None:
            return False
        if ans.strip() != pin:
            T.alert(self.root, APP_TITLE, "PIN ไม่ถูกต้อง", "error")
            return False
        return True

    # ---------------- เมนู ----------------
    def open_settings(self):
        if self.settings is not None:
            try:
                self.settings.win.deiconify()
                self.settings.win.lift()
                self.settings.win.focus_force()
                return
            except tk.TclError:
                self.settings = None
        if not self.ask_pin("เปิดหน้าตั้งค่า"):
            return
        from ui_settings import SettingsWindow
        self.settings = SettingsWindow(self)

    def apply_config(self, cfg):
        config.save_config(cfg)
        self.cfg = config.normalize(cfg)
        self.sync_autostart()
        self.checker.reload(self.cfg)
        log.info("บันทึกการตั้งค่าใหม่")

    def check_now(self):
        self.checker.wake()
        self.notify("กำลังตรวจข้อมูล...")

    def toggle_pause(self):
        paused = bool(self.cfg.get("paused"))
        if not paused and not self.ask_pin("หยุดตรวจชั่วคราว"):
            return
        cfg = dict(self.cfg, paused=not paused)
        self.apply_config(cfg)
        self.notify("หยุดตรวจชั่วคราวแล้ว" if not paused else "เริ่มตรวจต่อแล้ว")
        if self.icon is not None:
            self.icon.update_menu()

    def open_history(self):
        target = HISTORY_FILE if os.path.exists(HISTORY_FILE) else DATA_DIR
        try:
            os.startfile(target)
        except OSError as e:
            T.alert(self.root, APP_TITLE, str(e), "error")

    def open_data_dir(self):
        ensure_data_dir()
        os.startfile(DATA_DIR)

    # ---------------- อัปเดต ----------------
    def check_update(self, callback=None):
        """ตรวจเวอร์ชันใหม่จาก GitHub Releases (เฉพาะตอนผู้ใช้กดปุ่ม ไม่ตรวจอัตโนมัติ)"""
        def done(info, err):
            info = info or updater.UpdateInfo(current=APP_VERSION, error=str(err))
            self.update_info = info
            self.update_checked = time.strftime("%H:%M")
            if callback:
                callback(info)
            if info.error:
                log.info("ตรวจอัปเดต: %s", info.error)
                T.alert(self.root, "ตรวจสอบเวอร์ชันไม่สำเร็จ", info.error, "warning")
                return
            if not info.has_update:
                T.alert(self.root, "ตรวจสอบเวอร์ชัน", f"ใช้เวอร์ชันล่าสุดอยู่แล้ว ({APP_VERSION})", "success")
                return
            log.info("พบเวอร์ชันใหม่ %s (ปัจจุบัน %s)", info.latest, APP_VERSION)
            self.show_update(info)
        self.run_bg(lambda: updater.check_for_update(APP_VERSION), done)

    def show_update(self, info=None):
        info = info or self.update_info
        if not info or not info.has_update:
            return
        if self.update_dialog is not None and self.update_dialog.win.winfo_exists():
            self.update_dialog.win.lift()
            return
        from ui_update import UpdateDialog
        self.update_dialog = UpdateDialog(self, info)

    def quit(self):
        if not self.ask_pin("ปิดโปรแกรม"):
            return
        if not T.confirm(self.root, "ปิดโปรแกรม", "จะไม่มีการตรวจการจ่ายยาจนกว่าจะเปิดโปรแกรมใหม่ ปิดเลยไหม?",
                         ok="ปิดโปรแกรม", kind="warning", danger=True):
            return
        log.info("ปิดโปรแกรม")
        self.checker.stop()
        try:
            if self.icon is not None:
                self.icon.stop()
        except Exception:  # noqa: BLE001
            pass
        self.root.destroy()
        os._exit(0)

    # ---------------- main ----------------
    def sync_autostart(self):
        try:
            if autostart.sync(self.cfg.get("autostart", True)):
                log.info("เปิดอัตโนมัติเมื่อเปิดเครื่อง: %s", "เปิด" if self.cfg.get("autostart", True) else "ปิด")
        except OSError as e:
            log.warning("ตั้งค่าเปิดอัตโนมัติไม่สำเร็จ: %s", e)

    def run(self):
        self.sync_autostart()
        if autostart.launched_at_startup():
            log.info("เปิดอัตโนมัติหลังเปิดเครื่อง")
        log.info("เริ่ม %s %s ไฟล์ตั้งค่า: %s (ยาที่ตรวจเก็บในฐานข้อมูล)", APP_TITLE, APP_VERSION,
                 os.path.join(DATA_DIR, "config.json"))
        self.start_tray()
        self.checker.start()
        self.root.after(150, self.pump)
        if not self.cfg["db"].get("user"):
            self.root.after(800, self.open_settings)
        self.root.mainloop()


_MUTEX = None


def apply_installer_choice():
    """ตัวติดตั้งเรียก AuthenTricker.exe --set-autostart=1|0 --exit (ด้วยสิทธิ์ผู้ใช้ที่ติดตั้ง)
    บันทึกตัวเลือก "เปิดอัตโนมัติเมื่อเปิดเครื่อง" ลงการตั้งค่า + registry ของผู้ใช้คนนั้น คืน True ถ้าต้องปิดทันที"""
    choice = autostart.installer_choice()
    if choice is None:
        return False
    cfg = config.load_config()
    cfg["autostart"] = choice
    config.save_config(cfg)
    try:
        autostart.sync(choice)
    except OSError as e:
        log.warning("ตั้งค่าเปิดอัตโนมัติไม่สำเร็จ: %s", e)
    log.info("ตัวติดตั้ง: เปิดอัตโนมัติเมื่อเปิดเครื่อง = %s", "เปิด" if choice else "ปิด")
    return "--exit" in sys.argv[1:]


def main():
    global _MUTEX
    setup_logging()
    if apply_installer_choice():
        return
    T.enable_dpi_awareness()
    _MUTEX = single_instance()  # ต้องถือ handle ไว้ตลอด ไม่งั้น mutex ถูกปิดตอน GC
    if _MUTEX is None:
        root = tk.Tk()
        root.withdraw()
        T.init(root)
        T.alert(root, APP_TITLE, "AuthenTricker เปิดอยู่แล้ว ดูที่ไอคอนรูปโล่ใน System Tray (มุมขวาล่าง)")
        return
    App().run()


if __name__ == "__main__":
    main()
