pkgname=ytdl-gui-rc
pkgver=3.1rc1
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
sha256sums=(fd6af5e400b252c76afd4788f1279c18f577b03ed09859c30cfd3ab1a756d55b 3014958d561b99dffcf6351433847ffe67f88723edd85428ff95c9afaba03b27 f2114f98bdbf4953e832b5a556a5b79a03e2711a559986930c11821dc9f4f1a3)
