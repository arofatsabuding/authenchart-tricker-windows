# app_paths.py
# ==============================================================
# ตำแหน่งไฟล์ของโปรแกรม
#
# - APP_DIR    : โฟลเดอร์ที่ตัวโปรแกรมอยู่ (เช่น C:\Program Files\AuthenTricker) อ่านอย่างเดียว
# - DATA_DIR   : %APPDATA%\AuthenTricker ต้องเขียนได้เสมอ เก็บ config / state / log
# ตอนรันจาก .py (พัฒนา) ใช้โฟลเดอร์ข้างไฟล์ .py
# ==============================================================

import os
import sys

APP_NAME = "AuthenTricker"

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)
    _appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    DATA_DIR = os.path.join(_appdata, APP_NAME)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    RES_DIR = APP_DIR
    DATA_DIR = os.environ.get("TRICKER_DATA_DIR") or os.path.join(APP_DIR, "data")

CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
STATE_FILE = os.path.join(DATA_DIR, "state.json")      # รายการยาที่ตรวจไปแล้ว (ไม่เตือนซ้ำหลังเปิดโปรแกรมใหม่)
LOG_FILE = os.path.join(DATA_DIR, "tricker.log")       # log การทำงาน
HISTORY_FILE = os.path.join(DATA_DIR, "history.csv")   # ประวัติการแจ้งเตือนและสิ่งที่ผู้ใช้เลือก


def ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def resource(name):
    return os.path.join(RES_DIR, name)
