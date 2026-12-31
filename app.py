"""HDD Scan – jádro aplikace (Flask). V desktopové verzi (main.py) neběží žádný server: rozhraní volá endpointy
přes most pywebview uvnitř procesu. Jako skutečný server na 127.0.0.1 běží jen při vývoji (tools/dev_server.py)."""

import os
import subprocess
import sys
import threading
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, redirect, request

import classify
import scanner
from filesystem import fs
from version import VERSION

HOST = "127.0.0.1"
PORT = int(os.environ.get("HDDSCAN_PORT", "8767"))
LOCAL_HOSTS = {"127.0.0.1", "localhost"}

app = Flask(__name__, static_folder="static", static_url_path="/static")
_lock = threading.Lock()
_scan = None


@app.before_request
def guard():
    """Jen lokální přístup; vlastní hlavička brání požadavkům z cizích stránek (CSRF)."""
    if (request.host or "").rsplit(":", 1)[0] not in LOCAL_HOSTS:
        abort(403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("X-HddScan") != "1":
            abort(403)
        origin = request.headers.get("Origin")
        if origin and urlparse(origin).hostname not in LOCAL_HOSTS:
            abort(403)


@app.errorhandler(Exception)
def handle_error(e):
    if hasattr(e, "code") and hasattr(e, "description"):  # HTTP výjimky Flasku
        return jsonify(error=e.description), e.code
    app.logger.exception("Chyba")
    return jsonify(error=f"Neočekávaná chyba: {e}"), 500


def finished_scan():
    if _scan is None or _scan.status != "done":
        abort(409, "Nejdřív nechte disk proskenovat.")
    return _scan


def visible_scan():
    """Sken, jehož mapu lze procházet: hotový, nebo právě běžící (součty jsou zatím neúplné)."""
    if _scan is None or _scan.status not in ("running", "done"):
        abort(409, "Nejdřív nechte disk proskenovat.")
    return _scan


def inside_scan(path):
    """Normalizovaná cesta, která leží v naposledy skenované složce."""
    scan = visible_scan()
    if not os.path.isabs(path) or "\0" in path or (sys.platform == "win32" and '"' in path):
        abort(400, "Neplatná cesta.")
    path = os.path.normpath(path)
    if os.path.normcase(path) != os.path.normcase(scan.path) and scan.find(os.path.dirname(path)) is None:
        abort(400, "Položka není ve výsledku skenování.")
    if sys.platform == "darwin" and os.path.commonpath([scan.path, os.path.realpath(path)]) != scan.path:
        abort(400, "Položka není ve výsledku skenování.")
    return path


def level_arg():
    name = request.args.get("level")
    if not name:
        return None
    if name not in classify.LEVELS:
        abort(400, "Neznámá úroveň důležitosti.")
    return classify.LEVELS.index(name)


def body_path():
    data = request.get_json(silent=True)
    path = data.get("path") if isinstance(data, dict) else None
    if not isinstance(path, str) or not os.path.isabs(path) or "\0" in path:
        abort(400, "Chybí platná cesta.")
    return path


@app.get("/")
def index():  # jen vývojový server – desktop načítá static/index.html přímo
    return redirect("/static/index.html")


@app.get("/api/info")
def info():
    return jsonify(version=VERSION, platform=sys.platform, admin=sys.platform == "win32" and fs.is_admin(),
                   drives=fs.drives())


@app.post("/api/scan")
def scan_start():
    global _scan
    path = body_path()
    if not os.path.isdir(path):
        abort(400, "Složka neexistuje nebo k ní nemáte přístup.")
    with _lock:
        if _scan:
            _scan.cancel()
        _scan = scanner.Scan(path).start()
    return jsonify(_scan.progress())


@app.get("/api/scan")
def scan_status():
    return jsonify(_scan.progress() if _scan else {"status": "idle"})


@app.post("/api/scan/cancel")
def scan_cancel():
    if _scan:
        _scan.cancel()
    return jsonify(ok=True)


@app.get("/api/children")
def children():
    result = visible_scan().children(request.args.get("path", ""), level_arg())
    if result is None:
        abort(404, "Složka není ve výsledku skenování.")
    return jsonify(result)


@app.get("/api/links")
def links():
    """Kolik názvů (pevných odkazů) má soubor – zjišťuje se až pro vybranou položku."""
    return jsonify(links=fs.link_count(inside_scan(request.args.get("path", ""))))


@app.get("/api/top-files")
def top_files():
    return jsonify(finished_scan().top_files(level_arg()))


@app.get("/api/cleanup")
def cleanup():
    return jsonify(finished_scan().cleanup())


@app.post("/api/reveal")
def reveal():
    """Vybere položku ve správci souborů. Soubor se neotevírá."""
    path = inside_scan(body_path())
    if not os.path.lexists(fs.long_path(path) if sys.platform == "win32" else path):
        abort(404, "Položka už na disku není. Spusťte skenování znovu.")
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", "-R", path])
    else:
        explorer = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe")
        subprocess.Popen(f'"{explorer}" /select,"{path}"')
    return jsonify(ok=True)
