"""Čtení obsahu složky přímo přes Windows API.

Oproti os.scandir vrací i místo, které soubor na disku opravdu zabírá (soubory OneDrive uložené jen v cloudu,
komprimované a řídké soubory zabírají méně, než je jejich velikost), a ID souboru, podle kterého se pevný
odkaz (hard link) nezapočítá dvakrát. Nic neotevírá ani nestahuje obsah souborů."""

import ctypes
import os
import struct
import threading
from ctypes import wintypes
from typing import NamedTuple

ATTR_DIRECTORY = 0x10
ATTR_REPARSE = 0x400
LINK_TAGS = {0xA0000003, 0xA000000C}  # připojovací bod / junction, symbolický odkaz
EPOCH = 11644473600  # sekundy mezi roky 1601 a 1970

_ID_BOTH_DIR_INFO = 10
_NO_MORE_FILES = 18
_FALLBACK_ERRORS = {1, 50, 87}  # souborový systém tento dotaz neumí → os.scandir
_HEAD = struct.Struct("<I20xq8xqqIII28xq")  # FILE_ID_BOTH_DIR_INFO po FileId (104 B)
_BUF = 128 * 1024

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateFileW.restype = wintypes.HANDLE
_k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                             wintypes.DWORD, wintypes.HANDLE]
_k32.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_INVALID = wintypes.HANDLE(-1).value
_local = threading.local()


class Entry(NamedTuple):
    name: str
    is_dir: bool
    is_link: bool
    size: int      # logická velikost
    alloc: int     # místo na disku
    mtime: float
    file_id: int   # 0 = neznámé


def long_path(path: str) -> str:
    if path.startswith("\\\\"):
        return path if path.startswith("\\\\?\\") else "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


def list_dir(path: str) -> list:
    """Položky složky; OSError, když ji nejde přečíst."""
    handle = _k32.CreateFileW(long_path(path), 1, 7, None, 3, 0x02000000, None)  # FILE_LIST_DIRECTORY, sdílet vše
    if handle == _INVALID:
        raise ctypes.WinError(ctypes.get_last_error())
    buf = getattr(_local, "buf", None)
    if buf is None:
        buf = _local.buf = ctypes.create_string_buffer(_BUF)
    out = []
    unpack = _HEAD.unpack_from
    view = memoryview(buf).cast("B")
    try:
        while True:
            if not _k32.GetFileInformationByHandleEx(handle, _ID_BOTH_DIR_INFO, buf, _BUF):
                err = ctypes.get_last_error()
                if err == _NO_MORE_FILES:
                    return out
                if err in _FALLBACK_ERRORS and not out:
                    return _scandir(path)
                raise ctypes.WinError(err)
            pos = 0
            while True:
                nxt, written, size, alloc, attrs, name_len, tag, file_id = unpack(view, pos)
                name = bytes(view[pos + 104:pos + 104 + name_len]).decode("utf-16-le", "surrogatepass")
                if name != "." and name != "..":
                    out.append(Entry(name, bool(attrs & ATTR_DIRECTORY), bool(attrs & ATTR_REPARSE) and tag in LINK_TAGS,
                                     size, alloc, written / 1e7 - EPOCH, file_id))
                if not nxt:
                    break
                pos += nxt
    finally:
        _k32.CloseHandle(handle)


def _scandir(path: str) -> list:
    out = []
    with os.scandir(long_path(path)) as it:
        for e in it:
            try:
                st = e.stat(follow_symlinks=False)
                is_dir = e.is_dir(follow_symlinks=False)
                link = e.is_symlink() or e.is_junction()
            except OSError:
                continue
            out.append(Entry(e.name, is_dir or (link and e.is_dir()), link, st.st_size, st.st_size, st.st_mtime, 0))
    return out


def link_count(path: str) -> int:
    try:
        return os.stat(long_path(path), follow_symlinks=False).st_nlink
    except OSError:
        return 1


def drives() -> list:
    """Místní pevné a výměnné disky: písmeno, název, kapacita, volné místo."""
    out = []
    mask = _k32.GetLogicalDrives()
    for i in range(26):
        root = f"{chr(65 + i)}:\\"
        if not mask >> i & 1 or _k32.GetDriveTypeW(root) not in (2, 3):  # DRIVE_REMOVABLE, DRIVE_FIXED
            continue
        usage = disk_usage(root)
        if usage is None:  # prázdná čtečka karet
            continue
        label = ctypes.create_unicode_buffer(261)
        _k32.GetVolumeInformationW(root, label, 261, None, None, None, None, 0)
        out.append({"path": root, "label": label.value, "total": usage[0], "free": usage[1]})
    return out


def disk_usage(path: str):
    total, free = ctypes.c_ulonglong(), ctypes.c_ulonglong()
    if not _k32.GetDiskFreeSpaceExW(wintypes.LPCWSTR(path), None, ctypes.byref(total), ctypes.byref(free)):
        return None
    return total.value, free.value


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False
