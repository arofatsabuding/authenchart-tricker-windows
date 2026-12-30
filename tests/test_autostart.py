# เทสต์ลบรายการเปิดอัตโนมัติใน registry ของ v1.0.0 (registry จำลอง ไม่แตะของจริง)
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import autostart  # noqa: E402


def fake_winreg(store):
    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def delete(k, name):
        if name not in store:
            raise FileNotFoundError(name)
        del store[name]
    return types.SimpleNamespace(HKEY_CURRENT_USER=1, KEY_SET_VALUE=2, OpenKey=lambda *a: Key(), DeleteValue=delete)


class LegacyRunEntryTests(unittest.TestCase):
    def test_removes_v100_entry_once(self):
        store = {"AuthenTricker": r'"C:\Program Files\AuthenTricker\AuthenTricker.exe" --autostart', "Other": "x"}
        with mock.patch.dict(sys.modules, {"winreg": fake_winreg(store)}), mock.patch.object(sys, "platform", "win32"):
            self.assertTrue(autostart.remove_legacy_run_entry())
            self.assertFalse(autostart.remove_legacy_run_entry())
        self.assertEqual(store, {"Other": "x"})


if __name__ == "__main__":
    unittest.main()
