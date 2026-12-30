# history.py — บันทึกประวัติการแจ้งเตือนและสิ่งที่ผู้ใช้เลือก (เปิดด้วย Excel ได้)

import csv
import datetime
import logging
import os
import socket

from app_paths import HISTORY_FILE, ensure_data_dir
from db import to_text

HEADER = ["เวลา", "เครื่อง", "ผู้ใช้ Windows", "ผู้บันทึก (HOSxP)", "HN", "VN", "ผู้ป่วย", "สิทธิ", "ยา", "จำนวน",
          "ผิดเงื่อนไข", "การกระทำ", "เหตุผล/รายละเอียด"]


def add(v, action, detail=""):
    it = v.item
    try:
        ensure_data_dir()
        new = not os.path.exists(HISTORY_FILE)
        with open(HISTORY_FILE, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(HEADER)
            w.writerow([
                datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                socket.gethostname(),
                os.environ.get("USERNAME", ""),
                to_text(it.get("staff")),
                to_text(it.get("hn")),
                to_text(it.get("vn")),
                v.patient,
                f"{to_text(it.get('pttype'))} {v.pttype_name}".strip(),
                f"{to_text(it.get('icode'))} {v.drug}".strip(),
                to_text(it.get("qty")),
                " | ".join(p.message.replace("\n", " ") for p in v.problems),
                action,
                detail,
            ])
    except OSError as e:
        logging.getLogger("tricker").warning("บันทึกประวัติไม่สำเร็จ: %s", e)
