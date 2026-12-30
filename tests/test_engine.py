# เทสต์ตัวตรวจยาซ้ำด้วย sqlite จำลองตาราง HOSxP
# รัน: .venv\Scripts\python.exe -m unittest discover -s tests -v

import datetime
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("TRICKER_DATA_DIR", tempfile.mkdtemp(prefix="tricker-test-"))

import config  # noqa: E402
from checker import DrugChecker, State, thai_date  # noqa: E402
from db import Database, to_text  # noqa: E402

TODAY = datetime.date.today()


def d(days_ago):
    return (TODAY - datetime.timedelta(days=days_ago)).isoformat()


PLAI = {"id": "plai", "name": "ครีมไพล", "icodes": ["1600001", "1600002"], "all_pttypes": True,
        "interval_days": 30, "max_qty": 1, "units": "หลอด"}
UC_ONLY = {"id": "uc", "name": "ยา X เฉพาะบัตรทอง", "icodes": ["1700001"], "all_pttypes": False,
           "pttypes": ["10", "11"], "interval_days": 15, "max_qty": 0, "units": "เม็ด"}


class Base(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        fd, self.state_path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        os.remove(self.state_path)
        db = self.db = Database({"type": "sqlite", "database": self.path}).connect()
        db.execute("CREATE TABLE opitemrece (hos_guid TEXT PRIMARY KEY, vn TEXT, an TEXT, hn TEXT, icode TEXT, "
                   "qty REAL, unitprice REAL, sum_price REAL, vstdate TEXT, vsttime TEXT, pttype TEXT, staff TEXT, "
                   "last_modified TEXT)")
        db.execute("CREATE TABLE ovst (vn TEXT PRIMARY KEY, hn TEXT, pttype TEXT)")
        db.execute("CREATE TABLE patient (hn TEXT PRIMARY KEY, pname TEXT, fname TEXT, lname TEXT)")
        db.execute("CREATE TABLE drugitems (icode TEXT PRIMARY KEY, name TEXT, strength TEXT, units TEXT)")
        db.execute("CREATE TABLE pttype (pttype TEXT PRIMARY KEY, name TEXT)")
        db.execute("CREATE TABLE onlineuser (kskloginname TEXT, servername TEXT)")
        db.execute("INSERT INTO onlineuser VALUES ('doc1', 'PC-TEST')")   # doc1 login เครื่องนี้
        patcher = mock.patch("socket.gethostname", return_value="PC-TEST")
        patcher.start()
        self.addCleanup(patcher.stop)
        db.execute("INSERT INTO patient VALUES ('000123', 'นาย', 'สมชาย', 'ใจดี')")
        db.execute("INSERT INTO drugitems VALUES ('1600001', 'ครีมไพล', '25 g', 'หลอด')")
        db.execute("INSERT INTO pttype VALUES ('10', 'บัตรทอง'), ('20', 'ข้าราชการ')")
        self.n = 0
        self.seen = []
        self.clock = datetime.datetime.combine(TODAY, datetime.time(8, 0))   # นาฬิกาจำลองของฐานข้อมูล

    def tearDown(self):
        self.db.close()
        for p in (self.path, self.state_path):
            try:
                os.remove(p)
            except OSError:
                pass

    def tick(self, seconds=1):
        self.clock += datetime.timedelta(seconds=seconds)
        return self.clock

    def stamp(self, days_ago=0):
        return (self.tick() - datetime.timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")

    def give(self, icode="1600001", days_ago=0, qty=1, hn="000123", vn=None, pttype="10", staff="doc1"):
        self.n += 1
        vn = vn or f"vn{days_ago}"
        guid = f"g{self.n}"
        self.db.execute("INSERT INTO opitemrece VALUES (%s,%s,NULL,%s,%s,%s,50,%s,%s,'10:00:00',%s,%s,%s)",
                        (guid, vn, hn, icode, qty, 50 * qty, d(days_ago), pttype, staff, self.stamp(days_ago)))
        return guid

    def set_qty(self, guid, qty):
        """หมอแก้จำนวนใน HOSxP (last_modified เปลี่ยน)"""
        self.db.execute("UPDATE opitemrece SET qty = %s, last_modified = %s WHERE hos_guid = %s",
                        (qty, self.stamp(), guid))

    def checker(self, *rules, **kw):
        cfg = config.normalize({"db": {"database": self.path}, "rules": list(rules or [PLAI]), **kw})
        cfg["db"]["type"] = "sqlite"
        c = DrugChecker(cfg, State(self.state_path), on_violation=self.seen.append)
        c.db_now = lambda db: self.tick()
        return c

    def started(self, *rules, **kw):
        c = self.checker(*rules, **kw)
        self.assertEqual(c.poll_once(), [])   # รอบแรก: จำรายการที่มีอยู่ ไม่ย้อนเตือน
        return c


class IntervalTests(Base):
    def test_repeat_within_interval_is_caught(self):
        self.give(days_ago=10)
        c = self.started()
        self.give(days_ago=0)
        found = c.poll_once()
        self.assertEqual(len(found), 1)
        v = found[0]
        self.assertEqual([p.kind for p in v.problems], ["interval"])
        msg = v.problems[0].message
        self.assertIn(thai_date(d(10)), msg)
        self.assertIn("10 วันก่อน", msg)
        self.assertIn(thai_date(d(-20)), msg)       # จ่ายได้อีกครั้ง 30 วันหลังครั้งก่อน
        self.assertEqual(v.patient, "นายสมชาย ใจดี")
        self.assertEqual(v.drug, "ครีมไพล 25 g หลอด")
        self.assertEqual(v.pttype_name, "บัตรทอง")
        self.assertEqual(c.poll_once(), [])          # ไม่เตือนซ้ำ

    def test_after_interval_is_ok(self):
        self.give(days_ago=30)                       # ครบ 30 วันพอดี → จ่ายได้
        self.give(days_ago=45)
        c = self.started()
        self.give(days_ago=0)
        self.assertEqual(c.poll_once(), [])

    def test_other_code_of_same_drug_counts(self):
        self.give(icode="1600002", days_ago=5)
        c = self.started()
        self.give(icode="1600001")
        self.assertEqual(len(c.poll_once()), 1)

    def test_other_patient_and_same_visit_do_not_count(self):
        self.give(days_ago=3, hn="999")
        c = self.started()
        self.give(vn="v-today")
        self.assertEqual(c.poll_once(), [])
        self.give(vn="v-today", qty=1, icode="1600002")   # visit เดียวกัน → ไม่ใช่จ่ายซ้ำช่วงเวลา แต่เกินจำนวน
        found = c.poll_once()
        self.assertEqual([p.kind for p in found[0].problems], ["qty"])

    def test_pttype_scope(self):
        self.give(icode="1700001", days_ago=5, pttype="10")
        c = self.started(UC_ONLY)
        self.give(icode="1700001", pttype="20", vn="a")   # สิทธิ visit นี้ไม่อยู่ในกฎ → ไม่ตรวจ
        self.assertEqual(c.poll_once(), [])
        self.give(icode="1700001", pttype="11", vn="b")   # สิทธิในกฎ
        self.assertEqual(len(c.poll_once()), 1)

    def test_pttype_except_mode(self):
        """ทุกสิทธิ ยกเว้น 20 และ A7"""
        rule = dict(UC_ONLY, pttype_mode="except", pttypes=["20", "A7"])
        self.give(icode="1700001", days_ago=5, pttype="20")
        c = self.started(rule)
        self.give(icode="1700001", pttype="20", vn="a")    # สิทธิที่ยกเว้น → ไม่ตรวจ
        self.give(icode="1700001", pttype="A7", vn="b")
        self.assertEqual(c.poll_once(), [])
        self.give(icode="1700001", pttype="99", vn="c")    # สิทธิอื่น → ตรวจ (ครั้งก่อนสิทธิ 20 ก็นับ)
        self.assertEqual([p.kind for v in c.poll_once() for p in v.problems], ["interval"])

    def test_pttype_mode_normalize(self):
        n = config.normalize_rule
        self.assertEqual(n({"all_pttypes": False, "pttypes": ["10"]})["pttype_mode"], "only")   # รูปแบบเดิม
        self.assertEqual(n({"all_pttypes": True})["pttype_mode"], "all")
        self.assertEqual(n({"pttype_mode": "except", "pttypes": []})["pttype_mode"], "all")    # ไม่ยกเว้นสักสิทธิ
        r = n({"pttype_mode": "except", "pttypes": ["20"]})
        self.assertEqual((r["pttype_mode"], r["all_pttypes"], r["pttypes"]), ("except", False, ["20"]))
        self.assertEqual(n({"pttype_mode": "all", "pttypes": ["20"]})["pttypes"], [])

    def test_previous_visit_any_pttype_counts(self):
        self.give(icode="1700001", days_ago=5, pttype="20")  # ครั้งก่อนจ่ายสิทธิอื่น ก็นับ
        c = self.started(UC_ONLY)
        self.give(icode="1700001", pttype="10")
        self.assertEqual(len(c.poll_once()), 1)

    def test_pttype_from_item_then_ovst(self):
        self.give(icode="1700001", days_ago=5, pttype="20")
        self.db.execute("INSERT INTO ovst VALUES ('vx', '000123', '10'), ('vy', '000123', '10')")
        c = self.started(UC_ONLY)
        self.give(icode="1700001", pttype="20", vn="vy")   # ใช้ opitemrece.pttype = 20 ก่อน → ไม่ตรวจ
        self.assertEqual(c.poll_once(), [])
        self.give(icode="1700001", pttype="", vn="vx")     # ว่าง → ใช้ ovst.pttype = 10
        found = c.poll_once()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].item["pttype"], "10")


