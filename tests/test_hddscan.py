"""Klasifikace, skener a endpointy nad cvičnou složkou v dočasném adresáři."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as app_module  # noqa: E402
import classify as c  # noqa: E402
import scanner  # noqa: E402
from filesystem import fs  # noqa: E402


def level_of(path, root=c.ROOT):
    parts = PureWindowsPath(path).parts[1:] if root == c.ROOT else path.strip("/").split("/")
    return c.file_level(c.state_for(parts[:-1], root), parts[-1])[0]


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

    def test_mac_levels(self):
        cases = {
            "/System/Library/x.tmp": c.SYSTEM,
            "/private/var/db/data.db": c.SYSTEM,
            "/private/tmp/demo": c.TEMP,
            "/Applications/App.app/Contents/node_modules/a.js": c.APP,
            "/Library/Application Support/Editor/prefs.json": c.APP,
            "/Users/eva/Applications/Test.app/Contents/main": c.APP,
            "/Users/eva/Library/Mail/Inbox/letter.eml": c.PERSONAL,
            "/Users/eva/Library/Mobile Documents/iCloud/a.pages": c.PERSONAL,
            "/Users/eva/Library/CloudStorage/Cloud/a.tmp": c.PERSONAL,
            "/Users/eva/Library/Caches/Browser/a": c.TEMP,
            "/Users/eva/Pictures/Album.photoslibrary/database/a.tmp": c.PERSONAL,
            "/Users/eva/Documents/a.pages": c.PERSONAL,
            "/Users/eva/Downloads/installer.pkg": c.REVIEW,
            "/Users/eva/.Trash/old.txt": c.TEMP,
            "/Users/eva/Projects/app/node_modules/x.js": c.TEMP,
        }
        for path, want in cases.items():
            with self.subTest(path):
                self.assertEqual(level_of(path, c.MAC_ROOT), want)
        self.assertEqual(level_of("/.Trashes/501/a", c.MAC_VOLUME), c.TEMP)
        self.assertEqual(level_of("/System/x.pages", c.MAC_VOLUME), c.PERSONAL)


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
        if sys.platform == "win32":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "junction"), str(root / "velká")], check=True,
                           capture_output=True)
        else:
            (root / "junction").symlink_to(root / "velká")
            (root / "ven").symlink_to(root.parent)
            (root / "cyklus").symlink_to(root)
            (root / "soubor").symlink_to(root / "malá/x.zip")
        # mimo %TEMP%, kde by bylo vše postradatelné: klasifikaci začít jako v neznámé složce
        with mock.patch.object(c, "state_for", return_value=c.State(c.OTHER, "none", c.UNKNOWN)):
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
        folder = "VELKÁ" if sys.platform == "win32" else "velká"
        items = self.get("/api/children", path=str(self.root / folder)).get_json()["items"]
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
            for bad in ("C:\\Windows", str(self.root / ".." / "x"), str(self.root) + "x", 'C:\\a" /b', "relativni"):
                self.assertEqual(self.client.post("/api/reveal", json={"path": bad}, headers=h).status_code, 400, bad)
            self.assertEqual(self.client.post("/api/reveal", json={"path": str(self.root / "neni")},
                                              headers=h).status_code, 404)
            popen.assert_not_called()
            ok = self.client.post("/api/reveal", json={"path": str(self.root / "malá")}, headers=h)
            self.assertEqual(ok.status_code, 200)
            popen.assert_called_once()
            if sys.platform == "darwin":
                popen.assert_called_once_with(["/usr/bin/open", "-R", str(self.root / "malá")])

    @unittest.skipUnless(sys.platform == "darwin", "macOS")
    def test_mac_paths(self):
        self.assertEqual(self.get("/api/children", path=str(self.root / "VELKÁ")).status_code, 404)
        for path in (self.root / "ven", self.root / "ven" / "x", self.root / ".." / "x"):
            self.assertEqual(self.get("/api/links", path=str(path)).status_code, 400)
        info = self.get("/api/info").get_json()
        self.assertEqual(info["platform"], "darwin")
        self.assertEqual(info["drives"][0]["path"], "/")
        self.assertGreater(info["drives"][0]["total"], 0)
        self.assertEqual(scanner.split_path("/"), ("/", []))
        with mock.patch("os.path.ismount", side_effect=lambda path: path == "/Volumes/Můj disk"):
            self.assertEqual(scanner.split_path("/Volumes/Můj disk/Foto"), ("/Volumes/Můj disk", ["Foto"]))
            self.assertTrue(scanner.Scan("/Volumes/Můj disk").whole_drive)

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

    @unittest.skipUnless(sys.platform == "win32", "Windows API")
    def test_scandir_fallback(self):
        path = str(self.root / "velká")
        key = sorted((e.name, e.is_dir, e.is_link, e.size) for e in fs.list_dir(path) if not e.is_dir)
        self.assertEqual(key, sorted((e.name, e.is_dir, e.is_link, e.size) for e in fs._scandir(path) if not e.is_dir))

    @unittest.skipUnless(sys.platform == "darwin", "macOS")
    def test_sparse_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'disk "test" \\ 1'
            with path.open("wb") as file:
                file.seek(10 * 1024 * 1024)
                file.write(b"x")
            scan = wait(scanner.Scan(tmp).start())
            st = path.stat()
            self.assertEqual(scan.bytes, st.st_blocks * 512)
            self.assertEqual(scan.top_files()[0]["logical"], st.st_size)
            self.assertEqual(scan.children(scan.path)["items"][0]["path"], str(path.resolve()))

    @unittest.skipUnless(sys.platform == "darwin", "macOS")
    def test_replaced_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / "složka"
            folder.mkdir()
            scan = wait(scanner.Scan(str(root)).start())
            folder.rmdir()
            folder.symlink_to(root.parent)
            listing = scan.children(str(folder))
            self.assertTrue(listing["error"])
            self.assertEqual(listing["items"], [])

    @unittest.skipUnless(sys.platform == "darwin", "macOS")
    def test_mount_boundaries(self):
        entries = [mock.Mock() for _ in range(3)]
        for entry, name, device in zip(entries, ("Volumes", "Library", "Mount"), (1, 1, 2)):
            entry.name = name
            entry.stat.return_value = mock.Mock(st_dev=device, st_mode=0o40755, st_blocks=0)
        self.assertEqual([e.name for e in fs._read_entries(entries, 1, True)], ["Library"])


class CleanupTest(unittest.TestCase):
    def test_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(os.path.realpath(tmp))
            for rel in ("p/node_modules/x/node_modules/a.js", "p/main.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(os.urandom(20000))
            with mock.patch.object(c, "state_for", return_value=c.State(c.OTHER, "none", c.UNKNOWN)):
                s = scanner.Scan(str(root))
            s.run()
            self.assertEqual([i["path"] for i in s.cleanup()], [str(root / "p" / "node_modules")])


if __name__ == "__main__":
    unittest.main()
