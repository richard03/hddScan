# Sestavení samostatné aplikace macOS (./start.command --build).
import sys

sys.path.insert(0, SPECPATH)
from version import VERSION

a = Analysis(
    ["main.py"],
    datas=[("static", "static")],
    excludes=["tkinter", "_tkinter", "winfs", "webview.platforms.edgechromium"],
)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="HddScan", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="HddScan")
app = BUNDLE(
    coll,
    name="HDD Scan.app",
    icon="build/hddscan.icns",
    bundle_identifier="cz.hddscan.desktop",
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": "HDD Scan",
        "CFBundleShortVersionString": VERSION,
        "CFBundleDevelopmentRegion": "cs",
        "LSApplicationCategoryType": "public.app-category.utilities",
        "LSMultipleInstancesProhibited": True,
        "NSHighResolutionCapable": True,
        "NSDocumentsFolderUsageDescription": "HDD Scan počítá velikosti souborů ve složce Dokumenty.",
        "NSDownloadsFolderUsageDescription": "HDD Scan počítá velikosti stažených souborů.",
        "NSDesktopFolderUsageDescription": "HDD Scan počítá velikosti souborů na ploše.",
        "NSRemovableVolumesUsageDescription": "HDD Scan počítá velikosti souborů na připojených discích.",
        "NSNetworkVolumesUsageDescription": "HDD Scan počítá velikosti souborů ve vybrané síťové složce.",
    },
)
