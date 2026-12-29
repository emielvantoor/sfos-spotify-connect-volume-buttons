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


# Relevant lines from the two Jolla AppSupport captures.
SESSION = """    spotify-media-session com.spotify.music/spotify-media-session/6 (userId=0)
      ownerPid=6814, ownerUid=10069, userId=0
      package=com.spotify.music
      active=true
      state=PlaybackState {state=PLAYING(3), position=95709}
      volumeType={route}, controlType=ABSOLUTE, max=24, current=15, volumeControlId={control}
"""
STACK = """  HeadsetMediaButton com.android.server.telecom/HeadsetMediaButton/1 (userId=0)
    package=com.android.server.telecom
    active=false
    volumeType=LOCAL, controlType=ABSOLUTE, max=0, current=0, volumeControlId=null
  Sessions Stack - have 1 sessions:
"""
REMOTE = SESSION.replace("{route}", "REMOTE").replace("{control}", "com.spotify.music/SpotifyMediaRouteProviderService:example")
LOCAL = SESSION.replace("{route}", "LOCAL").replace("{control}", "null")


RESTARTED = LOCAL.replace("max=24, current=15", "max=0, current=0")
ROUTER = """        ProviderServiceProxy - package: com.spotify.music, bound: true
          {provider}:device | Desktop
          Active routing sessions:
            RoutingSessionInfo
              mClientPackageName=com.spotify.music
              mProviderId={provider}
              mSelectedRoutes=[{provider}:device]
              volume(current=9, max=24, handling=VARIABLE(1))
              mIsSystemSession=false
""".format(provider="com.spotify.music/com.spotify.connect.mediarouteproviderapi.SpotifyMediaRouteProviderService")


NO_ROUTE = ROUTER.split("RoutingSessionInfo")[0] + "<no active routing sessions>"
AUDIO = """Audio Focus stack entries (last is top of stack):
No external focus policy
Events log: focus commands as seen by MediaFocusControl
requestAudioFocus() callingPack=com.spotify.music
PlaybackActivityMonitor dump time: 20:33:41
  players:
  AudioPlaybackConfiguration piid:1 type:android.media.SoundPool u/pid:1000/245 state:idle
  AudioPlaybackConfiguration piid:2 type:android.media.SoundPool u/pid:10069/2387 state:idle
  ducked players piids:
"""
STARTED = "  AudioPlaybackConfiguration piid:3 type:AAudio u/pid:10069/2387 state:started"


