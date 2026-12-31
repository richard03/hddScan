"""Jak důležitý je soubor nebo složka – odhad podle umístění, názvu a přípony.

Klasifikace postupuje od kořene disku dolů: složka zdědí stav nadřazené složky a pravidla ho mohou změnit.
Obsah souborů se nečte. Pravidla jsou schválně opatrná: co neznáme, je „Neurčeno“, ne „Postradatelné“."""

from typing import NamedTuple

# Pořadí = index v součtech velikostí (scanner.Node.sizes) i pořadí barev v rozhraní.
SYSTEM, APP, PERSONAL, OTHER, REVIEW, TEMP = range(6)
LEVELS = ("system", "app", "personal", "other", "review", "temp")


class State(NamedTuple):
    level: int
    zone: str     # kde ve stromu jsme – určuje, která pravidla platí
    reason: str   # vysvětlení pro uživatele


ROOT = State(OTHER, "root", "Kořen disku.")
UNKNOWN = "Důležitost složky posuďte podle obsahu."

_WINDOWS = State(SYSTEM, "windows", "Součást Windows. Ručně nemažte, systém by přestal fungovat.")
_PROGRAMS = State(APP, "programs", "Nainstalovaný program. Odebírejte ho v Nastavení → Aplikace, ne mazáním složky.")
_GAMES = State(APP, "programs", "Knihovna her. Hry odinstalujte v příslušném spouštěči (Steam, Epic…).")
_BIN = State(TEMP, "temp", "Koš. Místo uvolníte jeho vysypáním.")
_SYSROOT = State(SYSTEM, "system", "Systémová složka Windows. Nemažte.")
_OLDWIN = State(TEMP, "temp", "Předchozí instalace Windows. Odeberte ji v Nastavení → Systém → Úložiště → Dočasné "
                "soubory; pak už se nepůjde vrátit k předchozí verzi.")
_UPGRADE = State(TEMP, "temp", "Pozůstatek po aktualizaci Windows. Odeberte ho nástrojem Vyčištění disku.")
_TEMP = State(TEMP, "temp", "Dočasné soubory. Obvykle je lze smazat, když programy, které je používají, neběží.")
_CACHE = State(TEMP, "temp", "Mezipaměť. Program si ji v případě potřeby vytvoří znovu.")
_DUMPS = State(TEMP, "temp", "Záznamy o pádech. Potřebné jen při řešení potíží.")
_PKG = State(TEMP, "temp", "Mezipaměť stažených balíčků. Při příštím použití se stáhnou znovu.")
_REGEN = State(TEMP, "temp", "Vytvořeno vývojovými nástroji. Lze znovu vytvořit instalací závislostí nebo sestavením "
               "projektu.")
_DOWNLOADS = State(REVIEW, "review", "Stažené soubory. Často už nepotřebné, ale projděte je, než je smažete.")
_USERS = State(OTHER, "users", "Profily uživatelů počítače.")
_PROFILE = State(PERSONAL, "profile", "Profil uživatele: osobní soubory i nastavení programů.")
_PERSONAL = State(PERSONAL, "personal", "Osobní soubory. Nenahraditelné, pokud nemáte zálohu.")
_APPDATA = State(APP, "appdata", "Data a nastavení programů. Smazáním můžete přijít o nastavení nebo uložená data.")
_PROGRAMDATA = State(APP, "appdata", "Společná data nainstalovaných programů. Nemažte ručně.")
_DOTDIR = State(APP, "appdata", "Nastavení a data nástroje v profilu uživatele.")
_SECRETS = State(PERSONAL, "keep", "Klíče a přihlašovací údaje. Smazáním můžete ztratit přístup ke službám.")
_VCS = State(PERSONAL, "keep", "Historie verzí projektu. Smazáním ztratíte neodeslané změny.")

MAC_ROOT = State(OTHER, "mac_root", "Startovací disk Macu.")
MAC_VOLUME = State(OTHER, "mac_volume", "Připojený svazek.")
_MAC_SYSTEM = State(SYSTEM, "system", "Součást macOS. Ručně nemažte.")
_MAC_APPS = State(APP, "programs", "Aplikace pro macOS. K odebrání použijte postup doporučený výrobcem.")
_MAC_LIBRARY = State(APP, "mac_library", "Knihovna s daty a nastavením aplikací. Ručně nemažte.")
_MAC_PROFILE = State(PERSONAL, "mac_profile", "Domovská složka uživatele.")
_MAC_VOLUME_DIRS = {
    ".trashes": _BIN, ".spotlight-v100": _MAC_SYSTEM, ".fseventsd": _MAC_SYSTEM,
    "backups.backupdb": State(SYSTEM, "system", "Zálohy Time Machine. Ručně nemažte."),
}
_MAC_ROOT_DIRS = {
    **_MAC_VOLUME_DIRS,
    **dict.fromkeys(("system", "usr", "bin", "sbin", "cores", "dev", "opt", ".vol"), _MAC_SYSTEM),
    "applications": _MAC_APPS, "library": _MAC_LIBRARY, "users": _USERS._replace(zone="mac_users"),
    "private": _MAC_SYSTEM._replace(zone="mac_private"), "tmp": _TEMP,
}

