# เทสต์เปิดอัตโนมัติเมื่อเปิดเครื่อง (registry จำลอง ไม่แตะ registry จริง)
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

    def query(k, name):
        if name not in store:
            raise FileNotFoundError(name)
        return store[name], 1

    def delete(k, name):
        if name not in store:
            raise FileNotFoundError(name)
        del store[name]
    return types.SimpleNamespace(
        HKEY_CURRENT_USER=1, KEY_SET_VALUE=2, REG_SZ=1,
        OpenKey=lambda *a: Key(), CreateKeyEx=lambda *a: Key(), QueryValueEx=query,
        SetValueEx=lambda k, name, r, t, v: store.__setitem__(name, v), DeleteValue=delete)


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.store = {}
        patches = [mock.patch.dict(sys.modules, {"winreg": fake_winreg(self.store)}),
                   mock.patch.object(sys, "frozen", True, create=True),
                   mock.patch.object(sys, "executable", r"C:\Program Files\AuthenTricker\AuthenTricker.exe")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_enable_disable(self):
        self.assertTrue(autostart.sync(True))
        self.assertEqual(self.store["AuthenTricker"],
                         r'"C:\Program Files\AuthenTricker\AuthenTricker.exe" --autostart')
        self.assertFalse(autostart.sync(True))           # ตรงอยู่แล้ว ไม่เขียนซ้ำ
        self.assertTrue(autostart.sync(False))
        self.assertNotIn("AuthenTricker", self.store)

    def test_path_updated_when_moved(self):
        self.store["AuthenTricker"] = r'"D:\old\AuthenTricker.exe" --autostart'
        self.assertTrue(autostart.sync(True))
        self.assertIn("Program Files", self.store["AuthenTricker"])

    def test_source_run_not_registered(self):
        with mock.patch.object(sys, "frozen", False):
            self.assertFalse(autostart.sync(True))
        self.assertEqual(self.store, {})


    def test_installer_choice(self):
        self.assertIs(autostart.installer_choice(["--set-autostart=1", "--exit"]), True)
        self.assertIs(autostart.installer_choice(["--set-autostart=0", "--exit"]), False)
        self.assertIsNone(autostart.installer_choice(["--autostart"]))

    def test_installer_choice_saved_to_config(self):
        import tempfile
        import config
        import tray_runner
        path = os.path.join(tempfile.mkdtemp(), "config.json")
        with mock.patch.object(config, "CONFIG_FILE", path), \
                mock.patch.object(sys, "argv", ["AuthenTricker.exe", "--set-autostart=0", "--exit"]):
            self.store["AuthenTricker"] = "old"
            self.assertTrue(tray_runner.apply_installer_choice())
            self.assertFalse(config.load_config()["autostart"])
        self.assertNotIn("AuthenTricker", self.store)

if __name__ == "__main__":
    unittest.main()
