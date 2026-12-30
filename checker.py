# checker.py
# ==============================================================
# ตรวจการจ่ายยาซ้ำ (HOSxP)
#
# ทุก N วินาที ดึงรายการทั้งหมดของวันนี้ที่คน login เครื่องนี้เป็นคนบันทึก
#   SELECT vn,hn,icode,qty,vstdate,vsttime,staff,pttype,last_modified FROM opitemrece
#   WHERE vstdate = CURDATE() AND staff IN (kskloginname ที่ login เครื่องนี้) ORDER BY last_modified DESC
# เอา last_modified ล่าสุดหาว่า vn ไหนคือ vn ที่ user คนนี้เพิ่งแก้ (ใหม่กว่ารอบก่อน)
# แล้วไล่ icode ทุกตัวของ vn นั้น ตัวไหนอยู่ในยาที่ตั้งไว้ → ตรวจตามเงื่อนไข
# กันเด้งซ้ำด้วยคู่ vn + icode: ยานี้ใน visit นี้เคยตรวจแล้วและจำนวนรวมเท่าเดิม → ไม่เด้ง
#   (บันทึก visit ซ้ำ / HOSxP เขียนแถวใหม่ / รอบที่ซ้อนกัน ก็ไม่เด้งซ้ำ)
#   จำนวนรวมเปลี่ยน → ตรวจเฉพาะเรื่องจำนวนซ้ำ
# เจอยาใหม่ใน visit → ตรวจตามกฎของยานั้น
#   1. สิทธิ (opitemrece.pttype) อยู่ในกฎไหม (ทุกสิทธิ / ทุกสิทธิยกเว้นบางสิทธิ / เฉพาะบางสิทธิ)
#   2. qty (รวมทุกบรรทัดของยานี้ใน visit) น้อยกว่าขั้นต่ำ หรือเกินขั้นสูงไหม
#   3. เอา hn + icode + vstdate ไปหาว่าเคยจ่ายภายใน X วันก่อนหน้าไหม (ไม่นับ visit เดียวกัน)
# ผิดข้อใด → ส่ง Violation ให้ UI เด้ง popup
# ==============================================================

import datetime
import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field

from app_paths import STATE_FILE, ensure_data_dir
from config import computer_name, pttype_applies
import rules_db
from db import Database, DbError, in_clause, to_date, to_num, to_text

log = logging.getLogger("tricker")

ITEM_TABLE = "opitemrece"
LOGIN_SQL = "SELECT kskloginname, servername FROM onlineuser WHERE servername = %s"
NOT_LOGGED_IN = "ยังไม่ได้ login เข้าใช้งาน HOSxP"
LOGIN_REFRESH_SECONDS = 10
RULES_REFRESH_SECONDS = 10   # โหลดยาที่ตรวจจากฐานข้อมูลใหม่ทุกกี่วินาที   # ถาม onlineuser ใหม่ทุกกี่วินาที (ดูว่ามีคน login อยู่ไหม / เปลี่ยนคนหรือยัง)
REQUIRED_COLUMNS = {"vn", "hn", "icode", "qty", "vstdate", "staff", "last_modified"}
MAX_BACKLOG_MINUTES = 15  # เปิดโปรแกรมใหม่ ย้อนดูรายการที่บันทึกระหว่างปิดได้ไม่เกินกี่นาที
OPTIONAL_COLUMNS = ["vsttime", "pttype", "hos_guid", "an", "unitprice", "sum_price"]
KEY_COLUMNS = ("vn", "an", "icode", "vstdate", "vsttime")


def to_datetime(v):
    if isinstance(v, datetime.datetime):
        return v.replace(microsecond=0)
    return datetime.datetime.fromisoformat(to_text(v)[:19])


def fmt_dt(v):
    return v.strftime("%Y-%m-%d %H:%M:%S")


def thai_date(d):
    d = to_date(d)
    if d is None:
        return "-"
    return f"{d.day:02d}/{d.month:02d}/{d.year + 543}"


def fmt_qty(n):
    n = to_num(n)
    return str(int(n)) if n == int(n) else f"{n:g}"


def login_text(users):
    """ข้อความแสดงคนที่ login เครื่องนี้"""
    return f"login: {', '.join(sorted(users))}" if users else NOT_LOGGED_IN


