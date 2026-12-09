#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
chmod 755 "$tmp"
stage="$tmp/usr/share/orbitarium"
install -d "$tmp/DEBIAN" "$stage"
install -m644 app.py gpu.py physics.py tours.py README.md requirements.txt pyproject.toml "$stage/"
cp -R assets core engine sim ui "$stage/"
find "$stage" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$stage" -name '*.pyc' -delete
install -D -m755 packaging/orbitarium "$tmp/usr/bin/orbitarium"
install -D -m755 packaging/orbitarium-shortcut "$tmp/usr/bin/orbitarium-shortcut"
install -D -m644 packaging/orbitarium.desktop "$tmp/usr/share/applications/orbitarium.desktop"
install -D -m644 packaging/orbitarium.svg "$tmp/usr/share/icons/hicolor/scalable/apps/orbitarium.svg"
cat > "$tmp/DEBIAN/control" <<'EOF'
Package: orbitarium
Version: 0.2.0
Architecture: all
Section: education
Priority: optional
Maintainer: Orbitarium
Depends: python3 (>= 3.10), python3-tk, python3-pil.imagetk, libgl1
Recommends: python3-venv, xdg-user-dirs
Description: Native universe atlas, observing gallery and physics lab
 Explore J2000 planetary orbits, a true-scale toggle, an N-body sandbox and
 Schwarzschild light rays, with a real-time OpenGL 3.3 deep-sky viewport,
 credited observations and optional local AI exhibits.
 .
 The 3D viewport needs Pyglet 2.1 or newer. The atlas works without it.
EOF
mkdir -p dist
dpkg-deb --root-owner-group --build "$tmp" dist/orbitarium_0.2.0_all.deb
