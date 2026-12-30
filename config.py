# config.py
# ==============================================================
# อ่าน/บันทึก config.json
# รหัสผ่านฐานข้อมูลเข้ารหัสด้วย Windows DPAPI (ถอดได้เฉพาะผู้ใช้ Windows คนเดิมบนเครื่องเดิม)
#
# กฎยา (drug rule) 1 ข้อ:
#   icodes        : รหัสยา (ใส่ได้หลายรหัส ถ้าเป็นยาเดียวกันคนละขนาด/คนละรหัส นับรวมกัน)
#   pttype_mode   : "all" = ทุกสิทธิ, "except" = ทุกสิทธิยกเว้น pttypes, "only" = เฉพาะสิทธิใน pttypes
#   all_pttypes   : True เมื่อ pttype_mode = "all" (รูปแบบเดิม ยังอ่านได้)
#   interval_days : จ่ายได้ 1 ครั้งต่อกี่วัน (0 = ไม่ตรวจช่วงเวลา)
#   min_qty       : ต้องจ่ายครั้งละอย่างน้อยเท่าไร (0 = ไม่กำหนด)
#   max_qty       : จ่ายได้ครั้งละไม่เกินเท่าไร (0 = ไม่จำกัด)
# ==============================================================

import base64
import copy
import json
import os
import uuid

from app_paths import CONFIG_FILE, ensure_data_dir

DEFAULTS = {
    "db": {
        "host": "127.0.0.1",
        "port": 3306,
        "database": "hos",
        "user": "",
        "password": "",
        "charset": "utf8mb4",
    },
    "poll_seconds": 1,
    "admin_pin": "",
    "paused": False,
    # popup เด้งที่เครื่องไหน: หาคนที่ login HOSxP เครื่องนี้จาก onlineuser (servername = ชื่อเครื่อง)
    # แล้วเด้งเฉพาะยาที่คนนั้นเป็นคนจ่าย (opitemrece.staff)
    "rules": [],
}

RULE_DEFAULTS = {
    "id": "",
    "enabled": True,
    "name": "",
    "icodes": [],
    "all_pttypes": True,
    "pttype_mode": "",
    "pttypes": [],
    "interval_days": 30,
    "min_qty": 0,
    "max_qty": 0,
    "units": "",
    "note": "",
}


# ---------------- DPAPI ----------------
def _protect(text):
    if not text:
        return ""
    try:
        import win32crypt
        blob = win32crypt.CryptProtectData(text.encode("utf-8"), "AuthenTricker", None, None, None, 0)
        return "dpapi:" + base64.b64encode(blob).decode("ascii")
    except Exception:  # noqa: BLE001
        return "b64:" + base64.b64encode(text.encode("utf-8")).decode("ascii")


def _unprotect(text):
    if not text:
        return ""
    try:
        if text.startswith("dpapi:"):
            import win32crypt
            _desc, data = win32crypt.CryptUnprotectData(base64.b64decode(text[6:]), None, None, None, 0)
            return data.decode("utf-8")
        if text.startswith("b64:"):
            return base64.b64decode(text[4:]).decode("utf-8")
    except Exception:  # noqa: BLE001
        return ""
    return text


# ---------------- normalize ----------------
def new_rule_id():
    return uuid.uuid4().hex[:8]


def _codes(values):
    out = []
    for v in values or []:
        s = str(v).strip()
        if s and s not in out:
            out.append(s)
    return out


def _int(v, default, lo=0):
    try:
        return max(lo, int(v))
    except (TypeError, ValueError):
        return default


def _num(v, default):
    try:
        n = float(v)
        return int(n) if n == int(n) else n
    except (TypeError, ValueError):
        return default


PTTYPE_MODES = ("all", "except", "only")


def pttype_applies(rule, pttype):
    """กฎนี้ใช้กับสิทธินี้ไหม"""
    mode = rule.get("pttype_mode") or ("all" if rule.get("all_pttypes", True) else "only")
    pts = rule.get("pttypes") or []
    if mode == "only":
        return pttype in pts
    if mode == "except":
        return pttype not in pts
    return True


def normalize_rule(r):
    out = copy.deepcopy(RULE_DEFAULTS)
    out.update({k: v for k, v in (r or {}).items() if k in RULE_DEFAULTS})
    out["id"] = out["id"] or new_rule_id()
    out["enabled"] = bool(out["enabled"])
    out["icodes"] = _codes(out["icodes"])
    out["pttypes"] = _codes(out["pttypes"])
    mode = str(out.get("pttype_mode") or "").strip().lower()
    if mode not in PTTYPE_MODES:
        mode = "all" if out["all_pttypes"] else "only"    # รูปแบบเดิม (ไม่มี pttype_mode)
    if mode == "except" and not out["pttypes"]:
        mode = "all"                                       # ยกเว้นไม่มีสักสิทธิ = ทุกสิทธิ
    if mode == "all":
        out["pttypes"] = []
    out["pttype_mode"] = mode
    out["all_pttypes"] = mode == "all"
    out["interval_days"] = _int(out["interval_days"], 30)
    out["max_qty"] = max(0, _num(out["max_qty"], 0))
    out["min_qty"] = max(0, _num(out["min_qty"], 0))
    for k in ("name", "units", "note"):
        out[k] = str(out[k] or "").strip()
    return out


def normalize(cfg):
    out = copy.deepcopy(DEFAULTS)
    cfg = cfg or {}
    for k, v in cfg.items():
        if k == "db" and isinstance(v, dict):
            out["db"].update(v)
        elif k in out:
            out[k] = v
    if "password_enc" in out["db"]:
        out["db"]["password"] = _unprotect(out["db"].pop("password_enc"))
    out["db"]["port"] = _int(out["db"].get("port"), 3306, 1)
    out["poll_seconds"] = _int(out["poll_seconds"], 1, 1)
    out.pop("computer_name", None)  # เดิมให้กรอกเอง ตอนนี้ใช้ชื่อเครื่อง Windows เสมอ
    out.pop("only_my_login", None)  # เลิกใช้: เด้งเฉพาะเมื่อคน login เครื่องนี้เป็นคนจ่ายยาเสมอ
    out.pop("login_sql", None)
    out["admin_pin"] = str(out.get("admin_pin") or "").strip()
    out["paused"] = bool(out.get("paused"))
    out.pop("autostart", None)  # เลิกใช้: ตัวติดตั้งสร้าง shortcut ใน Startup ของทุก user แทน (แบบ py-print)
    out.pop("auto_update", None)   # เลิกใช้: ตรวจเวอร์ชันเฉพาะตอนกดปุ่ม
    out.pop("skip_version", None)
    out["rules"] = [normalize_rule(r) for r in (out.get("rules") or [])]
    return out


def computer_name(cfg):
    import socket
    return socket.gethostname()


def load_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return normalize({})


def to_storable(cfg):
    data = copy.deepcopy(normalize(cfg))
    data["db"]["password_enc"] = _protect(data["db"].pop("password", ""))
    return data


def save_config(cfg):
    ensure_data_dir()
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(to_storable(cfg), f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_FILE)


def export_rules(cfg, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"rules": normalize(cfg)["rules"]}, f, ensure_ascii=False, indent=2)


def import_rules(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    rules = data.get("rules") if isinstance(data, dict) else data
    if not isinstance(rules, list):
        raise ValueError("ไฟล์ไม่มีรายการกฎยา (rules)")
    return [normalize_rule(r) for r in rules]
