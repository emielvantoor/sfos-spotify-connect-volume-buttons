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
        INTERFACE, in_signature="s", out_signature="b", sender_keyword="sender"
    )
    def Forward(self, direction, sender=None):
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

        try:
            result = subprocess.run(
                [ATTACH, "/system/bin/dumpsys", "activity", "activities"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as error:
            logging.warning("Unable to inspect Android foreground activity: %s", error)
            return False

        if not SPOTIFY_ACTIVITY.search(result.stdout):
            return False

        try:
            subprocess.run(
                [
                    ATTACH,
                    "/system/bin/input",
                    "keyevent",
                    "24" if direction == "up" else "25",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=5,
                check=True,
            )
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
    logging.info("Spotify volume helper started")
    GLib.MainLoop().run()
    return service


if __name__ == "__main__":
    main()