class QtyTests(Base):
    def test_over_max_qty(self):
        c = self.started()
        self.give(qty=2)
        v = c.poll_once()[0]
        self.assertEqual([p.kind for p in v.problems], ["qty"])
        self.assertIn("2 หลอด", v.problems[0].message)
        self.assertTrue(v.can_fix_qty)
        self.assertEqual(v.suggest_qty, 1)

    def test_under_min_qty(self):
        gel = {"id": "gel", "name": "เจล", "icodes": ["1800001"], "interval_days": 0, "min_qty": 2, "max_qty": 4,
               "units": "หลอด"}
        c = self.started(gel)
        self.give(icode="1800001", qty=1, vn="a")
        v = c.poll_once()[0]
        self.assertEqual([p.kind for p in v.problems], ["qty"])
        self.assertIn("น้อยกว่ากำหนด", v.problems[0].message)
        self.assertEqual(v.suggest_qty, 2)
        self.give(icode="1800001", qty=3, vn="b")          # อยู่ในช่วง 2–4 → ผ่าน
        self.give(icode="1800001", qty=5, vn="c")          # เกิน 4
        found = c.poll_once()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].suggest_qty, 4)
        exists, nv = c.apply_fix_qty(v, 2)
        self.assertIsNone(nv)

    def test_min_only_rule_and_decrease_rechecked(self):
        r = {"id": "m", "name": "ยา M", "icodes": ["1800002"], "interval_days": 0, "min_qty": 10, "units": "เม็ด"}
        self.assertEqual(len(self.checker(r).rules()), 1)
        c = self.started(r)
        g = self.give(icode="1800002", qty=10)
        self.assertEqual(c.poll_once(), [])
        self.set_qty(g, 5)
        found = c.poll_once()
        self.assertEqual(found[0].suggest_qty, 10)

    def test_qty_increased_later_is_rechecked(self):
        c = self.started()
        g = self.give(qty=1)
        self.assertEqual(c.poll_once(), [])
        self.set_qty(g, 3)
        found = c.poll_once()
        self.assertEqual([p.kind for p in found[0].problems], ["qty"])

    def test_fix_qty_updates_price(self):
        c = self.started()
        g = self.give(qty=2)
        v = c.poll_once()[0]
        exists, nv = c.apply_fix_qty(v, 1)
        self.assertTrue(exists)
        self.assertIsNone(nv)
        row = self.db.query("SELECT qty, sum_price FROM opitemrece WHERE hos_guid = %s", (g,))[0]
        self.assertEqual((row["qty"], row["sum_price"]), (1, 50))
        with self.assertRaises(ValueError):
            c.apply_fix_qty(v, 0)

    def test_fix_qty_does_not_clear_interval_problem(self):
        self.give(days_ago=3)
        c = self.started()
        self.give(qty=2)
        v = c.poll_once()[0]
        self.assertEqual(sorted(p.kind for p in v.problems), ["interval", "qty"])
        exists, nv = c.apply_fix_qty(v, 1)
        self.assertEqual([p.kind for p in nv.problems], ["interval"])

    def test_cancel_deletes_only_that_line(self):
        self.give(days_ago=3)
        c = self.started()
        g = self.give()
        v = c.poll_once()[0]
        c.apply_cancel(v)
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM opitemrece WHERE hos_guid = %s", (g,)), 0)
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM opitemrece"), 1)
        self.assertEqual(c.recheck(v), (False, None))


