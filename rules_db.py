# rules_db.py
# ==============================================================
# เก็บ "ยาที่ตรวจ" (เงื่อนไข) ในฐานข้อมูล HOSxP 3 ตาราง ทุกเครื่องใช้ชุดเดียวกัน
#   authenchart_tricker_drug_rule         1 แถว = 1 เงื่อนไข
#   authenchart_tricker_drug_rule_icode   รหัสยาของเงื่อนไข (หลายรหัส = นับรวมกัน)
#   authenchart_tricker_drug_rule_pttype  สิทธิ: all_pttypes = 'N' → ตรวจเฉพาะสิทธิเหล่านี้
#                                                 all_pttypes = 'X' → ตรวจทุกสิทธิ ยกเว้นสิทธิเหล่านี้
#                                                 all_pttypes = 'Y' → ทุกสิทธิ (ไม่ใช้ตารางนี้)
#
# ไม่ JOIN กับตาราง HOSxP (charset อาจไม่ตรงกัน) อ่านแยกแล้วเทียบในโปรแกรม
# ==============================================================

from config import normalize_rule
from db import DbError, to_num, to_text

TABLE_RULE = "authenchart_tricker_drug_rule"
TABLE_ICODE = "authenchart_tricker_drug_rule_icode"
TABLE_PTTYPE = "authenchart_tricker_drug_rule_pttype"
TABLES = (TABLE_RULE, TABLE_ICODE, TABLE_PTTYPE)

CREATE_SQL = """CREATE TABLE authenchart_tricker_drug_rule (
  rule_id        INT UNSIGNED NOT NULL AUTO_INCREMENT,
  rule_name      VARCHAR(255) NOT NULL,
  enabled        CHAR(1)      NOT NULL DEFAULT 'Y',
  all_pttypes    CHAR(1)      NOT NULL DEFAULT 'Y',
  interval_days  INT UNSIGNED NOT NULL DEFAULT 0,
  min_qty        DECIMAL(12,2) NOT NULL DEFAULT 0,
  max_qty        DECIMAL(12,2) NOT NULL DEFAULT 0,
  units          VARCHAR(50)  NULL,
  note           VARCHAR(255) NULL,
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  updated_by     VARCHAR(100) NULL,
  PRIMARY KEY (rule_id)
) ENGINE=InnoDB;

CREATE TABLE authenchart_tricker_drug_rule_icode (
  rule_id  INT UNSIGNED NOT NULL,
  icode    VARCHAR(7)   NOT NULL,
  PRIMARY KEY (rule_id, icode),
  KEY idx_icode (icode),
  CONSTRAINT fk_authenchart_tricker_icode_rule FOREIGN KEY (rule_id)
    REFERENCES authenchart_tricker_drug_rule (rule_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE authenchart_tricker_drug_rule_pttype (
  rule_id  INT UNSIGNED NOT NULL,
  pttype   CHAR(2)      NOT NULL,
  PRIMARY KEY (rule_id, pttype),
  CONSTRAINT fk_authenchart_tricker_pttype_rule FOREIGN KEY (rule_id)
    REFERENCES authenchart_tricker_drug_rule (rule_id) ON DELETE CASCADE
) ENGINE=InnoDB;
"""


def grant_sql(user="tricker", database="hos"):
    lines = [f"GRANT SELECT ON {database}.* TO '{user}'@'%';"]
    lines += [f"GRANT INSERT, UPDATE, DELETE ON {database}.{t} TO '{user}'@'%';" for t in TABLES]
    return "\n".join(lines)


def table_status(db):
    """{ชื่อตาราง: True/False} มีตารางนี้ในฐานข้อมูลหรือยัง"""
    return {t: bool(db.columns(t)) for t in TABLES}


def missing_tables(db):
    return [t for t, ok in table_status(db).items() if not ok]


def _yn(v):
    return "Y" if v else "N"


PTTYPE_DB = {"Y": "all", "N": "only", "X": "except"}   # ค่าในคอลัมน์ all_pttypes
MODE_DB = {v: k for k, v in PTTYPE_DB.items()}