ROOT_DIRS = {
    "windows": _WINDOWS, "program files": _PROGRAMS, "program files (x86)": _PROGRAMS, "programdata": _PROGRAMDATA,
    "users": _USERS, "$recycle.bin": _BIN, "windows.old": _OLDWIN, "$windows.~bt": _UPGRADE, "$windows.~ws": _UPGRADE,
    "$getcurrent": _UPGRADE, "system volume information": State(
        SYSTEM, "system", "Body obnovení a data systému. Velikost nastavíte v Ochraně systému."),
    "recovery": _SYSROOT, "boot": _SYSROOT, "efi": _SYSROOT, "$winreagent": _SYSROOT, "$sysreset": _SYSROOT,
    "config.msi": _SYSROOT, "documents and settings": _SYSROOT, "perflogs": _SYSROOT, "msocache": _PROGRAMS,
    "temp": _TEMP, "tmp": _TEMP,
    "steamlibrary": _GAMES, "steam": _GAMES, "epic games": _GAMES, "gog games": _GAMES, "xboxgames": _GAMES,
}
WINDOWS_DIRS = {
    "temp": _TEMP, "minidump": _DUMPS, "livekernelreports": _DUMPS,
    "winsxs": State(SYSTEM, "system", "Úložiště součástí Windows. Nemažte; zmenšit ho umí jen Vyčištění disku."),
    "installer": State(SYSTEM, "system", "Instalační databáze programů. Bez ní nepůjdou programy opravit ani "
                       "odinstalovat."),
    "softwaredistribution": State(SYSTEM, "winupdate", "Data služby Windows Update."),
}
PROFILE_DIRS = {
    "appdata": _APPDATA, "downloads": _DOWNLOADS, ".cache": _CACHE, ".npm": _PKG, ".ssh": _SECRETS, ".gnupg": _SECRETS,
    ".aws": _SECRETS, ".azure": _SECRETS, ".kube": _SECRETS,
}
CACHE_DIRS = {"cache", "caches", "cache_data", "code cache", "gpucache", "shadercache", "dxcache", "d3dscache",
              "glcache", "dawncache", "dawngraphitecache", "dawnwebgpucache", "grshadercache", "graphitedawncache",
              "cachestorage", "cacheddata", "component_crx_cache", "inetcache", "npm-cache", "pip-cache", "cache2"}
DUMP_DIRS = {"crashdumps", "crashpad", "crash reports"}
REGEN_DIRS = {"node_modules", "__pycache__", ".venv", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".gradle",
              ".parcel-cache", ".next", ".nuxt", ".turbo"}
VCS_DIRS = {".git", ".hg", ".svn"}

_FREE_ZONES = {"root", "none", "personal", "profile", "mac_root", "mac_volume", "mac_profile"}


def step(state: State, name: str) -> State:
    """Stav podsložky daného názvu."""
    n = name.lower()
    zone = state.zone
    if zone in ("temp", "system", "programs", "keep"):  # platí pro všechno uvnitř
        return state
    if zone in ("mac_root", "mac_volume"):
        dirs = _MAC_ROOT_DIRS if zone == "mac_root" else _MAC_VOLUME_DIRS
        if n in dirs:
            return dirs[n]
        state = State(OTHER, "none", UNKNOWN)
    elif zone == "mac_private":
        return _TEMP if n == "tmp" else _MAC_SYSTEM
    elif zone == "mac_users":
        return _MAC_PROFILE
    elif zone == "mac_library":
        if n == "caches":
            return _CACHE
        if n in ("mobile documents", "cloudstorage", "mail", "messages", "keychains", "calendars"):
            return _PERSONAL._replace(zone="keep")
        return _PROGRAMDATA
    elif zone == "root":
        hit = ROOT_DIRS.get(n)
        if hit:
            return hit
        state = State(OTHER, "none", UNKNOWN)
    elif zone == "windows":
        return WINDOWS_DIRS.get(n, state)
    elif zone == "winupdate":
        return _PKG if n == "download" else state
    elif zone == "users":
        return _PROFILE
    elif zone in ("profile", "mac_profile"):
        if zone == "mac_profile":
            if n == "library":
                return _MAC_LIBRARY
            if n == "applications":
                return _MAC_APPS
            if n == ".trash":
                return _BIN
        hit = PROFILE_DIRS.get(n)
        if hit:
            return hit
        if n.startswith("."):
            return _DOTDIR
        state = _PERSONAL
    elif zone == "appdata":
        if n in ("temp", "tmp"):
            return _TEMP
        if n in CACHE_DIRS:
            return _CACHE
        if n in DUMP_DIRS:
            return _DUMPS
        return state
    if n.endswith(".app"):
        return _MAC_APPS
    if n.endswith((".photoslibrary", ".photolibrary", ".musiclibrary")):
        return _PERSONAL._replace(zone="keep")
    if n in VCS_DIRS:
        return _VCS
    if n in REGEN_DIRS:
        return _REGEN
    if n == "steamapps":
        return _GAMES
    return state


