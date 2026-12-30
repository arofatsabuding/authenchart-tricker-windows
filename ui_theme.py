# ui_theme.py
# ==============================================================
# ธีมและชิ้นส่วน UI ที่ใช้ร่วมกัน (tkinter ล้วน + Pillow วาดมุมโค้งให้เนียน)
#   - สี / ฟอนต์ / ไอคอน (Segoe MDL2 Assets มีใน Windows 10/11)
#   - Button : ปุ่มมุมโค้ง มี hover / disabled
#   - Card   : กล่องพื้นขาวมุมโค้ง ขอบบาง
#   - Switch : สวิตช์เปิด/ปิด
#   - Segmented : ปุ่มเลือก 1 จากหลายตัว
#   - ScrollFrame : พื้นที่เลื่อนขึ้นลงได้
#   - alert / confirm / ask3 : กล่องข้อความแบบเดียวกับธีม (แทน messagebox)
# ==============================================================

import collections
import ctypes
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

# ---------------- สี ----------------
BG = "#f3f5fa"
SURFACE = "#ffffff"
SURFACE_ALT = "#f8fafc"
BORDER = "#e3e8f0"
BORDER_STRONG = "#cfd7e3"
TEXT = "#0f172a"
TEXT_2 = "#334155"
MUTED = "#64748b"
SUBTLE = "#94a3b8"

PRIMARY = "#2563eb"
PRIMARY_HOVER = "#1d4ed8"
PRIMARY_SOFT = "#eaf1ff"
PRIMARY_SOFT_HOVER = "#dbe7ff"
SUCCESS = "#16a34a"
SUCCESS_HOVER = "#15803d"
SUCCESS_SOFT = "#e9f9ef"
WARN = "#d97706"
WARN_SOFT = "#fff6e5"
DANGER = "#dc2626"
DANGER_HOVER = "#b91c1c"
DANGER_SOFT = "#fdeeee"
DANGER_SOFT_HOVER = "#fbdcdc"

SIDEBAR = "#101a38"
SIDEBAR_HOVER = "#1a2648"
SIDEBAR_ACTIVE = "#233262"
SIDEBAR_TEXT = "#aab6d3"
SIDEBAR_ACCENT = "#60a5fa"

# ---------------- ไอคอน (Segoe MDL2 Assets) ----------------
ICON_FONT = "Segoe MDL2 Assets"
I = {
    "shield": "\uEA18", "settings": "\uE713", "search": "\uE721", "add": "\uE710", "edit": "\uE70F",
    "delete": "\uE74D", "refresh": "\uE72C", "folder": "\uE838", "warning": "\uE7BA", "check": "\uE73E",
    "close": "\uE711", "info": "\uE946", "user": "\uE77B", "laptop": "\uE7F8", "pc": "\uE977",
    "download": "\uE896", "upload": "\uE898", "play": "\uE768", "pause": "\uE769", "chart": "\uE9D9",
    "health": "\uE95E", "doc": "\uE8A5", "history": "\uE81C", "calendar": "\uE787", "clock": "\uE823",
    "database": "\uEE94", "filter": "\uE71C", "power": "\uE7E8", "report": "\uE9F9", "eye": "\uE8A7",
    "save": "\uE74E", "plug": "\uE703", "question": "\uE9CE", "tag": "\uE8EC", "list": "\uE8FD",
    "cancel": "\uE711", "flask": "\uE9F9", "people": "\uE716", "stop": "\uE71A", "error": "\uE783",
}

FONT_FAMILY = "Tahoma"
F = {}            # ชื่อ → tkfont.Font
SCALE = 1.0
_HAS_ICON_FONT = True


def px(n):
    """แปลงขนาดพิกเซลตามความละเอียดจอ (DPI)"""
    return int(round(n * SCALE))


