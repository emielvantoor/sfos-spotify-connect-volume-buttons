#!/usr/bin/python3
"""Forward volume keys to Spotify running in Android AppSupport."""

import logging
import re
import subprocess

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib


SERVICE = "org.example.SpotifyVolume"
OBJECT = "/org/example/SpotifyVolume"
INTERFACE = SERVICE
ATTACH = "/usr/sbin/appsupport-attach"
SPOTIFY_ACTIVITY = re.compile(
    r"(?m)^\s*topResumedActivity=ActivityRecord\{[^\n]*\s"
    r"com\.spotify\.music/[^\s}]+"
)


def dumpsys(*args):
    return subprocess.run(
        [ATTACH, "/system/bin/dumpsys", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=True,
    ).stdout


SPOTIFY_PROVIDER = (
    "com.spotify.music/com.spotify.connect.mediarouteproviderapi."
    "SpotifyMediaRouteProviderService"
)


def dump_records(output, header):
    """Keep fields within a single indented dumpsys record."""
    records = []
    indent = None
    for line in output.splitlines():
        text = line.lstrip()
        if not text:
            continue
        depth = len(line) - len(text)
        if indent is not None and depth > indent:
            key, sep, value = text.partition("=")
            if sep:
                records[-1][key] = value.strip()
            continue
        indent = None
        if re.fullmatch(header, text):
            indent = depth
            records.append({})
    return records


def has_spotify_route(output):
    for route in dump_records(output, "RoutingSessionInfo"):
        if (route.get("mClientPackageName") == "com.spotify.music"
                and route.get("mProviderId") == SPOTIFY_PROVIDER
                and route.get("mIsSystemSession") == "false"
                and re.fullmatch(r"\[" + re.escape(SPOTIFY_PROVIDER) + r":[^\s,\]]+\]",
                                 route.get("mSelectedRoutes", ""))):
            return True
    return False


def spotify_audio_idle(output, uid):
    # Inspect current players and focus only. Event logs contain stale entries.
    _, heading, rest = output.partition("Audio Focus stack entries")
    stack, marker, rest = rest.partition("Events log: focus commands")
    if not heading or not marker:
        logging.info("Sailfish: missing audio focus data")
        return False
    if "com.spotify.music" in stack:
        logging.info("Sailfish: Spotify has audio focus")
        return False

    players = re.search(r"(?ms)^ *players: *\n(.*?)^ *ducked players piids:", rest)
    if not players:
        logging.info("Sailfish: missing player list")
        return False

    # An idle SoundPool can coexist with a started AAudio player.
    found = False
    for line in players[1].splitlines():
        if not line.strip():
            continue
        player = re.search(r"AudioPlaybackConfiguration .*?u/pid:(\d+)/\d+ state:(\w+)", line)
        if not player:
            logging.info("Sailfish: unrecognized player entry")
            return False
        if player[1] == uid:
            if player[2] != "idle":
                logging.info("Sailfish: Spotify player state=%s", player[2])
                return False
            found = True
    logging.info("Spotify: idle players without focus" if found else "Sailfish: no Spotify players")
    return found


def spotify_is_remote(output):
    sessions = dump_records(output, r"\S+ com\.spotify\.music/\S+ \(userId=\d+\)")
    active = [
        session for session in sessions
        if session.get("package") == "com.spotify.music" and session.get("active") == "true"
    ]
    if len(active) != 1:
        logging.info("Sailfish: active Spotify sessions=%d", len(active))
        return False

    session = active[0]
    volume = session.get("volumeType", "").split(",")
    if volume[0] == "REMOTE":
        logging.info("Spotify: remote session")
        return True
    if volume[0] != "LOCAL":
        logging.info("Sailfish: unknown volume type")
        return False

    if "max=0" in {field.strip() for field in volume[1:]}:
        if has_spotify_route(dumpsys("media_router")):
            logging.info("Spotify: selected Connect route")
            return True

    # Connect can report LOCAL even with a nonzero range or no router record.
    if not re.match(r"PlaybackState \{state=PLAYING\(3\)[,}]", session.get("state", "")):
        logging.info("Sailfish: local session is not playing")
        return False
    owner = re.search(r"\bownerUid=(\d+)\b", session.get("ownerPid", ""))
    if not owner:
        logging.info("Sailfish: missing session UID")
        return False
    return spotify_audio_idle(dumpsys("audio"), owner[1])


class SpotifyVolume(dbus.service.Object):
    def __init__(self, bus):
        self.bus = bus
        self.bus_daemon = dbus.Interface(
            bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"),
            "org.freedesktop.DBus",
        )
        self.name = dbus.service.BusName(SERVICE, bus, do_not_queue=True)
        super().__init__(self.name, OBJECT)

    @dbus.service.method(
        INTERFACE, in_signature="sib", out_signature="b", sender_keyword="sender"
    )
    def Forward(self, direction, steps, direct, sender=None):
        if sender != self.bus_daemon.GetNameOwner("org.nemomobile.compositor"):
            raise dbus.exceptions.DBusException(
                "Only the Sailfish compositor may request a volume key",
                name="org.freedesktop.DBus.Error.AccessDenied",
            )
        if direction not in ("up", "down"):
            raise dbus.exceptions.DBusException(
                "Invalid volume direction",
                name="org.freedesktop.DBus.Error.InvalidArgs",
            )

        if not 1 <= steps <= 5:
            raise dbus.exceptions.DBusException(
                "Volume steps must be between 1 and 5",
                name="org.freedesktop.DBus.Error.InvalidArgs",
            )

        try:
            if not SPOTIFY_ACTIVITY.search(dumpsys("activity", "activities")):
                logging.info("Sailfish: Spotify foreground check failed")
                return False
            if not direct and not spotify_is_remote(dumpsys("media_session")):
                return False
        except (OSError, subprocess.SubprocessError) as error:
            logging.warning("Unable to inspect Android playback: %s", error)
            return False

        try:
            subprocess.run(
                [
                    ATTACH,
                    "/system/bin/input",
                    "keyevent",
                ] + ["24" if direction == "up" else "25"] * steps,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=5,
                check=True,
            )
            logging.info("Android key command completed (direct=%s)", bool(direct))
        except OSError as error:
            logging.error("Unable to start Android volume key command: %s", error)
            return False
        except subprocess.SubprocessError as error:
            logging.error("Unable to forward Android volume key: %s", error)
            # Delivery may already have occurred; avoid a second volume change.
        return True


def main():
    logging.basicConfig(level=logging.INFO)
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    service = SpotifyVolume(bus)
    logging.info("Spotify volume helper 0.4.4 started")
    GLib.MainLoop().run()
    return service


if __name__ == "__main__":
    main()
