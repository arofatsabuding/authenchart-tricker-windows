# updater.py
# ==============================================================
# ตรวจเวอร์ชันและอัปเดตผ่าน GitHub Releases
#   - release ล่าสุดของ GITHUB_REPO (tag เช่น v1.2.0) ต้องแนบ AuthenTricker-Setup.exe
#   - ถ้าแนบ AuthenTricker-Setup.exe.sha256 ด้วย จะตรวจ SHA-256 ของไฟล์ก่อนติดตั้ง
#   - ดาวน์โหลดลงโฟลเดอร์ชั่วคราว (.part → เปลี่ยนชื่อเมื่อครบ) แล้วรันตัวติดตั้งแบบ /SILENT
#     ตัวติดตั้งปิดโปรแกรมเดิม ติดตั้งทับ แล้วเปิดโปรแกรมกลับขึ้นมาเอง (การตั้งค่าใน %APPDATA% ไม่หาย)
# ==============================================================

import hashlib
import os
import sys
import tempfile
from dataclasses import dataclass

import requests

GITHUB_REPO = "arofatsabuding/authenchart-tricker-windows"
UPDATE_ASSET_NAME = "AuthenTricker-Setup.exe"
CHECKSUM_ASSET_NAME = UPDATE_ASSET_NAME + ".sha256"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"
API_LATEST = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "AuthenTricker-updater"}


def parse_version(v):
    v = (v or "").strip().lstrip("vV")
    parts = []
    for p in v.split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


@dataclass
class UpdateInfo:
    current: str
    latest: str = ""
    has_update: bool = False
    url: str = ""            # ลิงก์ดาวน์โหลด Setup.exe
    size: int = 0
    checksum_url: str = ""
    notes: str = ""          # รายละเอียด release (body)
    published: str = ""      # วันที่ปล่อย (YYYY-MM-DD)
    page: str = RELEASES_URL
    error: str = ""


def check_for_update(current):
    """ถาม GitHub ว่ามีเวอร์ชันใหม่กว่า current ไหม (ไม่โยน exception: ดู .error)"""
    info = UpdateInfo(current=current)
    try:
        res = requests.get(API_LATEST, headers=HEADERS, timeout=10)
        if res.status_code == 404:
            info.error = "ยังไม่มีเวอร์ชันที่ปล่อยบน GitHub"
            return info
        if res.status_code != 200:
            info.error = f"เช็คอัปเดตไม่สำเร็จ (HTTP {res.status_code})"
            return info
        data = res.json()
    except Exception as e:  # noqa: BLE001
        info.error = f"เช็คอัปเดตไม่สำเร็จ: {e}"
        return info
    info.latest = data.get("tag_name") or ""
    info.notes = (data.get("body") or "").strip()
    info.published = (data.get("published_at") or "")[:10]
    info.page = data.get("html_url") or RELEASES_URL
    if not info.latest:
        info.error = "ไม่พบข้อมูลเวอร์ชันจาก GitHub"
        return info
    for a in data.get("assets", []):
        if a.get("name") == UPDATE_ASSET_NAME:
            info.url, info.size = a.get("browser_download_url") or "", int(a.get("size") or 0)
        elif a.get("name") == CHECKSUM_ASSET_NAME:
            info.checksum_url = a.get("browser_download_url") or ""
    info.has_update = parse_version(info.latest) > parse_version(current)
    if info.has_update and not info.url:
        info.error = f"เวอร์ชัน {info.latest} ยังไม่ได้แนบไฟล์ {UPDATE_ASSET_NAME}"
        info.has_update = False
    return info


def can_self_update():
    """อัปเดตเองได้เฉพาะตอนรันเป็น .exe ที่ติดตั้งแล้ว (รันจาก source ให้ git pull เอง)"""
    return bool(getattr(sys, "frozen", False))


def _expected_sha256(info):
    if not info.checksum_url:
        return ""
    res = requests.get(info.checksum_url, headers=HEADERS, timeout=15)
    res.raise_for_status()
    token = (res.text.strip().split() or [""])[0].lower()  # รูปแบบ "<hash>  AuthenTricker-Setup.exe"
    if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
        raise RuntimeError("ไฟล์ checksum ไม่ถูกต้อง")
    return token


def download(info, progress=None, cancelled=None):
    """ดาวน์โหลดตัวติดตั้ง คืน path   progress(done_bytes, total_bytes)  cancelled() → True = หยุด"""
    expected = _expected_sha256(info)
    folder = os.path.join(tempfile.gettempdir(), "AuthenTricker-update")
    os.makedirs(folder, exist_ok=True)
    final = os.path.join(folder, f"AuthenTricker-Setup-{info.latest}.exe")
    part = final + ".part"
    sha = hashlib.sha256()
    done = 0
    with requests.get(info.url, headers=HEADERS, stream=True, timeout=(10, 60)) as res:
        res.raise_for_status()
        total = int(res.headers.get("Content-Length") or info.size or 0)
        with open(part, "wb") as f:
            for chunk in res.iter_content(chunk_size=65536):
                if cancelled and cancelled():
                    raise InterruptedError("ยกเลิกการดาวน์โหลด")
                if chunk:
                    f.write(chunk)
                    sha.update(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
    if total and done != total:
        raise RuntimeError(f"ดาวน์โหลดไม่ครบ ({done:,} จาก {total:,} ไบต์)")
    if expected and sha.hexdigest() != expected:
        os.remove(part)
        raise RuntimeError("ไฟล์ที่ดาวน์โหลดไม่ตรงกับ checksum (ไฟล์อาจเสีย) ลองใหม่อีกครั้ง")
    os.replace(part, final)
    return final


def run_installer(path):
    """รันตัวติดตั้งแบบเงียบ (Windows ถาม UAC) แล้วปิดโปรแกรมนี้ ตัวติดตั้งจะเปิดโปรแกรมใหม่เอง"""
    if not can_self_update():
        raise RuntimeError("อัปเดตอัตโนมัติใช้ได้เฉพาะโปรแกรมที่ติดตั้งจาก AuthenTricker-Setup.exe")
    os.startfile(path, "open", "/SILENT /SP- /SUPPRESSMSGBOXES /NORESTART")
    os._exit(0)


def download_and_run(info_or_url):
    """ใช้แบบเดิมได้: download_and_run(info)"""
    info = info_or_url if isinstance(info_or_url, UpdateInfo) else UpdateInfo(current="", latest="new",
                                                                              url=info_or_url)
    run_installer(download(info))
