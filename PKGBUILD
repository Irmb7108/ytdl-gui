pkgname=ytdl-gui-rc
pkgver=3.1rc2
pkgrel=1
pkgdesc='IR-MB YouTube Downloader GUI test build'
arch=('any')
url='https://github.com/Irmb7108/ytdl-gui'
depends=('python' 'python-pyqt6' 'yt-dlp' 'ffmpeg' 'deno')
source=('main.py' 'extras.py' 'ytdl-gui.desktop')
package() {
  install -Dm644 main.py "$pkgdir/usr/lib/$pkgname/main.py"
  install -Dm644 extras.py "$pkgdir/usr/lib/$pkgname/extras.py"
  install -Dm644 ytdl-gui.desktop "$pkgdir/usr/share/applications/$pkgname.desktop"
  mkdir -p "$pkgdir/usr/bin"
  printf '%s\n' '#!/bin/sh' 'exec /usr/bin/python /usr/lib/ytdl-gui-rc/main.py "$@"' > "$pkgdir/usr/bin/$pkgname"
  chmod 755 "$pkgdir/usr/bin/$pkgname"
}
sha256sums=(6f50fced642299959efe2f0b0ccf92c37b9489884c19a1b496ac75e8a6b32377 3014958d561b99dffcf6351433847ffe67f88723edd85428ff95c9afaba03b27 f2114f98bdbf4953e832b5a556a5b79a03e2711a559986930c11821dc9f4f1a3)
