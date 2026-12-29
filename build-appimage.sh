#!/usr/bin/env bash
# Build a local Arch-oriented AppImage for YTDL GUI. Not a multi-distro release build.
# PyQt6's free edition is GPLv3: do not redistribute this bundle under MIT-only terms.
set -Eeuo pipefail

ROOT="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
APPDIR="$ROOT/.appimage-work/AppDir"
OUT="$ROOT/dist/YTDL-GUI-3.1-RC1-x86_64.AppImage"

for file in main.py extras.py; do
  [[ -f "$ROOT/$file" ]] || { echo "Missing $file. Save this script beside main.py and extras.py." >&2; exit 1; }
done
for tool in python pyinstaller yt-dlp ffmpeg ffprobe deno; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Missing dependency: $tool" >&2; exit 1; }
done

APPIMAGETOOL="${APPIMAGETOOL:-appimagetool}"
if [[ "$APPIMAGETOOL" == */* ]]; then
  [[ -x "$APPIMAGETOOL" ]] || { echo "APPIMAGETOOL is not executable: $APPIMAGETOOL" >&2; exit 1; }
  TOOL="$APPIMAGETOOL"
else
  TOOL="$(command -v "$APPIMAGETOOL" || true)"
  [[ -n "$TOOL" ]] || {
    echo "Install appimagetool from a trusted source, then rerun." >&2
    echo "Official releases: https://github.com/AppImage/appimagetool/releases" >&2
    echo "Or set APPIMAGETOOL=/path/to/appimagetool-x86_64.AppImage" >&2
    exit 1
  }
fi

cd "$ROOT"
python -m unittest discover -v
QT_QPA_PLATFORM=offscreen python main.py --self-test

# PyInstaller collects Python, PyQt6, Qt libraries and Qt platform plugins.
pyinstaller --noconfirm --clean --windowed --name YTDL-GUI \
  --collect-all PyQt6 --hidden-import extras main.py

rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/bin"
cp -a "$ROOT/dist/YTDL-GUI" "$APPDIR/usr/lib/ytdl-gui"

cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
set -eu
APPDIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)"
export PATH="$APPDIR/usr/bin:$PATH"
exec "$APPDIR/usr/lib/ytdl-gui/YTDL-GUI" "$@"
RUN
chmod +x "$APPDIR/AppRun"
ln -s ../../AppRun "$APPDIR/usr/bin/ytdl-gui"

cat > "$APPDIR/ytdl-gui.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=YTDL GUI 3.1 RC1
Comment=YouTube downloader for Linux
Exec=ytdl-gui
Icon=ytdl-gui
Categories=AudioVideo;Network;
Terminal=false
DESKTOP

cat > "$APPDIR/ytdl-gui.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="128" height="128"><rect width="64" height="64" rx="14" fill="#122739"/><path d="M32 12V40M19 27L32 40L45 27" stroke="#68e7bd" stroke-width="6" stroke-linecap="round" fill="none"/><path d="M12 51H52" stroke="#55bcff" stroke-width="5"/></svg>
SVG

if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$APPDIR/ytdl-gui.desktop"
fi
mkdir -p "$ROOT/dist"
ARCH=x86_64 VERSION=3.1.0-rc1 "$TOOL" "$APPDIR" "$OUT"
chmod +x "$OUT"
sha256sum "$OUT" | tee "$OUT.sha256"
printf '\nBuilt locally: %s\n' "$OUT"
printf 'This AppImage bundles the GUI and PyQt6. yt-dlp, ffmpeg, ffprobe, and deno remain system dependencies.\n'
printf 'A build made on Arch is intended for testing on Arch; use an Ubuntu 22.04 CI build for broader distro compatibility.\n'
