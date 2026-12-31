"""Svazky macOS a čtení metadat bez otevírání obsahu souborů."""

import os
import shutil
import stat
from typing import NamedTuple


class Entry(NamedTuple):
    name: str
    is_dir: bool
    is_link: bool
    size: int
    alloc: int
    mtime: float
    file_id: tuple[int, int] | None


def list_dir(path: str) -> list:
    """Vynechat odkazy, speciální soubory a přechody na jiné svazky."""
    # Složku mohl od zařazení do fronty nahradit odkaz. Čteme přes jeden deskriptor.
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW_ANY", os.O_NOFOLLOW))
    try:
        with os.scandir(fd) as entries:
            return _read_entries(entries, os.fstat(fd).st_dev, path.lower() == "/system")
    finally:
        os.close(fd)


def _read_entries(entries, device, in_system):
    out = []
    for entry in entries:
        # Data jsou už vidět pod /Users, /Applications atd. přes firmlinky APFS.
        if in_system and entry.name == "Volumes":
            continue
        try:
            st = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        is_dir = stat.S_ISDIR(st.st_mode)
        if st.st_dev != device or not (is_dir or stat.S_ISREG(st.st_mode)):
            continue
        file_id = (device, st.st_ino) if not is_dir and st.st_nlink > 1 else None
        out.append(Entry(entry.name, is_dir, False, st.st_size, st.st_blocks * 512, st.st_mtime, file_id))
    return out


def link_count(path: str) -> int:
    try:
        return os.lstat(path).st_nlink
    except OSError:
        return 1


def disk_usage(path: str):
    try:
        usage = shutil.disk_usage(path)
        return usage.total, usage.free
    except OSError:
        return None


def drives() -> list:
    """Viditelné místní svazky včetně startovacího disku a připojených médií."""
    from Foundation import (NSFileManager, NSURLVolumeIsLocalKey, NSURLVolumeNameKey,
                            NSVolumeEnumerationSkipHiddenVolumes)

    keys = [NSURLVolumeIsLocalKey, NSURLVolumeNameKey]
    urls = NSFileManager.defaultManager().mountedVolumeURLsIncludingResourceValuesForKeys_options_(
        keys, NSVolumeEnumerationSkipHiddenVolumes)
    out = []
    for url in urls:
        path = str(url.path())
        values, _ = url.resourceValuesForKeys_error_(keys, None)
        if path != "/" and not (values and values.get(NSURLVolumeIsLocalKey)):
            continue
        usage = disk_usage(path)
        if usage and usage[0]:
            name = values.get(NSURLVolumeNameKey) if values else None
            out.append({"path": path, "label": str(name or os.path.basename(path) or "Startovací disk"),
                        "total": usage[0], "free": usage[1]})
    return sorted(out, key=lambda drive: drive["path"] != "/")
