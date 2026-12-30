# AuthenTricker — ตรวจการจ่ายยาซ้ำ (HOSxP, Windows)

โปรแกรมทำงานเบื้องหลังที่ System Tray คอยดูการสั่งยาใน HOSxP (ตาราง `opitemrece`) ทุกไม่กี่วินาที
ทุกไม่กี่วินาทีดึงรายการทั้งหมดของวันนี้ที่คน login HOSxP เครื่องนี้เป็นคนบันทึก
```sql
SELECT vn,hn,icode,qty,vstdate,vsttime,staff,pttype,last_modified FROM opitemrece
WHERE vstdate = CURDATE() AND staff IN (kskloginname ที่ login เครื่องนี้) ORDER BY last_modified DESC
```
เอา `last_modified` ล่าสุดมาหาว่า **vn ไหนคือ vn ที่ user คนนี้เพิ่งแก้** (ใหม่กว่ารอบก่อน) แล้วไล่ icode ทุกตัวของ vn นั้น
ตัวไหนอยู่ในยาที่ตั้งไว้ จะตรวจตามเงื่อนไข
**จำภาพรวมของแต่ละ visit** (จำนวนแถวยา, จำนวนยารวม, last_modified ล่าสุด) แล้วเทียบกับรอบก่อนทุกวินาที visit ไหนเปลี่ยน (เพิ่ม/ลบ/แก้ยา หรือกดบันทึกใหม่) ตรวจยาในเงื่อนไขทุกตัวของ visit นั้นครบทุกเงื่อนไข (จำนวน + จ่ายซ้ำในช่วงวัน + สิทธิ)
ไม่ใช้ last_modified ตัดสินว่าแถวไหนใหม่ เพราะ HOSxP ฝั่งเครื่องลูกเป็นคนใส่เวลานี้ (นาฬิกาเครื่องช้า หรือใส่ตอนแก้หน้าจอแล้วกดบันทึกทีหลัง) แถวที่เวลาเก่ากว่ารอบก่อนจะไม่หลุด ถ้า popup ของ visit นั้นเปิดอยู่ จะอัปเดตเป็นข้อมูลล่าสุดในหน้าต่างเดิม

**เวลาเริ่มใช้เครื่องนี้**: เจอ `kskloginname` บนเครื่องนี้ครั้งแรกเมื่อไร จะบันทึกเวลานั้นไว้ (เวลาของฐานข้อมูล)
รายการที่ `last_modified` ก่อนเวลานั้น (เช่นคีย์จากเครื่องอื่นก่อนมาเครื่องนี้) จะไม่เด้งที่เครื่องนี้
ถ้าตรวจทุก 10 วินาทีแล้วเจอคน login เปลี่ยน จะเริ่มนับเวลาใหม่ คนเดิมยัง login อยู่ (รวมถึงเปิดโปรแกรมใหม่) ใช้เวลาเดิม ดูเวลาได้ที่หน้า **ทั่วไป**

1. **สิทธิ** (`opitemrece.pttype` ถ้าว่างใช้ `ovst.pttype`) อยู่ในเงื่อนไขไหม (ตั้งได้ 2 แบบ: ทุกสิทธิ โดยยกเว้นบางสิทธิได้ / เฉพาะบางสิทธิ)
2. **qty** (รวมทุกบรรทัดของยานี้ใน visit) น้อยกว่าขั้นต่ำ หรือเกินขั้นสูงไหม
3. เอา **hn + icode + vstdate** ไปหาว่าเคยจ่ายภายในกี่วันที่กำหนดไหม (ไม่นับ visit เดียวกัน ครั้งก่อนจ่ายด้วยสิทธิอะไรก็นับ)

ถ้าผิดเงื่อนไข จะเด้ง popup บอกชื่อผู้ป่วย สิทธิ ยา วันที่เคยได้รับครั้งก่อน วันที่จ่ายได้อีกครั้ง และจำนวนที่ควรแก้
โปรแกรมนี้**แจ้งเตือนอย่างเดียว ไม่แก้ข้อมูลในฐานข้อมูล** ผู้ใช้ต้องไปแก้ในโปรแกรม HOSxP เอง
popup มีปุ่ม **รับทราบ** และ **ปิด** ยาหลายตัวใน visit เดียวกัน (vn เดียวกัน) ที่ผิดเงื่อนไขรวมอยู่ใน popup เดียว
เหตุผลแสดงตัวใหญ่: **จ่ายเกินจำนวนสูงสุด**, **จ่ายน้อยกว่าขั้นต่ำ**, **จ่ายซ้ำไม่ถึง N วัน** ผู้ป่วยคนอื่นจะต่อคิวเป็น popup ถัดไป

