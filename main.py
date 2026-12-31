"""HDD Scan – desktopová aplikace v nativním okně (Edge WebView2 nebo WKWebView).

Stránka se načítá ze složky static a volá Python přes most pywebview bez síťového serveru."""

import ctypes
import json
import os
import sys
import webbrowser
from pathlib import Path


def unblock_bundled_dlls():
    """Exe stažené z internetu: značka Mark of the Web u přibalených knihoven brání .NET je načíst."""
    if not getattr(sys, "frozen", False):
        return
    for dll in Path(sys._MEIPASS).rglob("*.dll"):
        try:
            os.remove(f"{dll}:Zone.Identifier")
        except OSError:
            pass


if sys.platform == "win32":
    from ctypes import wintypes
    unblock_bundled_dlls()

import webview  # noqa: E402  (až po odblokování knihoven)

import app as server_app  # noqa: E402

APP_NAME = "HDD Scan"
APP_HOST = "hddscan-app.example"  # virtuální doména (.example nikdy neexistuje na internetu)
APP_PREFIX = f"https://{APP_HOST}/"
if sys.platform == "win32":
    DATA_DIR = Path(os.environ.get("HDDSCAN_DATA") or Path(os.environ["APPDATA"]) / "HddScan")
    WINDOW_FILE = DATA_DIR / "window.json"
WEBVIEW2_CLIENT = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_DOWNLOAD = "https://developer.microsoft.com/microsoft-edge/webview2/"
_mutex = None  # drží se po celou dobu běhu procesu


def acquire_single_instance() -> bool:
    global _mutex
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    _mutex = k32.CreateMutexW(None, False, "Local\\HddScan")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def activate_existing():
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    hwnd = user32.FindWindowW(None, APP_NAME)
    if hwnd:
        hwnd = wintypes.HWND(hwnd)
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)


def webview2_installed() -> bool:
    import winreg
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\" + WEBVIEW2_CLIENT),
                      (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + WEBVIEW2_CLIENT),
                      (winreg.HKEY_CURRENT_USER, "Software\\" + WEBVIEW2_CLIENT)):
        try:
            with winreg.OpenKey(root, key) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def navigation_allowed(uri: str) -> bool:
    """Okno smí zobrazovat jen aplikaci – cizí stránka by dostala most do Pythonu."""
    return uri.startswith(APP_PREFIX) or uri == "about:blank"


def setup_webview(folder):
    """Virtuální doména → složka static (žádný port) a zákaz navigace mimo aplikaci."""
    from webview.platforms import edgechromium
    from Microsoft.Web.WebView2.Core import CoreWebView2HostResourceAccessKind

    original = edgechromium.EdgeChrome.on_webview_ready

    def guard(_sender, args):
        try:
            if not navigation_allowed(str(args.Uri)):
                args.Cancel = True
        except Exception:
            args.Cancel = True

    def on_webview_ready(self, sender, args):
        if args.IsSuccess:
            core = sender.CoreWebView2
            core.SetVirtualHostNameToFolderMapping(APP_HOST, folder, CoreWebView2HostResourceAccessKind.Deny)
            core.NavigationStarting += guard
            core.FrameNavigationStarting += guard
        original(self, sender, args)

    edgechromium.EdgeChrome.on_webview_ready = on_webview_ready


class Api:
    """Funkce volatelné z JavaScriptu přes window.pywebview.api.*"""

    def __init__(self):
        self._window = None  # podtržítko: pywebview neexportuje do JS

    def request(self, method, path, body=None):
        """Volání endpointu /api/* uvnitř procesu (bez sítě). Vrací {status, data}."""
        if not isinstance(path, str) or not path.startswith("/api/") or method not in ("GET", "POST"):
            return {"status": 400, "data": {"error": "Neplatný požadavek."}}
        with server_app.app.test_client() as client:
            r = client.open(path, method=method, json=body, headers={"X-HddScan": "1"})
        return {"status": r.status_code, "data": r.get_json(silent=True)}

    def choose_folder(self):
        res = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return (res if isinstance(res, str) else res[0]) if res else None


def resource(name):
    return str(Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / name)


