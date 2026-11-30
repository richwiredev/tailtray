pkgname=tailtray
pkgver=1.0.0
pkgrel=1
pkgdesc="System-tray client for Tailscale on Linux"
arch=('any')
url="https://github.com/richwiredev/tailtray"
license=('MIT')
depends=('python' 'tailscale' 'pyside6')
makedepends=('python-build' 'python-installer' 'python-setuptools' 'python-wheel')
source=("$pkgname-$pkgver.tar.gz::$url/archive/v$pkgver.tar.gz")
sha256sums=('SKIP')

build() {
  cd "$pkgname-$pkgver"
  python -m build --wheel --no-isolation
}

package() {
  cd "$pkgname-$pkgver"
  python -m installer --destdir="$pkgdir" dist/*.whl
  install -Dm644 tailtray.desktop "$pkgdir/usr/share/applications/tailtray.desktop"
  install -Dm644 tailtray/icons/tailtray.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/tailtray.svg"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
