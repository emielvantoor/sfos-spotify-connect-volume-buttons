# Spotify Connect volume buttons

> [!NOTE]
> **AI disclosure**
> AI generated the code for this patch under human direction.

Experimental Patchmanager patch for Android Spotify on Sailfish OS 5.2.0.23.
It forwards hardware volume keys to Android while Spotify is foregrounded.
Spotify selects whether the phone or the connected device changes volume.
No Spotify Web API or network access is used by this patch.

**Confirmed on device.** The hardware volume buttons work while Spotify
is in the foreground. Switching apps, using the buttons on the lock screen
and rolling back the patch still need verification.

The helper runs as root because `appsupport-attach` requires privileged access.
Its system D-Bus method accepts only requests from the Sailfish compositor,
accepts only volume-up or volume-down, and checks Android's resumed activity
before forwarding. A focus change between that check and delivery can still
misroute a key. Android can also accept a key that Spotify ignores; that case
cannot be detected reliably. Avoid using this experimental patch when reliable
volume or screenshot shortcuts are important.

## RPM installation

On a Linux host with Python 3 and rpmbuild (rpm-tools on Arch), run
`./build-rpm.sh` from the project directory. It runs the helper tests and
writes an unsigned RPM under `dist/noarch/`. The project has no declared
license, so the spec uses LicenseRef-Unspecified. Confirm licensing before
redistribution.

Use one installation method at a time. If previously installed with
install.sh, follow the manual rollback below first. Install Patchmanager
and AppSupport on the phone. Keep the patch inactive during installation,
upgrades and removal. After deactivation, follow Patchmanager's UI restart
instructions before proceeding.

Copy the RPM to the phone and run in its directory as root.

```sh
pkcon install-local ./spotify-connect-volume-buttons-0.1.0-1.noarch.rpm
systemctl status spotify-volume-helper.service --no-pager
```

The RPM checks patch compatibility before copying files and starts the
privileged helper on first install. Activate the patch in Patchmanager
and perform the playback and shortcut checks below.

To remove the RPM after deactivation, run as root.

```sh
pkcon remove spotify-connect-volume-buttons
```

## Manual installation preparation

Transfer this directory to `/home/defaultuser/MediaVolumeButtons` on the phone.
The VS Code SFTP profile is configured for this staging directory, not for
automatic installation; it does not store a password or upload on save.
Verify the SFTP client's server host key before using it. Create the staging
directory first if needed.

From a root shell on the phone, install the required Sailfish packages:

```sh
pkcon install python3-dbus python3-gobject
```

## Experimental installation

With Patchmanager installed and the patch inactive, run as root on the phone:

```sh
cd /home/defaultuser/MediaVolumeButtons
sh install.sh
```

The script checks Python dependencies, runs the helper tests and performs a
forward-only patch dry run before installing files. It then reloads D-Bus and
systemd, enables the helper and restarts it. A successful dry run does not
prove that the patch behaves correctly. If installation fails after copying
files, use the rollback steps below.

Activate the patch in Patchmanager and follow its instructions for restarting
the Sailfish UI. Check local and Connect playback, other applications, lock
screen, calls, quick presses, long presses and the screenshot shortcut. Check
helper errors with `journalctl -u spotify-volume-helper.service`.

## Manual rollback

First deactivate the patch in Patchmanager and follow its UI restart
instructions. Then stop the helper and remove its installation:

```sh
cd /home/defaultuser/MediaVolumeButtons
sh uninstall.sh
```

Confirm that the patch is inactive when prompted. The Python packages are
left installed because other software may use them.