class PollingTests(Base):
    def test_state_survives_restart(self):
        c = self.started()
        self.give(qty=2, vn="a")
        self.assertEqual(len(c.poll_once()), 1)
        c2 = self.checker()
        self.assertEqual(c2.poll_once(), [])
        self.give(qty=2, vn="b")
        self.assertEqual(len(c2.poll_once()), 1)

    def test_new_drug_rule_does_not_alert_old_rows(self):
        self.give(icode="1700001", pttype="10", vn="x", days_ago=1)
        self.give(icode="1700001", pttype="10", vn="y")
        c = self.started()
        c.reload(dict(c.cfg, rules=config.normalize({"rules": [PLAI, UC_ONLY]})["rules"]))
        self.assertEqual(c.poll_once(), [])
        self.give(icode="1700001", pttype="10", vn="z")
        self.assertEqual(len(c.poll_once()), 1)

    def test_popup_only_where_dispenser_is_logged_in(self):
        self.db.execute("DELETE FROM onlineuser")
        self.db.execute("INSERT INTO onlineuser VALUES ('Doc1', 'PC-TEST'), ('nurse2', 'PC-OPD2')")
        c = self.started()
        self.assertEqual(c.login_users(c.get_db()), {"Doc1"})
        self.give(qty=5, staff="nurse2", vn="a")        # คนจ่ายไม่ได้ login เครื่องนี้
        self.assertEqual(c.poll_once(), [])
        self.give(qty=5, staff="Doc1", vn="b")
        self.assertEqual(len(c.poll_once()), 1)
        self.db.execute("UPDATE onlineuser SET kskloginname = 'doc9' WHERE servername = 'PC-TEST'")
        self.give(qty=5, staff="Doc1", vn="c")          # ยังไม่ครบ 10 วินาที → ใช้คน login เดิม
        self.assertEqual(len(c.poll_once()), 1)
        with mock.patch("time.monotonic", return_value=time.monotonic() + 11):
            self.give(qty=5, staff="doc1", vn="d")      # ครบ 10 วินาที → เห็นว่าเปลี่ยนเป็น doc9 แล้ว
            self.assertEqual(c.poll_once(), [])
            self.assertEqual(c.login, {"doc9"})
            self.give(qty=5, staff="doc9", vn="e")
            self.assertEqual(len(c.poll_once()), 1)
        self.db.execute("DELETE FROM onlineuser")       # ไม่มีใคร login → ไม่เด้ง
        c.current_login(c.get_db(), force=True)
        self.give(qty=5, staff="doc9", vn="f")
        self.assertEqual(c.poll_once(), [])

    def test_query_only_today_and_logged_in_staff(self):
        c = self.started()
        self.give(qty=5, staff="nurse2", vn="a")          # คนอื่นจ่าย → ไม่ดึงมาเลย
        self.give(qty=5, days_ago=1, vn="b")             # เมื่อวาน → ไม่ดึง
        self.assertEqual(c.poll_once(), [])
        self.give(qty=5, vn="c")                         # วันนี้ + doc1 ที่ login เครื่องนี้ → ตรวจ
        self.assertEqual(len(c.poll_once()), 1)

    def test_new_login_does_not_alert_old_rows(self):
        c = self.started()
        self.give(qty=5, staff="nurse2", vn="a")          # nurse2 คีย์ที่เครื่องอื่น 2 นาทีก่อนมาเครื่องนี้
        self.tick(120)
        self.db.execute("UPDATE onlineuser SET kskloginname = 'nurse2'")
        c.current_login(c.get_db(), force=True)          # เจอ nurse2 ครั้งแรก → บันทึกเวลาเริ่มใช้เครื่องนี้
        self.assertIn("nurse2", c.login_since)
        self.assertEqual(c.poll_once(), [])               # vn a แก้ก่อนเวลาเริ่ม → ไม่เกี่ยวกับเครื่องนี้
        self.give(qty=5, staff="nurse2", vn="b")
        self.assertEqual(len(c.poll_once()), 1)

    def test_login_time_kept_for_same_user_and_reset_on_change(self):
        c = self.started()
        t1 = c.login_since["doc1"]
        self.tick(30)
        c.current_login(c.get_db(), force=True)
        self.assertEqual(c.login_since["doc1"], t1)       # คนเดิม → เวลาเดิม
        c2 = self.checker()                               # เปิดโปรแกรมใหม่ คนเดิมยัง login
        c2.poll_once()
        self.assertEqual(c2.login_since["doc1"], t1)
        self.db.execute("UPDATE onlineuser SET kskloginname = 'nurse2'")
        c2.current_login(c2.get_db(), force=True)
        self.db.execute("UPDATE onlineuser SET kskloginname = 'doc1'")
        self.tick(5)
        c2.current_login(c2.get_db(), force=True)
        self.assertGreater(c2.login_since["doc1"], t1)    # เปลี่ยนคนแล้วกลับมา → เริ่มนับใหม่

    def test_resave_alerts_again_every_time_last_modified_changes(self):
        c = self.started()
        g = self.give(qty=2, vn="a")
        self.assertEqual(len(c.poll_once()), 1)
        self.assertEqual(c.poll_once(), [])                # ไม่มีการบันทึกใหม่ (last_modified เท่าเดิม) → ไม่ตรวจซ้ำ
        self.set_qty(g, 2)                                 # กดบันทึกซ้ำ จำนวนเท่าเดิม แต่ last_modified เปลี่ยน → ตรวจใหม่
        self.assertEqual(len(c.poll_once()), 1)
        self.db.execute("DELETE FROM opitemrece WHERE hos_guid = %s", (g,))
        self.give(qty=2, vn="a")                           # HOSxP ลบแล้วเขียนแถวใหม่ → ตรวจใหม่
        self.assertEqual(len(c.poll_once()), 1)

    def test_overlap_reread_not_rechecked(self):
        c = self.started()
        self.give(qty=2, vn="a")
        self.assertEqual(len(c.poll_once()), 1)
        for _ in range(5):                                  # รอบถัดๆ ไปยังอ่านแถวเดิมในช่วงทับซ้อน 15 วินาที
            self.assertEqual(c.poll_once(), [])

    def test_only_recently_modified_rows(self):
        g = self.give(qty=5, vn="old")                     # บันทึกไว้ก่อนเปิดโปรแกรม
        self.tick(120)
        c = self.started()
        self.assertEqual(c.poll_once(), [])
        self.set_qty(g, 6)                                 # หมอเปิดมาแก้ทีหลัง → last_modified ใหม่ → ตรวจ
        self.assertEqual(len(c.poll_once()), 1)

    def test_restart_shortly_after_catches_missed_rows(self):
        c = self.started()
        self.give(qty=2, vn="a")
        self.assertEqual(len(c.poll_once()), 1)
        self.give(qty=2, vn="b")                           # บันทึกตอนโปรแกรมปิดอยู่
        self.tick(120)
        c2 = self.checker()
        found = c2.poll_once()
        self.assertEqual([to_text(v.item["vn"]) for v in found], ["b"])

    def test_latest_vn_checks_every_watched_drug_in_visit(self):
        c = self.started()
        self.give(icode="9999999", qty=1, vn="v1")          # ยาอื่นที่ไม่ได้ตั้งไว้ → ไม่ตรวจ
        self.give(icode="1600001", qty=3, vn="v1")          # ยาในเงื่อนไข ใน vn เดียวกัน → ตรวจ
        found = c.poll_once()
        self.assertEqual([(to_text(v.item["vn"]), to_text(v.item["icode"])) for v in found], [("v1", "1600001")])
        self.assertEqual(c.poll_once(), [])                 # ไม่มีอะไรเปลี่ยน → ไม่ตรวจซ้ำ
        self.give(icode="9999998", qty=1, vn="v1")          # กดบันทึก visit เพิ่มยาอื่น → ตรวจยาในเงื่อนไขของ visit ใหม่
        self.assertEqual([to_text(v.item["icode"]) for v in c.poll_once()], ["1600001"])

    def test_disabled_or_unrelated_drug(self):
        c = self.started(dict(PLAI, enabled=False))
        self.give(qty=9)
        self.assertEqual(c.poll_once(), [])
        c2 = self.started()
        self.give(icode="9999999", qty=9, vn="other")
        self.assertEqual(c2.poll_once(), [])

    def test_late_commit_with_old_last_modified_still_checked(self):
        """HOSxP ใส่ last_modified จากเครื่องลูก (นาฬิกาช้า / ใส่เวลาตอนแก้หน้าจอ แล้วกดบันทึกทีหลัง)
        แถวเข้าฐานหลังรอบก่อนไปนานแล้ว แต่เวลาเก่ากว่า → เดิมหลุด ตอนนี้ต้องเจอ"""
        self.give(days_ago=138, vn="old")
        c = self.started(dict(PLAI, interval_days=365, max_qty=1))
        self.tick(120)
        c.poll_once()
        g = self.give(qty=1, vn="today")                    # จำนวนผ่าน แต่ผิดแค่จำนวนวัน
        self.db.execute("UPDATE opitemrece SET last_modified = %s WHERE hos_guid = %s",
                        ((self.clock - datetime.timedelta(seconds=90)).strftime("%Y-%m-%d %H:%M:%S"), g))
        found = c.poll_once()
        self.assertEqual([p.kind for p in found[0].problems], ["interval"])
        self.assertEqual(c.poll_once(), [])                 # ไม่มีอะไรเปลี่ยน → ไม่เด้งซ้ำ

    def test_resave_with_same_last_modified_and_qty_but_row_count_change(self):
        c = self.started()
        self.give(qty=2, vn="a")
        self.assertEqual(len(c.poll_once()), 1)
        self.give(icode="9999999", qty=1, vn="a")           # เพิ่มยาอื่นใน visit → visit เปลี่ยน → ตรวจใหม่
        self.assertEqual(len(c.poll_once()), 1)

    def test_restart_does_not_realert_unchanged_visits(self):
        c = self.started()
        self.give(qty=2, vn="a")
        self.assertEqual(len(c.poll_once()), 1)
        c2 = self.checker()                                  # เปิดโปรแกรมใหม่ (state เดิม)
        self.assertEqual(c2.poll_once(), [])

    def test_first_save_with_old_last_modified_still_checked(self):
        """เปิดหน้าจอค้างไว้ 20 นาทีแล้วค่อยกดบันทึก (last_modified เก่า) → visit ใหม่ต้องตรวจ"""
        c = self.started()
        g = self.give(qty=5, vn="slow")
        self.db.execute("UPDATE opitemrece SET last_modified = %s WHERE hos_guid = %s",
                        ((self.clock - datetime.timedelta(minutes=20)).strftime("%Y-%m-%d %H:%M:%S"), g))
        self.assertEqual([p.kind for v in c.poll_once() for p in v.problems], ["qty"])

    def test_restart_after_long_close_does_not_alert_backlog(self):
        self.started()
        self.tick(30 * 60)
        self.give(qty=5, vn="while_closed")                 # บันทึกตอนโปรแกรมปิดอยู่ (ปิดไป 40 นาที)
        self.tick(10 * 60)
        c2 = self.checker()
        self.assertEqual(c2.poll_once(), [])
        self.give(qty=5, vn="after")
        self.assertEqual(len(c2.poll_once()), 1)

    def test_reemit_updates_open_popup(self):
        c = self.started()
        self.give(qty=2)
        v = c.poll_once()[0]
        c._emit(v)                                          # ส่งซ้ำได้ (หน้า popup แทนที่ด้วยข้อมูลล่าสุด)
        self.assertEqual(len(self.seen), 2)

    def test_scan_recent(self):
        self.give(days_ago=20, vn="a")
        self.give(days_ago=10, vn="b")      # ซ้ำกับ a
        self.give(days_ago=2, vn="c", qty=3)  # ซ้ำกับ b + เกินจำนวน
        c = self.checker()
        n, found = c.scan_recent(config.normalize_rule(PLAI), 30)
        self.assertEqual(n, 3)
        self.assertEqual(sorted(to_text(v.item["vn"]) for v in found), ["b", "c"])

    def test_missing_table_is_reported(self):
        self.db.execute("DROP TABLE opitemrece")
        with self.assertRaises(Exception) as cm:
            self.checker().poll_once()
        self.assertIn("opitemrece", str(cm.exception))


