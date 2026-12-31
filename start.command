#!/bin/zsh
# Dvojklikem spustí aplikaci, s parametrem --build sestaví balíček pro macOS.
set -eu
cd "${0:A:h}"

if [[ ! -x .venv/bin/python ]]; then
    # Finder nemusí mít v PATH Python z Homebrew.
    export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
    if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then
        echo "Nainstalujte Python 3.12 nebo novější z python.org nebo přes Homebrew."
        exit 1
    fi
    python3 -m venv .venv
fi

if ! cmp -s requirements.txt .venv/requirements.installed; then
    .venv/bin/python -m pip install -r requirements.txt
    cp requirements.txt .venv/requirements.installed
fi

if [[ ${1:-} == --build ]]; then
    .venv/bin/python -m pip install -r requirements-build.txt
    mkdir -p build
    /usr/bin/sips -s format icns assets/hddscan.ico --out build/hddscan.icns
    .venv/bin/python -m PyInstaller --noconfirm --clean HddScan-mac.spec
    /usr/bin/codesign --verify --deep --strict "dist/HDD Scan.app"
    echo "Hotovo: dist/HDD Scan.app"
else
    exec .venv/bin/python main.py
fi