def restore_window(window):
    """Poloha a velikost z minula; okno mimo dnešní obrazovky zůstane na výchozím místě."""
    try:
        st = json.loads(WINDOW_FILE.read_text("utf-8"))
        from System.Drawing import Point, Rectangle, Size
        from System.Windows.Forms import FormStartPosition, FormWindowState, Screen
        form = window.native
        title = Rectangle(int(st["x"]) + 40, int(st["y"]), max(int(st["width"]) - 80, 1), 40)
        if any(s.WorkingArea.IntersectsWith(title) for s in Screen.AllScreens):
            form.StartPosition = FormStartPosition.Manual
            form.Location = Point(int(st["x"]), int(st["y"]))
            form.Size = Size(int(st["width"]), int(st["height"]))
        if st.get("maximized"):
            form.WindowState = FormWindowState.Maximized
    except FileNotFoundError:
        pass  # první spuštění
    except Exception as e:
        print("Polohu okna nelze obnovit:", e)


def save_window(window):
    try:
        from System.Windows.Forms import FormWindowState
        form = window.native
        b = form.Bounds if form.WindowState == FormWindowState.Normal else form.RestoreBounds
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        WINDOW_FILE.write_text(json.dumps({"x": b.X, "y": b.Y, "width": b.Width, "height": b.Height,
                                           "maximized": form.WindowState == FormWindowState.Maximized}), "utf-8")
    except Exception as e:
        print("Polohu okna nelze uložit:", e)


class MacApi(Api):
    def copy_path(self, path):
        from AppKit import NSPasteboard, NSPasteboardTypeString
        path = server_app.inside_scan(path)
        pasteboard = NSPasteboard.generalPasteboard()
        pasteboard.clearContents()
        if not pasteboard.setString_forType_(path, NSPasteboardTypeString):
            raise RuntimeError("Cestu se nepodařilo zkopírovat.")


def mac_page():
    """WKWebView načte vše z paměti. pywebview potřebuje eval pro volání mostu."""
    import secrets

    static = Path(resource("static"))
    nonce = secrets.token_hex(16)
    html = (static / "index.html").read_text("utf-8")
    css = (static / "style.css").read_text("utf-8")
    js = (static / "app.js").read_text("utf-8")
    policy = f"default-src 'none'; script-src 'nonce-{nonce}' 'unsafe-eval'"
    return (html.replace("default-src 'self'; script-src 'self'", policy)
            .replace('<link rel="stylesheet" href="style.css">', f"<style>{css}</style>")
            .replace('<script src="app.js"></script>', f'<script nonce="{nonce}">{js}</script>'))


def mac_main():
    from webview.platforms.cocoa import BrowserView
    from WebKit import WKNavigationActionPolicyAllow, WKNavigationActionPolicyCancel

    class HddScanDelegate(BrowserView.BrowserDelegate):
        # Most do Pythonu smí dostat jen přibalená stránka.
        def webView_decidePolicyForNavigationAction_decisionHandler_(self, view, action, handler):
            target = action.targetFrame()
            allowed = target and target.isMainFrame() and str(action.request().URL().absoluteString()) == "about:blank"
            handler(WKNavigationActionPolicyAllow if allowed else WKNavigationActionPolicyCancel)

    BrowserView.BrowserDelegate = HddScanDelegate
    api = MacApi()
    webview.settings["ALLOW_FILE_URLS"] = False
    window = webview.create_window(APP_NAME, html=mac_page(), js_api=api, width=1400, height=880,
                                   min_size=(960, 600), text_select=True)
    api._window = window
    window.events.before_show += lambda: window.native.setFrameAutosaveName_("HddScanMain")
    webview.start()


def main():
    if sys.platform == "darwin":
        return mac_main()
    if not acquire_single_instance():
        activate_existing()
        return
    if not webview2_installed():
        if ctypes.windll.user32.MessageBoxW(None, "Chybí součást Microsoft Edge WebView2. Otevřít stránku ke stažení?",
                                            APP_NAME, 0x04 | 0x30) == 6:
            webbrowser.open(WEBVIEW2_DOWNLOAD)
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p("HddScan.Desktop"))
    setup_webview(resource("static"))
    api = Api()
    window = webview.create_window(APP_NAME, APP_PREFIX + "index.html", js_api=api, width=1400, height=880,
                                   min_size=(960, 600), text_select=True)
    api._window = window
    window.events.before_show += lambda: restore_window(window)
    window.events.closing += lambda: save_window(window)
    webview.start(icon=resource("assets/hddscan.ico"), private_mode=False, storage_path=str(DATA_DIR / "webview"))


if __name__ == "__main__":
    main()
