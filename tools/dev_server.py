r"""Vývojový server: rozhraní v běžném prohlížeči. Desktopová verze žádný server nespouští.

    .venv\Scripts\python tools\dev_server.py            (port 8767, nebo HDDSCAN_PORT)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402

if __name__ == "__main__":
    print(f"Vývojový server HDD Scan: http://{app.HOST}:{app.PORT}/  (ukončení: Ctrl+C)")
    app.app.run(host=app.HOST, port=app.PORT, threaded=True)
