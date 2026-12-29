#!/bin/sh
set -eu

if [ "$(id -u)" != 0 ]; then
    echo "Run this script from a root shell on the Sailfish phone." >&2
    exit 1
fi

CDPATH='' cd -P "$(dirname "$0")"
umask 022

echo "Checking Python dependencies, helper tests and patch compatibility..."
if ! /usr/bin/python3 -c 'import dbus, gi; from gi.repository import GLib'; then
    echo "Install dependencies with pkcon install python3-dbus python3-gobject" >&2
    exit 1
fi
test -f tests/test_helper.py || { echo "Missing tests/test_helper.py" >&2; exit 1; }
/usr/bin/python3 -B -m unittest discover -s tests -v
patch --dry-run --forward --batch -d / -p1 < unified_diff.patch

install -Dm755 helper/spotify-volume-helper.py /usr/libexec/spotify-volume-helper.py
install -Dm644 helper/spotify-volume-helper.service /etc/systemd/system/spotify-volume-helper.service
install -Dm644 helper/org.example.SpotifyVolume.conf /etc/dbus-1/system.d/org.example.SpotifyVolume.conf
install -Dm644 patch.json /usr/share/patchmanager/patches/spotify-connect-volume-buttons/patch.json
install -Dm644 main.qml /usr/share/patchmanager/patches/spotify-connect-volume-buttons/main.qml
install -Dm644 unified_diff.patch /usr/share/patchmanager/patches/spotify-connect-volume-buttons/unified_diff.patch
dbus-send --system --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.ReloadConfig
systemctl daemon-reload
systemctl enable spotify-volume-helper.service
systemctl restart spotify-volume-helper.service
systemctl status spotify-volume-helper.service --no-pager

echo "Activate Spotify Connect volume buttons in Patchmanager and follow its UI restart instructions."
