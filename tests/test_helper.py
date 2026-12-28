import importlib.util
import pathlib
import subprocess
import sys
import types
import unittest
from unittest import mock


dbus_stub = types.ModuleType("dbus")
service_stub = types.ModuleType("dbus.service")
mainloop_stub = types.ModuleType("dbus.mainloop")
glib_stub = types.ModuleType("dbus.mainloop.glib")
gi_stub = types.ModuleType("gi")
repository_stub = types.ModuleType("gi.repository")
service_stub.Object = object
service_stub.method = lambda *args, **kwargs: lambda function: function
glib_stub.DBusGMainLoop = lambda **kwargs: None
dbus_stub.service = service_stub


class DBusException(Exception):
    def __init__(self, message, **kwargs):
        super().__init__(message)


dbus_stub.exceptions = types.SimpleNamespace(DBusException=DBusException)
repository_stub.GLib = types.SimpleNamespace()
stub_modules = {
    "dbus": dbus_stub,
    "dbus.service": service_stub,
    "dbus.mainloop": mainloop_stub,
    "dbus.mainloop.glib": glib_stub,
    "gi": gi_stub,
    "gi.repository": repository_stub,
}

path = pathlib.Path(__file__).resolve().parents[1] / "helper" / "spotify-volume-helper.py"
spec = importlib.util.spec_from_file_location("spotify_volume_helper", path)
helper = importlib.util.module_from_spec(spec)
with mock.patch.dict(sys.modules, stub_modules):
    spec.loader.exec_module(helper)

SPOTIFY = (
    "topResumedActivity=ActivityRecord{1899cfb u0 "
    "com.spotify.music/com.spotify.nowplaying.NowPlayingActivity t615}"
)


class HelperTests(unittest.TestCase):
    def setUp(self):
        daemon = types.SimpleNamespace(GetNameOwner=lambda name: ":1.5")
        self.service = types.SimpleNamespace(bus_daemon=daemon)

    def forward(self, direction="down", sender=":1.5"):
        return helper.SpotifyVolume.Forward(self.service, direction, sender=sender)

    @mock.patch.object(helper.subprocess, "run")
    def test_spotify_receives_volume_key(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY, stderr=""),
            subprocess.CompletedProcess([], 0),
        ]
        self.assertTrue(self.forward("up"))
        self.assertEqual(
            run.call_args.args[0],
            [helper.ATTACH, "/system/bin/input", "keyevent", "24"],
        )

    @mock.patch.object(helper.subprocess, "run")
    def test_down_uses_android_volume_down(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY, stderr=""),
            subprocess.CompletedProcess([], 0),
        ]
        self.assertTrue(self.forward("down"))
        self.assertEqual(run.call_args.args[0][-1], "25")

    @mock.patch.object(helper.subprocess, "run")
    def test_other_android_app_is_not_forwarded(self, run):
        run.return_value = subprocess.CompletedProcess(
            [], 0, stdout=SPOTIFY.replace("com.spotify.music", "other.app"), stderr=""
        )
        self.assertFalse(self.forward())
        self.assertEqual(run.call_count, 1)

    @mock.patch.object(helper.subprocess, "run")
    def test_spotify_only_in_background_is_not_forwarded(self, run):
        output = SPOTIFY.replace("topResumedActivity", "mFocusedApp")
        run.return_value = subprocess.CompletedProcess([], 0, stdout=output, stderr="")
        self.assertFalse(self.forward())
        self.assertEqual(run.call_count, 1)

    @mock.patch.object(helper.subprocess, "run")
    def test_inspection_failure_uses_normal_volume(self, run):
        run.side_effect = subprocess.TimeoutExpired("dumpsys", 5)
        self.assertFalse(self.forward())

    @mock.patch.object(helper.subprocess, "run")
    def test_injection_timeout_does_not_repeat_the_change(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY, stderr=""),
            subprocess.TimeoutExpired("input", 5),
        ]
        self.assertTrue(self.forward())

    @mock.patch.object(helper.subprocess, "run")
    def test_non_compositor_cannot_send_keys(self, run):
        with self.assertRaises(helper.dbus.exceptions.DBusException):
            self.forward(sender=":1.99")
        run.assert_not_called()

    @mock.patch.object(helper.subprocess, "run")
    def test_invalid_direction_is_rejected(self, run):
        with self.assertRaises(helper.dbus.exceptions.DBusException):
            self.forward("invalid")
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
