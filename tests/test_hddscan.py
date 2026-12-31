"""Klasifikace, skener a endpointy nad cvičnou složkou v dočasném adresáři."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as app_module  # noqa: E402
import classify as c  # noqa: E402
import scanner  # noqa: E402
import winfs  # noqa: E402


def level_of(path):
    _, parts = scanner.split_path(path)
    return c.file_level(c.state_for(parts[:-1]), parts[-1])[0]


class ClassifyTest(unittest.TestCase):
    def test_levels(self):
        cases = {
            r"C:\pagefile.sys": c.SYSTEM,
            r"C:\Windows\System32\kernel32.dll": c.SYSTEM,
            r"C:\Windows\Installer\a.msi": c.SYSTEM,
            r"C:\Windows\Temp\x.dat": c.TEMP,
            r"C:\Windows\SoftwareDistribution\Download\x.cab": c.TEMP,
            r"C:\Windows\SoftwareDistribution\DataStore\x.edb": c.SYSTEM,
            r"C:\Program Files\App\node_modules\a.js": c.APP,
            r"C:\Program Files\App\Temp\a.tmp": c.APP,
            r"C:\Users\eva\ntuser.dat.log1": c.SYSTEM,
            r"C:\Users\eva\Documents\a.docx": c.PERSONAL,
            r"C:\Users\eva\Documents\setup.exe": c.PERSONAL,
            r"C:\Users\eva\Documents\neznamy.xyz": c.PERSONAL,
            r"C:\Users\eva\Downloads\a.pdf": c.REVIEW,
            r"C:\Users\eva\Downloads\a.crdownload": c.TEMP,
            r"C:\Users\eva\AppData\Local\Temp\a.docx": c.TEMP,
            r"C:\Users\eva\AppData\Local\X\Code Cache\a": c.TEMP,
            r"C:\Users\eva\AppData\Roaming\X\data.db": c.APP,
            r"C:\Users\eva\.ssh\id_ed25519": c.PERSONAL,
            r"D:\Foto\a.jpg": c.PERSONAL,
            r"D:\Neco\a.xyz": c.OTHER,
            r"D:\Neco\a.iso": c.REVIEW,
            r"D:\Projekt\node_modules\x\a.js": c.TEMP,
            r"D:\Projekt\.git\objects\pack\a.tmp": c.PERSONAL,
            r"D:\Neco\Windows\a.xyz": c.OTHER,
        }
        for path, want in cases.items():
            with self.subTest(path):
                self.assertEqual(c.LEVELS[level_of(path)], c.LEVELS[want])


def wait(scan):
    end = time.monotonic() + 30
    while scan.status == "running" and time.monotonic() < end:
        time.sleep(0.01)
    return scan


class ScanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = root = Path(os.path.realpath(tmp.name))

        def put(rel, kb):
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(os.urandom(kb * 1024))
        put("velká/film č. 1.mkv", 400)
        put("velká/hluboko/a/b/x.xyz", 100)
        put("malá/x.zip", 40)
        (root / "prázdná").mkdir()
        os.link(root / "velká/film č. 1.mkv", root / "velká/hluboko/odkaz.mkv")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "junction"), str(root / "velká")], check=True,
                       capture_output=True)
        # mimo %TEMP%, kde by bylo vše postradatelné: klasifikaci začít jako v neznámé složce
        with mock.patch.object(c, "state_for", lambda parts: c.State(c.OTHER, "none", c.UNKNOWN)):
            cls.scan = scanner.Scan(str(root))
        cls.scan.start()
        wait(cls.scan)
        app_module._scan = cls.scan
        cls.client = app_module.app.test_client()

    def get(self, url, **q):
        return self.client.get(url, query_string=q)

    def test_totals(self):
        s = self.scan
        self.assertEqual(s.status, "done", s.message)
        # odkaz ani junction se nepočítají podruhé
        self.assertAlmostEqual(s.root.total / 1024, 540, delta=16)
        self.assertEqual(s.root.total, s.bytes)
        self.assertEqual(s.root.files, 4)
        self.assertEqual(s.root.dirs, 6)
        self.assertAlmostEqual(s.root.sizes[c.PERSONAL] / 1024, 400, delta=8)
        self.assertAlmostEqual(s.root.sizes[c.REVIEW] / 1024, 40, delta=8)

    def test_children(self):
        items = self.get("/api/children", path=str(self.root)).get_json()["items"]
        self.assertEqual([i["name"] for i in items], ["velká", "malá", "prázdná"])
        self.assertEqual(items[0]["level"], "personal")
        self.assertEqual([i["name"] for i in items[0]["inner"]["items"]][0], "film č. 1.mkv")
        self.assertNotIn("inner", items[2])  # prázdná složka
        film = str(self.root / "velká" / "film č. 1.mkv")
        self.assertEqual(self.get("/api/links", path=film).get_json()["links"], 2)
        self.assertEqual(self.get("/api/links", path="C:\\Windows\\explorer.exe").status_code, 400)
        items = self.get("/api/children", path=str(self.root / "VELKÁ")).get_json()["items"]
        self.assertEqual({i["name"] for i in items}, {"film č. 1.mkv", "hluboko"})
        items = self.get("/api/children", path=str(self.root), level="review").get_json()["items"]
        self.assertEqual([i["name"] for i in items], ["malá"])
        self.assertEqual(self.get("/api/children", path="C:\\Windows").status_code, 404)
        self.assertEqual(self.get("/api/children", path=str(self.root), level="x").status_code, 400)

    def test_top_files(self):
        top = self.get("/api/top-files").get_json()
        self.assertEqual(len(top), 3)
        self.assertEqual(top[0]["level"], "personal")
        self.assertEqual([i["name"] for i in self.get("/api/top-files", level="review").get_json()], ["x.zip"])

    def test_reveal(self):
        h = {"X-HddScan": "1"}
        with mock.patch.object(app_module.subprocess, "Popen") as popen:
            for bad in ("C:\\Windows", str(self.root) + "\\..\\x", str(self.root) + "x", 'C:\\a" /b', "relativni"):
                self.assertEqual(self.client.post("/api/reveal", json={"path": bad}, headers=h).status_code, 400, bad)
            self.assertEqual(self.client.post("/api/reveal", json={"path": str(self.root / "neni")},
                                              headers=h).status_code, 404)
            popen.assert_not_called()
            ok = self.client.post("/api/reveal", json={"path": str(self.root / "malá")}, headers=h)
            self.assertEqual(ok.status_code, 200)
            popen.assert_called_once()

    def test_guard(self):
        self.assertEqual(self.client.post("/api/scan", json={"path": "C:\\"}).status_code, 403)
        self.assertEqual(self.client.get("/api/info", headers={"Host": "evil.example"}).status_code, 403)

    def test_missing_folder(self):
        self.assertEqual(wait(scanner.Scan(str(self.root / "neni")).start()).status, "error")

    def test_cancel(self):
        s = scanner.Scan(str(self.root))
        s.cancel()
        s.run()
        self.assertEqual(s.status, "cancelled")

    def test_live(self):
        """Mapa jde procházet už během skenování a součty nadřazených složek průběžně sedí."""
        s = scanner.Scan(str(self.root))
        with mock.patch.object(app_module, "_scan", s):
            s._queue.extend(s._read(s._queue.popleft()))
            self.assertEqual((s.root.total, s.root.dirs), (0, 3))
            while s._queue:
                s._queue.extend(s._read(s._queue.popleft()))
                self.assertEqual(s.root.total, s.bytes)
                self.assertEqual(s.root.total, sum(n.total for n in s.root.children))
                self.assertEqual(self.get("/api/scan").get_json()["root"]["size"], s.bytes)
                self.assertEqual(self.get("/api/children", path=str(self.root)).status_code, 200)
            self.assertEqual(s.root.total, self.scan.root.total)
            self.assertEqual(self.get("/api/top-files").status_code, 409)
            s.status = "cancelled"
            self.assertEqual(self.get("/api/children", path=str(self.root)).status_code, 409)

    def test_scandir_fallback(self):
        path = str(self.root / "velká")
        key = sorted((e.name, e.is_dir, e.is_link, e.size) for e in winfs.list_dir(path) if not e.is_dir)
        self.assertEqual(key, sorted((e.name, e.is_dir, e.is_link, e.size) for e in winfs._scandir(path) if not e.is_dir))


class CleanupTest(unittest.TestCase):
    def test_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(os.path.realpath(tmp))
            for rel in ("p/node_modules/x/node_modules/a.js", "p/main.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(os.urandom(20000))
            with mock.patch.object(c, "state_for", lambda parts: c.State(c.OTHER, "none", c.UNKNOWN)):
                s = scanner.Scan(str(root))
            s.run()
            self.assertEqual([i["path"] for i in s.cleanup()], [str(root / "p" / "node_modules")])


if __name__ == "__main__":
    unittest.main()
