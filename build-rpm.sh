#!/bin/sh
set -eu
CDPATH='' cd -P "$(dirname "$0")"
if ! command -v rpmbuild >/dev/null 2>&1; then
    echo "Missing rpmbuild. On CachyOS or Arch, run: sudo pacman -S --needed rpm-tools" >&2
    exit 1
fi
python3 -B -m unittest discover -s tests
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
mkdir "$build/SOURCES"
cp main.qml patch.json unified_diff.patch helper/spotify-volume-helper.* helper/org.example.SpotifyVolume.conf "$build/SOURCES/"
rpmbuild -bb --define "_tmppath $build" --define "_dbpath $build/db" --define "_topdir $build" \
    --define "_rpmdir $build/RPMS" rpm/spotify-connect-volume-buttons.spec
mkdir -p dist/noarch
for package in "$build"/RPMS/noarch/*.rpm; do
    rpmkeys --dbpath "$build/db" --checksig --nosignature "$package"
    mv "$package" dist/noarch/
    printf 'Built %s/dist/noarch/%s\n' "$PWD" "${package##*/}"
done