@dataclass
class Problem:
    kind: str          # "interval" | "qty"
    rule: dict
    message: str
    suggest: float = 0  # จำนวนที่แนะนำให้แก้ (เฉพาะ kind == "qty")


@dataclass
class Violation:
    key: str
    item: dict                       # แถวจาก opitemrece
    problems: list = field(default_factory=list)
    patient: str = ""
    drug: str = ""
    pttype_name: str = ""

    @property
    def can_fix_qty(self):
        return any(p.kind == "qty" for p in self.problems)

    @property
    def suggest_qty(self):
        vals = [p.suggest for p in self.problems if p.kind == "qty" and p.suggest]
        return vals[0] if vals else 0


class State:
    def __init__(self, path=STATE_FILE):
        self.path = path
        try:
            with open(path, "r", encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value):
        self.data[key] = value

    def save(self):
        try:
            if self.path == STATE_FILE:
                ensure_data_dir()
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False)
            for i in range(5):  # Windows/แอนตี้ไวรัสอาจล็อกไฟล์ชั่วครู่ → ลองใหม่
                try:
                    os.replace(tmp, self.path)
                    break
                except PermissionError:
                    if i == 4:
                        raise
                    time.sleep(0.05 * (i + 1))
        except OSError as e:
            log.warning("บันทึก state ไม่สำเร็จ: %s", e)