ทุกการแจ้งเตือนและสิ่งที่ผู้ใช้เลือกบันทึกไว้ที่ `%APPDATA%\AuthenTricker\history.csv` เปิดด้วย Excel ได้

ตัวอย่างกฎ: **ครีมไพล** ตรวจทุกสิทธิ จ่ายได้ 1 ครั้งทุก 30 วัน ครั้งละไม่เกิน 1 หลอด

## ติดตั้ง

1. เปิด `AuthenTricker-Setup.exe` (ถ้า SmartScreen เตือน กด **More info → Run anyway**)
2. โปรแกรมทำงานเบื้องหลังที่ System Tray (ไอคอนโล่ + แคปซูลยา + ป้ายแจ้งเตือนสีส้ม) และเปิดหน้าตั้งค่าให้เองในครั้งแรก
   ตัวติดตั้งมีตัวเลือก (ติ๊กไว้ทั้งคู่): **สร้าง shortcut บน Desktop** และ **เปิดอัตโนมัติเมื่อเปิดเครื่อง**
   เปิดอัตโนมัติใช้แบบเดียวกับ AuthenAPI: shortcut ในโฟลเดอร์ Startup ของทุก user (`C:\ProgramData\Microsoft\Windows\Start Menu\Programs\StartUp`)
   ใคร login เครื่องนั้นก็เปิดให้ ปิดได้ใน Task Manager → Startup apps หรือติดตั้งใหม่แล้วไม่ติ๊ก ถอนการติดตั้งแล้ว shortcut ถูกลบ
3. เมนูที่ไอคอน: ตั้งค่ายาที่ตรวจ, ตรวจทันที, หยุดตรวจชั่วคราว, ประวัติการแจ้งเตือน, ตรวจสอบเวอร์ชัน, ออก
   ไอคอนเป็นสีเทาเมื่อเชื่อมต่อฐานข้อมูลไม่ได้ เอาเมาส์ชี้เพื่อดูสาเหตุ

## ตั้งค่า

**แท็บฐานข้อมูล HOSxP** (MySQL / MariaDB): host, พอร์ต, ชื่อฐานข้อมูล, ผู้ใช้, รหัสผ่าน และชุดตัวอักษร (HOSxP รุ่นเก่าที่ใช้ TIS-620 ให้ใส่ `tis620`)
กด **ทดสอบการเชื่อมต่อ** โปรแกรมจะเช็คด้วยว่าพบตาราง `opitemrece` ส่วนรหัสผ่านเข้ารหัสด้วย Windows DPAPI

**ตารางเก็บยาที่ตรวจ (ต้องสร้างก่อนใช้งาน ครั้งเดียวต่อโรงพยาบาล)**
ยาที่ตรวจเก็บในฐานข้อมูล HOSxP ทุกเครื่องใช้ชุดเดียวกัน แก้ที่เครื่องไหนก็เห็นทุกเครื่อง (โปรแกรมโหลดใหม่ทุก 10 วินาที)
- `authenchart_tricker_drug_rule`: 1 แถว = 1 เงื่อนไข
- `authenchart_tricker_drug_rule_icode`: รหัสยาของเงื่อนไข
- `authenchart_tricker_drug_rule_pttype`: สิทธิของเงื่อนไข ความหมายขึ้นกับคอลัมน์ `all_pttypes` ของ `_drug_rule`: `Y` = ทุกสิทธิ (ไม่ใช้ตารางนี้), `X` = ทุกสิทธิ **ยกเว้น**สิทธิในตารางนี้, `N` = **เฉพาะ**สิทธิในตารางนี้

SQL สร้างตารางอยู่ในแท็บฐานข้อมูล (ปุ่ม **คัดลอก SQL**) หรือ `rules_db.CREATE_SQL` ใช้แค่ `ENGINE=InnoDB` ไม่ระบุ charset (ใช้ค่าของฐานแต่ละที่)
สร้างแล้วกด **ตรวจสอบตาราง** ให้ขึ้น "สร้างแล้ว" ครบ 3 ตาราง ถ้ายังไม่ครบ แท็บยาที่ตรวจจะขึ้นแถบเตือนและโปรแกรมยังไม่ตรวจยา
ถ้าเคยตั้งยาไว้ในเครื่อง (`config.json` รุ่นก่อน) จะมีปุ่ม **ย้ายขึ้นฐานข้อมูล** ให้