class ConfigTests(unittest.TestCase):
    def test_roundtrip_hides_password(self):
        cfg = config.normalize({"db": {"password": "secret"}, "rules": [PLAI]})
        stored = config.to_storable(cfg)
        self.assertNotIn("secret", str(stored))
        back = config.normalize(stored)
        self.assertEqual(back["db"]["password"], "secret")
        self.assertEqual(back["rules"][0]["icodes"], ["1600001", "1600002"])

    def test_rule_normalize(self):
        r = config.normalize_rule({"icodes": [" 1 ", "1", "2"], "interval_days": "x", "max_qty": "1.5"})
        self.assertEqual(r["icodes"], ["1", "2"])
        self.assertEqual(r["interval_days"], 30)
        self.assertEqual(r["max_qty"], 1.5)
        self.assertEqual(r["min_qty"], 0)



class RecheckAllConditionsTests(Base):
    def test_qty_change_rechecks_interval_too(self):
        """เคสจริง: เคยได้ 138 วันก่อน, ตั้ง 365 วัน + ไม่เกิน 1 → แก้จำนวนเป็น 3 ต้องเตือนครบ 2 ข้อ"""
        rule = dict(PLAI, interval_days=365, max_qty=1)
        self.give(days_ago=138, vn="old")
        c = self.started(rule)
        g = self.give(qty=1, vn="today")
        self.assertEqual([p.kind for p in c.poll_once()[0].problems], ["interval"])
        c.done(self.seen[-1])
        self.set_qty(g, 3)
        self.assertEqual(sorted(p.kind for p in c.poll_once()[0].problems), ["interval", "qty"])

    def test_rule_changed_then_resave_rechecks(self):
        """ตรวจแล้วตอนตั้ง 30 วัน (ไม่ผิด) → ผู้ดูแลแก้เป็น 365 วัน → บันทึก visit เดิมอีกครั้งต้องเตือน"""
        self.give(days_ago=138, vn="old")
        c = self.started(dict(PLAI, interval_days=30))
        g = self.give(qty=1, vn="today")
        self.assertEqual(c.poll_once(), [])
        c.reload(dict(c.cfg, rules=config.normalize({"rules": [dict(PLAI, interval_days=365)]})["rules"]))
        self.set_qty(g, 1)                                  # บันทึกซ้ำ จำนวนเท่าเดิม
        found = c.poll_once()
        self.assertEqual([p.kind for p in found[0].problems], ["interval"])
        self.assertIn("365 วัน", found[0].problems[0].message)
        self.assertEqual(c.poll_once(), [])                 # ไม่มีการบันทึกใหม่ → ไม่เด้งซ้ำ