def load_rules(db):
    """เงื่อนไขทั้งหมด (รูปแบบเดียวกับ config.normalize_rule, id = rule_id เป็นข้อความ)"""
    rows = db.query(f"SELECT rule_id, rule_name, enabled, all_pttypes, interval_days, min_qty, max_qty, "
                    f"units, note, updated_at, updated_by FROM {TABLE_RULE} ORDER BY rule_id")
    icodes, pttypes = {}, {}
    for r in db.query(f"SELECT rule_id, icode FROM {TABLE_ICODE} ORDER BY icode"):
        icodes.setdefault(to_text(r["rule_id"]), []).append(to_text(r["icode"]))
    for r in db.query(f"SELECT rule_id, pttype FROM {TABLE_PTTYPE} ORDER BY pttype"):
        pttypes.setdefault(to_text(r["rule_id"]), []).append(to_text(r["pttype"]))
    out = []
    for r in rows:
        rid = to_text(r["rule_id"])
        rule = normalize_rule({
            "id": rid,
            "name": to_text(r["rule_name"]),
            "enabled": to_text(r["enabled"]).upper() != "N",
            "pttype_mode": PTTYPE_DB.get(to_text(r["all_pttypes"]).strip().upper(), "all"),
            "interval_days": int(to_num(r["interval_days"])),
            "min_qty": to_num(r["min_qty"]),
            "max_qty": to_num(r["max_qty"]),
            "units": to_text(r["units"]),
            "note": to_text(r["note"]),
            "icodes": icodes.get(rid, []),
            "pttypes": pttypes.get(rid, []),
        })
        rule["updated_at"] = to_text(r["updated_at"])
        rule["updated_by"] = to_text(r["updated_by"])
        out.append(rule)
    return out


class _Tx:
    """BEGIN ... COMMIT (error → ROLLBACK) ให้เงื่อนไขกับรหัสยาเปลี่ยนพร้อมกัน"""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        self.db.execute("BEGIN" if self.db.kind == "sqlite" else "START TRANSACTION")
        return self.db

    def __exit__(self, exc_type, *exc):
        try:
            self.db.execute("ROLLBACK" if exc_type else "COMMIT")
        except DbError:
            if exc_type is None:
                raise
        return False


def _exists(db, rule_id):
    rid = to_text(rule_id)
    return rid.isdigit() and db.scalar(f"SELECT COUNT(*) FROM {TABLE_RULE} WHERE rule_id = %s", (int(rid),))


def _save(db, rule, by):
    r = normalize_rule(rule)
    vals = (r["name"], _yn(r["enabled"]), MODE_DB[r["pttype_mode"]], int(r["interval_days"]),
            r["min_qty"], r["max_qty"], r["units"] or None, r["note"] or None, by or None)
    if _exists(db, r["id"]):
        rid = int(r["id"])
        db.execute(f"UPDATE {TABLE_RULE} SET rule_name = %s, enabled = %s, all_pttypes = %s, interval_days = %s, "
                   f"min_qty = %s, max_qty = %s, units = %s, note = %s, updated_by = %s"
                   + (", updated_at = CURRENT_TIMESTAMP" if db.kind == "sqlite" else "")
                   + " WHERE rule_id = %s", vals + (rid,))
        db.execute(f"DELETE FROM {TABLE_ICODE} WHERE rule_id = %s", (rid,))
        db.execute(f"DELETE FROM {TABLE_PTTYPE} WHERE rule_id = %s", (rid,))
    else:
        rid = int(db.insert(f"INSERT INTO {TABLE_RULE} (rule_name, enabled, all_pttypes, interval_days, min_qty, "
                            f"max_qty, units, note, updated_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)", vals))
    for c in r["icodes"]:
        db.execute(f"INSERT INTO {TABLE_ICODE} (rule_id, icode) VALUES (%s, %s)", (rid, c))
    if r["pttype_mode"] != "all":
        for p in r["pttypes"]:
            db.execute(f"INSERT INTO {TABLE_PTTYPE} (rule_id, pttype) VALUES (%s, %s)", (rid, p))
    return str(rid)


def save_rule(db, rule, by=""):
    """เพิ่ม (id ยังไม่มีในตาราง) หรือแก้เงื่อนไข คืน rule_id (ข้อความ)"""
    with _Tx(db):
        return _save(db, rule, by)


def save_many(db, rules, by="", replace=False):
    """นำเข้าหลายรายการ replace=True → ลบของเดิมทั้งหมดก่อน (รายการที่นำเข้าเป็นของใหม่เสมอ)"""
    with _Tx(db):
        if replace:
            for t in (TABLE_ICODE, TABLE_PTTYPE, TABLE_RULE):
                db.execute(f"DELETE FROM {t}")
        return [_save(db, dict(r, id=""), by) for r in rules]


def set_enabled(db, rule_id, enabled, by=""):
    db.execute(f"UPDATE {TABLE_RULE} SET enabled = %s, updated_by = %s"
               + (", updated_at = CURRENT_TIMESTAMP" if db.kind == "sqlite" else "")
               + " WHERE rule_id = %s", (_yn(enabled), by or None, int(rule_id)))


def delete_rule(db, rule_id):
    with _Tx(db):  # ลบลูกเองด้วย เผื่อฐานที่ FK ไม่ทำงาน
        rid = int(rule_id)
        db.execute(f"DELETE FROM {TABLE_ICODE} WHERE rule_id = %s", (rid,))
        db.execute(f"DELETE FROM {TABLE_PTTYPE} WHERE rule_id = %s", (rid,))
        db.execute(f"DELETE FROM {TABLE_RULE} WHERE rule_id = %s", (rid,))
