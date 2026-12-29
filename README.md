# Spotify Connect volume buttons

> [!NOTE]
> **AI disclosure**
> AI generated the code for this patch under human direction.

Experimental Patchmanager patch for Android Spotify on Sailfish OS 5.2.0.23.
With Spotify in the foreground, use your phone's volume buttons to adjust
the volume on your Spotify Connect device.

<a href="docs/pictures/1000070562.png"><img src="docs/pictures/volume-preview.png" width="240" alt="Spotify Connect volume overlay on Sailfish OS. Open the full screenshot."></a>

By default, hardware volume buttons use native Sailfish volume for local playback.
With Spotify in the foreground, the helper checks Android's media sessions
on each request. An active Spotify session with `volumeType=REMOTE` receives
keys even while paused. After a restart Spotify may report `LOCAL` with
`max=0`. Only in that case the helper also checks `dumpsys media_router`
for a selected Spotify Connect route in a non-system Spotify routing session.
For any remaining LOCAL session marked PLAYING, the helper checks Android
audio activity regardless of the volume range or provider listing. It infers remote
playback only when Spotify has no audio focus and at least one player for
its session UID exists, with all such players idle. This heuristic can
misclassify transitions and adds one AppSupport query in this case. Missing or unreadable sessions
fall back to Sailfish. No Spotify Web API or network access is needed.

For diagnosis, run `journalctl -fu spotify-volume-helper.service` as root
and press a volume button once. The helper logs the routing decision and
whether the Android command completed. Command completion cannot confirm
that the remote device changed volume.

**Device verification.** AppSupport dumps confirmed the local and remote
volume types. Test taps and holds in both modes, switch devices without
restarting Spotify, and check responsiveness, app switching and lock-screen
behaviour. Test restarting Spotify during remote playback before opening track details.

The helper runs as root because `appsupport-attach` requires privileged access.
Its system D-Bus method accepts only requests from the Sailfish compositor,
accepts only volume-up or volume-down, and checks Android's resumed activity
before forwarding. A focus change between that check and delivery can still
misroute a key. Android can also accept a key that Spotify ignores; that case
cannot be detected reliably. Avoid using this experimental patch when reliable
volume or screenshot shortcuts are important.

## Release notes

### v0.4.4 (experimental)

**Rapid taps and held buttons**

While the helper is busy, repeated taps in Android apps no longer build up
a queue. A held button resumes once the helper is ready. A released volume-up
tap never waits behind another request. One volume-down tap can follow a
pending volume-up request if the helper replies within 350 ms of release.
A new press replaces that correction. This also affects Android apps that
fall back to native volume.

Commands already sent can still take effect after release. Start with one
step per press and test rapid taps at low volume.

**Sailfish screenshot shortcut**

Press both volume buttons together and hold for the Sailfish screenshot
shortcut. In foreground Android apps the patch waits up to 200 ms for the
second button before sending a volume request. Releasing a single button
sooner sends the request immediately. If the second button arrives later,
the first volume change may already have reached Spotify.

Run `node tests/volume-keys.test.cjs` to simulate button handling. On the
phone, test both button orders with Spotify open and check that one
screenshot is saved, volume stays unchanged and the next tap still works.

### v0.4.2 (experimental)

Changes since v0.1.0 for Sailfish OS 5.2.0.23 with AppSupport and Patchmanager.

- **Automatic volume routing.** Local playback now uses native Sailfish
  volume controls by default. With Spotify in the foreground, the helper
  checks the playback device on every request and forwards volume keys to
  active Connect sessions, even when paused. If it cannot determine the
  target, it falls back to Sailfish.
- **Configurable volume steps.** Choose 1–5 steps per remote button press
  or hold repeat in [Volume settings](#volume-settings). Patchmanager saves
  your preference. The default is 1.
- **Improved detection after a restart.** The helper checks for additional
  signs of Connect playback when Android reports a local session. Detection
  can still be inaccurate while switching devices.
- **Optional direct forwarding.** If detection misses a Connect session,
  enable **Always send volume keys to Spotify**. While Spotify is in the
  foreground, the step count can then affect local playback too.
- **Diagnostics and testing.** The helper now logs routing decisions and
  command results. The expanded suite includes 20 automated helper tests.
  Long presses, app switching and lock-screen behavior still need device testing.

**Upgrading from v0.1.0** requires updating the helper and patch together
because the D-Bus interface changed. Deactivate the patch and follow
Patchmanager's UI restart instructions before [installing the RPM](#rpm-installation).
Reactivate the patch after installation.

### v0.1.0 (experimental) — December 28, 2026

The initial release added hardware volume button support for Android
Spotify on Sailfish OS 5.2.0.23 with AppSupport and Patchmanager.

- **Volume control.** While Spotify was in the foreground, the patch
  forwarded volume keys to Android. Spotify chose whether to adjust the
  phone or the connected device. The patch required no Spotify Web API
  credentials or network access.
- **Background helper.** A privileged systemd service accepted volume
  requests only from the Sailfish compositor and checked that Spotify
  was in the foreground before forwarding each key.
- **Installation.** The release included an RPM, manual installation
  and removal scripts, and automated helper tests.

On-device testing confirmed that the buttons worked with Spotify in the
foreground. App switching, lock-screen behavior, screenshot shortcuts
and rollback remained unverified at release.

## Volume settings

In Settings, open Patchmanager and tap **Spotify Connect volume buttons**.
Choose 1–5 steps per press (default 1). The setting is saved when you release
the slider and applies to each remote press and hold repeat. The connected
device determines the size of each step. Local volume is unaffected in automatic mode.

If Connect playback continues after restarting Spotify but Android reports
no active route, enable **Always send volume keys to Spotify**. This skips
route detection while Spotify is in the foreground. Spotify chooses the
target, so the step count can also affect local playback. Turn the switch
off to restore automatic routing. About remains below the switch.

Upgrade the helper and patch together because the D-Bus call now includes
the step count and forwarding mode. After upgrading, test both directions at 1 and 2 steps at
low volume, check a hold, then reopen settings to verify persistence.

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
pkcon install-local ./spotify-connect-volume-buttons-0.4.4-1.noarch.rpm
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

Copy the project files to any folder on the phone. The installation and
rollback examples use `/home/defaultuser/MediaVolumeButtons`. Replace that
path with the folder you chose in both `cd` commands.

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