SQLITE_RULE_TABLES = (
    "CREATE TABLE authenchart_tricker_drug_rule (rule_id INTEGER PRIMARY KEY AUTOINCREMENT, rule_name TEXT NOT NULL, "
    "enabled TEXT NOT NULL DEFAULT 'Y', all_pttypes TEXT NOT NULL DEFAULT 'Y', interval_days INTEGER NOT NULL DEFAULT 0, "
    "min_qty REAL NOT NULL DEFAULT 0, max_qty REAL NOT NULL DEFAULT 0, units TEXT, note TEXT, "
    "created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_by TEXT)",
    "CREATE TABLE authenchart_tricker_drug_rule_icode (rule_id INTEGER NOT NULL, icode TEXT NOT NULL, "
    "PRIMARY KEY (rule_id, icode))",
    "CREATE TABLE authenchart_tricker_drug_rule_pttype (rule_id INTEGER NOT NULL, pttype TEXT NOT NULL, "
    "PRIMARY KEY (rule_id, pttype))",
)


class RulesDbTests(Base):
    def make_tables(self):
        for sql in SQLITE_RULE_TABLES:
            self.db.execute(sql)

    def test_missing_tables_reported(self):
        import rules_db
        self.assertEqual(len(rules_db.missing_tables(self.db)), 3)
        self.make_tables()
        self.assertEqual(rules_db.missing_tables(self.db), [])

    def test_save_load_update_delete(self):
        import rules_db
        self.make_tables()
        rid = rules_db.save_rule(self.db, dict(UC_ONLY, id=""), "PC-TEST doc1")
        rid2 = rules_db.save_rule(self.db, dict(PLAI, id=""), "PC-TEST")
        rules = rules_db.load_rules(self.db)
        self.assertEqual([r["id"] for r in rules], [rid, rid2])
        r = rules[0]
        self.assertEqual((r["icodes"], r["pttypes"], r["all_pttypes"], r["interval_days"]),
                         (["1700001"], ["10", "11"], False, 15))
        self.assertEqual(r["updated_by"], "PC-TEST doc1")
        # แก้: เปลี่ยนรหัสยา/สิทธิ → แถวลูกถูกแทนที่ทั้งชุด
        rules_db.save_rule(self.db, dict(r, icodes=["1700002"], pttype_mode="all", max_qty=2))
        r = rules_db.load_rules(self.db)[0]
        self.assertEqual((r["id"], r["icodes"], r["pttypes"], r["max_qty"]), (rid, ["1700002"], [], 2))
        # ทุกสิทธิ ยกเว้น → all_pttypes = 'X' + สิทธิที่ยกเว้นในตารางลูก
        rules_db.save_rule(self.db, dict(r, pttype_mode="except", pttypes=["20", "A7"]))
        self.assertEqual(self.db.scalar("SELECT all_pttypes FROM authenchart_tricker_drug_rule WHERE rule_id = %s",
                                        (int(rid),)), "X")
        r = rules_db.load_rules(self.db)[0]
        self.assertEqual((r["pttype_mode"], r["pttypes"]), ("except", ["20", "A7"]))
        rules_db.set_enabled(self.db, rid, False)
        self.assertFalse(rules_db.load_rules(self.db)[0]["enabled"])
        rules_db.delete_rule(self.db, rid)
        self.assertEqual([r["id"] for r in rules_db.load_rules(self.db)], [rid2])
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM authenchart_tricker_drug_rule_icode WHERE rule_id = %s",
                                        (int(rid),)), 0)

    def test_import_replace(self):
        import rules_db
        self.make_tables()
        rules_db.save_rule(self.db, dict(UC_ONLY, id=""))
        rules_db.save_many(self.db, [PLAI, PLAI], replace=True)
        self.assertEqual([r["name"] for r in rules_db.load_rules(self.db)], ["ครีมไพล", "ครีมไพล"])

    def test_checker_uses_rules_from_database(self):
        import rules_db
        c = self.checker()                     # cfg มี PLAI แต่โหมดฐานข้อมูลต้องไม่ใช้
        c.rules_from_db = True
        c.sync_rules(c.get_db(), force=True)
        self.assertEqual(len(c.rules_missing), 3)
        self.assertEqual(c.rules(), [])
        self.make_tables()
        rules_db.save_rule(self.db, dict(PLAI, id=""))
        c.sync_rules(c.get_db())               # ยังไม่ครบ 10 วินาที → ใช้ของเดิม
        self.assertEqual(c.rules(), [])
        c.refresh_rules_soon()
        c.sync_rules(c.get_db())
        self.assertEqual(c.rules_missing, [])
        self.assertEqual([r["name"] for r in c.rules()], ["ครีมไพล"])
        self.assertEqual(c.poll_once(), [])
        self.give(qty=3)
        self.assertEqual(len(c.poll_once()), 1)

if __name__ == "__main__":
    unittest.main()
