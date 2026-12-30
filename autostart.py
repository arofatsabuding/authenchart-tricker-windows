# autostart.py
# ==============================================================
# เปิด AuthenTricker อัตโนมัติหลัง login Windows (ทำงานเบื้องหลังที่ System Tray)
# ใช้ registry ของผู้ใช้คนที่ใช้โปรแกรม: HKCU\Software\Microsoft\Windows\CurrentVersion\Run
#   - ไม่ต้องใช้สิทธิ์ผู้ดูแล, ผู้ใช้ปิดเองได้ใน Task Manager → Startup apps
#   - ใช้ได้เฉพาะ .exe ที่ติดตั้งแล้ว (รันจาก source จะไม่ลงทะเบียน)
# ==============================================================

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "AuthenTricker"
FLAG = "--autostart"


def supported():
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def command():
    return f'"{sys.executable}" {FLAG}'


def current():
    """คำสั่งที่ลงทะเบียนไว้ ('' = ไม่ได้ตั้ง)"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return str(winreg.QueryValueEx(k, VALUE_NAME)[0])
    except OSError:
        return ""


def is_enabled():
    return bool(current())


def set_enabled(on):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(k, VALUE_NAME)
            except FileNotFoundError:
                pass


def sync(enabled):
    """ทำให้ registry ตรงกับการตั้งค่า (และอัปเดต path ถ้าย้ายที่ติดตั้ง) คืน True ถ้ามีการเปลี่ยน"""
    if not supported():
        return False
    want = command() if enabled else ""
    if current() == want:
        return False
    set_enabled(enabled)
    return True


def installer_choice(argv=None):
    """ตัวติดตั้งส่ง --set-autostart=1/0 มา (ตัวเลือก Startup app ตอนติดตั้ง) คืน True/False/None"""
    for a in (sys.argv[1:] if argv is None else argv):
        if a.startswith("--set-autostart="):
            return a.split("=", 1)[1].strip() not in ("0", "false", "no", "")
    return None


def launched_at_startup():
    return FLAG in sys.argv[1:]
