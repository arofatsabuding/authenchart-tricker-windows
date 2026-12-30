# เทสต์ตัวตรวจเวอร์ชัน/อัปเดต (จำลอง GitHub API ไม่ต่อเน็ตจริง)
import hashlib
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("TRICKER_DATA_DIR", tempfile.mkdtemp(prefix="tricker-test-"))

import updater  # noqa: E402

PAYLOAD = b"fake installer " * 1000


class Resp:
    def __init__(self, status=200, json=None, text="", content=b""):
        self.status_code, self._json, self.text, self.content = status, json, text, content
        self.headers = {"Content-Length": str(len(content))} if content else {}

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self.content), chunk_size):
            yield self.content[i:i + chunk_size]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def release(tag="v1.2.0", sha=True):
    assets = [{"name": "AuthenTricker-Setup.exe", "browser_download_url": "https://x/setup.exe",
               "size": len(PAYLOAD)}]
    if sha:
        assets.append({"name": "AuthenTricker-Setup.exe.sha256", "browser_download_url": "https://x/setup.sha256"})
    return {"tag_name": tag, "body": "- แก้บั๊ก", "published_at": "2026-12-30T10:00:00Z",
            "html_url": "https://github.com/x/releases/tag/" + tag, "assets": assets}


class UpdaterTests(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(updater.parse_version("v1.2"), (1, 2, 0))
        self.assertGreater(updater.parse_version("v1.10.0"), updater.parse_version("v1.9.9"))

    def test_newer_version_found(self):
        with mock.patch("requests.get", return_value=Resp(json=release())):
            info = updater.check_for_update("v1.0.0")
        self.assertTrue(info.has_update)
        self.assertEqual((info.latest, info.published, info.notes), ("v1.2.0", "2026-12-30", "- แก้บั๊ก"))
        self.assertEqual(info.error, "")

    def test_same_version_no_update(self):
        with mock.patch("requests.get", return_value=Resp(json=release("v1.0.0"))):
            self.assertFalse(updater.check_for_update("v1.0.0").has_update)

    def test_errors_do_not_raise(self):
        with mock.patch("requests.get", return_value=Resp(status=404)):
            self.assertIn("ยังไม่มีเวอร์ชัน", updater.check_for_update("v1.0.0").error)
        with mock.patch("requests.get", side_effect=OSError("no network")):
            info = updater.check_for_update("v1.0.0")
        self.assertFalse(info.has_update)
        self.assertIn("no network", info.error)
        rel = release()
        rel["assets"] = []
        with mock.patch("requests.get", return_value=Resp(json=rel)):
            info = updater.check_for_update("v1.0.0")
        self.assertFalse(info.has_update)
        self.assertIn("ยังไม่ได้แนบไฟล์", info.error)

    def _download(self, sha_text):
        info = updater.UpdateInfo(current="v1.0.0", latest="v9.9.9-test", has_update=True,
                                  url="https://x/setup.exe", size=len(PAYLOAD), checksum_url="https://x/setup.sha256")

        def get(url, **kw):
            return Resp(text=sha_text) if url.endswith("sha256") else Resp(content=PAYLOAD)
        seen = []
        with mock.patch("requests.get", side_effect=get):
            path = updater.download(info, progress=lambda d, t: seen.append((d, t)))
        return path, seen

    def test_download_verifies_checksum(self):
        good = hashlib.sha256(PAYLOAD).hexdigest()
        path, seen = self._download(f"{good}  AuthenTricker-Setup.exe\n")
        try:
            with open(path, "rb") as f:
                self.assertEqual(f.read(), PAYLOAD)
            self.assertEqual(seen[-1], (len(PAYLOAD), len(PAYLOAD)))
        finally:
            os.remove(path)
        with self.assertRaises(RuntimeError):
            self._download("0" * 64)

    def test_run_installer_refuses_from_source(self):
        with self.assertRaises(RuntimeError):
            updater.run_installer("x.exe")


if __name__ == "__main__":
    unittest.main()
