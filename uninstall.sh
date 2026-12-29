#!/bin/sh
set -eu

if [ "$(id -u)" != 0 ]; then
    echo "Run this script from a root shell on the Sailfish phone." >&2
    exit 1
fi

printf 'Is the patch inactive in Patchmanager and any required UI restart complete? [y/N] '
read -r answer
case "$answer" in
    y|Y|yes|YES) ;;
    *) echo "Cancelled. Deactivate the patch first."; exit 1 ;;
esac

if [ -f /etc/systemd/system/spotify-volume-helper.service ]; then
    systemctl disable --now spotify-volume-helper.service
fi
rm -f /usr/libexec/spotify-volume-helper.py
rm -f /etc/systemd/system/spotify-volume-helper.service
rm -f /etc/dbus-1/system.d/org.example.SpotifyVolume.conf
rm -f /usr/share/patchmanager/patches/spotify-connect-volume-buttons/patch.json
rm -f /usr/share/patchmanager/patches/spotify-connect-volume-buttons/main.qml
rm -f /usr/share/patchmanager/patches/spotify-connect-volume-buttons/unified_diff.patch
patch_dir=/usr/share/patchmanager/patches/spotify-connect-volume-buttons
if [ -d "$patch_dir" ]; then
    rmdir "$patch_dir" || echo "Leaving the patch directory in place." >&2
fi
dbus-send --system --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.ReloadConfig
systemctl daemon-reload
echo "Spotify volume helper and patch files removed."
