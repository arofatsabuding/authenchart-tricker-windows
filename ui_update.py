# ui_update.py
# ==============================================================
# หน้าต่าง "มีเวอร์ชันใหม่": รายละเอียด release, ดาวน์โหลดพร้อมแถบความคืบหน้า แล้วติดตั้ง
# ==============================================================

import threading
import tkinter as tk
import webbrowser
from tkinter import ttk

import ui_theme as T
import updater
from ui_theme import F, I, px


def mb(n):
    return f"{n / 1048576:.1f} MB"


class UpdateDialog:
    def __init__(self, app, info):
        self.app = app
        self.info = info
        self.cancel = threading.Event()
        self.busy = False
        win = self.win = tk.Toplevel(app.root)
        win.title("AuthenTricker  •  อัปเดตโปรแกรม")
        win.configure(bg=T.SURFACE)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        app.set_icon(win)
        win.protocol("WM_DELETE_WINDOW", self.on_later)
        win.bind("<Escape>", lambda e: self.on_later())

        st = ttk.Style(win)
        st.configure("Update.Horizontal.TProgressbar", troughcolor=T.SURFACE_ALT, background=T.PRIMARY,
                     bordercolor=T.BORDER, lightcolor=T.PRIMARY, darkcolor=T.PRIMARY, thickness=px(10))

        body = tk.Frame(win, bg=T.SURFACE)
        body.pack(fill="both", expand=True, padx=px(26), pady=(px(24), px(16)))
        head = tk.Frame(body, bg=T.SURFACE)
        head.pack(fill="x")
        T.icon_badge(head, "upload", d=50).pack(side="left", padx=(0, px(14)))
        t = tk.Frame(head, bg=T.SURFACE)
        t.pack(side="left", fill="x", expand=True)
        tk.Label(t, text=f"มีเวอร์ชันใหม่ {info.latest}", font=F["h2"], fg=T.TEXT, bg=T.SURFACE,
                 anchor="w").pack(fill="x")
        sub = f"เวอร์ชันที่ใช้อยู่ {info.current}"
        if info.published:
            sub += f"  •  ปล่อยเมื่อ {info.published}"
        if info.size:
            sub += f"  •  ขนาด {mb(info.size)}"
        tk.Label(t, text=sub, font=F["small"], fg=T.MUTED, bg=T.SURFACE, anchor="w").pack(fill="x")

        T.field_label(body, "มีอะไรใหม่").pack(fill="x", pady=(px(18), px(6)))
        notes = info.notes or "ไม่มีรายละเอียด"
        lines = min(10, max(3, notes.count("\n") + 2))
        txt = tk.Text(body, height=lines, width=58, font=F["body"], bg=T.SURFACE_ALT, fg=T.TEXT_2, bd=0,
                      relief="flat", wrap="word", padx=px(12), pady=px(10), highlightthickness=1,
                      highlightbackground=T.BORDER)
        txt.insert("1.0", notes)
        txt.configure(state="disabled")
        txt.pack(fill="x")

        self.prog_box = tk.Frame(body, bg=T.SURFACE)
        self.prog_var = tk.DoubleVar(value=0)
        ttk.Progressbar(self.prog_box, variable=self.prog_var, maximum=100,
                        style="Update.Horizontal.TProgressbar").pack(fill="x")
        self.prog_lbl = tk.Label(self.prog_box, text="", font=F["small"], fg=T.MUTED, bg=T.SURFACE, anchor="w")
        self.prog_lbl.pack(fill="x", pady=(px(6), 0))

        self.note = tk.Label(body, font=F["small"], fg=T.MUTED, bg=T.SURFACE, anchor="w", justify="left",
                             wraplength=px(500))
        if updater.can_self_update():
            self.note.configure(text="กด \"อัปเดตเลย\" แล้ว Windows จะถามสิทธิ์ผู้ดูแลระบบ โปรแกรมจะปิดชั่วคราว "
                                     "ติดตั้งทับ แล้วเปิดกลับขึ้นมาเอง การตั้งค่าและยาที่ตรวจไม่หาย")
        else:
            self.note.configure(text="กำลังรันจาก source code อัปเดตเองไม่ได้ เปิดหน้าดาวน์โหลดเพื่อดาวน์โหลดตัวติดตั้ง")
        self.note.pack(fill="x", pady=(px(12), 0))

        foot = tk.Frame(win, bg=T.SURFACE_ALT)
        foot.pack(fill="x")
        tk.Frame(foot, bg=T.BORDER, height=1).pack(fill="x")
        self.row = tk.Frame(foot, bg=T.SURFACE_ALT)
        self.row.pack(fill="x", padx=px(20), pady=px(12))
        self.show_buttons()
        win.update_idletasks()
        T.center(win, max(px(560), win.winfo_reqwidth()), win.winfo_reqheight())
        win.lift()
        win.focus_force()

    def show_buttons(self, downloading=False):
        for w in self.row.winfo_children():
            w.destroy()
        if downloading:
            T.Button(self.row, text="ยกเลิก", kind="secondary", command=self.on_cancel).pack(side="right")
            return
        if updater.can_self_update():
            T.Button(self.row, text="อัปเดตเลย", icon=I["download"], kind="primary",
                     command=self.on_update).pack(side="right")
        else:
            T.Button(self.row, text="เปิดหน้าดาวน์โหลด", icon=I["download"], kind="primary",
                     command=lambda: (webbrowser.open(self.info.page), self.close())).pack(side="right")
        T.Button(self.row, text="ไว้ทีหลัง", kind="secondary", command=self.on_later).pack(side="right",
                                                                                          padx=px(8))

    # ---------------- ปุ่ม ----------------
    def close(self):
        self.app.update_dialog = None
        if self.win.winfo_exists():
            self.win.destroy()

    def on_later(self):
        if self.busy:
            return self.on_cancel()
        self.close()

    def on_cancel(self):
        self.cancel.set()

    def on_update(self):
        self.busy = True
        self.cancel.clear()
        self.show_buttons(downloading=True)
        self.note.pack_forget()
        self.prog_box.pack(fill="x", pady=(px(16), 0))
        self.prog_lbl.configure(text="กำลังเริ่มดาวน์โหลด...")
        self.fit()

        def progress(done, total):
            self.app.call_ui(self.set_progress, done, total)

        def work():
            path = updater.download(self.info, progress, self.cancel.is_set)
            self.app.call_ui(self.prog_lbl.configure, {"text": "ดาวน์โหลดครบแล้ว กำลังเปิดตัวติดตั้ง..."})
            updater.run_installer(path)   # สำเร็จ = โปรแกรมปิดตัวเอง

        def done(_r, err):
            self.busy = False
            if not self.win.winfo_exists():
                return
            self.prog_box.pack_forget()
            self.note.pack(fill="x", pady=(px(12), 0))
            self.show_buttons()
            self.fit()
            if err and not isinstance(err, InterruptedError):
                T.alert(self.win, "อัปเดตไม่สำเร็จ", str(err), "error")
        self.app.run_bg(work, done)

    def fit(self):
        """ปรับความสูงหน้าต่างตามของข้างใน (ตอนสลับแถบดาวน์โหลด)"""
        self.win.update_idletasks()
        x, y = self.win.winfo_x(), self.win.winfo_y()
        self.win.geometry(f"{self.win.winfo_width()}x{self.win.winfo_reqheight()}+{x}+{y}")

    def set_progress(self, done, total):
        if not self.win.winfo_exists():
            return
        if total:
            self.prog_var.set(done * 100 / total)
            self.prog_lbl.configure(text=f"กำลังดาวน์โหลด {mb(done)} / {mb(total)}  ({done * 100 // total}%)")
        else:
            self.prog_lbl.configure(text=f"กำลังดาวน์โหลด {mb(done)}")