class HelperTests(unittest.TestCase):
    def setUp(self):
        daemon = types.SimpleNamespace(GetNameOwner=lambda name: ":1.5")
        self.service = types.SimpleNamespace(bus_daemon=daemon)

    def forward(self, direction="down", sender=":1.5", steps=1, direct=False):
        return helper.SpotifyVolume.Forward(self.service, direction, steps, direct, sender=sender)

    @mock.patch.object(helper.subprocess, "run")
    def test_direct_mode_skips_route_detection(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
            subprocess.CompletedProcess([], 0),
        ]
        self.assertTrue(self.forward(direct=True, steps=2))
        self.assertEqual(run.call_args.args[0],
                         [helper.ATTACH, "/system/bin/input", "keyevent", "25", "25"])

    @mock.patch.object(helper.subprocess, "run")
    def test_direct_mode_still_requires_compositor_and_foreground_spotify(self, run):
        with self.assertRaises(helper.dbus.exceptions.DBusException):
            self.forward(direct=True, sender=":1.99")
        run.assert_not_called()
        run.return_value = subprocess.CompletedProcess([], 0, stdout="")
        self.assertFalse(self.forward(direct=True))
        self.assertEqual(run.call_count, 1)

    @mock.patch.object(helper.subprocess, "run")
    def test_restart_with_selected_connect_route(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
            subprocess.CompletedProcess([], 0, stdout=STACK + RESTARTED),
            subprocess.CompletedProcess([], 0, stdout=ROUTER),
            subprocess.CompletedProcess([], 0),
        ]
        self.assertTrue(self.forward(steps=2))
        self.assertEqual(run.call_args_list[2].args[0],
                         [helper.ATTACH, "/system/bin/dumpsys", "media_router"])
        self.assertEqual(run.call_args.args[0],
                         [helper.ATTACH, "/system/bin/input", "keyevent", "25", "25"])

    @mock.patch.object(helper.subprocess, "run")
    def test_restart_without_route_checks_current_audio(self, run):
        playing = AUDIO.replace("  ducked", STARTED + "\n  ducked")
        focused = AUDIO.replace("No external", "pack: com.spotify.music -- uid: 10069\nNo external")
        for audio, expected in (
            (AUDIO, True), (playing, False), (focused, False),
            (playing.replace("10069/2387 state:started", "100690/2387 state:started"), True),
            (AUDIO.replace("10069/", "9999/"), False),
            (AUDIO.split("ducked")[0], False), ("", False),
            (subprocess.TimeoutExpired("audio", 5), False),
        ):
            with self.subTest(audio=audio):
                run.reset_mock()
                run.side_effect = [
                    subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
                    subprocess.CompletedProcess([], 0, stdout=STACK + RESTARTED),
                    subprocess.CompletedProcess([], 0, stdout=NO_ROUTE),
                    subprocess.CompletedProcess([], 0, stdout=audio)
                    if isinstance(audio, str) else audio,
                    subprocess.CompletedProcess([], 0),
                ]
                self.assertEqual(self.forward(), expected)
                self.assertEqual(run.call_args_list[3].args[0][-1], "audio")
                self.assertEqual(run.call_count, 5 if expected else 4)

    @mock.patch.object(helper.subprocess, "run")
    def test_paused_without_route_does_not_infer_remote(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
            subprocess.CompletedProcess([], 0, stdout=STACK + RESTARTED.replace("PLAYING(3)", "PAUSED(2)")),
            subprocess.CompletedProcess([], 0, stdout=NO_ROUTE),
        ]
        self.assertFalse(self.forward())

    @mock.patch.object(helper.subprocess, "run")
    def test_nonzero_local_range_checks_audio_without_router(self, run):
        for session in (LOCAL, LOCAL + REMOTE.replace("com.spotify.music", "other.app")):
            run.side_effect = [
                subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
                subprocess.CompletedProcess([], 0, stdout=STACK + session),
                subprocess.CompletedProcess([], 0, stdout=AUDIO),
                subprocess.CompletedProcess([], 0),
            ]
            self.assertTrue(self.forward())
            self.assertEqual(run.call_args_list[-2].args[0][-1], "audio")

    @mock.patch.object(helper.subprocess, "run")
    def test_missing_provider_still_checks_audio(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
            subprocess.CompletedProcess([], 0, stdout=STACK + RESTARTED),
            subprocess.CompletedProcess([], 0, stdout="MediaRoute2ProviderWatcher"),
            subprocess.CompletedProcess([], 0, stdout=AUDIO),
            subprocess.CompletedProcess([], 0),
        ]
        self.assertTrue(self.forward())

    @mock.patch.object(helper.subprocess, "run")
    def test_restart_without_confirmed_route_uses_phone(self, run):
        empty = ROUTER.replace(helper.SPOTIFY_PROVIDER + ":device]", "]")
        other = ROUTER.replace("mClientPackageName=com.spotify.music", "mClientPackageName=other")
        for router in (
            "", ROUTER.split("Active routing sessions:")[0], empty, other, empty + other,
            ROUTER.replace("mIsSystemSession=false", "mIsSystemSession=true"),
            ROUTER.replace("mProviderId=com.spotify.music", "mProviderId=other"),
            ROUTER.replace("mSelectedRoutes=[com.spotify.music", "mSelectedRoutes=[other"),
            subprocess.TimeoutExpired("media_router", 5),
        ):
            with self.subTest(router=router):
                run.reset_mock()
                run.side_effect = [
                    subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
                    subprocess.CompletedProcess([], 0, stdout=STACK + RESTARTED),
                    subprocess.CompletedProcess([], 0, stdout=router)
                    if isinstance(router, str) else router,
                    subprocess.CompletedProcess([], 0, stdout=AUDIO.replace("  ducked", STARTED + "\n  ducked")),
                ]
                self.assertFalse(self.forward())
                self.assertEqual(run.call_count, 4 if isinstance(router, str) else 3)

    @mock.patch.object(helper.subprocess, "run")
    def test_spotify_receives_volume_key(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY, stderr=""),
            subprocess.CompletedProcess([], 0, stdout=STACK + REMOTE),
            subprocess.CompletedProcess([], 0),
        ]
        self.assertTrue(self.forward("up"))
        self.assertEqual(
            run.call_args.args[0],
            [helper.ATTACH, "/system/bin/input", "keyevent", "24"],
        )

    @mock.patch.object(helper.subprocess, "run")
    def test_step_count_batches_remote_keys(self, run):
        for direction, code, steps in (("up", "24", 3), ("down", "25", 5)):
            run.side_effect = [
                subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
                subprocess.CompletedProcess([], 0, stdout=STACK + REMOTE),
                subprocess.CompletedProcess([], 0),
            ]
            self.assertTrue(self.forward(direction, steps=steps))
            self.assertEqual(run.call_args.args[0],
                             [helper.ATTACH, "/system/bin/input", "keyevent"] + [code] * steps)

    @mock.patch.object(helper.subprocess, "run")
    def test_invalid_steps_are_rejected_before_inspection(self, run):
        for steps in (-1, 0, 6):
            with self.assertRaises(helper.dbus.exceptions.DBusException):
                self.forward(steps=steps)
        run.assert_not_called()

    @mock.patch.object(helper.subprocess, "run")
    def test_down_uses_android_volume_down(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=SPOTIFY, stderr=""),
            subprocess.CompletedProcess([], 0, stdout=STACK + REMOTE),
            subprocess.CompletedProcess([], 0),
        ]
        self.assertTrue(self.forward("down"))
        self.assertEqual(run.call_args.args[0][-1], "25")

    @mock.patch.object(helper.subprocess, "run")
    def test_local_or_uncertain_route_uses_normal_volume(self, run):
        other = REMOTE.replace("com.spotify.music", "other.app")
        for session in (
            other, REMOTE + LOCAL, LOCAL.replace("ownerUid", "missingUid"),
            REMOTE.replace("active=true", "active=false"),
            REMOTE.replace("volumeType=REMOTE", "volumeType=UNKNOWN"),
            LOCAL.split("      volumeType")[0] + other,
            "", "invalid output", subprocess.TimeoutExpired("media_session", 5),
            subprocess.CalledProcessError(1, "media_session"),
        ):
            with self.subTest(session=session):
                run.reset_mock()
                run.side_effect = [
                    subprocess.CompletedProcess([], 0, stdout=SPOTIFY),
                    subprocess.CompletedProcess([], 0, stdout=STACK + session)
                    if isinstance(session, str) else session,
                ]
                self.assertFalse(self.forward(steps=5))
                self.assertEqual(run.call_count, 2)
                self.assertEqual(run.call_args.args[0], [
                    helper.ATTACH, "/system/bin/dumpsys", "media_session"
                ])

    @mock.patch.object(helper.subprocess, "run")
    def test_paused_remote_then_local_rechecks_route(self, run):
        foreground = subprocess.CompletedProcess([], 0, stdout=SPOTIFY)
        run.side_effect = [
            foreground,
            subprocess.CompletedProcess([], 0, stdout=STACK + REMOTE.replace("PLAYING(3)", "PAUSED(2)")),
            subprocess.CompletedProcess([], 0),
            foreground,
            subprocess.CompletedProcess([], 0, stdout=STACK + LOCAL),
            subprocess.CompletedProcess([], 0, stdout=AUDIO.replace("  ducked", STARTED + "\n  ducked")),
        ]
        self.assertTrue(self.forward())
        self.assertFalse(self.forward())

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
            subprocess.CompletedProcess([], 0, stdout=STACK + REMOTE),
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
