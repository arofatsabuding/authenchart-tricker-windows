# ui_settings.py
# ==============================================================
# หน้าตั้งค่า (เมนูด้านซ้าย): ยาที่ตรวจ / ทั่วไป / ฐานข้อมูล HOSxP
# และหน้าตั้งกฎยาทีละตัว (DrugRuleEditor) + หน้าผลทดสอบย้อนหลัง (ScanResult)
# ==============================================================

import copy
import time
import tkinter as tk
from tkinter import filedialog, ttk

import config
import rules_db
import ui_theme as T
from checker import LOGIN_REFRESH_SECONDS, NOT_LOGGED_IN, DrugChecker, fmt_qty, thai_date
from db import Database, to_text
from ui_theme import F, I, px


def drug_fullname(r):
    """ชื่อยาเต็ม: name + strength + units"""
    return " ".join(x for x in (to_text(r.get("name")).strip(), to_text(r.get("strength")).strip(),
                                to_text(r.get("units")).strip()) if x)


def thai_datetime(s):
    """'2026-12-30 12:40:37' → '30/12/2569 12:40:37'"""
    s = to_text(s)
    return f"{thai_date(s[:10])} {s[11:19]}".strip()


def pttype_text(rule):
    mode = rule.get("pttype_mode") or ("all" if rule.get("all_pttypes", True) else "only")
    pts = rule.get("pttypes") or []
    shown = ", ".join(pts[:5]) + (f" +{len(pts) - 5}" if len(pts) > 5 else "")
    if mode == "all" or (mode == "except" and not pts):
        return "ทุกสิทธิ"
    if mode == "except":
        return f"ทุกสิทธิ ยกเว้น {shown}"
    return f"เฉพาะ {shown}" if pts else "(ยังไม่เลือก)"


def qty_text(r):
    lo, hi, u = r.get("min_qty") or 0, r.get("max_qty") or 0, r.get("units") or ""
    if lo and hi:
        t = fmt_qty(lo) if lo == hi else f"{fmt_qty(lo)}–{fmt_qty(hi)}"
    elif hi:
        t = f"≤ {fmt_qty(hi)}"
    elif lo:
        t = f"≥ {fmt_qty(lo)}"
    else:
        return "ไม่จำกัด"
    return f"{t} {u}".strip()


def rule_summary(r):
    parts = [pttype_text(r)]
    if r.get("interval_days"):
        parts.append(f"จ่ายได้ 1 ครั้งทุก {r['interval_days']} วัน")
    lo, hi, u = r.get("min_qty") or 0, r.get("max_qty") or 0, r.get("units") or "หน่วย"
    if lo:
        parts.append(f"ครั้งละอย่างน้อย {fmt_qty(lo)} {u}")
    if hi:
        parts.append(f"ครั้งละไม่เกิน {fmt_qty(hi)} {u}")
    return "  •  ".join(parts)


PAGES = (("rules", "ยาที่ตรวจ", "health"), ("general", "ทั่วไป", "settings"), ("db", "ฐานข้อมูล HOSxP", "database"))