แนะนำให้สร้างผู้ใช้ฐานข้อมูลแยกสำหรับโปรแกรมนี้ อ่าน HOSxP อย่างเดียว เขียนได้เฉพาะ 3 ตารางนี้
```sql
CREATE USER 'tricker'@'%' IDENTIFIED BY '...';
GRANT SELECT ON hos.* TO 'tricker'@'%';
GRANT INSERT, UPDATE, DELETE ON hos.authenchart_tricker_drug_rule        TO 'tricker'@'%';
GRANT INSERT, UPDATE, DELETE ON hos.authenchart_tricker_drug_rule_icode  TO 'tricker'@'%';
GRANT INSERT, UPDATE, DELETE ON hos.authenchart_tricker_drug_rule_pttype TO 'tricker'@'%';
```

**แท็บยาที่ตรวจ**: กด **เพิ่มยา** แล้วตั้ง 3 ส่วน
1. **ยา**: เลือกจากรายการยาที่ใช้งานอยู่ (`` SELECT icode,`name`,strength,units FROM drugitems WHERE istatus = 'Y' ``) แสดงชื่อเป็น name + strength + units พิมพ์ชื่อหรือรหัสเพื่อกรอง ใส่ได้หลายรหัส (เช่น ครีมไพลคนละขนาด) จะนับรวมเป็นยาตัวเดียวกัน
2. **สิทธิ** (รายชื่อจาก `` SELECT pttype,`name` FROM pttype WHERE isuse = 'Y' ``) เลือกได้ 2 แบบ:
   - **ทุกสิทธิ (ยกเว้นได้)** ค่าเริ่มต้น ติ๊กไว้ทุกสิทธิ คลิกเอาเครื่องหมายออกจากสิทธิที่ไม่ต้องตรวจ
   - **เฉพาะบางสิทธิ** ตรวจเฉพาะสิทธิที่ติ๊ก
3. **เงื่อนไข**: จ่ายได้ 1 ครั้งทุกกี่วัน (0 = ไม่ตรวจ), ครั้งละอย่างน้อยเท่าไร (0 = ไม่กำหนด) และครั้งละไม่เกินเท่าไร (0 = ไม่จำกัด) นับรวมทุกรหัสใน visit เดียวกัน หน่วยดึงจาก `drugitems.units`

ปุ่ม **ทดสอบกับการจ่ายยาย้อนหลัง 30 วัน** แสดงรายการที่จะโดนเตือน โดยไม่แก้ข้อมูล
**ส่งออก / นำเข้า** ใช้สำรองรายการยา หรือคัดลอกไปโรงพยาบาลอื่น (นำเข้า = บันทึกลงฐานข้อมูล มีผลทุกเครื่อง)

**แท็บทั่วไป**
- ตรวจทุกกี่วินาที (ค่าเริ่มต้น 1)
- **ชื่อเครื่อง (computer name)**: ดึงจากชื่อเครื่อง Windows อัตโนมัติ ไม่ต้องกรอก
- **ผู้ใช้ HOSxP (kskloginname)**: แสดงคนที่ login เครื่องนี้อยู่เสมอ จาก
  `SELECT kskloginname, servername FROM onlineuser WHERE servername = '<ชื่อเครื่อง>'` ถ้าไม่มีจะแสดง "ยังไม่ได้ login เข้าใช้งาน HOSxP"
  ตรวจใหม่ทุก 10 วินาที popup จะเด้งเฉพาะรายการที่ `opitemrece.staff` ตรงกับคนที่ login เครื่องนี้เท่านั้น ถ้าไม่มีใคร login ก็ไม่เด้ง
- ใช้คอลัมน์ `opitemrece`: `vn, hn, icode, qty, vstdate, vsttime, staff, pttype, last_modified` และใช้ `patient`, `drugitems`, `pttype`, `onlineuser` สำหรับชื่อและคน login
- เปิดโปรแกรมครั้งแรกจะไม่เตือนรายการเก่า เปิดใหม่หลังปิดไป จะย้อนดูรายการที่บันทึกระหว่างปิดได้ไม่เกิน 15 นาที
- log การทำงานอยู่ที่ `%APPDATA%\AuthenTricker\tricker.log`

