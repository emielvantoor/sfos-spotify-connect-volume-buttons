%global _rpmformat 4
%global _binary_payload w9.gzdio
%global patchdir /usr/share/patchmanager/patches/%{name}
%global unit spotify-volume-helper.service
Name: spotify-connect-volume-buttons
Version: 0.4.2
Release: 1
Summary: Forward volume keys to Android Spotify on Sailfish OS
License: LicenseRef-Unspecified
BuildArch: noarch
Source5: main.qml
Source0: patch.json
Source1: unified_diff.patch
Source2: spotify-volume-helper.py
Source3: spotify-volume-helper.service
Source4: org.example.SpotifyVolume.conf
Requires: patchmanager
Requires: python3-dbus
Requires: python3-gobject
Requires: systemd
Requires: dbus
Requires(pre): patch

%description
Experimental Patchmanager patch and privileged AppSupport helper for
Sailfish OS 5.2.0.23. Activate manually in Patchmanager after installation.

%prep
# Embed the diff so compatibility can be checked before installing any files.
echo "patch --dry-run --forward --batch -d / -p1 <<'END_PATCH' || exit 1" > pre.sh
cat %{SOURCE1} >> pre.sh
echo END_PATCH >> pre.sh

%install
install -Dm644 %{SOURCE5} %{buildroot}%{patchdir}/main.qml
install -Dm644 %{SOURCE0} %{buildroot}%{patchdir}/patch.json
install -Dm644 %{SOURCE1} %{buildroot}%{patchdir}/unified_diff.patch
install -Dm755 %{SOURCE2} %{buildroot}/usr/libexec/spotify-volume-helper.py
install -Dm644 %{SOURCE3} %{buildroot}/usr/lib/systemd/system/%{unit}
install -Dm644 %{SOURCE4} %{buildroot}/etc/dbus-1/system.d/org.example.SpotifyVolume.conf

%pre -f pre.sh

%post
dbus-send --system --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.ReloadConfig
systemctl daemon-reload
if [ "$1" -eq 1 ]; then
    systemctl enable %{unit} && systemctl start %{unit}
else
    systemctl try-restart %{unit}
fi

%preun
if [ "$1" -eq 0 ]; then
    systemctl stop %{unit}
    systemctl disable %{unit}
fi

%postun
systemctl daemon-reload
if [ "$1" -eq 0 ]; then
    dbus-send --system --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.ReloadConfig
fi

%files
%{patchdir}
/usr/libexec/spotify-volume-helper.py
/usr/lib/systemd/system/%{unit}
/etc/dbus-1/system.d/org.example.SpotifyVolume.conf