def enable_dpi_awareness():
    """เรียกก่อนสร้าง Tk เพื่อให้ตัวหนังสือคมชัดบนจอที่ตั้ง scale 125%/150%"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def init(root):
    """ตั้งฟอนต์และ ttk style (เรียกครั้งเดียวหลังสร้าง Tk)"""
    global FONT_FAMILY, SCALE, _HAS_ICON_FONT
    if F:
        return
    SCALE = max(1.0, root.winfo_fpixels("1i") / 96.0)
    fams = set(tkfont.families(root))
    FONT_FAMILY = next((f for f in ("Leelawadee UI", "Leelawadee", "Segoe UI", "Tahoma") if f in fams), "Tahoma")
    _HAS_ICON_FONT = ICON_FONT in fams
    spec = {
        "body": (10, "normal"), "body_b": (10, "bold"), "small": (9, "normal"), "small_b": (9, "bold"),
        "xs": (8, "normal"), "xs_b": (8, "bold"), "h1": (17, "bold"), "h2": (12, "bold"), "h3": (11, "bold"),
        "big": (20, "bold"), "btn": (10, "bold"), "btn_sm": (9, "bold"),
    }
    for name, (size, weight) in spec.items():
        F[name] = tkfont.Font(root, family=FONT_FAMILY, size=size, weight=weight)
    for name, size in (("icon", 11), ("icon_sm", 9), ("icon_lg", 16), ("icon_xl", 26)):
        F[name] = tkfont.Font(root, family=ICON_FONT if _HAS_ICON_FONT else FONT_FAMILY, size=size)
    F["mono"] = tkfont.Font(root, family="Consolas", size=9)
    root.option_add("*Font", F["body"])

    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure(".", font=F["body"], background=SURFACE, foreground=TEXT)
    field = dict(fieldbackground=SURFACE, background=SURFACE, foreground=TEXT, bordercolor=BORDER_STRONG,
                 lightcolor=SURFACE, darkcolor=SURFACE, insertcolor=TEXT, padding=(px(8), px(6)),
                 selectbackground=PRIMARY_SOFT, selectforeground=TEXT, arrowcolor=MUTED)
    focus_map = dict(bordercolor=[("focus", PRIMARY)], lightcolor=[("focus", PRIMARY)],
                     darkcolor=[("focus", PRIMARY)])
    for s in ("TEntry", "TCombobox", "TSpinbox"):
        st.configure(s, **field)
        st.map(s, **focus_map, fieldbackground=[("readonly", SURFACE), ("disabled", SURFACE_ALT)],
               foreground=[("disabled", SUBTLE)])
    st.configure("TSpinbox", arrowsize=px(12))
    st.configure("TCombobox", arrowsize=px(14))
    root.option_add("*TCombobox*Listbox.font", F["body"])
    root.option_add("*TCombobox*Listbox.selectBackground", PRIMARY_SOFT)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)

    st.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, borderwidth=0,
                 rowheight=px(38), font=F["body"], bordercolor=SURFACE, lightcolor=SURFACE, darkcolor=SURFACE)
    st.map("Treeview", background=[("selected", PRIMARY_SOFT)], foreground=[("selected", TEXT)])
    st.configure("Treeview.Heading", background=SURFACE_ALT, foreground=MUTED, font=F["small_b"], relief="flat",
                 borderwidth=0, padding=(px(10), px(8)), bordercolor=BORDER, lightcolor=SURFACE_ALT,
                 darkcolor=SURFACE_ALT)
    st.map("Treeview.Heading", background=[("active", "#eef2f7")])
    st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    for orient in ("Vertical", "Horizontal"):
        st.layout(f"Slim.{orient}.TScrollbar", [(f"{orient}.Scrollbar.trough", {"sticky": "nswe", "children": [
            (f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        st.configure(f"Slim.{orient}.TScrollbar", troughcolor=SURFACE, background="#d5dce7", bordercolor=SURFACE,
                     lightcolor="#d5dce7", darkcolor="#d5dce7", gripcount=0, arrowsize=px(8), width=px(8))
        st.map(f"Slim.{orient}.TScrollbar", background=[("active", "#b8c2d1")])
    st.layout("Page.Vertical.TScrollbar", st.layout("Slim.Vertical.TScrollbar"))
    st.configure("Page.Vertical.TScrollbar", troughcolor=BG, background="#cfd6e2", bordercolor=BG,
                 lightcolor="#cfd6e2", darkcolor="#cfd6e2", gripcount=0, width=px(8))
    st.map("Page.Vertical.TScrollbar", background=[("active", "#b8c2d1")])

    for s in ("TCheckbutton", "TRadiobutton"):
        st.configure(s, background=SURFACE, foreground=TEXT, font=F["body"], indicatorbackground=SURFACE,
                     indicatorforeground=PRIMARY, upperbordercolor=BORDER_STRONG, lowerbordercolor=BORDER_STRONG,
                     focuscolor=SURFACE)
        st.map(s, background=[("active", SURFACE)], indicatorbackground=[("selected", SURFACE)])


def parent_bg(w):
    try:
        return w.cget("bg")
    except tk.TclError:
        return SURFACE


# ---------------- วาดรูปมุมโค้ง (antialias ด้วยการวาดใหญ่แล้วย่อ) ----------------
_IMG_CACHE = collections.OrderedDict()


def rounded_image(w, h, r, fill, border=None, width=1):
    w, h = max(2, int(w)), max(2, int(h))
    key = (w, h, r, fill, border, width)
    img = _IMG_CACHE.get(key)
    if img is not None:
        _IMG_CACHE.move_to_end(key)
        return img
    k = 4
    big = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    rr = min(r, h // 2, w // 2) * k
    if border and w > 2 * width + 2 and h > 2 * width + 2:
        d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), rr, fill=border)
        bw = width * k
        d.rounded_rectangle((bw, bw, w * k - 1 - bw, h * k - 1 - bw), max(0, rr - bw), fill=fill)
    else:
        d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), rr, fill=fill)
    img = ImageTk.PhotoImage(big.resize((w, h), Image.LANCZOS))
    _IMG_CACHE[key] = img
    while len(_IMG_CACHE) > 400:
        _IMG_CACHE.popitem(last=False)
    return img


def circle_image(d, fill):
    return rounded_image(d, d, d // 2, fill)


# ---------------- ปุ่ม ----------------
KINDS = {
    #            fill           hover              text      border
    "primary": (PRIMARY, PRIMARY_HOVER, "#ffffff", None),
    "secondary": (SURFACE, "#f1f4f9", TEXT_2, BORDER_STRONG),
    "danger": (DANGER, DANGER_HOVER, "#ffffff", None),
    "danger_soft": (DANGER_SOFT, DANGER_SOFT_HOVER, DANGER, None),
    "success": (SUCCESS, SUCCESS_HOVER, "#ffffff", None),
    "soft": (PRIMARY_SOFT, PRIMARY_SOFT_HOVER, PRIMARY, None),
    "ghost": (None, "#eef2f7", TEXT_2, None),
    "nav": (None, SIDEBAR_HOVER, SIDEBAR_TEXT, None),
    "nav_active": (SIDEBAR_ACTIVE, SIDEBAR_ACTIVE, "#ffffff", None),
    "seg_on": (SURFACE, SURFACE, PRIMARY, BORDER),
    "seg_off": ("#eef2f7", "#e4e9f1", MUTED, None),
}
PILL_COLORS = {"neutral": ("#eef2f7", TEXT_2), "success": (SUCCESS_SOFT, SUCCESS), "warn": (WARN_SOFT, WARN),
               "danger": (DANGER_SOFT, DANGER), "primary": (PRIMARY_SOFT, PRIMARY)}
for _k, (_fill, _fg) in PILL_COLORS.items():
    KINDS[f"pill_{_k}"] = (_fill, _fill, _fg, None)
SIZES = {"md": (36, 14, "btn", "icon"), "sm": (30, 10, "btn_sm", "icon_sm"), "lg": (42, 18, "btn", "icon"),
         "nav": (40, 14, "body", "icon")}


class Button(tk.Canvas):
    def __init__(self, parent, text="", icon=None, command=None, kind="secondary", size="md", width=None,
                 anchor="center", radius=8, tooltip=None):
        self._bg = parent_bg(parent)
        h, self._padx, fkey, ikey = SIZES[size]
        self._th = px(h)
        self._font, self._ifont = F[fkey], F[ikey]
        self._text, self._icon, self._kind = text, icon, kind
        self._cmd, self._anchor, self._r = command, anchor, px(radius)
        self._fixed_w = px(width) if width else None
        self._state, self._hover = "normal", False
        super().__init__(parent, height=self._th, bg=self._bg, highlightthickness=0, bd=0,
                         cursor="hand2" if command else "")
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Configure>", lambda e: self._draw())
        self._layout()
        if tooltip:
            Tooltip(self, tooltip)

    def _layout(self):
        gap = px(7) if (self._icon and self._text) else 0
        iw = self._ifont.measure(self._icon) if self._icon and _HAS_ICON_FONT else 0
        tw = self._font.measure(self._text) if self._text else 0
        self._content_w = iw + gap + tw
        w = self._fixed_w or (self._content_w + 2 * px(self._padx))
        if not self._text:
            w = self._fixed_w or self._th
        super().configure(width=w)
        self._draw()

    def _colors(self):
        fill, hover, fg, border = KINDS[self._kind]
        if self._state == "disabled":
            if fill in (None, SURFACE):
                return fill or self._bg, SUBTLE, border
            return "#c7cfdb", "#ffffff", None
        f = hover if self._hover else fill
        return (f or self._bg), fg, border

    def _draw(self):
        self.delete("all")
        w = int(self.cget("width"))
        if self.winfo_ismapped() and self.winfo_width() > 2:
            w = self.winfo_width()
        h = self._th
        fill, fg, border = self._colors()
        if fill != self._bg or border:
            self._img = rounded_image(w, h, self._r, fill, border)
            self.create_image(0, 0, image=self._img, anchor="nw")
        x = w // 2 - self._content_w // 2 if self._anchor == "center" else px(self._padx)
        if self._icon and _HAS_ICON_FONT:
            self.create_text(x, h // 2 + 1, text=self._icon, font=self._ifont, fill=fg, anchor="w")
            x += self._ifont.measure(self._icon) + (px(7) if self._text else 0)
        if self._text:
            self.create_text(x, h // 2, text=self._text, font=self._font, fill=fg, anchor="w")

    def _set_hover(self, on):
        if self._state == "disabled" or not self._cmd:
            on = False
        if on != self._hover:
            self._hover = on
            self._draw()

    def _click(self, e):
        if self._state == "disabled" or not self._cmd:
            return
        if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self._cmd()

    def set(self, text=None, icon=None, kind=None, state=None):
        if text is not None:
            self._text = text
        if icon is not None:
            self._icon = icon
        if kind is not None:
            self._kind = kind
        if state is not None:
            self._state = state
            super().configure(cursor="hand2" if (state != "disabled" and self._cmd) else "")
        self._layout()

    def configure(self, cnf=None, **kw):  # รองรับ .configure(state=...) แบบปุ่มปกติ
        if "state" in kw or "text" in kw:
            self.set(text=kw.pop("text", None), state=kw.pop("state", None))
        if kw or cnf:
            return super().configure(cnf, **kw)

    config = configure


def Pill(parent, text, kind="neutral", icon=None):
    """ป้ายเล็กๆ แสดงสถานะ (กดไม่ได้)"""
    return Button(parent, text=text, icon=icon, kind=f"pill_{kind}", size="sm", radius=15)


def set_pill(pill, text, kind, icon=None):
    pill.set(text=text, kind=f"pill_{kind}", icon=icon)


def icon_label(parent, key, size="icon", fg=MUTED, bg=None):
    return tk.Label(parent, text=I.get(key, key) if _HAS_ICON_FONT else "", font=F[size], fg=fg,
                    bg=bg or parent_bg(parent))


def icon_badge(parent, key, fill=PRIMARY_SOFT, fg=PRIMARY, d=40, size="icon_lg"):
    """ไอคอนในวงกลม/สี่เหลี่ยมมุมโค้ง"""
    c = tk.Canvas(parent, width=px(d), height=px(d), bg=parent_bg(parent), highlightthickness=0, bd=0)
    c._img = rounded_image(px(d), px(d), px(d) // 3, fill)
    c.create_image(0, 0, image=c._img, anchor="nw")
    if _HAS_ICON_FONT:
        c.create_text(px(d) // 2, px(d) // 2 + 1, text=I.get(key, key), font=F[size], fill=fg)
    return c


# ---------------- การ์ด ----------------
class Card(tk.Frame):
    """กล่องพื้นขาวมุมโค้ง ใส่ของลงใน .body"""

    def __init__(self, parent, padding=18, radius=12, fill=SURFACE, border=BORDER):
        bg = parent_bg(parent)
        super().__init__(parent, bg=bg)
        self._fill, self._border, self._r = fill, border, px(radius)
        self._bgl = tk.Label(self, bd=0, bg=bg)
        self._bgl.place(x=0, y=0, relwidth=1, relheight=1)
        inset = px(4)
        self.shell = tk.Frame(self, bg=fill)
        self.shell.pack(fill="both", expand=True, padx=inset, pady=inset)
        self.body = tk.Frame(self.shell, bg=fill)
        p = max(0, px(padding) - inset)
        self.body.pack(fill="both", expand=True, padx=p, pady=p)
        self.bind("<Configure>", self._redraw)

    def _redraw(self, e):
        self._img = rounded_image(e.width, e.height, self._r, self._fill, self._border)
        self._bgl.configure(image=self._img)


def card_header(card, title, subtitle=None, icon=None, right=None):
    """หัวการ์ด: ไอคอน + ชื่อ + คำอธิบาย (+ ของด้านขวา)"""
    row = tk.Frame(card.body, bg=card._fill)
    row.pack(fill="x", pady=(0, px(12)))
    if icon:
        icon_badge(row, icon, d=34, size="icon").pack(side="left", padx=(0, px(10)))
    txt = tk.Frame(row, bg=card._fill)
    txt.pack(side="left", fill="x", expand=True)
    tk.Label(txt, text=title, font=F["h3"], fg=TEXT, bg=card._fill, anchor="w").pack(fill="x")
    if subtitle:
        tk.Label(txt, text=subtitle, font=F["small"], fg=MUTED, bg=card._fill, anchor="w", justify="left").pack(
            fill="x")
    if right is not None:
        right(row).pack(side="right")
    return row


def label(parent, text, kind="body", fg=TEXT, **kw):
    return tk.Label(parent, text=text, font=F[kind], fg=fg, bg=parent_bg(parent), **kw)


def hint(parent, text, **kw):
    return tk.Label(parent, text=text, font=F["small"], fg=MUTED, bg=parent_bg(parent), justify="left",
                    anchor="w", **kw)


def field_label(parent, text):
    return tk.Label(parent, text=text, font=F["small_b"], fg=TEXT_2, bg=parent_bg(parent), anchor="w")


def listbox(parent, **kw):
    opts = dict(font=F["body"], bd=0, relief="flat", highlightthickness=1, highlightbackground=BORDER,
                highlightcolor=PRIMARY, selectbackground=PRIMARY_SOFT, selectforeground=TEXT, activestyle="none",
                fg=TEXT, bg=SURFACE, exportselection=False)
    opts.update(kw)
    return tk.Listbox(parent, **opts)


def with_scrollbar(parent, widget_factory, bg=None):
    """สร้าง widget (Listbox/Treeview) พร้อม scrollbar บาง คืน (frame, widget)"""
    box = tk.Frame(parent, bg=bg or parent_bg(parent))
    w = widget_factory(box)
    sb = ttk.Scrollbar(box, orient="vertical", command=w.yview, style="Slim.Vertical.TScrollbar")
    w.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y", padx=(px(2), 0))
    w.pack(side="left", fill="both", expand=True)
    return box, w


# ---------------- สวิตช์ ----------------
class Switch(tk.Canvas):
    def __init__(self, parent, variable, command=None, text=None):
        self._bg = parent_bg(parent)
        self.var, self.cmd = variable, command
        self._tw, self._th = px(40), px(22)
        self._text = text
        tw = F["body"].measure(text) + px(10) if text else 0
        super().__init__(parent, width=self._tw + tw, height=self._th, bg=self._bg, highlightthickness=0, bd=0,
                         cursor="hand2")
        self.bind("<Button-1>", self._toggle)
        variable.trace_add("write", lambda *a: self._draw())
        self._draw()

    def _draw(self):
        self.delete("all")
        on = bool(self.var.get())
        self._track = rounded_image(self._tw, self._th, self._th // 2, PRIMARY if on else "#cbd3df")
        self.create_image(0, 0, image=self._track, anchor="nw")
        d = self._th - px(6)
        self._knob = circle_image(d, "#ffffff")
        x = self._tw - d - px(3) if on else px(3)
        self.create_image(x, px(3), image=self._knob, anchor="nw")
        if self._text:
            self.create_text(self._tw + px(10), self._th // 2, text=self._text, font=F["body"], fill=TEXT, anchor="w")

    def _toggle(self, e=None):
        self.var.set(not bool(self.var.get()))
        if self.cmd:
            self.cmd()


# ---------------- ปุ่มเลือก 1 จากหลายตัว ----------------
class Segmented(tk.Frame):
    def __init__(self, parent, options, variable, command=None):
        bg = parent_bg(parent)
        super().__init__(parent, bg=bg)
        self.var, self.cmd, self.buttons = variable, command, {}
        holder = tk.Frame(self, bg="#eef2f7")
        holder.pack()
        inner = tk.Frame(holder, bg="#eef2f7")
        inner.pack(padx=px(3), pady=px(3))
        for value, text, icon in options:
            b = Button(inner, text=text, icon=icon, size="sm", kind="ghost", radius=7,
                       command=lambda v=value: self._pick(v))
            b.pack(side="left")
            self.buttons[value] = b
        variable.trace_add("write", lambda *a: self._render())
        self._render()

    def _pick(self, v):
        self.var.set(v)
        if self.cmd:
            self.cmd()

    def _render(self):
        cur = self.var.get()
        for v, b in self.buttons.items():
            b.set(kind="seg_on" if v == cur else "seg_off")


# ---------------- พื้นที่เลื่อน ----------------
class ScrollFrame(tk.Frame):
    def __init__(self, parent, bg=BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Page.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self._update())
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self._win, width=e.width), self._update()))
        self.bind_all_wheel()

    def _update(self):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        need = self.inner.winfo_reqheight() > self.canvas.winfo_height() + 1
        if need and not self.sb.winfo_ismapped():
            self.sb.pack(side="right", fill="y", before=self.canvas)
        elif not need and self.sb.winfo_ismapped():
            self.sb.pack_forget()
            self.canvas.yview_moveto(0)

    def bind_all_wheel(self):
        def wheel(e):
            w = e.widget
            if isinstance(w, (tk.Listbox, ttk.Treeview, tk.Text)):
                return
            try:
                if not str(w).startswith(str(self)):
                    return
            except Exception:  # noqa: BLE001
                return
            if self.inner.winfo_height() > self.canvas.winfo_height():
                self.canvas.yview_scroll(int(-e.delta / 120) * 3, "units")
        self.canvas.bind_all("<MouseWheel>", wheel, add="+")


# ---------------- tooltip ----------------
class Tooltip:
    def __init__(self, widget, text):
        self.w, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")

    def show(self, e=None):
        if self.tip:
            return
        x = self.w.winfo_rootx() + self.w.winfo_width() // 2
        y = self.w.winfo_rooty() + self.w.winfo_height() + px(6)
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.attributes("-topmost", True)
        tk.Label(self.tip, text=self.text, font=F["small"], bg="#1e293b", fg="white", padx=px(8), pady=px(4)).pack()
        self.tip.update_idletasks()
        self.tip.geometry(f"+{x - self.tip.winfo_width() // 2}+{y}")

    def hide(self, e=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


# ---------------- หน้าต่าง ----------------
def center(win, w, h, parent=None, top_third=False):
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w, h = min(w, sw - px(40)), min(h, sh - px(80))
    if parent is not None and parent.winfo_ismapped():
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
    else:
        x = (sw - w) // 2
        y = (sh - h) // 3 if top_third else (sh - h) // 2
    win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")


# ---------------- กล่องข้อความ ----------------
_DIALOG_KIND = {
    "info": ("info", PRIMARY_SOFT, PRIMARY), "success": ("check", SUCCESS_SOFT, SUCCESS),
    "warning": ("warning", WARN_SOFT, WARN), "danger": ("warning", DANGER_SOFT, DANGER),
    "error": ("error", DANGER_SOFT, DANGER), "question": ("question", PRIMARY_SOFT, PRIMARY),
}


def dialog(parent, title, message, kind="info", buttons=(("ตกลง", "primary", True),), cancel_value=None):
    """กล่องข้อความแบบ modal คืนค่าของปุ่มที่กด (ปิดหน้าต่าง = cancel_value)"""
    top = parent.winfo_toplevel() if parent is not None else None
    win = tk.Toplevel(top)
    win.title(title)
    win.configure(bg=SURFACE)
    win.resizable(False, False)
    try:
        if top is not None and top.winfo_ismapped():
            win.transient(top)
        if top is not None and top.attributes("-topmost"):
            win.attributes("-topmost", True)
    except tk.TclError:
        pass
    try:
        from app_paths import resource
        win.iconbitmap(resource("app.ico"))
    except Exception:  # noqa: BLE001
        pass
    result = {"v": cancel_value}

    body = tk.Frame(win, bg=SURFACE)
    body.pack(fill="both", expand=True, padx=px(24), pady=(px(22), px(14)))
    icon, soft, strong = _DIALOG_KIND.get(kind, _DIALOG_KIND["info"])
    icon_badge(body, icon, fill=soft, fg=strong, d=44).pack(side="left", anchor="n", padx=(0, px(16)))
    txt = tk.Frame(body, bg=SURFACE)
    txt.pack(side="left", fill="both", expand=True)
    tk.Label(txt, text=title, font=F["h3"], fg=TEXT, bg=SURFACE, anchor="w").pack(fill="x")
    tk.Label(txt, text=message, font=F["body"], fg=TEXT_2, bg=SURFACE, anchor="w", justify="left",
             wraplength=px(380)).pack(fill="x", pady=(px(6), 0))

    foot = tk.Frame(win, bg=SURFACE_ALT)
    foot.pack(fill="x")
    tk.Frame(foot, bg=BORDER, height=1).pack(fill="x")
    row = tk.Frame(foot, bg=SURFACE_ALT)
    row.pack(fill="x", padx=px(20), pady=px(12))

    def done(v):
        result["v"] = v
        win.destroy()
    first = None
    for text, k, value in reversed(buttons):
        b = Button(row, text=text, kind=k, command=lambda v=value: done(v))
        b.pack(side="right", padx=(px(8), 0))
        first = first or (b, value)
    win.protocol("WM_DELETE_WINDOW", lambda: done(cancel_value))
    win.bind("<Escape>", lambda e: done(cancel_value))
    win.bind("<Return>", lambda e: done(buttons[-1][2]))
    win.update_idletasks()
    center(win, max(px(460), win.winfo_reqwidth()), win.winfo_reqheight(), parent=top)
    win.lift()
    win.focus_force()
    try:
        win.grab_set()
    except tk.TclError:
        pass
    win.wait_window()
    return result["v"]


def alert(parent, title, message, kind="info"):
    dialog(parent, title, message, kind, (("ตกลง", "primary", True),), cancel_value=True)


def confirm(parent, title, message, ok="ตกลง", cancel="ยกเลิก", kind="question", danger=False):
    return bool(dialog(parent, title, message, kind,
                       ((cancel, "secondary", False), (ok, "danger" if danger else "primary", True)), False))


def ask3(parent, title, message, yes="บันทึก", no="ไม่บันทึก", cancel="ยกเลิก", kind="question"):
    """คืน True / False / None"""
    return dialog(parent, title, message, kind,
                  ((cancel, "ghost", None), (no, "secondary", False), (yes, "primary", True)), None)
