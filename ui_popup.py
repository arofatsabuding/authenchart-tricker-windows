# ui_popup.py
# ==============================================================
# หน้าต่างแจ้งเตือนเมื่อจ่ายยาไม่เป็นไปตามเงื่อนไข
#   - visit เดียวกัน (vn เดียวกัน) ผิดหลายยา/หลายเงื่อนไข → รวมเป็น popup เดียว
#   - เหตุผลแสดงตัวใหญ่: จ่ายเกินจำนวนสูงสุด / จ่ายน้อยกว่าขั้นต่ำ / จ่ายซ้ำไม่ถึง N วัน
#   - แจ้งเตือนอย่างเดียว ผู้ใช้ต้องไปแก้ในโปรแกรมหลัก (HOSxP) เอง
#   - ปุ่ม "รับทราบ" / "ปิด" (บันทึกลงประวัติทุกรายการ) ไม่แก้ข้อมูลในฐานข้อมูล
# ==============================================================

import time
import tkinter as tk

import history
import ui_theme as T
from checker import fmt_qty
from db import to_text
from ui_theme import F, I, px

HEAD = "#d9482b"        # ส้มแดงเดียวกับป้ายในโลโก้
HEAD_2 = "#e8603f"
HEAD_SUB = "#ffe1d6"
REASON = "#c2261b"      # สีหัวข้อเหตุผล
WIDTH = 500             # ความกว้าง popup (ก่อนคูณ DPI)
WRAP = WIDTH - 100


def _beep():
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONHAND)
    except Exception:  # noqa: BLE001
        pass


def visit_key(v):
    it = v.item
    return to_text(it.get("vn")) or to_text(it.get("an")) or f"hn:{to_text(it.get('hn'))}"


def reason(p):
    """(หัวข้อสั้นๆ ตัวใหญ่, ไอคอน)"""
    if p.kind == "interval":
        days = p.rule.get("interval_days") or ""
        return (f"จ่ายซ้ำไม่ถึง {days} วัน" if days else "จ่ายซ้ำก่อนครบกำหนด"), "calendar"
    if "น้อยกว่า" in p.message:
        return "จ่ายน้อยกว่าขั้นต่ำ", "download"
    return "จ่ายเกินจำนวนสูงสุด", "upload"


def rule_text(p, units):
    """เงื่อนไขที่ตั้งไว้ของข้อนี้ (แสดงเน้น ให้รู้ว่ากำหนดไว้เท่าไร)"""
    r = p.rule
    u = f" {units}" if units else ""
    if p.kind == "interval":
        return f"จ่ายได้ {r.get('interval_days')} วันครั้ง" if r.get("interval_days") else ""
    if "น้อยกว่า" in p.message:
        return f"ต้องจ่ายครั้งละอย่างน้อย {fmt_qty(r.get('min_qty'))}{u}" if r.get("min_qty") else ""
    return f"จ่ายได้ไม่เกินครั้งละ {fmt_qty(r.get('max_qty'))}{u}" if r.get("max_qty") else ""


def units_of(v):
    return next((p.rule.get("units") for p in v.problems if p.rule.get("units")), "")


