#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
chmod 755 "$tmp"
stage="$tmp/usr/share/orbitarium"
install -d "$tmp/DEBIAN" "$stage"
install -m644 app.py gpu.py physics.py tours.py README.md "$stage/"
cp -R assets vendor "$stage/"
find "$stage" -type d -name __pycache__ -prune -exec rm -rf {} +
install -D -m755 packaging/orbitarium "$tmp/usr/bin/orbitarium"
install -D -m755 packaging/orbitarium-shortcut "$tmp/usr/bin/orbitarium-shortcut"
install -D -m644 packaging/orbitarium.desktop "$tmp/usr/share/applications/orbitarium.desktop"
install -D -m644 packaging/orbitarium.svg "$tmp/usr/share/icons/hicolor/scalable/apps/orbitarium.svg"
cat > "$tmp/DEBIAN/control" <<'EOF'
Package: orbitarium
Version: 0.1.0
Architecture: all
Section: education
Priority: optional
Maintainer: Orbitarium
Depends: python3 (>= 3.10), python3-tk, python3-pil.imagetk, libgl1
Recommends: xdg-user-dirs
Description: Native universe atlas, observing gallery and physics lab
 Explore approximate planetary orbits and Schwarzschild light rays with an
 OpenGL viewport, credited observations, and optional local AI exhibits.
EOF
mkdir -p dist
dpkg-deb --root-owner-group --build "$tmp" dist/orbitarium_0.1.0_all.deb
