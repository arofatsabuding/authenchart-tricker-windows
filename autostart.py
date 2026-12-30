# autostart.py
# ==============================================================
# เปิดอัตโนมัติเมื่อเปิดเครื่อง: ใช้แบบเดียวกับ py-print (AuthenAPI)
#   ตัวติดตั้งสร้าง shortcut ใน Startup ของทุก user ({commonstartup}) เมื่อติ๊ก "เปิดอัตโนมัติเมื่อเปิดเครื่อง"
#   โปรแกรมไม่ได้ลงทะเบียนเอง
#
# v1.0.0 เคยลงทะเบียนที่ HKCU\Software\Microsoft\Windows\CurrentVersion\Run
# → ลบทิ้งตอนเปิดโปรแกรม กันเปิดซ้ำจาก 2 ที่
# ==============================================================

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "AuthenTricker"


def remove_legacy_run_entry():
    """ลบรายการ Run ใน registry ที่ v1.0.0 สร้างไว้ คืน True ถ้ามีและลบแล้ว"""
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