## Build release

ต้องมี Python 3.12 และ [Inno Setup 6](https://jrsoftware.org/isinfo.php)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m PyInstaller AuthenTricker.spec --noconfirm --distpath dist-release --workpath build
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" /DAppVersion=1.0.0 installer\AuthenTricker.iss
# checksum ให้ตัวอัปเดตตรวจว่าไฟล์ไม่เสีย
$h = (Get-FileHash dist-release\AuthenTricker-Setup.exe -Algorithm SHA256).Hash.ToLower()
"$h  AuthenTricker-Setup.exe" | Out-File -Encoding ascii -NoNewline dist-release\AuthenTricker-Setup.exe.sha256
```

1. แก้ `APP_VERSION` ใน `tray_runner.py` และใช้เลขเดียวกันใน `/DAppVersion=`
2. build ตามด้านบน จะได้ `dist-release\AuthenTricker-Setup.exe` และ `.sha256`
3. สร้าง GitHub release tag `v<เวอร์ชัน>` (เช่น `v1.1.0`) ที่ repo `arofatsabuding/authenchart-tricker-windows`
   แนบ `AuthenTricker-Setup.exe` และ `AuthenTricker-Setup.exe.sha256` (ชื่อต้องตรงทุกตัวอักษร) รายละเอียด release จะแสดงเป็น "มีอะไรใหม่" ในโปรแกรม

### ตรวจเวอร์ชันและอัปเดตในโปรแกรม
- **ไม่ตรวจอัตโนมัติ** ตรวจเฉพาะตอนกด **ตรวจสอบเวอร์ชัน** (เมนู tray หรือแท็บ **ทั่วไป → เวอร์ชันโปรแกรม**)
- เจอเวอร์ชันใหม่: เปิดหน้าต่าง "มีเวอร์ชันใหม่" (รายละเอียด release, ขนาดไฟล์) ปุ่ม **อัปเดตเลย / ไว้ทีหลัง**
- **อัปเดตเลย**: ดาวน์โหลดพร้อมแถบความคืบหน้า (ยกเลิกได้) ตรวจขนาดและ SHA-256 แล้วรันตัวติดตั้งแบบเงียบ
  ตัวติดตั้งปิดโปรแกรมเดิม ติดตั้งทับ และเปิดโปรแกรมกลับขึ้นมาเอง การตั้งค่าใน `%APPDATA%` และยาที่ตรวจในฐานข้อมูลไม่หาย
- เมนู tray **ตรวจสอบเวอร์ชัน** เปลี่ยนเป็น **อัปเดตเป็น vX** หลังตรวจเจอเวอร์ชันใหม่
- รันจาก source (`python tray_runner.py`) อัปเดตเองไม่ได้ จะมีปุ่มเปิดหน้าดาวน์โหลดแทน

## โครงสร้าง

- `tray_runner.py`: ตัวหลัก (tray, คิว popup, อัปเดต)
- `checker.py`: ตรวจการจ่ายยาซ้ำ / จำนวนน้อยหรือเกิน
- `db.py`: เชื่อม MySQL / MariaDB
- `rules_db.py`: อ่าน/เขียนยาที่ตรวจในตาราง `authenchart_tricker_*` และ SQL สร้างตาราง
- `ui_popup.py` / `ui_settings.py`: หน้าแจ้งเตือน / หน้าตั้งค่า (เมนูด้านซ้าย) และหน้าแก้ไขยา
- `ui_theme.py`: ธีม สี ฟอนต์ (Leelawadee UI) ไอคอน (Segoe MDL2) ปุ่มมุมโค้ง การ์ด สวิตช์ และกล่องข้อความ
- `updater.py` / `ui_update.py`: ตรวจเวอร์ชันจาก GitHub Releases, ดาวน์โหลด + ตรวจ SHA-256, หน้าต่างอัปเดต
- `autostart.py`: ลบรายการเปิดอัตโนมัติใน registry ที่ v1.0.0 สร้างไว้ (ตอนนี้ตัวติดตั้งสร้าง shortcut ใน Startup แทน)
- `make_icon.py`: สร้าง `app.png` / `app.ico` / `logo.png` (สไตล์เดียวกับ Authen API)
- `config.py`, `history.py`, `app_paths.py`
- `tests/test_engine.py`: เทสต์ด้วย sqlite ที่จำลองตาราง HOSxP
