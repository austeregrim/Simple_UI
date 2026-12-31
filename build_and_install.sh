#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$(pwd)"

echo "==> Generating application icons..."
QT_QPA_PLATFORM=offscreen python3 scripts/generate_icon.py

echo "==> Preparing PyInstaller build environment..."
if [ ! -d ".build-venv" ] || [ ! -x ".build-venv/bin/python" ] || ! .build-venv/bin/python -c "import PyQt5" 2>/dev/null; then
  rm -rf .build-venv
  uv venv --python /usr/bin/python3 --system-site-packages .build-venv
fi
uv pip install --python .build-venv/bin/python pyinstaller

echo "==> Building standalone executable bundle..."
.build-venv/bin/pyinstaller \
  --noconfirm \
  --clean \
  --onedir \
  --windowed \
  --name simple-ui \
  --icon simple_ui/assets/simple-ui.png \
  --add-data "simple_ui/assets:simple_ui/assets" \
  simple_ui/__main__.py

echo "==> Installing executable to ~/.local/share/simple-ui/ ..."
INSTALL_DIR="$HOME/.local/share/simple-ui"
BIN_DIR="$HOME/.local/bin"
mkdir -p "$INSTALL_DIR" "$BIN_DIR"
rm -rf "${INSTALL_DIR:?}"/*
cp -a dist/simple-ui/. "$INSTALL_DIR/"
ln -sf "$INSTALL_DIR/simple-ui" "$BIN_DIR/simple-ui"

echo "==> Installing icons into hicolor theme..."
ICON_BASE="$HOME/.local/share/icons/hicolor"
mkdir -p "$ICON_BASE/scalable/apps"
cp -f "$ROOT/simple_ui/assets/simple-ui.svg" "$ICON_BASE/scalable/apps/simple-ui.svg"
for sz in 16 24 32 48 64 96 128 256; do
  mkdir -p "$ICON_BASE/${sz}x${sz}/apps"
  cp -f "$ROOT/simple_ui/assets/icons/${sz}x${sz}/simple-ui.png" "$ICON_BASE/${sz}x${sz}/apps/simple-ui.png"
done

echo "==> Installing desktop launcher entry..."
APPS_DIR="$HOME/.local/share/applications"
mkdir -p "$APPS_DIR"
cat > "$APPS_DIR/simple-ui.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Simple UI
Comment=UI layout planning tool for desktop, mobile, and handheld screens
Exec=$BIN_DIR/simple-ui %f
Icon=simple-ui
Terminal=false
Categories=Development;Graphics;GUIDesigner;
StartupWMClass=simple-ui
StartupNotify=true
MimeType=application/json;
EOF
chmod +x "$APPS_DIR/simple-ui.desktop"

echo "==> Refreshing desktop and icon caches..."
update-desktop-database "$APPS_DIR" 2>/dev/null || true
gtk-update-icon-cache -f -t "$ICON_BASE" 2>/dev/null || true

echo "==> Done! Launch 'Simple UI' from your app launcher or run: simple-ui"
