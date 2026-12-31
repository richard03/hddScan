# -*- mode: python ; coding: utf-8 -*-
# Sestavení jediného souboru dist\HddScan.exe (spouští build.bat).
import os
import sys

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                  VarFileInfo, VarStruct, VSVersionInfo)

sys.path.insert(0, SPECPATH)
from version import VERSION  # noqa: E402

a = Analysis(
    ["main.py"],
    datas=[("static", "static"), ("assets/hddscan.ico", "assets")],
    excludes=["tkinter", "_tkinter", "unittest", "pydoc", "xmlrpc", "setuptools", "pkg_resources", "multiprocessing"],
    optimize=2,
)
nums = tuple(int(x) for x in VERSION.split(".")) + (0,)
exe = EXE(
    PYZ(a.pure), a.scripts, a.binaries, a.datas, [],
    name="HddScan",
    upx=False,  # UPX zvyšuje falešná hlášení antivirů
    console=False,
    icon=["assets/hddscan.ico"],
    version=VSVersionInfo(
        ffi=FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[StringFileInfo([StringTable("040504B0", [
                  StringStruct("ProductName", "HDD Scan"), StringStruct("FileDescription", "HDD Scan"),
                  StringStruct("ProductVersion", VERSION), StringStruct("FileVersion", VERSION),
                  StringStruct("OriginalFilename", "HddScan.exe")])]),
              VarFileInfo([VarStruct("Translation", [0x0405, 1200])])]),
)