class AlertPopup:
    def __init__(self, app, violations, remaining=0, preview=False):
        self.app = app
        self.checker = app.checker
        self.vs = list(violations) if isinstance(violations, (list, tuple)) else [violations]
        self.key = visit_key(self.vs[0])
        self.remaining = remaining
        self.preview = preview  # หน้าตัวอย่างจากหน้าตั้งค่า: กดปุ่มแล้วไม่บันทึกประวัติ
        self.found_at = time.strftime("%H:%M")

        self.win = tk.Toplevel(app.root)
        self.win.title("แจ้งเตือน: จ่ายยาไม่เป็นไปตามเงื่อนไข")
        self.win.configure(bg=T.SURFACE)
        self.win.attributes("-topmost", True)
        self.win.protocol("WM_DELETE_WINDOW", self.on_close)
        self.win.resizable(False, False)
        app.set_icon(self.win)

        self.body = tk.Frame(self.win, bg=T.SURFACE)
        self.body.pack(fill="both", expand=True)
        self.render()
        self.place()
        self.win.lift()
        self.win.focus_force()
        _beep()

    # ---------------- รวมรายการ visit เดียวกัน ----------------
    def accepts(self, v):
        return not self.preview and visit_key(v) == self.key

    def add(self, v):
        """มีอีกยาใน visit เดียวกันผิดเงื่อนไข ระหว่างที่ popup เปิดอยู่ → เพิ่มเข้า popup นี้"""
        keys = [x.key for x in self.vs]
        if v.key in keys:          # ยาเดิมบันทึกซ้ำ → แทนที่ตำแหน่งเดิม (การ์ดไม่สลับที่)
            self.vs[keys.index(v.key)] = v
        else:
            self.vs.append(v)
        self.render()
        self.place()
        self.win.lift()
        _beep()

    def set_remaining(self, n):
        if n != self.remaining:
            self.remaining = n
            self.render()

    def place(self):
        self.win.update_idletasks()
        h = min(self.win.winfo_reqheight(), self.win.winfo_screenheight() - px(80))
        T.center(self.win, px(WIDTH), h, top_third=True)

    # ---------------- วาดเนื้อหา ----------------
    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        first = self.vs[0].item
        n_problems = sum(len(v.problems) for v in self.vs)

        # ปุ่ม (pack ก่อน ให้อยู่ล่างสุดเสมอแม้เนื้อหายาว)
        foot = tk.Frame(self.body, bg=T.SURFACE_ALT)
        foot.pack(side="bottom", fill="x")
        tk.Frame(foot, bg=T.BORDER, height=1).pack(fill="x")
        inner = tk.Frame(foot, bg=T.SURFACE_ALT)
        inner.pack(fill="x", padx=px(18), pady=px(12))
        T.Button(inner, text="รับทราบ", icon=I["check"], kind="primary", width=130,
                 command=self.on_ack).pack(side="right")
        T.Button(inner, text="ปิด", kind="secondary", width=80, command=self.on_close).pack(
            side="right", padx=px(8))
        if self.remaining:
            T.Pill(inner, f"ผู้ป่วยอื่นรออีก {self.remaining} รายการ", "warn").pack(side="left")
        self.win.bind("<Return>", lambda e: self.on_ack())
        self.win.bind("<Escape>", lambda e: self.on_close())

        # หัว
        head = tk.Frame(self.body, bg=HEAD)
        head.pack(fill="x")
        hin = tk.Frame(head, bg=HEAD)
        hin.pack(fill="x", padx=px(18), pady=px(14))
        T.icon_badge(hin, "warning", fill=HEAD_2, fg="white", d=38, size="icon").pack(side="left")
        t = tk.Frame(hin, bg=HEAD)
        t.pack(side="left", padx=px(12), fill="x", expand=True)
        tk.Label(t, text="จ่ายยาไม่ตรงเงื่อนไข", font=F["h3"], fg="white", bg=HEAD, anchor="w").pack(fill="x")
        sub = f"{self.found_at} น."
        if to_text(first.get("staff")):
            sub += f"  •  ผู้บันทึก {to_text(first.get('staff'))}"
        if self.preview:
            sub += "  •  ตัวอย่าง"
        tk.Label(t, text=sub, font=F["xs"], fg=HEAD_SUB, bg=HEAD, anchor="w").pack(fill="x")
        badge = f" {len(self.vs)} ยา • {n_problems} ข้อ " if len(self.vs) > 1 else f" {n_problems} ข้อ "
        tk.Label(hin, text=badge, font=F["small_b"], fg=HEAD, bg="white").pack(side="right")

        content = tk.Frame(self.body, bg=T.SURFACE)
        content.pack(fill="both", expand=True, padx=px(18), pady=(px(12), px(12)))

        # ผู้ป่วย (ใช้ร่วมกันทุกยาใน visit นี้)
        v0 = self.vs[0]
        prow = tk.Frame(content, bg=T.SURFACE_ALT, highlightthickness=1, highlightbackground=T.BORDER)
        prow.pack(fill="x")
        T.icon_label(prow, "user", "icon_sm", fg=T.MUTED, bg=T.SURFACE_ALT).pack(side="left", padx=(px(10), 0))
        pt = f"{to_text(first.get('pttype'))} {v0.pttype_name}".strip()
        info = f"{v0.patient or 'ไม่ทราบชื่อผู้ป่วย'}   HN {to_text(first.get('hn'))}" + (f"   สิทธิ {pt}" if pt else "")
        tk.Label(prow, text=info, font=F["small"], fg=T.TEXT_2, bg=T.SURFACE_ALT, anchor="w", justify="left",
                 wraplength=px(WRAP)).pack(side="left", fill="x", padx=px(8), pady=px(7))

        for i, v in enumerate(self.vs):
            self.drug_block(content, v, divider=i > 0)

        nrow = tk.Frame(content, bg=T.SURFACE)
        nrow.pack(fill="x", pady=(px(12), 0))
        T.icon_label(nrow, "info", "icon_sm", fg=T.PRIMARY, bg=T.SURFACE).pack(side="left")
        tk.Label(nrow, text="แก้ไขรายการนี้ในโปรแกรม HOSxP  (โปรแกรมนี้แจ้งเตือนเท่านั้น)", font=F["xs"],
                 fg=T.MUTED, bg=T.SURFACE, anchor="w").pack(side="left", padx=px(6))

    def drug_block(self, parent, v, divider=False):
        """ยา 1 ตัว = การ์ด 1 ใบ (ชื่อยา จำนวน และทุกเหตุผลที่ผิดของยานั้น)"""
        it = v.item
        card = T.Card(parent, padding=14, radius=12)
        card.pack(fill="x", pady=(px(12), 0))
        parent = card.body
        drow = tk.Frame(parent, bg=T.SURFACE)
        drow.pack(fill="x")
        T.icon_badge(drow, "health", d=34, size="icon").pack(side="left", anchor="n")
        dt = tk.Frame(drow, bg=T.SURFACE)
        dt.pack(side="left", padx=px(10), fill="x", expand=True)
        tk.Label(dt, text=v.drug, font=F["body_b"], fg=T.TEXT, bg=T.SURFACE, anchor="w", justify="left",
                 wraplength=px(WRAP - 110)).pack(fill="x")
        tk.Label(dt, text=f"รหัส {to_text(it.get('icode'))}", font=F["xs"], fg=T.MUTED, bg=T.SURFACE,
                 anchor="w").pack(fill="x")
        qbad = any(p.kind == "qty" for p in v.problems)
        qbox = tk.Frame(drow, bg=T.SURFACE)
        qbox.pack(side="right", anchor="n")
        tk.Label(qbox, text="สั่งครั้งนี้", font=F["xs"], fg=T.MUTED, bg=T.SURFACE, anchor="e").pack(fill="x")
        tk.Label(qbox, text=f"{fmt_qty(it.get('qty'))} {units_of(v)}".strip(), font=F["h3"],
                 fg=T.DANGER if qbad else T.TEXT, bg=T.SURFACE, anchor="e").pack(fill="x")
        for p in v.problems:
            self.problem_row(parent, p, units_of(v))

    def problem_row(self, parent, p, units):
        title, icon = reason(p)
        box = tk.Frame(parent, bg=T.DANGER_SOFT)
        box.pack(fill="x", pady=(px(10), 0))
        tk.Frame(box, bg=REASON, width=px(5)).pack(side="left", fill="y")
        inner = tk.Frame(box, bg=T.DANGER_SOFT)
        inner.pack(side="left", fill="x", expand=True, padx=px(12), pady=px(10))
        hrow = tk.Frame(inner, bg=T.DANGER_SOFT)
        hrow.pack(fill="x")
        T.icon_label(hrow, icon, "icon_lg", fg=REASON, bg=T.DANGER_SOFT).pack(side="left")
        tk.Label(hrow, text=title, font=F["h1"], fg=REASON, bg=T.DANGER_SOFT, anchor="w").pack(
            side="left", padx=px(8))
        rule = rule_text(p, units)
        if rule:  # เงื่อนไขที่กำหนด: เน้นกว่าส่วนอื่น
            rbox = tk.Frame(inner, bg="white", highlightthickness=1, highlightbackground="#f3b4ad")
            rbox.pack(anchor="w", pady=(px(6), px(2)))
            tk.Label(rbox, text="กำหนด", font=F["small_b"], fg="white", bg=REASON, padx=px(8)).pack(
                side="left", fill="y")
            tk.Label(rbox, text=rule, font=F["h2"], fg=T.TEXT, bg="white", padx=px(10), pady=px(4)).pack(side="left")
        tk.Label(inner, text=p.message, font=F["small"], fg=T.TEXT_2, bg=T.DANGER_SOFT, anchor="w",
                 justify="left", wraplength=px(WRAP - 50)).pack(fill="x", pady=(px(4), 0))
        if p.kind == "qty" and p.suggest:
            tk.Label(inner, text=f" ควรแก้จำนวนเป็น {fmt_qty(p.suggest)} {units} ".replace("  ", " "),
                     font=F["small_b"], fg=T.SUCCESS, bg=T.SUCCESS_SOFT).pack(anchor="w", pady=(px(6), 0))

    # ---------------- ปุ่ม ----------------
    def on_ack(self):
        self.finish("รับทราบ")

    def on_close(self):
        self.finish("ปิด")

    def finish(self, action):
        for v in self.vs:
            if not self.preview:
                history.add(v, action, "")
                self.checker.done(v)
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.app.popup_closed(None)