def _table(level, reason, exts):
    return {"." + e: (level, reason) for e in exts.split()}


_R_INSTALL = "Instalační soubor nebo obraz disku. Po instalaci většinou nepotřebný."
_R_ARCHIVE = "Archiv. Zkontrolujte, zda už není rozbalený jinde."
_R_BACKUP = "Záloha nebo starší verze souboru. Ověřte, zda ji ještě potřebujete."
_R_TMP = "Dočasný nebo nedokončený soubor."
_R_DUMP = "Výpis paměti po pádu. Potřebný jen při řešení potíží."
_R_DOC = "Dokument, fotografie, video nebo jiný soubor vytvořený uživatelem."
_R_CODE = "Zdrojový kód nebo data projektu."
_R_BIN = "Spustitelný soubor nebo knihovna programu."
_R_VM = "Disk virtuálního počítače. Obsahuje celý systém včetně dat."

FREE_EXT = {
    **_table(REVIEW, _R_INSTALL, "iso img msi msix msixbundle appx appxbundle cab dmg pkg mpkg"),
    **_table(REVIEW, _R_ARCHIVE, "zip 7z rar tar gz tgz bz2 xz zst"),
    **_table(REVIEW, _R_BACKUP, "bak old orig"),
    **_table(REVIEW, "Záznam o běhu programu. Starší záznamy obvykle nejsou potřeba.", "log etl"),
    **_table(TEMP, _R_TMP, "tmp temp crdownload part partial"),
    **_table(TEMP, _R_DUMP, "dmp mdmp hprof"),
    **_table(PERSONAL, _R_DOC,
             "doc docx docm odt rtf txt md pdf xls xlsx xlsm ods csv ppt pptx odp epub pst ost eml msg kdbx pages numbers key "
             "jpg jpeg png gif webp heic tif tiff bmp svg raw cr2 cr3 nef arw dng orf rw2 psd psb ai indd xcf fig pen "
             "mp4 mov mkv avi wmv m4v mts webm mp3 wav flac m4a aac ogg wma aiff prproj aep blend dwg dxf skp stl"),
    **_table(PERSONAL, _R_CODE,
             "py js ts jsx tsx mjs html css scss java kt cs c cpp h hpp rs go rb php sql sh ps1 bat ipynb json yaml yml "
             "toml xml db sqlite sqlite3 swift"),
    **_table(PERSONAL, _R_VM, "vhd vhdx vmdk vdi qcow2"),
    **_table(APP, _R_BIN, "exe dll sys pyd so lib dylib"),
}
ROOT_FILES = {
    "pagefile.sys": (SYSTEM, "Stránkovací soubor (virtuální paměť). Velikost se mění v nastavení systému."),
    "swapfile.sys": (SYSTEM, "Odkládací soubor Windows. Spravuje ho systém."),
    "hiberfil.sys": (SYSTEM, "Soubor pro hibernaci a rychlé spuštění. Odstraní ho příkaz „powercfg /h off“ "
                             "spuštěný jako správce (vypne hibernaci)."),
    "bootmgr": (SYSTEM, "Zavaděč Windows. Nemažte."),
    "bootnxt": (SYSTEM, "Zavaděč Windows. Nemažte."),
    "dumpstack.log": (SYSTEM, "Systémový soubor Windows."),
    "dumpstack.log.tmp": (SYSTEM, "Systémový soubor Windows."),
}
PROFILE_FILES = ("ntuser.", "usrclass.")


def file_level(state: State, name: str) -> tuple:
    """(úroveň, důvod) souboru ve složce s daným stavem."""
    n = name.lower()
    zone = state.zone
    if zone == "root":
        hit = ROOT_FILES.get(n)
        if hit:
            return hit
    elif zone == "profile" and n.startswith(PROFILE_FILES):
        return SYSTEM, "Registr uživatelského profilu. Nemažte."
    dot = n.rfind(".")
    ext = n[dot:] if dot >= 0 else ""
    if zone == "windows" and ext == ".dmp":
        return TEMP, _R_DUMP
    if zone in _FREE_ZONES:
        hit = FREE_EXT.get(ext)
        # Mezi osobními soubory nic nesnižujeme na „program“: i exe nebo dll tam dal uživatel.
        if hit and not (hit[0] == APP and state.level == PERSONAL):
            return hit
        if state.level == OTHER:
            return OTHER, "Typ souboru ani umístění neprozrazují, k čemu slouží."
    elif zone == "review":
        hit = FREE_EXT.get(ext)
        if hit and hit[0] in (TEMP, REVIEW):
            return hit
    return state.level, state.reason


def state_for(parts, root=ROOT) -> State:
    """Stav složky podle částí cesty pod kořenem disku."""
    state = root
    for p in parts:
        state = step(state, p)
    return state