class DrugChecker:
    def __init__(self, cfg, state=None, on_violation=None, on_status=None, rules_from_db=False):
        self.cfg = cfg
        # rules_from_db=True (โปรแกรมจริง): อ่านยาที่ตรวจจากตาราง authenchart_tricker_* ทุก RULES_REFRESH_SECONDS
        # False (เทสต์ / ทดสอบย้อนหลังในหน้าแก้ไขยา): ใช้ cfg["rules"]
        self.rules_from_db = rules_from_db
        self.db_rules = []
        self.rules_missing = []   # ตารางเงื่อนไขที่ยังไม่ได้สร้าง
        self._rules_at = 0.0
        self.state = state or State()
        self.on_violation = on_violation or (lambda v: None)
        self.on_status = on_status or (lambda ok, text: None)
        self.db = None
        self.pending = set()
        self.pending_lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self.login = None        # set ของ loginname ที่ login เครื่องนี้อยู่ (ล่าสุด)
        self.login_since = {}    # loginname (ตัวเล็ก) → เวลาที่เจอ login เครื่องนี้ครั้งแรก (เวลาฐานข้อมูล)
        self._prev_users = None  # คนที่ login เครื่องนี้ในรอบก่อน (ใครหายไปแล้วกลับมา → ตั้งภาพรวมใหม่)
        self._started_at = None  # เวลาฐานข้อมูลตอนตรวจรอบแรกหลังเปิดโปรแกรม
        self._login_at = 0.0

    # ---------------- config / db ----------------
    def reload(self, cfg):
        self.cfg = cfg
        self.close_db()
        self._login_at = 0.0
        self._rules_at = 0.0
        self.wake()

    def refresh_rules_soon(self):
        """มีคนแก้ยาที่ตรวจ → โหลดจากฐานข้อมูลใหม่รอบถัดไป"""
        self._rules_at = 0.0
        self.wake()

    def sync_rules(self, db, force=False):
        """โหลดยาที่ตรวจจากฐานข้อมูล (ทุก RULES_REFRESH_SECONDS วินาที) เครื่องอื่นแก้ก็เห็นตาม"""
        now = time.monotonic()
        if not force and self._rules_at and now - self._rules_at < RULES_REFRESH_SECONDS:
            return self.db_rules
        missing = rules_db.missing_tables(db)
        rules = [] if missing else rules_db.load_rules(db)
        if missing and missing != self.rules_missing:
            log.warning("ยังไม่ได้สร้างตารางเงื่อนไข: %s", ", ".join(missing))
        if [r["id"] for r in rules] != [r["id"] for r in self.db_rules]:
            log.info("โหลดยาที่ตรวจจากฐานข้อมูล %d รายการ", len(rules))
        self.rules_missing, self.db_rules, self._rules_at = missing, rules, now
        return rules

    def rules(self):
        source = self.db_rules if self.rules_from_db else self.cfg.get("rules", [])
        return [r for r in source if r.get("enabled") and r.get("icodes")
                and (r.get("interval_days") or r.get("max_qty") or r.get("min_qty"))
                and (r.get("pttype_mode") != "only" or r.get("pttypes"))]

    def new_db(self):
        return Database(self.cfg["db"]).connect()

    def get_db(self):
        if self.db is None:
            self.db = self.new_db()
        return self.db

    def close_db(self):
        if self.db is not None:
            self.db.close()
        self.db = None

    def schema(self, db):
        """ตรวจว่า opitemrece มีคอลัมน์ที่ต้องใช้ คืนชุดคอลัมน์ที่มี"""
        cols = db.columns(ITEM_TABLE)
        if not cols:
            raise DbError(f"ไม่พบตาราง {ITEM_TABLE} ในฐานข้อมูลนี้ (ใช่ฐานข้อมูล HOSxP หรือไม่)")
        missing = REQUIRED_COLUMNS - cols
        if missing:
            raise DbError(f"ตาราง {ITEM_TABLE} ไม่มีคอลัมน์ {', '.join(sorted(missing))}")
        return cols

    def _cols(self, db):
        """คอลัมน์ของ opitemrece (จำไว้ต่อ connection จะได้ไม่ถามฐานข้อมูลซ้ำ)"""
        cols = getattr(db, "_item_cols", None)
        if cols is None:
            cols = db._item_cols = self.schema(db)
        return cols

    # ---------------- thread ----------------
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="tricker-checker", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def wake(self):
        self._wake.set()

    def _loop(self):
        backoff = 0
        while not self._stop.is_set():
            wait = self.cfg.get("poll_seconds", 1)
            if self.cfg.get("paused"):
                self.on_status(True, "หยุดตรวจชั่วคราว")
            elif not self.cfg.get("db", {}).get("user") and self.rules_from_db:
                self.on_status(False, "ยังไม่ได้ตั้งค่าฐานข้อมูล")
            else:
                try:
                    if self.rules_from_db:
                        self.sync_rules(self.get_db())
                    if self.rules_missing:
                        self.on_status(False, "ยังไม่ได้สร้างตารางเงื่อนไขยาในฐานข้อมูล (ดูหน้า ฐานข้อมูล HOSxP)")
                        self._wake.wait(max(wait, 10))
                        self._wake.clear()
                        continue
                    if not self.rules():
                        self.on_status(True, "ยังไม่มียาที่เปิดตรวจ")
                        self._wake.wait(wait)
                        self._wake.clear()
                        continue
                    self.poll_once()
                    backoff = 0
                    text = f"กำลังตรวจยา {len(self.rules())} รายการ"
                    text += f" · {login_text(self.login)}"
                    self.on_status(True, text)
                except Exception as e:  # noqa: BLE001 - ห้ามตาย ทำงานต่อเสมอ
                    log.warning("ตรวจไม่สำเร็จ: %s", e)
                    self.close_db()
                    backoff = min(backoff + 1, 6)
                    wait = max(wait, 5 * backoff)
                    self.on_status(False, f"เชื่อมต่อฐานข้อมูลไม่ได้: {e}")
            self._wake.wait(wait)
            self._wake.clear()

    # ---------------- helpers ----------------
    def db_today(self, db):
        if db.kind == "sqlite":
            return to_date(db.scalar("SELECT date('now', 'localtime')"))
        return to_date(db.scalar("SELECT CURDATE()"))

    def db_now(self, db):
        if db.kind == "sqlite":
            return to_datetime(db.scalar("SELECT datetime('now', 'localtime')"))
        return to_datetime(db.scalar("SELECT NOW()"))

    def item_key(self, item):
        if item.get("hos_guid"):
            return to_text(item["hos_guid"])
        return "|".join(to_text(item.get(k)) for k in KEY_COLUMNS)

    def key_where(self, item, cols):
        """WHERE ระบุบรรทัดยานี้บรรทัดเดียว"""
        if "hos_guid" in cols and item.get("hos_guid"):
            return "hos_guid = %s", [item["hos_guid"]]
        parts, params = [], []
        for k in KEY_COLUMNS:
            if k not in cols:
                continue
            if item.get(k) is None:
                parts.append(f"{k} IS NULL")
            else:
                parts.append(f"{k} = %s")
                params.append(item[k])
        return " AND ".join(parts), params

    def select_cols(self, cols):
        return ", ".join(sorted(REQUIRED_COLUMNS) + [c for c in OPTIONAL_COLUMNS if c in cols])

    def rules_for(self, icode, rules=None):
        icode = to_text(icode)
        return [r for r in (rules if rules is not None else self.rules()) if icode in r["icodes"]]

    def item_pttype(self, db, item):
        """สิทธิของรายการยานี้ (opitemrece.pttype) ถ้าว่าง ใช้สิทธิของ visit (ovst.pttype)"""
        pt = to_text(item.get("pttype"))
        if pt:
            return pt
        if to_text(item.get("vn")):
            try:
                pt = to_text(db.scalar("SELECT pttype FROM ovst WHERE vn = %s", (item["vn"],)))
                if pt:
                    return pt
            except DbError:
                pass
        return ""

    # ---------------- polling ----------------
    @staticmethod
    def visit_key(r):
        """visit ของแถวยา: vn (OPD) / an (IPD) / hn"""
        return to_text(r.get("vn")) or (f"an:{to_text(r.get('an'))}" if to_text(r.get("an")) else
                                        f"hn:{to_text(r.get('hn'))}")

    def poll_once(self):
        """ตรวจการเปลี่ยนแปลงของรายการยาวันนี้ ของคนที่ login เครื่องนี้

        ไม่ใช้ last_modified ตัดสินว่าแถวไหนใหม่ (HOSxP ฝั่งเครื่องลูกเป็นคนใส่เวลา อาจช้ากว่าเวลาที่แถวเข้าฐานจริง)
        แต่จำ "ภาพรวม" ของแต่ละ visit (จำนวนแถว, จำนวนยารวม, last_modified ล่าสุด) แล้วเทียบกับรอบก่อน
        visit ไหนเปลี่ยน (เพิ่ม/ลบ/แก้ยา หรือกดบันทึกใหม่) → ตรวจยาในเงื่อนไขทุกตัวของ visit นั้น ครบทุกเงื่อนไข"""
        db = self.get_db()
        cols = self._cols(db)
        rules = self.rules()
        icodes = sorted({c for r in rules for c in r["icodes"]})   # ว่างได้: ยังจำภาพรวมไว้ตั้งต้น
        users = sorted(self.current_login(db))   # kskloginname ที่ login เครื่องนี้
        now = self.db_now(db)
        today = now.date().isoformat()
        snap = self.state.get("snap") or {}
        if snap.get("date") != today:
            snap = {"date": today, "users": [], "visits": {}}
        # คนที่ยังไม่มีภาพรวมตั้งต้น (เพิ่ง login / login กลับมาใหม่ / เปิดโปรแกรมครั้งแรก)
        if self._prev_users is None:
            self._started_at = now
            # เปิดโปรแกรมใหม่: ใช้ภาพรวมเดิมต่อได้ถ้าเพิ่งปิดไปไม่เกิน MAX_BACKLOG_MINUTES (เวลาฐานข้อมูล)
            # ปิดไปนานกว่านั้น → ตั้งภาพรวมใหม่ ไม่ย้อนเตือนรายการที่บันทึกระหว่างปิด
            at = to_datetime(snap["at"]) if snap.get("at") else None
            fresh = at is not None and now - at <= datetime.timedelta(minutes=MAX_BACKLOG_MINUTES)
            prev_users = set(snap.get("users") or []) if fresh else set()
        else:
            prev_users = set(self._prev_users)
        based = {u for u in (snap.get("users") or []) if u in users and u in prev_users}
        old = snap.get("visits") or {}
        found = []
        rows = []
        if users:
            uph, unames = in_clause(users)
            rows = db.query(f"SELECT {self.select_cols(cols)} FROM {ITEM_TABLE} "
                            f"WHERE vstdate = %s AND staff IN ({uph}) ORDER BY last_modified DESC",
                            [today] + unames)
        visits = {}
        for r in rows:                      # แถวแรกของแต่ละ visit/ยา = แก้ล่าสุด
            visits.setdefault(self.visit_key(r), []).append(r)
        lower = {u.lower(): u for u in users}
        watched = set(icodes)
        sigs = {}
        for vkey, items in visits.items():
            lm = max((to_text(r.get("last_modified"))[:19] for r in items), default="")
            sig = [len(items), round(sum(to_num(r.get("qty")) for r in items), 3), lm]
            sigs[vkey] = sig
            if old.get(vkey) == sig:
                continue                     # visit นี้ไม่มีอะไรเปลี่ยนจากรอบก่อน
            staff = lower.get(to_text(items[0].get("staff")).strip().lower(), "")
            lmdt = to_datetime(lm) if lm else None
            if staff not in based:
                # ยังไม่มีภาพรวมตั้งต้นของคนนี้: ตรวจเฉพาะ visit ที่เพิ่งแก้หลังเจอคนนี้ login (เผื่อ 60 วินาที)
                # ที่เหลือถือว่าคีย์ก่อนมาเครื่องนี้ / ก่อนเปิดโปรแกรม → จำไว้เฉยๆ ไม่เตือน
                # (เริ่มนับจากเวลาที่เจอ login หรือเวลาที่เปิดโปรแกรม แล้วแต่อันไหนหลังกว่า)
                start = self.login_since.get(staff.lower())
                start = max(to_datetime(start), self._started_at) if start else None
                if not (lmdt and start and lmdt >= start - datetime.timedelta(seconds=60)):
                    continue
            seen_ic = set()
            for r in items:
                ic = to_text(r.get("icode"))
                if ic in watched and ic not in seen_ic:
                    seen_ic.add(ic)
                    v = self.evaluate(db, r, rules)
                    if v:
                        found.append(v)
        self._prev_users = list(users)
        new_snap = {"date": today, "users": list(users), "visits": sigs}
        old_snap = dict(self.state.get("snap") or {})
        old_at = to_datetime(old_snap.pop("at")) if old_snap.get("at") else None
        # เขียนไฟล์เมื่อมีอะไรเปลี่ยน หรืออย่างน้อยนาทีละครั้ง (ให้รู้ว่าโปรแกรมเปิดอยู่ถึงเมื่อไร)
        if new_snap != old_snap or old_at is None or now - old_at >= datetime.timedelta(seconds=60) \
                or self.state.get("checked") is not None:
            self.state.set("snap", dict(new_snap, at=fmt_dt(now)))
            self.state.set("checked", None)  # รูปแบบเดิม (v1.0.x) ไม่ใช้แล้ว
            self.state.save()                # เขียนไฟล์เฉพาะตอนมีอะไรเปลี่ยน
        for v in found:
            self._emit(v)
        return found

    def _emit(self, v):
        with self.pending_lock:  # ถ้ายังเปิด popup ของรายการนี้อยู่ หน้าต่างจะอัปเดตเป็นข้อมูลล่าสุด
            self.pending.add(v.key)
        log.info("จ่ายยาผิดเงื่อนไข hn=%s vn=%s icode=%s: %s", to_text(v.item.get("hn")), to_text(v.item.get("vn")),
                 to_text(v.item.get("icode")), " / ".join(p.message.replace("\n", " ") for p in v.problems))
        self.on_violation(v)

    def done(self, v):
        with self.pending_lock:
            self.pending.discard(v.key)

    def current_login(self, db, force=False):
        """คนที่ login เครื่องนี้ ถาม onlineuser ใหม่ทุก LOGIN_REFRESH_SECONDS วินาที ระหว่างนั้นใช้ค่าเดิม"""
        now = time.monotonic()
        if force or self.login is None or now - self._login_at >= LOGIN_REFRESH_SECONDS:
            users = self.login_users(db)
            first = self.login is None
            # คนเดิมยัง login อยู่ → ใช้เวลาเดิม / คนใหม่ (หรือเปลี่ยนคน) → เริ่มนับจากตอนนี้
            # เปิดโปรแกรมใหม่แล้วยังเป็นคนเดิม → ใช้เวลาที่บันทึกไว้ใน state
            before = self.login_since if not first else (self.state.get("login_since") or {})
            db_now = None
            since = {}
            for u in users:
                k = u.lower()
                if k in before:
                    since[k] = before[k]
                else:
                    db_now = db_now or fmt_dt(self.db_now(db))
                    since[k] = db_now
            if users != self.login:
                log.info("เครื่อง %s: %s %s", computer_name(self.cfg), login_text(users),
                         " ".join(f"(เริ่ม {v})" for v in since.values()))
            self.login, self._login_at, self.login_since = users, now, since
            self.state.set("login_since", since)
        return self.login

    def login_users(self, db):
        """kskloginname ของคนที่ login HOSxP อยู่ที่เครื่องนี้"""
        rows = db.query(LOGIN_SQL, (computer_name(self.cfg),))
        return {to_text(r["kskloginname"]).strip() for r in rows} - {""}

    # ---------------- ตรวจ ----------------
    def evaluate(self, db, item, rules=None):
        if to_num(item.get("qty")) <= 0:
            return None
        cols = self._cols(db)
        pttype = self.item_pttype(db, item)
        problems = []
        for rule in self.rules_for(item.get("icode"), rules):
            if not pttype_applies(rule, pttype):
                continue
            if rule["max_qty"] or rule["min_qty"]:
                p = self._check_qty(db, item, rule)
                if p:
                    problems.append(p)
            if rule["interval_days"]:
                p = self._check_interval(db, item, rule, cols)
                if p:
                    problems.append(p)
        if not problems:
            return None
        v = Violation(key=self.item_key(item), item=item, problems=problems)
        v.item["pttype"] = pttype
        self.enrich(db, v)
        return v

    def _check_qty(self, db, item, rule):
        units = rule.get("units") or "หน่วย"
        ph, codes = in_clause(rule["icodes"])
        vn = to_text(item.get("vn"))
        if vn:
            total = to_num(db.scalar(f"SELECT SUM(qty) FROM {ITEM_TABLE} WHERE vn = %s AND icode IN ({ph}) "
                                     f"AND qty > 0", [item["vn"]] + codes))
        else:
            total = to_num(item.get("qty"))
        lo, hi = to_num(rule["min_qty"]), to_num(rule["max_qty"])
        if hi and total > hi:
            return Problem("qty", rule, f"จ่ายครั้งนี้ {fmt_qty(total)} {units} เกินกำหนด "
                                        f"(จ่ายได้ครั้งละไม่เกิน {fmt_qty(hi)} {units})", suggest=hi)
        if lo and total < lo:
            return Problem("qty", rule, f"จ่ายครั้งนี้ {fmt_qty(total)} {units} น้อยกว่ากำหนด "
                                        f"(ต้องจ่ายครั้งละอย่างน้อย {fmt_qty(lo)} {units})", suggest=lo)
        return None

    def _check_interval(self, db, item, rule, cols):
        cur = to_date(item.get("vstdate"))
        if cur is None:
            return None
        days = int(rule["interval_days"])
        cutoff = cur - datetime.timedelta(days=days)
        ph, codes = in_clause(rule["icodes"])
        sql = (f"SELECT vstdate, vn, qty FROM {ITEM_TABLE} "
               f"WHERE hn = %s AND icode IN ({ph}) AND vstdate > %s AND vstdate <= %s AND qty > 0")
        params = [item["hn"]] + codes + [cutoff.isoformat(), cur.isoformat()]
        vn = to_text(item.get("vn"))
        if vn:
            sql += " AND (vn IS NULL OR vn <> %s)"
            params.append(item["vn"])
        elif "hos_guid" in cols and item.get("hos_guid"):
            sql += " AND hos_guid <> %s"
            params.append(item["hos_guid"])
        sql += " ORDER BY vstdate DESC"
        prev = None
        for row in db.query(sql, params):
            # visit เดียวกันไม่นับ (กรองแล้วใน SQL) และรายการวันเดียวกันที่บันทึกทีหลังก็ไม่นับ
            prev = row
            break
        if prev is None:
            return None
        pd = to_date(prev["vstdate"])
        ago = (cur - pd).days
        nxt = pd + datetime.timedelta(days=days)
        units = rule.get("units") or "หน่วย"
        when = "วันนี้" if ago == 0 else f"{ago} วันก่อน"
        return Problem("interval", rule,
                       f"เคยได้รับยานี้เมื่อ {thai_date(pd)} ({when}) จำนวน {fmt_qty(prev['qty'])} {units}\n"
                       f"กำหนดจ่ายได้ 1 ครั้งทุก {days} วัน จ่ายครั้งถัดไปได้ตั้งแต่ {thai_date(nxt)}")

    def enrich(self, db, v):
        """ชื่อคนไข้ / ชื่อยา / ชื่อสิทธิ (ถ้าอ่านไม่ได้ก็ข้าม)"""
        it = v.item
        try:
            r = db.query("SELECT pname, fname, lname FROM patient WHERE hn = %s", (it["hn"],))
            if r:
                v.patient = " ".join(x for x in (to_text(r[0]["pname"]) + to_text(r[0]["fname"]),
                                                 to_text(r[0]["lname"])) if x)
        except DbError:
            pass
        try:
            r = db.query("SELECT `name`, strength, units FROM drugitems WHERE icode = %s", (it["icode"],))
            if r:  # ชื่อเต็ม: name + strength + units
                v.drug = " ".join(x for x in (to_text(r[0].get(k)).strip() for k in ("name", "strength", "units")) if x)
        except DbError:
            pass
        if not v.drug:
            v.drug = next((p.rule.get("name") for p in v.problems if p.rule.get("name")), to_text(it["icode"]))
        try:
            if it.get("pttype"):
                v.pttype_name = to_text(db.scalar("SELECT name FROM pttype WHERE pttype = %s", (it["pttype"],)))
        except DbError:
            pass

    # ---------------- แก้ไข / ยกเลิก (เรียกจาก UI) ----------------
    def fetch_item(self, db, v):
        cols = self._cols(db)
        where, params = self.key_where(v.item, cols)
        rows = db.query(f"SELECT {self.select_cols(cols)} FROM {ITEM_TABLE} WHERE {where}", params)
        return rows[0] if rows else None

    def recheck(self, v):
        """คืน (ยังมีรายการนี้อยู่ไหม, Violation ใหม่ หรือ None ถ้าผ่านแล้ว)"""
        with self.new_db() as db:
            item = self.fetch_item(db, v)
            if item is None:
                return False, None
            return True, self.evaluate(db, item, self.rules() or [p.rule for p in v.problems])

    def apply_fix_qty(self, v, new_qty):
        n = to_num(new_qty)
        if n <= 0:
            raise ValueError("จำนวนต้องมากกว่า 0 (ถ้าไม่จ่ายยานี้ ให้กด \"ยกเลิกรายการยานี้\")")
        with self.new_db() as db:
            cols = self._cols(db)
            where, params = self.key_where(v.item, cols)
            sets, sp = ["qty = %s"], [n]
            if "sum_price" in cols and "unitprice" in cols:
                sets.append("sum_price = unitprice * %s")
                sp.append(n)
            db.execute(f"UPDATE {ITEM_TABLE} SET {', '.join(sets)} WHERE {where}", sp + params)
        return self.recheck(v)

    def apply_cancel(self, v):
        with self.new_db() as db:
            cols = self._cols(db)
            where, params = self.key_where(v.item, cols)
            return db.execute(f"DELETE FROM {ITEM_TABLE} WHERE {where}", params)

    # ---------------- ทดสอบกฎกับข้อมูลย้อนหลัง ----------------
    def scan_recent(self, rule, days=30):
        """ตรวจการจ่ายยาของกฎนี้ย้อนหลัง N วัน (ไม่เด้ง ไม่แก้ข้อมูล) คืน (จำนวนรายการ, [Violation])"""
        with self.new_db() as db:
            cols = self._cols(db)
            today = self.db_today(db)
            ph, codes = in_clause(rule["icodes"])
            items = db.query(f"SELECT {self.select_cols(cols)} FROM {ITEM_TABLE} WHERE icode IN ({ph}) "
                             f"AND vstdate >= %s AND qty > 0 ORDER BY vstdate DESC LIMIT 500",
                             codes + [(today - datetime.timedelta(days=days)).isoformat()])
            out = [v for v in (self.evaluate(db, it, [rule]) for it in items) if v]
            return len(items), out
