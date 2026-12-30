# db.py
# ==============================================================
# ตัวเชื่อมฐานข้อมูล MySQL / MariaDB (pymysql)
# type = "sqlite" ใช้เฉพาะในเทสต์ (ผู้ใช้เลือกไม่ได้)
#
# คำสั่ง SQL ทั้งหมดใช้ placeholder แบบ %s
# ==============================================================

import datetime
import decimal


class DbError(Exception):
    pass


def to_text(value):
    """แปลงค่าจากฐานข้อมูลเป็นข้อความ (None → '') รองรับ TIS-620 ของ HOSxP รุ่นเก่า"""
    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        for enc in ("utf-8", "cp874"):
            try:
                return raw.decode(enc).strip()
            except UnicodeDecodeError:
                continue
        return raw.decode("latin-1").strip()
    if isinstance(value, datetime.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, datetime.timedelta):  # pymysql คืน TIME เป็น timedelta
        s = int(value.total_seconds())
        return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
    if isinstance(value, decimal.Decimal):
        return format(value.normalize(), "f") if value == value.to_integral() else format(value, "f")
    return str(value).strip()


def to_date(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    s = to_text(value)[:10]
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        return None


def to_num(value):
    try:
        return float(to_text(value) or 0)
    except ValueError:
        return 0.0


class Database:
    def __init__(self, dbcfg):
        self.cfg = dict(dbcfg or {})
        self.kind = self.cfg.get("type") or "mysql"
        self.conn = None

    def connect(self):
        c = self.cfg
        try:
            if self.kind == "sqlite":
                import sqlite3
                self.conn = sqlite3.connect(c.get("database") or ":memory:", isolation_level=None,
                                            check_same_thread=False)
            else:
                import pymysql
                self.conn = pymysql.connect(
                    host=c.get("host") or "127.0.0.1",
                    port=int(c.get("port") or 3306),
                    user=c.get("user") or "",
                    password=c.get("password") or "",
                    database=c.get("database") or None,
                    charset=c.get("charset") or "utf8mb4",
                    autocommit=True,
                    connect_timeout=5,
                    read_timeout=30,
                    write_timeout=30,
                )
        except Exception as e:  # noqa: BLE001
            raise DbError(f"เชื่อมต่อฐานข้อมูลไม่สำเร็จ: {e}") from e
        return self

    def close(self):
        try:
            if self.conn is not None:
                self.conn.close()
        except Exception:  # noqa: BLE001
            pass
        self.conn = None

    def __enter__(self):
        if self.conn is None:
            self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def _run(self, sql, params):
        if self.conn is None:
            self.connect()
        params = tuple(params or ())
        if self.kind == "sqlite":
            sql = sql.replace("%s", "?")
        cur = self.conn.cursor()
        try:
            if params or self.kind == "sqlite":
                cur.execute(sql, params)
            else:
                cur.execute(sql)
        except Exception as e:  # noqa: BLE001
            try:
                cur.close()
            except Exception:  # noqa: BLE001
                pass
            raise DbError(str(e)) from e
        return cur

    def query(self, sql, params=()):
        cur = self._run(sql, params)
        try:
            if cur.description is None:
                return []
            cols = [str(d[0]).lower() for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
        finally:
            cur.close()

    def scalar(self, sql, params=()):
        cur = self._run(sql, params)
        try:
            row = cur.fetchone()
            return row[0] if row else None
        finally:
            cur.close()

    def execute(self, sql, params=()):
        cur = self._run(sql, params)
        try:
            return cur.rowcount
        finally:
            cur.close()

    def insert(self, sql, params=()):
        """INSERT แล้วคืน id ที่ AUTO_INCREMENT สร้าง"""
        cur = self._run(sql, params)
        try:
            return cur.lastrowid
        finally:
            cur.close()

    def columns(self, table):
        """ชื่อคอลัมน์ทั้งหมดของตาราง (ตัวพิมพ์เล็ก) ว่าง = ไม่มีตารางนี้"""
        try:
            if self.kind == "sqlite":
                return {str(r["name"]).lower() for r in self.query(f"PRAGMA table_info({table})")}
            return {to_text(r["field"]).lower() for r in self.query(f"SHOW COLUMNS FROM `{table}`")}
        except DbError:
            return set()


def in_clause(values):
    """('%s, %s', [..]) สำหรับ IN (...)"""
    values = list(values)
    return ", ".join(["%s"] * len(values)), values