# ======================================================================
# หน้าตั้งค่าหลัก
# ======================================================================
class SettingsWindow:
    def __init__(self, app):
        self.app = app
        self.cfg = copy.deepcopy(app.cfg)
        self.rules = []              # ยาที่ตรวจ (อ่านจากตาราง authenchart_tricker_* ในฐานข้อมูล)
        self.rules_state = "idle"    # idle / loading / ok / missing / error
        self.rules_error = ""
        self.tables = {}             # {ชื่อตาราง: True/False}
        self.win = tk.Toplevel(app.root)
        self.win.title(f"AuthenTricker  •  ตั้งค่า ({app.version})")
        self.win.configure(bg=T.BG)
        self.win.minsize(px(940), px(600))
        app.set_icon(self.win)
        self.win.protocol("WM_DELETE_WINDOW", self.on_close)
        T.center(self.win, px(1080), px(740))

        self.build_sidebar()
        main = tk.Frame(self.win, bg=T.BG)
        main.pack(side="left", fill="both", expand=True)
        self.build_footer(main)
        self.header = tk.Frame(main, bg=T.BG)
        self.header.pack(fill="x", padx=px(32), pady=(px(26), px(14)))
        self.h_title = tk.Label(self.header, text="", font=F["h1"], fg=T.TEXT, bg=T.BG, anchor="w")
        self.h_title.pack(fill="x")
        self.h_sub = tk.Label(self.header, text="", font=F["body"], fg=T.MUTED, bg=T.BG, anchor="w")
        self.h_sub.pack(fill="x", pady=(px(2), 0))

        self.stack = tk.Frame(main, bg=T.BG)
        self.stack.pack(fill="both", expand=True, padx=px(32), pady=(0, px(8)))
        self.pages = {"rules": tk.Frame(self.stack, bg=T.BG)}
        for k in ("general", "db"):  # หน้าแบบฟอร์ม: เลื่อนขึ้นลงได้ถ้าหน้าต่างเตี้ย
            self.pages[k] = T.ScrollFrame(self.stack, bg=T.BG)
        self.build_rules_page(self.pages["rules"])
        self.build_general_page(self.pages["general"].inner)
        self.build_db_page(self.pages["db"].inner)
        self.show_page("db" if not self.cfg["db"].get("user") else "rules")
        if self.cfg["db"].get("user"):
            self.load_rules()
        else:
            self.set_rules_state("nodb")
        self.refresh_login(repeat=True)
        self.tick_status()

    # ---------------- โครงหน้า ----------------
    def build_sidebar(self):
        sb = tk.Frame(self.win, bg=T.SIDEBAR, width=px(236))
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        brand = tk.Frame(sb, bg=T.SIDEBAR)
        brand.pack(fill="x", padx=px(18), pady=(px(22), px(26)))
        try:  # โลโก้โปรแกรม (ถ้าโหลดไม่ได้ใช้ไอคอนโล่แทน)
            from PIL import Image, ImageTk
            from app_paths import resource
            self.logo_img = ImageTk.PhotoImage(Image.open(resource("logo.png")).resize((px(42), px(42)), Image.LANCZOS))
            tk.Label(brand, image=self.logo_img, bg=T.SIDEBAR, bd=0).pack(side="left")
        except Exception:  # noqa: BLE001
            T.icon_badge(brand, "shield", fill=T.PRIMARY, fg="white", d=40).pack(side="left")
        txt = tk.Frame(brand, bg=T.SIDEBAR)
        txt.pack(side="left", padx=px(10))
        tk.Label(txt, text="AuthenTricker", font=F["h3"], fg="white", bg=T.SIDEBAR, anchor="w").pack(fill="x")
        tk.Label(txt, text="ตรวจเงื่อนไขการจ่ายยา", font=F["xs"], fg=T.SIDEBAR_TEXT, bg=T.SIDEBAR,
                 anchor="w").pack(fill="x")

        tk.Label(sb, text="เมนู", font=F["xs_b"], fg="#6b7aa1", bg=T.SIDEBAR, anchor="w").pack(
            fill="x", padx=px(22), pady=(0, px(6)))
        self.nav = {}
        for key, text, icon in PAGES:
            b = T.Button(sb, text=text, icon=I[icon], kind="nav", size="nav", anchor="w", width=200,
                         command=lambda k=key: self.show_page(k))
            b.pack(fill="x", padx=px(14), pady=px(2))
            self.nav[key] = b

        bottom = tk.Frame(sb, bg=T.SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=px(14), pady=px(16))
        box = tk.Frame(bottom, bg=T.SIDEBAR_HOVER)
        box.pack(fill="x")
        inner = tk.Frame(box, bg=T.SIDEBAR_HOVER)
        inner.pack(fill="x", padx=px(12), pady=px(10))
        top = tk.Frame(inner, bg=T.SIDEBAR_HOVER)
        top.pack(fill="x")
        self.dot = tk.Canvas(top, width=px(10), height=px(10), bg=T.SIDEBAR_HOVER, highlightthickness=0)
        self.dot.pack(side="left", pady=px(2))
        tk.Label(top, text="สถานะการตรวจ", font=F["xs_b"], fg="white", bg=T.SIDEBAR_HOVER).pack(
            side="left", padx=px(6))
        self.status_lbl = tk.Label(inner, text="", font=F["xs"], fg=T.SIDEBAR_TEXT, bg=T.SIDEBAR_HOVER,
                                   anchor="w", justify="left", wraplength=px(180))
        self.status_lbl.pack(fill="x", pady=(px(4), 0))
        tk.Label(bottom, text=f"เวอร์ชัน {self.app.version}", font=F["xs"], fg="#6b7aa1", bg=T.SIDEBAR,
                 anchor="w").pack(fill="x", pady=(px(10), 0))

    def tick_status(self):
        if not self.win.winfo_exists():
            return
        ok, text = self.app.status
        self.dot.delete("all")
        self.dot.create_oval(1, 1, px(9), px(9), fill="#22c55e" if ok else "#ef4444", outline="")
        self.status_lbl.configure(text=text)
        self.win.after(1500, self.tick_status)

    def build_footer(self, parent):
        foot = tk.Frame(parent, bg=T.SURFACE)
        foot.pack(side="bottom", fill="x")
        tk.Frame(foot, bg=T.BORDER, height=1).pack(fill="x")
        row = tk.Frame(foot, bg=T.SURFACE)
        row.pack(fill="x", padx=px(32), pady=px(12))
        self.save_icon = T.icon_label(row, "check", "icon_sm", fg=T.SUCCESS)
        self.save_status = tk.Label(row, text="ยาที่ตรวจบันทึกลงฐานข้อมูลทันทีที่กดบันทึกในหน้าแก้ไขยา", font=F["small"],
                                    fg=T.MUTED, bg=T.SURFACE)
        self.save_status.pack(side="left")
        T.Button(row, text="บันทึก", icon=I["save"], kind="primary", command=self.on_save).pack(side="right")
        T.Button(row, text="ปิด", kind="secondary", command=self.on_close).pack(side="right", padx=px(8))

    def show_page(self, key):
        titles = {
            "rules": ("ยาที่ตรวจ", "เมื่อมีการจ่ายยาในรายการนี้ โปรแกรมจะตรวจการจ่ายซ้ำก่อนครบกำหนด และจำนวนต่อครั้ง"),
            "general": ("ทั่วไป", "เครื่องนี้ ผู้ใช้ HOSxP ที่ login และความถี่ในการตรวจ"),
            "db": ("ฐานข้อมูล HOSxP", "การเชื่อมต่อ MySQL / MariaDB ของ HOSxP"),
        }
        for k, page in self.pages.items():
            page.pack_forget()
            self.nav[k].set(kind="nav_active" if k == key else "nav")
        self.pages[key].pack(fill="both", expand=True)
        self.h_title.configure(text=titles[key][0])
        self.h_sub.configure(text=titles[key][1])
        self.current = key

    def flash(self, text, ok=True):
        self.save_status.configure(text=text, fg=T.SUCCESS if ok else T.DANGER)
        self.save_icon.configure(text=I["check"] if ok else I["error"], fg=T.SUCCESS if ok else T.DANGER)
        self.save_icon.pack(side="left", padx=(0, px(6)), before=self.save_status)

    # ---------------- หน้า: ยาที่ตรวจ ----------------
    def build_rules_page(self, page):
        self.banner = tk.Frame(page, bg=T.BG)
        stats = self.stats_frame = tk.Frame(page, bg=T.BG)
        stats.pack(fill="x", pady=(0, px(14)))
        self.stat_vals = {}
        for i, (key, text, icon, fill, fg) in enumerate((
                ("total", "ยาที่ตั้งไว้", "health", T.PRIMARY_SOFT, T.PRIMARY),
                ("on", "เปิดตรวจอยู่", "check", T.SUCCESS_SOFT, T.SUCCESS),
                ("off", "ปิดไว้", "pause", "#eef2f7", T.MUTED))):
            c = T.Card(stats, padding=16)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else px(12), 0))
            stats.columnconfigure(i, weight=1)
            T.icon_badge(c.body, icon, fill=fill, fg=fg, d=42).pack(side="left")
            t = tk.Frame(c.body, bg=T.SURFACE)
            t.pack(side="left", padx=px(12))
            self.stat_vals[key] = tk.Label(t, text="0", font=F["big"], fg=T.TEXT, bg=T.SURFACE, anchor="w")
            self.stat_vals[key].pack(fill="x")
            tk.Label(t, text=text, font=F["small"], fg=T.MUTED, bg=T.SURFACE, anchor="w").pack(fill="x")

        card = T.Card(page, padding=0)
        card.pack(fill="both", expand=True)
        bar = tk.Frame(card.body, bg=T.SURFACE)
        bar.pack(fill="x", padx=px(16), pady=px(14))
        sbox = tk.Frame(bar, bg=T.SURFACE)
        sbox.pack(side="left")
        T.icon_label(sbox, "search", "icon_sm", fg=T.SUBTLE, bg=T.SURFACE).pack(side="left", padx=(0, px(6)))
        self.rule_filter = tk.StringVar()
        e = ttk.Entry(sbox, textvariable=self.rule_filter, width=28)
        e.pack(side="left")
        self.rule_filter.trace_add("write", lambda *a: self.refresh_rules())
        T.Button(bar, text="เพิ่มยา", icon=I["add"], kind="primary", command=self.on_add_rule).pack(side="right")
        T.Button(bar, text="ส่งออก", icon=I["upload"], kind="secondary", size="md",
                 command=self.on_export).pack(side="right", padx=px(8))
        T.Button(bar, text="นำเข้า", icon=I["download"], kind="secondary", command=self.on_import).pack(side="right")
        tk.Frame(card.body, bg=T.BORDER, height=1).pack(fill="x")

        acts = tk.Frame(card.body, bg=T.SURFACE)
        acts.pack(side="bottom", fill="x", padx=px(16), pady=px(10))
        tk.Frame(card.body, bg=T.BORDER, height=1).pack(side="bottom", fill="x")
        self.row_btns = [
            T.Button(acts, text="แก้ไข", icon=I["edit"], kind="soft", size="sm", command=self.on_edit_rule),
            T.Button(acts, text="เปิด/ปิดการตรวจ", icon=I["power"], kind="secondary", size="sm",
                     command=self.on_toggle_rule),
            T.Button(acts, text="ลบ", icon=I["delete"], kind="danger_soft", size="sm", command=self.on_delete_rule),
        ]
        for b in self.row_btns:
            b.pack(side="left", padx=(0, px(8)))
        T.hint(acts, "ดับเบิลคลิกที่แถวเพื่อแก้ไข  •  คลิกขวาเพื่อดูคำสั่ง").pack(side="right")
        self.rules_holder = tk.Frame(card.body, bg=T.SURFACE)
        self.rules_holder.pack(fill="both", expand=True)
        cols = ("on", "name", "codes", "pttype", "days", "qty")

        def mk(box):
            tv = ttk.Treeview(box, columns=cols, show="headings", selectmode="browse")
            for c, text, w, anchor in (("on", "สถานะ", 100, "w"), ("name", "ยา", 190, "w"),
                                       ("codes", "รหัสยา", 120, "w"), ("pttype", "สิทธิที่ตรวจ", 120, "w"),
                                       ("days", "จ่ายได้ทุก", 80, "center"), ("qty", "จำนวนต่อครั้ง", 110, "center")):
                tv.heading(c, text=text, anchor=anchor)
                tv.column(c, width=px(w), minwidth=px(60), anchor=anchor, stretch=c in ("name", "pttype", "codes"))
            return tv
        self.tree_box, self.tree = T.with_scrollbar(self.rules_holder, mk, bg=T.SURFACE)
        self.tree.tag_configure("off", foreground=T.SUBTLE)
        self.tree.tag_configure("odd", background="#fbfcfe")
        self.tree.bind("<Double-1>", lambda e: self.on_edit_rule())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.update_row_actions())
        self.tree.bind("<Button-3>", self.on_rule_menu)
        self.tree.bind("<Delete>", lambda e: self.on_delete_rule())

        self.empty = tk.Frame(self.rules_holder, bg=T.SURFACE)
        T.icon_badge(self.empty, "health", d=64, size="icon_xl").pack(pady=(px(40), px(12)))
        tk.Label(self.empty, text="ยังไม่มียาที่ตรวจ", font=F["h2"], fg=T.TEXT, bg=T.SURFACE).pack()
        tk.Label(self.empty, text="เพิ่มยาที่ต้องการตรวจ เช่น ครีมไพล จ่ายได้ 30 วันต่อครั้ง ครั้งละไม่เกิน 1 หลอด",
                 font=F["body"], fg=T.MUTED, bg=T.SURFACE).pack(pady=(px(4), px(16)))
        T.Button(self.empty, text="เพิ่มยาตัวแรก", icon=I["add"], kind="primary", command=self.on_add_rule).pack()

        self.refresh_rules()

    # ---------------- ยาที่ตรวจ ↔ ฐานข้อมูล ----------------
    def by_text(self):
        """updated_by: ชื่อเครื่อง + คนที่ login"""
        users = ",".join(sorted(self.app.checker.login or []))
        return f"{config.computer_name(self.cfg)} {users}".strip()[:100]

    def db_task(self, work, done_msg=None, select=None, err_title="บันทึกลงฐานข้อมูลไม่สำเร็จ"):
        """ทำงานกับฐานข้อมูลเบื้องหลัง แล้วโหลดยาที่ตรวจใหม่ทั้งหมด (เห็นของเครื่องอื่นด้วย)"""
        form = self.db_form()

        def job():
            with Database(form) as db:
                res = work(db)
                status = rules_db.table_status(db)
                rules = rules_db.load_rules(db) if all(status.values()) else []
                return res, status, rules

        def done(out, err):
            if not self.win.winfo_exists():
                return
            if err:
                if done_msg is None:  # โหลดเฉยๆ
                    self.rules_error = str(err)
                    self.set_rules_state("error")
                else:
                    self.flash(f"บันทึกไม่สำเร็จ: {err}", ok=False)
                    T.alert(self.win, err_title, str(err), "error")
                return
            res, status, rules = out
            self.rules_loaded(status, rules)
            self.refresh_rules(select(res) if callable(select) else select)
            if done_msg:
                self.flash(f"{done_msg}  •  บันทึกลงฐานข้อมูลแล้ว {time.strftime('%H:%M:%S')}")
            self.app.checker.refresh_rules_soon()
        self.app.run_bg(job, done)

    def load_rules(self):
        self.set_rules_state("loading")
        self.db_task(lambda db: None)

    def rules_loaded(self, status, rules):
        self.tables = status
        self.rules = rules
        self.update_table_card()
        self.set_rules_state("ok" if all(status.values()) else "missing")

    def set_rules_state(self, state):
        self.rules_state = state
        for w in self.banner.winfo_children():
            w.destroy()
        legacy = len(self.cfg.get("rules") or [])
        missing = [t for t, ok in self.tables.items() if not ok]
        spec = {
            "loading": ("info", "clock", "กำลังโหลดยาที่ตรวจจากฐานข้อมูล...", None, []),
            "nodb": ("warn", "database", "ยังไม่ได้ตั้งค่าฐานข้อมูล",
                     "ยาที่ตรวจเก็บไว้ในฐานข้อมูล HOSxP ตั้งค่าการเชื่อมต่อก่อน",
                     [("ไปหน้าฐานข้อมูล", "primary", lambda: self.show_page("db"))]),
            "missing": ("warn", "warning", f"ยังไม่ได้สร้างตารางเก็บยาที่ตรวจ ({len(missing)} จาก 3 ตาราง)",
                        "ต้องสร้างตาราง authenchart_tricker_drug_rule, _icode, _pttype ในฐานข้อมูล HOSxP ก่อน "
                        "ระหว่างนี้โปรแกรมยังไม่ตรวจยา",
                        [("ตรวจสอบอีกครั้ง", "secondary", self.load_rules),
                         ("ดูวิธีสร้างตาราง", "primary", lambda: self.show_page("db"))]),
            "error": ("danger", "error", "โหลดยาที่ตรวจจากฐานข้อมูลไม่ได้", self.rules_error,
                      [("ไปหน้าฐานข้อมูล", "secondary", lambda: self.show_page("db")),
                       ("ลองใหม่", "primary", self.load_rules)]),
        }.get(state)
        if state == "ok" and legacy:
            spec = ("info", "upload", f"พบยาที่ตรวจ {legacy} รายการที่เคยตั้งไว้ในเครื่องนี้",
                    "ตอนนี้ยาที่ตรวจเก็บในฐานข้อมูล (ทุกเครื่องใช้ร่วมกัน) ย้ายรายการเดิมขึ้นฐานข้อมูลได้เลย",
                    [("ไม่ต้องย้าย", "ghost", self.on_discard_legacy),
                     ("ย้ายขึ้นฐานข้อมูล", "primary", self.on_migrate_legacy)])
        if not spec:
            self.banner.pack_forget()
        else:
            kind, icon, title, sub, buttons = spec
            fill, fg = {"info": (T.PRIMARY_SOFT, T.PRIMARY), "warn": (T.WARN_SOFT, T.WARN),
                        "danger": (T.DANGER_SOFT, T.DANGER)}[kind]
            box = T.Card(self.banner, padding=14, fill=fill, border=fill)
            box.pack(fill="x")
            T.icon_label(box.body, icon, "icon_lg", fg=fg, bg=fill).pack(side="left", padx=(px(2), px(12)))
            for text, k, cmd in reversed(buttons):
                T.Button(box.body, text=text, kind=k, size="sm", command=cmd).pack(side="right", padx=(px(8), 0))
            txt = tk.Frame(box.body, bg=fill)
            txt.pack(side="left", fill="x", expand=True)
            tk.Label(txt, text=title, font=F["h3"], fg=T.TEXT, bg=fill, anchor="w").pack(fill="x")
            if sub:
                tk.Label(txt, text=sub, font=F["small"], fg=T.TEXT_2, bg=fill, anchor="w", justify="left",
                         wraplength=px(520)).pack(fill="x")
            self.banner.pack(fill="x", pady=(0, px(14)), before=self.stats_frame)
        if hasattr(self, "tree"):
            self.refresh_rules()

    def need_tables(self):
        """เพิ่ม/แก้ยาได้เมื่อตารางพร้อมแล้วเท่านั้น"""
        if self.rules_state == "ok":
            return True
        msg = {"missing": "ยังไม่ได้สร้างตารางเก็บยาที่ตรวจในฐานข้อมูล\nสร้างตาราง 3 ตารางตาม SQL ในหน้า "
                          "\"ฐานข้อมูล HOSxP\" ก่อน แล้วกด \"ตรวจสอบตาราง\"",
               "loading": "กำลังโหลดยาที่ตรวจจากฐานข้อมูล รอสักครู่"}.get(
            self.rules_state, "ยังเชื่อมต่อฐานข้อมูลไม่ได้ ตั้งค่าในหน้า \"ฐานข้อมูล HOSxP\" ก่อน")
        T.alert(self.win, "ยังแก้ยาที่ตรวจไม่ได้", msg, "warning")
        if self.rules_state != "loading":
            self.show_page("db")
        return False

    def on_migrate_legacy(self):
        legacy = list(self.cfg.get("rules") or [])
        if not legacy or not self.need_tables():
            return
        by = self.by_text()

        def work(db):
            return rules_db.save_many(db, legacy, by)

        def after(_ids):
            self.cfg["rules"] = []
            self.autosave(quiet=True)
            self.set_rules_state(self.rules_state)
            return None
        self.db_task(work, f"ย้ายยาที่ตรวจ {len(legacy)} รายการขึ้นฐานข้อมูลแล้ว", select=after)

    def on_discard_legacy(self):
        if T.confirm(self.win, "ไม่ย้ายรายการเดิม", "ลบยาที่ตรวจที่เคยตั้งไว้ในเครื่องนี้ (ไม่กระทบรายการในฐานข้อมูล) ใช่ไหม?\n"
                     "ถ้าอยากเก็บไว้ กด \"ส่งออก\" ก่อนได้", ok="ลบรายการเดิม", kind="warning"):
            self.cfg["rules"] = []
            self.autosave(quiet=True)
            self.set_rules_state(self.rules_state)

    def refresh_rules(self, select=None):
        rules = self.rules
        on = sum(1 for r in rules if r.get("enabled"))
        for k, v in (("total", len(rules)), ("on", on), ("off", len(rules) - on)):
            self.stat_vals[k].configure(text=str(v))
        words = self.rule_filter.get().strip().lower().split() if hasattr(self, "rule_filter") else []
        self.tree.delete(*self.tree.get_children())
        shown = 0
        for r in rules:
            hay = f"{r.get('name')} {' '.join(r.get('icodes', []))} {r.get('note', '')}".lower()
            if not all(w in hay for w in words):
                continue
            tags = (() if r.get("enabled") else ("off",)) + (("odd",) if shown % 2 else ())
            self.tree.insert("", "end", iid=r["id"], tags=tags, values=(
                "●  เปิดตรวจ" if r.get("enabled") else "○  ปิดไว้",
                r.get("name"),
                ", ".join(r.get("icodes", [])),
                pttype_text(r),
                f"{r['interval_days']} วัน" if r.get("interval_days") else "—",
                qty_text(r),
            ))
            shown += 1
        if rules:
            self.empty.pack_forget()
            self.tree_box.pack(fill="both", expand=True)
        else:
            self.tree_box.pack_forget()
            self.empty.pack(fill="both", expand=True)
        if select and self.tree.exists(select):
            self.tree.selection_set(select)
            self.tree.see(select)
        self.update_row_actions()

    def update_row_actions(self):
        state = "normal" if self.tree.selection() else "disabled"
        for b in self.row_btns:
            b.set(state=state)

    def on_rule_menu(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        m = tk.Menu(self.win, tearoff=0, font=F["body"], bg=T.SURFACE, fg=T.TEXT, activebackground=T.PRIMARY_SOFT,
                    activeforeground=T.TEXT, bd=0)
        m.add_command(label="  แก้ไข", command=self.on_edit_rule)
        m.add_command(label="  เปิด/ปิดการตรวจ", command=self.on_toggle_rule)
        m.add_separator()
        m.add_command(label="  ลบ", command=self.on_delete_rule, foreground=T.DANGER)
        m.tk_popup(e.x_root, e.y_root)

    def selected_rule(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return next((r for r in self.rules if r["id"] == sel[0]), None)

    def on_add_rule(self):
        if self.need_tables():
            DrugRuleEditor(self, config.normalize_rule({"id": "new"}), is_new=True)

    def on_edit_rule(self):
        r = self.selected_rule()
        if r and self.need_tables():
            DrugRuleEditor(self, copy.deepcopy(r))

    def rule_saved(self, rule, is_new):
        by = self.by_text()
        if is_new:
            rule = dict(rule, id="")
        self.db_task(lambda db: rules_db.save_rule(db, rule, by),
                     f"{'เพิ่ม' if is_new else 'แก้ไข'} \"{rule['name']}\"", select=lambda rid: rid)

    def on_toggle_rule(self):
        r = self.selected_rule()
        if r and self.need_tables():
            on = not r.get("enabled")
            by = self.by_text()
            self.db_task(lambda db: rules_db.set_enabled(db, r["id"], on, by),
                         f"{'เปิด' if on else 'ปิด'}ตรวจ \"{r['name']}\"", select=r["id"])

    def on_delete_rule(self):
        r = self.selected_rule()
        if r and self.need_tables() and T.confirm(
                self.win, "ลบยาที่ตรวจ", f"เลิกตรวจยา \"{r.get('name')}\" และลบออกจากฐานข้อมูลใช่ไหม?\n"
                "(ทุกเครื่องจะเลิกตรวจยานี้)", ok="ลบ", kind="danger", danger=True):
            self.db_task(lambda db: rules_db.delete_rule(db, r["id"]), f"ลบ \"{r['name']}\"")

    def on_export(self):
        path = filedialog.asksaveasfilename(parent=self.win, defaultextension=".json",
                                            initialfile="tricker-drugs.json", filetypes=[("JSON", "*.json")])
        if path:
            config.export_rules({"rules": self.rules}, path)
            T.alert(self.win, "ส่งออกแล้ว", f"บันทึกยาที่ตรวจ {len(self.rules)} รายการไว้ที่\n{path}\n\n"
                    "ใช้สำรองไว้ หรือนำไปกด \"นำเข้า\" ที่โรงพยาบาลอื่นได้", "success")

    def on_import(self):
        if not self.need_tables():
            return
        path = filedialog.askopenfilename(parent=self.win, filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            rules = config.import_rules(path)
        except Exception as e:  # noqa: BLE001
            T.alert(self.win, "นำเข้าไม่สำเร็จ", str(e), "error")
            return
        replace = T.dialog(self.win, "นำเข้ายาที่ตรวจ", f"พบ {len(rules)} รายการในไฟล์ จะนำเข้าแบบไหน?", "question",
                           (("ยกเลิก", "ghost", None), ("เพิ่มต่อท้าย", "secondary", False),
                            ("แทนที่ทั้งหมด", "primary", True)))
        if replace is None:
            return
        if replace and not T.confirm(self.win, "แทนที่ทั้งหมด", f"ลบยาที่ตรวจในฐานข้อมูลทั้ง {len(self.rules)} รายการ "
                                     f"แล้วใช้ {len(rules)} รายการจากไฟล์แทนใช่ไหม?\n(มีผลกับทุกเครื่อง)",
                                     ok="แทนที่", kind="danger", danger=True):
            return
        by = self.by_text()
        self.db_task(lambda db: rules_db.save_many(db, rules, by, replace=replace),
                     f"นำเข้ายาที่ตรวจ {len(rules)} รายการ")

    # ---------------- หน้า: ทั่วไป ----------------
    def build_general_page(self, page):
        self.poll_var = tk.StringVar(value=str(self.cfg.get("poll_seconds", 1)))

        c = T.Card(page)
        c.pack(fill="x")
        T.card_header(c, "เครื่องนี้", "ใช้หาว่าใคร login HOSxP อยู่ที่เครื่องนี้ popup จะเด้งเฉพาะรายการที่คนนั้นจ่ายยา",
                      icon="laptop")
        tiles = tk.Frame(c.body, bg=T.SURFACE)
        tiles.pack(fill="x")
        tiles.columnconfigure(0, weight=1, uniform="t")
        tiles.columnconfigure(1, weight=1, uniform="t")

        t1 = T.Card(tiles, padding=14, fill=T.SURFACE_ALT)
        t1.grid(row=0, column=0, sticky="nsew", padx=(0, px(6)))
        tk.Label(t1.body, text="ชื่อเครื่อง (computer name)", font=F["small_b"], fg=T.TEXT_2, bg=T.SURFACE_ALT,
                 anchor="w").pack(fill="x")
        tk.Label(t1.body, text=config.computer_name(self.cfg), font=F["h2"], fg=T.TEXT, bg=T.SURFACE_ALT,
                 anchor="w").pack(fill="x", pady=(px(4), px(2)))
        tk.Label(t1.body, text="ดึงจากชื่อเครื่อง Windows อัตโนมัติ (onlineuser.servername)", font=F["xs"],
                 fg=T.MUTED, bg=T.SURFACE_ALT, anchor="w").pack(fill="x")

        t2 = T.Card(tiles, padding=14, fill=T.SURFACE_ALT)
        t2.grid(row=0, column=1, sticky="nsew", padx=(px(6), 0))
        top = tk.Frame(t2.body, bg=T.SURFACE_ALT)
        top.pack(fill="x")
        tk.Label(top, text="ผู้ใช้ HOSxP ที่ login (kskloginname)", font=F["small_b"], fg=T.TEXT_2,
                 bg=T.SURFACE_ALT, anchor="w").pack(side="left")
        T.Button(top, icon=I["refresh"], kind="ghost", size="sm", command=self.refresh_login,
                 tooltip="ตรวจตอนนี้").pack(side="right")
        lrow = tk.Frame(t2.body, bg=T.SURFACE_ALT)
        lrow.pack(fill="x", pady=(px(2), px(2)))
        self.login_pill = T.Pill(lrow, "กำลังตรวจ...", "neutral", icon=I["user"])
        self.login_pill.pack(side="left")
        self.login_since_lbl = tk.Label(t2.body, text="", font=F["xs"], fg=T.TEXT_2, bg=T.SURFACE_ALT, anchor="w")
        self.login_since_lbl.pack(fill="x")
        tk.Label(t2.body, text=f"ตรวจใหม่ทุก {LOGIN_REFRESH_SECONDS} วินาที  •  รายการที่แก้ก่อนเวลาเริ่มใช้ จะไม่เด้งที่เครื่องนี้",
                 font=F["xs"], fg=T.MUTED, bg=T.SURFACE_ALT, anchor="w").pack(fill="x")

        c2 = T.Card(page)
        c2.pack(fill="x", pady=(px(14), 0))
        T.card_header(c2, "การตรวจ", "ความถี่ในการดึงข้อมูลการจ่ายยาจากฐานข้อมูล", icon="clock")
        row = tk.Frame(c2.body, bg=T.SURFACE)
        row.pack(fill="x")
        tk.Label(row, text="ตรวจทุกๆ", font=F["body"], fg=T.TEXT, bg=T.SURFACE).pack(side="left")
        ttk.Spinbox(row, from_=1, to=600, textvariable=self.poll_var, width=6, justify="center").pack(
            side="left", padx=px(8))
        tk.Label(row, text="วินาที", font=F["body"], fg=T.TEXT, bg=T.SURFACE).pack(side="left")
        T.hint(row, "   แนะนำ 1 วินาที: หมอบันทึกแล้ว popup ขึ้นแทบทันที").pack(side="left")

        c3 = T.Card(page)
        c3.pack(fill="x", pady=(px(14), 0))
        T.card_header(c3, "เครื่องมือ", "ดูหน้าตาการแจ้งเตือน และไฟล์ประวัติ/log ของเครื่องนี้", icon="report")
        row = tk.Frame(c3.body, bg=T.SURFACE)
        row.pack(fill="x")
        T.Button(row, text="ดูตัวอย่างหน้าแจ้งเตือน", icon=I["eye"], kind="soft",
                 command=self.app.show_sample_popup).pack(side="left")
        T.Button(row, text="เปิดโฟลเดอร์ประวัติ / log", icon=I["folder"], kind="secondary",
                 command=self.app.open_data_dir).pack(side="left", padx=px(8))

        # ----- เวอร์ชัน / อัปเดต -----
        c4 = T.Card(page)
        c4.pack(fill="x", pady=(px(14), 0))
        T.card_header(c4, "เวอร์ชันโปรแกรม", "กด \"ตรวจสอบเวอร์ชัน\" เมื่อต้องการดูว่ามีเวอร์ชันใหม่ไหม (ไม่ตรวจอัตโนมัติ)", icon="upload")
        row = tk.Frame(c4.body, bg=T.SURFACE)
        row.pack(fill="x")
        left = tk.Frame(row, bg=T.SURFACE)
        left.pack(side="left")
        tk.Label(left, text="เวอร์ชันที่ใช้อยู่", font=F["small"], fg=T.MUTED, bg=T.SURFACE, anchor="w").pack(fill="x")
        tk.Label(left, text=self.app.version, font=F["h2"], fg=T.TEXT, bg=T.SURFACE, anchor="w").pack(fill="x")
        self.ver_pill = T.Pill(row, "ยังไม่ได้ตรวจ", "neutral")
        self.ver_pill.pack(side="left", padx=px(18))
        self.ver_install = T.Button(row, text="ดูรายละเอียด / อัปเดต", icon=I["download"], kind="primary",
                                    command=self.app.show_update)
        self.ver_btn = T.Button(row, text="ตรวจสอบเวอร์ชัน", icon=I["refresh"], kind="secondary",
                                command=self.on_check_update)
        self.ver_btn.pack(side="right")
        self.ver_hint = T.hint(c4.body, "")
        self.ver_hint.pack(fill="x", pady=(px(8), 0))
        self.show_update_state(self.app.update_info)

    def show_update_state(self, info):
        if not self.win.winfo_exists():
            return
        self.ver_install.pack_forget()
        when = f"ตรวจล่าสุด {self.app.update_checked} น." if self.app.update_checked else ""
        if info is None:
            T.set_pill(self.ver_pill, "ยังไม่ได้ตรวจ", "neutral")
            self.ver_hint.configure(text="")
            return
        if info.error:
            T.set_pill(self.ver_pill, "ตรวจไม่ได้", "warn", icon=I["warning"])
            self.ver_hint.configure(text=f"{info.error}  {when}".strip())
        elif info.has_update:
            T.set_pill(self.ver_pill, f"มีเวอร์ชันใหม่ {info.latest}", "primary", icon=I["upload"])
            self.ver_install.pack(side="right", padx=(px(8), 0))
            self.ver_hint.configure(text=when)
        else:
            T.set_pill(self.ver_pill, "เป็นเวอร์ชันล่าสุดแล้ว", "success", icon=I["check"])
            self.ver_hint.configure(text=when)

    def on_check_update(self):
        T.set_pill(self.ver_pill, "กำลังตรวจสอบ...", "neutral", icon=I["clock"])
        self.ver_btn.set(state="disabled")

        def cb(info):
            if self.win.winfo_exists():
                self.ver_btn.set(state="normal")
                self.show_update_state(info)
        self.app.check_update(callback=cb)

    def refresh_login(self, repeat=False):
        """แสดง kskloginname ของคนที่ login เครื่องนี้ (ตรวจซ้ำทุก 10 วินาทีขณะเปิดหน้าตั้งค่า)"""
        if not self.win.winfo_exists():
            return
        cfg = self.collect()

        def work():
            with Database(cfg["db"]) as db:
                return DrugChecker(cfg).login_users(db)

        def done(users, err):
            if not self.win.winfo_exists():
                return
            if err:
                T.set_pill(self.login_pill, "อ่านตาราง onlineuser ไม่ได้", "danger", icon=I["error"])
            elif users:
                T.set_pill(self.login_pill, ", ".join(sorted(users)), "success", icon=I["user"])
            else:
                T.set_pill(self.login_pill, NOT_LOGGED_IN, "warn", icon=I["user"])
            since = [self.app.checker.login_since.get(u.lower()) for u in sorted(users or [])]
            since = [x for x in since if x]
            self.login_since_lbl.configure(text=f"เริ่มใช้เครื่องนี้ตั้งแต่ {thai_datetime(since[0])}" if since else "")
        if cfg["db"].get("user"):
            self.app.run_bg(work, done)
        else:
            T.set_pill(self.login_pill, "ยังไม่ได้ตั้งค่าฐานข้อมูล", "warn", icon=I["database"])
        if repeat:
            self.win.after(LOGIN_REFRESH_SECONDS * 1000, lambda: self.refresh_login(repeat=True))

    # ---------------- หน้า: ฐานข้อมูล ----------------
    def build_db_page(self, page):
        d = self.cfg["db"]
        self.db_vars = {k: tk.StringVar(value=str(d.get(k, ""))) for k in
                        ("host", "port", "database", "user", "password", "charset")}
        c = T.Card(page)
        c.pack(fill="x")
        T.card_header(c, "การเชื่อมต่อ", "ฐานข้อมูล MySQL / MariaDB ของ HOSxP", icon="database")
        grid = tk.Frame(c.body, bg=T.SURFACE)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=3, uniform="g")
        grid.columnconfigure(1, weight=2, uniform="g")
        fields = [("host", "เครื่องฐานข้อมูล (host / IP)", 0, 0), ("port", "พอร์ต", 0, 1),
                  ("database", "ชื่อฐานข้อมูล", 1, 0), ("charset", "ชุดตัวอักษร", 1, 1),
                  ("user", "ผู้ใช้", 2, 0), ("password", "รหัสผ่าน", 2, 1)]
        for key, text, r, col in fields:
            cell = tk.Frame(grid, bg=T.SURFACE)
            cell.grid(row=r, column=col, sticky="we", padx=(0 if col == 0 else px(12), 0), pady=(0, px(12)))
            T.field_label(cell, text).pack(fill="x", pady=(0, px(4)))
            if key == "charset":
                w = ttk.Combobox(cell, textvariable=self.db_vars[key], values=("utf8mb4", "utf8", "tis620"))
            else:
                w = ttk.Entry(cell, textvariable=self.db_vars[key], show="•" if key == "password" else "")
            w.pack(fill="x")
        T.hint(c.body, "HOSxP รุ่นเก่าที่เก็บภาษาไทยเป็น TIS-620 ให้เลือก tis620  •  รุ่นใหม่ใช้ utf8mb4").pack(fill="x")
        row = tk.Frame(c.body, bg=T.SURFACE)
        row.pack(fill="x", pady=(px(14), 0))
        self.test_btn = T.Button(row, text="ทดสอบการเชื่อมต่อ", icon=I["plug"], kind="primary",
                                 command=self.on_test_db)
        self.test_btn.pack(side="left")
        self.db_pill = T.Pill(row, "ยังไม่ได้ทดสอบ", "neutral")
        self.db_pill.pack(side="left", padx=px(12))

        # ----- ตารางเก็บยาที่ตรวจ -----
        c3 = T.Card(page)
        c3.pack(fill="x", pady=(px(14), 0))
        T.card_header(c3, "ตารางเก็บยาที่ตรวจ (ต้องสร้างก่อนใช้งาน)",
                      "ยาที่ตรวจเก็บไว้ในฐานข้อมูล HOSxP ทุกเครื่องใช้ชุดเดียวกัน แก้ที่เครื่องไหนก็เห็นทุกเครื่อง",
                      icon="list")
        steps = tk.Frame(c3.body, bg=T.SURFACE)
        steps.pack(fill="x", pady=(0, px(10)))
        for n, text in enumerate(("คัดลอก SQL ด้านล่าง ไปรันใน HeidiSQL / Navicat / phpMyAdmin "
                                  "ด้วยผู้ใช้ที่มีสิทธิ์สร้างตาราง (ทำครั้งเดียวต่อโรงพยาบาล)",
                                  "กด \"ตรวจสอบตาราง\" ให้ขึ้น \"สร้างแล้ว\" ครบ 3 ตาราง"), 1):
            r = tk.Frame(steps, bg=T.SURFACE)
            r.pack(fill="x", pady=(0, px(4)))
            T.Pill(r, str(n), "primary").pack(side="left", padx=(0, px(8)))
            tk.Label(r, text=text, font=F["body"], fg=T.TEXT_2, bg=T.SURFACE, anchor="w", justify="left",
                     wraplength=px(600)).pack(side="left", fill="x")
        tbl = tk.Frame(c3.body, bg=T.SURFACE_ALT, highlightthickness=1, highlightbackground=T.BORDER)
        tbl.pack(fill="x", pady=(px(4), px(12)))
        self.table_pills = {}
        for t in rules_db.TABLES:
            r = tk.Frame(tbl, bg=T.SURFACE_ALT)
            r.pack(fill="x", padx=px(12), pady=px(5))
            tk.Label(r, text=t, font=F["mono"], fg=T.TEXT, bg=T.SURFACE_ALT, anchor="w").pack(side="left")
            self.table_pills[t] = T.Pill(r, "ยังไม่ได้ตรวจ", "neutral")
            self.table_pills[t].pack(side="right")
        row = tk.Frame(c3.body, bg=T.SURFACE)
        row.pack(fill="x", pady=(0, px(10)))
        self.check_tables_btn = T.Button(row, text="ตรวจสอบตาราง", icon=I["refresh"], kind="primary",
                                         command=self.on_check_tables)
        self.check_tables_btn.pack(side="left")
        T.Button(row, text="คัดลอก SQL", icon=I["doc"], kind="secondary",
                 command=lambda: self.copy_text(rules_db.CREATE_SQL, "คัดลอก SQL สร้างตารางแล้ว")).pack(
            side="left", padx=px(8))
        self.tables_pill = T.Pill(row, "ยังไม่ได้ตรวจ", "neutral")
        self.tables_pill.pack(side="left", padx=px(4))

        def mk(box):
            t = tk.Text(box, height=14, font=F["mono"], bg="#0f172a", fg="#e2e8f0", bd=0, relief="flat",
                        padx=px(12), pady=px(10), insertbackground="white", wrap="none")
            t.insert("1.0", rules_db.CREATE_SQL.strip())
            t.configure(state="disabled")
            return t
        box, _code = T.with_scrollbar(c3.body, mk, bg=T.SURFACE)
        box.pack(fill="x")

        # ----- สิทธิ์ผู้ใช้ -----
        c2 = T.Card(page)
        c2.pack(fill="x", pady=(px(14), 0))
        T.card_header(c2, "สิทธิ์ผู้ใช้ที่แนะนำ", "สร้างผู้ใช้แยกสำหรับโปรแกรมนี้: อ่านข้อมูล HOSxP ได้อย่างเดียว "
                      "เขียนได้เฉพาะ 3 ตารางเก็บยาที่ตรวจ", icon="info")
        grant = "CREATE USER 'tricker'@'%' IDENTIFIED BY '...';\n" + rules_db.grant_sql()
        code = tk.Text(c2.body, height=grant.count("\n") + 1, font=F["mono"], bg="#0f172a", fg="#e2e8f0", bd=0,
                       relief="flat", padx=px(12), pady=px(10), insertbackground="white", wrap="none")
        code.insert("1.0", grant)
        code.configure(state="disabled")
        code.pack(fill="x")
        T.Button(c2.body, text="คัดลอก", icon=I["doc"], kind="secondary", size="sm",
                 command=lambda: self.copy_text(grant, "คัดลอกคำสั่งสิทธิ์ผู้ใช้แล้ว")).pack(anchor="w", pady=(px(10), 0))

    def copy_text(self, text, msg):
        self.win.clipboard_clear()
        self.win.clipboard_append(text)
        self.flash(msg)

    def update_table_card(self):
        for t, pill in self.table_pills.items():
            ok = self.tables.get(t)
            if ok is None:
                T.set_pill(pill, "ยังไม่ได้ตรวจ", "neutral")
            elif ok:
                T.set_pill(pill, "สร้างแล้ว", "success", icon=I["check"])
            else:
                T.set_pill(pill, "ยังไม่มี", "danger", icon=I["error"])
        if self.tables:
            n = sum(1 for v in self.tables.values() if v)
            if n == len(rules_db.TABLES):
                T.set_pill(self.tables_pill, "พร้อมใช้งาน ครบ 3 ตาราง", "success", icon=I["check"])
            else:
                T.set_pill(self.tables_pill, f"สร้างแล้ว {n} จาก 3 ตาราง", "warn", icon=I["warning"])

    def on_check_tables(self):
        T.set_pill(self.tables_pill, "กำลังตรวจสอบ...", "neutral", icon=I["clock"])
        self.check_tables_btn.set(state="disabled")
        form = self.db_form()

        def work():
            with Database(form) as db:
                status = rules_db.table_status(db)
                return status, (rules_db.load_rules(db) if all(status.values()) else [])

        def done(res, err):
            if not self.win.winfo_exists():
                return
            self.check_tables_btn.set(state="normal")
            if err:
                T.set_pill(self.tables_pill, "เชื่อมต่อฐานข้อมูลไม่ได้", "danger", icon=I["error"])
                self.rules_error = str(err)
                self.set_rules_state("error")
                return
            self.rules_loaded(*res)
            self.app.checker.refresh_rules_soon()
        self.app.run_bg(work, done)

    def db_form(self):
        out = {k: v.get().strip() for k, v in self.db_vars.items()}
        out["password"] = self.db_vars["password"].get()
        try:
            out["port"] = int(out["port"] or 3306)
        except ValueError:
            out["port"] = 3306
        return out

    def on_test_db(self):
        T.set_pill(self.db_pill, "กำลังเชื่อมต่อ...", "neutral", icon=I["clock"])
        self.test_btn.set(state="disabled")
        form = self.db_form()

        def work():
            with Database(form) as db:
                DrugChecker({"db": form}).schema(db)
                status = rules_db.table_status(db)
                rules = rules_db.load_rules(db) if all(status.values()) else []
                return db.scalar("SELECT VERSION()"), status, rules

        def done(res, err):
            if not self.win.winfo_exists():
                return
            self.test_btn.set(state="normal")
            if err:
                T.set_pill(self.db_pill, "เชื่อมต่อไม่ได้", "danger", icon=I["error"])
                T.alert(self.win, "เชื่อมต่อไม่สำเร็จ", str(err), "error")
            else:
                ver, status, rules = res
                T.set_pill(self.db_pill, f"เชื่อมต่อได้  •  {to_text(ver)}", "success", icon=I["check"])
                self.rules_loaded(status, rules)
                self.autosave()
                self.refresh_login()
        self.app.run_bg(work, done)

    # ---------------- บันทึก ----------------
    def collect(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["db"] = self.db_form()
        cfg["poll_seconds"] = self.poll_var.get()
        return config.normalize(cfg)

    def on_save(self):
        try:
            self.app.apply_config(self.collect())
        except Exception as e:  # noqa: BLE001
            T.alert(self.win, "บันทึกไม่สำเร็จ", str(e), "error")
            return
        self.cfg = copy.deepcopy(self.app.cfg)
        self.flash(f"บันทึกแล้ว {time.strftime('%H:%M:%S')}  •  เริ่มตรวจตามการตั้งค่าใหม่แล้ว")

    def autosave(self, quiet=False):
        """บันทึกการตั้งค่าเครื่องนี้ทันทีเมื่อทดสอบฐานข้อมูลผ่าน (กันลืมกดบันทึก)"""
        try:
            self.app.apply_config(self.collect())
        except Exception as e:  # noqa: BLE001
            self.flash(f"บันทึกอัตโนมัติไม่สำเร็จ: {e}", ok=False)
            return
        self.cfg = copy.deepcopy(self.app.cfg)
        if not quiet:
            self.flash(f"บันทึกอัตโนมัติแล้ว {time.strftime('%H:%M:%S')}")

    def on_close(self):
        if self.collect() != config.normalize(self.app.cfg):
            ans = T.ask3(self.win, "ยังไม่ได้บันทึก", "มีการเปลี่ยนแปลงที่ยังไม่บันทึก บันทึกก่อนปิดไหม?")
            if ans is None:
                return
            if ans:
                try:
                    self.app.apply_config(self.collect())
                except Exception as e:  # noqa: BLE001
                    T.alert(self.win, "บันทึกไม่สำเร็จ", str(e), "error")
                    return
        self.win.destroy()
        self.app.settings = None


# ======================================================================
# หน้าตั้งยาที่ตรวจ 1 ตัว
# ======================================================================
class DrugRuleEditor:
    def __init__(self, settings, rule, is_new=False):
        self.settings = settings
        self.app = settings.app
        self.rule = rule
        self.is_new = is_new
        self.icodes = list(rule["icodes"])
        self.drug_names = {}
        self.search_results = []
        self.all_drugs = []
        self.pttypes = []                       # [(code, name)]
        only = rule.get("pttype_mode") == "only"
        self.pt_only = set(rule["pttypes"]) if only else set()        # แบบ "เฉพาะบางสิทธิ": สิทธิที่เลือก
        self.pt_excl = set() if only else set(rule["pttypes"])        # แบบ "ทุกสิทธิ": สิทธิที่ยกเว้น
        self.pt_shown = []
        self.pt_loaded = False

        self.win = tk.Toplevel(settings.win)
        self.win.title("เพิ่มยาที่ตรวจ" if is_new else f"แก้ไข: {rule.get('name')}")
        self.win.configure(bg=T.BG)
        self.win.minsize(px(860), px(560))
        self.win.transient(settings.win)
        self.app.set_icon(self.win)
        T.center(self.win, px(960), px(820), parent=settings.win)

        self.build_header()
        self.build_footer()
        self.scroll = T.ScrollFrame(self.win, bg=T.BG)
        self.scroll.pack(fill="both", expand=True)
        body = tk.Frame(self.scroll.inner, bg=T.BG)
        body.pack(fill="both", expand=True, padx=px(28), pady=(px(4), px(20)))
        self.build_drug(body)
        self.build_pttype(body)
        self.build_limits(body)
        self.update_summary()
        self.load_pttypes()
        self.load_drug_list()
        self.win.grab_set()

    # ---------------- หัว / ท้าย ----------------
    def build_header(self):
        h = tk.Frame(self.win, bg=T.BG)
        h.pack(fill="x", padx=px(28), pady=(px(22), px(12)))
        T.icon_badge(h, "health", d=46).pack(side="left")
        t = tk.Frame(h, bg=T.BG)
        t.pack(side="left", padx=px(14))
        tk.Label(t, text="เพิ่มยาที่ตรวจ" if self.is_new else "แก้ไขยาที่ตรวจ", font=F["h1"], fg=T.TEXT, bg=T.BG,
                 anchor="w").pack(fill="x")
        self.summary = tk.Label(t, text="", font=F["small"], fg=T.MUTED, bg=T.BG, anchor="w")
        self.summary.pack(fill="x")
        self.enabled_var = tk.BooleanVar(value=self.rule.get("enabled", True))
        T.Switch(h, self.enabled_var, text="เปิดตรวจยานี้").pack(side="right")

    def build_footer(self):
        foot = tk.Frame(self.win, bg=T.SURFACE)
        foot.pack(side="bottom", fill="x")
        tk.Frame(foot, bg=T.BORDER, height=1).pack(fill="x")
        row = tk.Frame(foot, bg=T.SURFACE)
        row.pack(fill="x", padx=px(28), pady=px(12))
        T.Button(row, text="ทดสอบกับการจ่ายยาย้อนหลัง 30 วัน", icon=I["chart"], kind="soft",
                 command=self.on_scan).pack(side="left")
        T.Button(row, text="บันทึก", icon=I["save"], kind="primary", command=self.on_ok).pack(side="right")
        T.Button(row, text="ยกเลิก", kind="secondary", command=self.win.destroy).pack(side="right", padx=px(8))

    def section(self, parent, num, title, subtitle):
        c = T.Card(parent)
        c.pack(fill="x", pady=(0, px(14)))
        row = tk.Frame(c.body, bg=T.SURFACE)
        row.pack(fill="x", pady=(0, px(12)))
        cv = tk.Canvas(row, width=px(28), height=px(28), bg=T.SURFACE, highlightthickness=0)
        cv._img = T.circle_image(px(28), T.PRIMARY)
        cv.create_image(0, 0, image=cv._img, anchor="nw")
        cv.create_text(px(14), px(14), text=str(num), font=F["small_b"], fill="white")
        cv.pack(side="left", anchor="n")
        t = tk.Frame(row, bg=T.SURFACE)
        t.pack(side="left", padx=px(10), fill="x", expand=True)
        tk.Label(t, text=title, font=F["h3"], fg=T.TEXT, bg=T.SURFACE, anchor="w").pack(fill="x")
        tk.Label(t, text=subtitle, font=F["small"], fg=T.MUTED, bg=T.SURFACE, anchor="w").pack(fill="x")
        return c.body, row

    # ---------------- 1. ยา ----------------
    def build_drug(self, parent):
        f, _row = self.section(parent, 1, "เลือกยา", "เลือกได้หลายรหัส (เช่น ยาเดียวกันคนละขนาด) จะนับรวมเป็นยาตัวเดียวกัน")
        cols = tk.Frame(f, bg=T.SURFACE)
        cols.pack(fill="x")
        cols.columnconfigure(0, weight=3, uniform="d")
        cols.columnconfigure(1, weight=2, uniform="d")

        left = tk.Frame(cols, bg=T.SURFACE)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, px(14)))
        top = tk.Frame(left, bg=T.SURFACE)
        top.pack(fill="x", pady=(0, px(6)))
        T.field_label(top, "รายการยาในโรงพยาบาล").pack(side="left")
        T.Button(top, icon=I["refresh"], kind="ghost", size="sm", tooltip="โหลดรายการยาใหม่",
                 command=lambda: self.load_drug_list(force=True)).pack(side="right")
        srow = tk.Frame(left, bg=T.SURFACE)
        srow.pack(fill="x")
        T.icon_label(srow, "search", "icon_sm", fg=T.SUBTLE, bg=T.SURFACE).pack(side="left", padx=(0, px(6)))
        self.search_var = tk.StringVar()
        ent = ttk.Entry(srow, textvariable=self.search_var)
        ent.pack(side="left", fill="x", expand=True)
        self.search_var.trace_add("write", lambda *a: self.filter_drugs())
        box, self.result_list = T.with_scrollbar(left, lambda b: T.listbox(b, height=8), bg=T.SURFACE)
        box.pack(fill="both", expand=True, pady=(px(8), 0))
        self.result_list.bind("<Double-1>", lambda e: self.on_add_drug())
        self.result_list.bind("<Return>", lambda e: self.on_add_drug())
        self.drug_hint = T.hint(left, "กำลังโหลดรายการยา...")
        self.drug_hint.pack(fill="x", pady=(px(4), 0))

        right = tk.Frame(cols, bg=T.SURFACE)
        right.grid(row=0, column=1, sticky="nsew")
        T.field_label(right, "ยาที่ตรวจ").pack(fill="x", pady=(px(4), px(10)))
        box, self.code_list = T.with_scrollbar(right, lambda b: T.listbox(b, height=6, bg=T.SURFACE_ALT),
                                               bg=T.SURFACE)
        box.pack(fill="both", expand=True)
        self.code_list.bind("<Delete>", lambda e: self.on_remove_drug())
        brow = tk.Frame(right, bg=T.SURFACE)
        brow.pack(fill="x", pady=(px(8), 0))
        T.Button(brow, text="เพิ่มที่เลือก", icon=I["add"], kind="soft", size="sm", command=self.on_add_drug).pack(
            side="left")
        T.Button(brow, text="เอาออก", icon=I["delete"], kind="danger_soft", size="sm",
                 command=self.on_remove_drug).pack(side="left", padx=px(6))
        mrow = tk.Frame(right, bg=T.SURFACE)
        mrow.pack(fill="x", pady=(px(8), 0))
        self.manual_code = tk.StringVar()
        e = ttk.Entry(mrow, textvariable=self.manual_code, width=12)
        e.pack(side="left", fill="x", expand=True)
        e.bind("<Return>", lambda ev: self.on_add_manual())
        T.Button(mrow, text="ใส่รหัสเอง", kind="secondary", size="sm", command=self.on_add_manual).pack(
            side="left", padx=(px(6), 0))

        nrow = tk.Frame(f, bg=T.SURFACE)
        nrow.pack(fill="x", pady=(px(14), 0))
        T.field_label(nrow, "ชื่อที่แสดงใน popup").pack(fill="x", pady=(0, px(4)))
        self.name_var = tk.StringVar(value=self.rule.get("name", ""))
        ttk.Entry(nrow, textvariable=self.name_var).pack(fill="x")
        self.name_var.trace_add("write", lambda *a: self.update_summary())
        self.refresh_codes()

    def refresh_codes(self):
        self.code_list.delete(0, "end")
        for c in self.icodes:
            self.code_list.insert("end", f"  {c}    {self.drug_names.get(c, '')}")
        if not self.icodes:
            self.code_list.insert("end", "  (ยังไม่ได้เลือกยา: ดับเบิลคลิกยาทางซ้าย)")
            self.code_list.itemconfigure(0, fg=T.SUBTLE)

    def load_drug_list(self, force=False):
        """รายการยาที่ใช้งานอยู่ทั้งหมด (โหลดครั้งเดียวต่อการเปิดหน้าตั้งค่า แล้วกรองในเครื่อง)"""
        cached = getattr(self.settings, "drug_cache", None)
        if cached is not None and not force:
            self.drug_list_loaded(cached)
            return
        self.drug_hint.configure(text="กำลังโหลดรายการยา...", fg=T.MUTED)
        form = self.settings.db_form()

        def work():
            with Database(form) as db:
                rows = db.query("SELECT icode,`name`,strength,units FROM drugitems WHERE istatus = 'Y'")
            out = [(to_text(r["icode"]), drug_fullname(r), to_text(r["units"]).strip()) for r in rows]
            out.sort(key=lambda x: (x[1], x[0]))
            return out

        def done(rows, err):
            if not self.win.winfo_exists():
                return
            if err:
                self.drug_hint.configure(text="โหลดรายการยาไม่ได้ ตรวจหน้าฐานข้อมูล (ใส่รหัสเองได้)", fg=T.DANGER)
                self.drug_list_loaded([])
                return
            self.settings.drug_cache = rows
            self.drug_hint.configure(fg=T.MUTED)
            self.drug_list_loaded(rows)
        self.app.run_bg(work, done)

    def drug_list_loaded(self, rows):
        self.all_drugs = rows
        for code, name, _u in rows:
            self.drug_names.setdefault(code, name)
        self.refresh_codes()
        self.filter_drugs()

    def filter_drugs(self):
        words = self.search_var.get().strip().lower().split()
        rows = [r for r in self.all_drugs if all(w in f"{r[0]} {r[1]}".lower() for w in words)]
        self.search_results = rows[:500]
        self.result_list.delete(0, "end")
        for i, (code, name, units) in enumerate(self.search_results):
            self.result_list.insert("end", f"  {name}    ·  {code}")
            if code in self.icodes:
                self.result_list.itemconfigure(i, fg=T.PRIMARY)
        total = len(self.all_drugs)
        if total:
            more = "  (แสดง 500 รายการแรก พิมพ์เพิ่มเพื่อกรอง)" if len(rows) > 500 else ""
            self.drug_hint.configure(text=f"พบ {len(rows):,} จาก {total:,} รายการ{more}  •  ดับเบิลคลิกเพื่อเพิ่ม")

    def on_add_drug(self):
        sel = self.result_list.curselection()
        if not sel or sel[0] >= len(self.search_results):
            return
        code, name, units = self.search_results[sel[0]]
        self.drug_names[code] = name
        if code not in self.icodes:
            self.icodes.append(code)
        if not self.name_var.get().strip():
            self.name_var.set(name)
        if units and (not self.units_var.get().strip() or self.icodes == [code]):
            self.units_var.set(units)  # ช่องหน่วยไม่แสดงแล้ว: ใช้หน่วยของยาตัวแรกที่เลือก
        self.refresh_codes()
        self.filter_drugs()
        self.result_list.selection_set(sel[0])
        self.update_summary()

    def on_add_manual(self):
        code = self.manual_code.get().strip()
        if code and code not in self.icodes:
            self.icodes.append(code)
            self.manual_code.set("")
            self.refresh_codes()
            self.update_summary()

    def on_remove_drug(self):
        sel = self.code_list.curselection()
        if sel and sel[0] < len(self.icodes):
            del self.icodes[sel[0]]
            self.refresh_codes()
            self.filter_drugs()
            self.update_summary()

    # ---------------- 2. สิทธิ ----------------
    def build_pttype(self, parent):
        f, row = self.section(parent, 2, "สิทธิการรักษา",
                              "ดูสิทธิของ visit ที่จ่ายครั้งนี้ ถ้าตรงเงื่อนไข จะนับการจ่ายครั้งก่อนทุกสิทธิ")
        self.all_var = tk.StringVar(value="only" if self.rule.get("pttype_mode") == "only" else "except")
        T.Segmented(row, [("except", "ทุกสิทธิ (ยกเว้นได้)", None), ("only", "เฉพาะบางสิทธิ", None)], self.all_var,
                    command=self.on_scope).pack(side="right", anchor="n")
        self.pt_area = tk.Frame(f, bg=T.SURFACE)
        self.pt_area.pack(fill="both", expand=True)
        top = tk.Frame(self.pt_area, bg=T.SURFACE)
        top.pack(fill="x", pady=(0, px(8)))
        T.icon_label(top, "search", "icon_sm", fg=T.SUBTLE, bg=T.SURFACE).pack(side="left", padx=(0, px(6)))
        self.pt_filter = tk.StringVar()
        ttk.Entry(top, textvariable=self.pt_filter, width=30).pack(side="left")
        self.pt_filter.trace_add("write", lambda *a: self.render_pttypes())
        self.pt_count = T.Pill(top, "ทุกสิทธิ", "primary")
        self.pt_count.pack(side="right")
        self.pt_clear = T.Button(top, text="ล้าง", kind="ghost", size="sm", command=self.clear_pttypes)
        self.pt_clear.pack(side="right", padx=px(6))
        box, self.pt_list = T.with_scrollbar(self.pt_area, lambda b: T.listbox(b, height=8, selectbackground=T.SURFACE,
                                                                                activestyle="none"), bg=T.SURFACE)
        box.pack(fill="both", expand=True)
        self.pt_list.bind("<ButtonRelease-1>", self.on_pt_click)
        self.pt_list.bind("<space>", self.on_pt_click)
        self.pt_hint = T.hint(self.pt_area, "")
        self.pt_hint.pack(fill="x", pady=(px(4), 0))
        self.on_scope()

    def load_pttypes(self):
        form = self.settings.db_form()

        def work():
            with Database(form) as db:
                return db.query("SELECT pttype,`name` FROM pttype WHERE isuse = 'Y' ORDER BY pttype")

        def done(rows, err):
            if not self.win.winfo_exists():
                return
            rows = rows or []
            have = {to_text(r["pttype"]) for r in rows}
            items = [(to_text(r["pttype"]), to_text(r["name"])) for r in rows]
            items += [(c, "(ไม่ได้ใช้งานแล้ว หรือไม่พบในตาราง pttype)") for c in self.rule["pttypes"] if c not in have]
            self.pttypes = items
            self.pt_loaded = not err or bool(items)
            self.render_pttypes()
            if err and not items:
                self.pt_list.insert("end", "  (โหลดรายชื่อสิทธิไม่ได้ ตรวจหน้าฐานข้อมูล)")
        self.app.run_bg(work, done)

    def excluding(self):
        return self.all_var.get() == "except"

    def render_pttypes(self):
        words = self.pt_filter.get().strip().lower().split()
        self.pt_shown = [(c, n) for c, n in self.pttypes if all(w in f"{c} {n}".lower() for w in words)]
        self.pt_list.delete(0, "end")
        self.pt_list.selection_clear(0, "end")
        excl = self.excluding()
        for i, (c, n) in enumerate(self.pt_shown):
            if excl:
                out = c in self.pt_excl          # ติ๊กไว้ทุกสิทธิ เอาออก = ยกเว้น
                self.pt_list.insert("end", f"  {'☐' if out else '☑'}   {c}   {n}" + ("   (ยกเว้น ไม่ตรวจ)" if out else ""))
                self.pt_list.itemconfigure(i, fg=T.DANGER if out else T.TEXT, bg=T.DANGER_SOFT if out else T.SURFACE)
            else:
                on = c in self.pt_only
                self.pt_list.insert("end", f"  {'☑' if on else '☐'}   {c}   {n}")
                self.pt_list.itemconfigure(i, fg=T.PRIMARY if on else T.TEXT, bg=T.PRIMARY_SOFT if on else T.SURFACE)
        if excl:
            n = len(self.pt_excl)
            T.set_pill(self.pt_count, f"ยกเว้น {n} สิทธิ" if n else "ตรวจทุกสิทธิ", "danger" if n else "primary")
            self.pt_clear.set(text="ติ๊กทุกสิทธิ")
            self.pt_hint.configure(text="ติ๊กไว้ทุกสิทธิ คลิกสิทธิที่ไม่ต้องตรวจเพื่อเอาเครื่องหมายออก (ยกเว้น)")
        else:
            T.set_pill(self.pt_count, f"เลือกแล้ว {len(self.pt_only)} สิทธิ", "primary")
            self.pt_clear.set(text="ล้าง")
            self.pt_hint.configure(text="ตรวจเฉพาะสิทธิที่ติ๊ก คลิกที่สิทธิเพื่อเลือก / เลิกเลือก")
        self.update_summary()

    def on_pt_click(self, e=None):
        if e is not None and e.type == tk.EventType.ButtonRelease:
            idx = self.pt_list.nearest(e.y)
        else:
            idx = self.pt_list.index("active")
        if idx is None or idx < 0 or idx >= len(self.pt_shown):
            return
        code = self.pt_shown[idx][0]
        (self.pt_excl if self.excluding() else self.pt_only).symmetric_difference_update({code})
        top = self.pt_list.yview()[0]
        self.render_pttypes()
        self.pt_list.yview_moveto(top)

    def clear_pttypes(self):
        (self.pt_excl if self.excluding() else self.pt_only).clear()
        self.render_pttypes()

    def selected_pttypes(self):
        order = [c for c, _n in self.pttypes]
        chosen = self.pt_excl if self.excluding() else self.pt_only
        return sorted(chosen, key=lambda c: order.index(c) if c in order else len(order))

    def on_scope(self):
        self.render_pttypes()

    # ---------------- 3. เงื่อนไข ----------------
    def build_limits(self, parent):
        f, _row = self.section(parent, 3, "เงื่อนไขการจ่าย", "ใส่ 0 ในช่องที่ไม่ต้องการตรวจ")
        self.days_var = tk.StringVar(value=str(self.rule.get("interval_days", 30)))
        self.qty_var = tk.StringVar(value=fmt_qty(self.rule.get("max_qty", 0)))
        self.min_var = tk.StringVar(value=fmt_qty(self.rule.get("min_qty", 0)))
        self.units_var = tk.StringVar(value=self.rule.get("units", ""))
        self.note_var = tk.StringVar(value=self.rule.get("note", ""))

        tiles = tk.Frame(f, bg=T.SURFACE)
        tiles.pack(fill="x")
        self.unit_labels = []
        for i, (icon, title, var, unit, hint, top_) in enumerate((
                ("calendar", "จ่ายได้ 1 ครั้งทุก", self.days_var, "วัน", "0 = ไม่ตรวจการจ่ายซ้ำ", 3650),
                ("download", "ครั้งละอย่างน้อย", self.min_var, None, "0 = ไม่กำหนดขั้นต่ำ", 100000),
                ("upload", "ครั้งละไม่เกิน", self.qty_var, None, "0 = ไม่จำกัด", 100000))):
            tiles.columnconfigure(i, weight=1, uniform="l")
            t = T.Card(tiles, padding=14, fill=T.SURFACE_ALT)
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else px(10), 0))
            hrow = tk.Frame(t.body, bg=T.SURFACE_ALT)
            hrow.pack(fill="x")
            T.icon_label(hrow, icon, "icon_sm", fg=T.PRIMARY, bg=T.SURFACE_ALT).pack(side="left")
            tk.Label(hrow, text=title, font=F["small_b"], fg=T.TEXT_2, bg=T.SURFACE_ALT).pack(side="left",
                                                                                              padx=px(6))
            vrow = tk.Frame(t.body, bg=T.SURFACE_ALT)
            vrow.pack(fill="x", pady=(px(8), px(4)))
            ttk.Spinbox(vrow, from_=0, to=top_, textvariable=var, width=7, justify="center").pack(side="left")
            ul = tk.Label(vrow, text=unit or "", font=F["body"], fg=T.TEXT, bg=T.SURFACE_ALT)
            ul.pack(side="left", padx=px(8))
            if unit is None:
                self.unit_labels.append(ul)
            tk.Label(t.body, text=hint, font=F["xs"], fg=T.MUTED, bg=T.SURFACE_ALT, anchor="w").pack(fill="x")
            var.trace_add("write", lambda *a: self.update_summary())

        # หน่วย / หมายเหตุ ไม่แสดงให้แก้: หน่วยดึงจาก drugitems.units อัตโนมัติเมื่อเลือกยา
        self.units_var.trace_add("write", lambda *a: self.update_summary())

    def update_summary(self):
        if not hasattr(self, "units_var") or not hasattr(self, "all_var"):
            return
        for ul in self.unit_labels:
            ul.configure(text=self.units_var.get() or "หน่วย")
        r = self.collect()
        name = r["name"] or "ยังไม่ได้เลือกยา"
        self.summary.configure(text=f"{name}  •  {rule_summary(r)}")

    # ---------------- บันทึก / ทดสอบ ----------------
    def collect(self):
        r = copy.deepcopy(self.rule)
        r.update({
            "name": self.name_var.get().strip() or (self.drug_names.get(self.icodes[0], "") if self.icodes else ""),
            "enabled": self.enabled_var.get(),
            "icodes": list(self.icodes),
            "pttype_mode": self.all_var.get(),            # except ที่ไม่ยกเว้นสักสิทธิ → normalize เป็น all
            "pttypes": self.selected_pttypes(),
            "interval_days": self.days_var.get(),
            "max_qty": self.qty_var.get(),
            "min_qty": self.min_var.get(),
            "units": self.units_var.get(),
            "note": self.note_var.get(),
        })
        return config.normalize_rule(r)

    def validate(self, r):
        if not r["icodes"]:
            return "กรุณาเลือกยาอย่างน้อย 1 รหัส"
        if r["pttype_mode"] == "only" and not r["pttypes"]:
            return "เลือกสิทธิอย่างน้อย 1 สิทธิ หรือเลือก \"ทุกสิทธิ (ยกเว้นได้)\""
        if not r["interval_days"] and not r["max_qty"] and not r["min_qty"]:
            return "ตั้งอย่างน้อย 1 เงื่อนไข: จ่ายได้ทุกกี่วัน หรือ จำนวนขั้นต่ำ/สูงสุดต่อครั้ง"
        if r["max_qty"] and r["min_qty"] > r["max_qty"]:
            return "จำนวนขั้นต่ำต้องไม่มากกว่าจำนวนสูงสุด"
        others = {c: x["name"] for x in self.settings.rules if x["id"] != r["id"] for c in x["icodes"]}
        dup = [f"• {c} (อยู่ใน \"{others[c]}\")" for c in r["icodes"] if c in others]
        if dup and not T.confirm(self.win, "รหัสยาซ้ำ", "รหัสยานี้ตั้งไว้แล้ว:\n" + "\n".join(dup) +
                                 "\n\nจะตรวจทั้งสองรายการ บันทึกต่อไหม?", ok="บันทึกต่อ", kind="warning"):
            return ""
        return None

    def on_ok(self):
        r = self.collect()
        err = self.validate(r)
        if err is not None:
            if err:
                T.alert(self.win, "ตั้งค่ายังไม่ครบ", err, "warning")
            return
        self.settings.rule_saved(r, self.is_new)
        self.win.destroy()

    def on_scan(self):
        r = self.collect()
        if not r["icodes"] or (not r["interval_days"] and not r["max_qty"] and not r["min_qty"]):
            T.alert(self.win, "ตั้งค่ายังไม่ครบ", "เลือกยาและตั้งเงื่อนไขก่อนทดสอบ", "warning")
            return
        checker = DrugChecker(config.normalize(dict(self.settings.collect(), rules=[r])), state=_NullState())

        def done(res, e):
            if not self.win.winfo_exists():
                return
            if e:
                T.alert(self.win, "ทดสอบไม่สำเร็จ", str(e), "error")
                return
            ScanResult(self.win, self.app, r, *res)
        self.app.run_bg(lambda: checker.scan_recent(r, 30), done)


class _NullState:
    def get(self, key):
        return None

    def set(self, key, value):
        pass

    def save(self):
        pass


# ======================================================================
# ผลทดสอบย้อนหลัง
# ======================================================================
class ScanResult:
    def __init__(self, parent, app, rule, total, found):
        win = self.win = tk.Toplevel(parent)
        win.title(f"ผลทดสอบ: {rule['name']}")
        win.configure(bg=T.BG)
        app.set_icon(win)
        T.center(win, px(980), px(560), parent=parent)

        h = tk.Frame(win, bg=T.BG)
        h.pack(fill="x", padx=px(24), pady=(px(20), px(12)))
        T.icon_badge(h, "chart", d=44).pack(side="left")
        t = tk.Frame(h, bg=T.BG)
        t.pack(side="left", padx=px(12))
        tk.Label(t, text=f"ผลทดสอบย้อนหลัง 30 วัน: {rule['name']}", font=F["h2"], fg=T.TEXT, bg=T.BG,
                 anchor="w").pack(fill="x")
        tk.Label(t, text="ทดสอบเท่านั้น ไม่แก้ข้อมูลและไม่เด้ง popup", font=F["small"], fg=T.MUTED, bg=T.BG,
                 anchor="w").pack(fill="x")
        T.Pill(h, f"ผิดเงื่อนไข {len(found)}", "danger" if found else "success").pack(side="right")
        T.Pill(h, f"จ่ายทั้งหมด {total}", "neutral").pack(side="right", padx=px(8))

        foot = tk.Frame(win, bg=T.BG)
        foot.pack(side="bottom", fill="x", padx=px(24), pady=px(14))
        T.Button(foot, text="ปิด", kind="secondary", command=win.destroy).pack(side="right")

        card = T.Card(win, padding=0)
        card.pack(fill="both", expand=True, padx=px(24))
        if not found:
            T.icon_badge(card.body, "check", fill=T.SUCCESS_SOFT, fg=T.SUCCESS, d=60, size="icon_xl").pack(
                pady=(px(50), px(10)))
            tk.Label(card.body, text="ไม่พบการจ่ายที่ผิดเงื่อนไข", font=F["h2"], fg=T.TEXT, bg=T.SURFACE).pack()
            return
        cols = ("date", "hn", "patient", "pttype", "qty", "problem")

        def mk(box):
            tv = ttk.Treeview(box, columns=cols, show="headings")
            for c, text, w in (("date", "วันที่", 90), ("hn", "HN", 80), ("patient", "ผู้ป่วย", 160),
                               ("pttype", "สิทธิ", 60), ("qty", "จำนวน", 60), ("problem", "ผิดเงื่อนไข", 440)):
                tv.heading(c, text=text, anchor="w")
                tv.column(c, width=px(w), anchor="w", stretch=c == "problem")
            return tv
        box, tree = T.with_scrollbar(card.body, mk, bg=T.SURFACE)
        box.pack(fill="both", expand=True, padx=(0, px(4)), pady=(0, px(4)))
        tree.tag_configure("odd", background="#fbfcfe")
        for i, v in enumerate(found):
            it = v.item
            tree.insert("", "end", tags=("odd",) if i % 2 else (), values=(
                thai_date(it.get("vstdate")), to_text(it.get("hn")), v.patient, to_text(it.get("pttype")),
                fmt_qty(it.get("qty")), " | ".join(p.message.replace("\n", " ") for p in v.problems)))
