"""The real ffplay backend, driven by a real ``OCPMediaPlayer`` on a FakeBus
through ovoscope's player harness. The ffplay process is a fake.
"""
import signal
import unittest

from ovos_utils.ocp import MediaEntry, PlaybackType, PlayerState
from ovoscope.media import OCPPlayerHarness

from fake_ffplay import FakePopen
from ovos_media_plugin_ffplay import FFPlayOCPAudioService

URI = "http://example.com/song.mp3"


def _factory(bus):
    return FFPlayOCPAudioService({}, bus)


class TestFFPlayEndToEnd(unittest.TestCase):
    def setUp(self):
        self.popen = FakePopen()
        self.addCleanup(self.popen.patch().stop)
        self.addCleanup(self.popen.end_all)

    def test_play_pause_resume_stop_through_ocp(self):
        with OCPPlayerHarness(backend_factory=_factory) as h:
            h.play(MediaEntry(uri=URI, playback=PlaybackType.AUDIO))
            h.assert_player_state(PlayerState.PLAYING)
            h.assert_now_playing_uri(URI)
            process = self.popen.processes[-1]
            self.assertEqual(process.cmd[-1], URI)

            h.pause()
            h.assert_player_state(PlayerState.PAUSED)
            self.assertEqual(process.signals, [signal.SIGSTOP])

            h.resume()
            h.assert_player_state(PlayerState.PLAYING)
            self.assertEqual(process.signals, [signal.SIGSTOP, signal.SIGCONT])

            h.stop()
            h.assert_player_state(PlayerState.STOPPED)
            # ovos-media defers a stop that comes in the first second of a track
            self.assertTrue(process.commanded.wait(5), "ffplay was not stopped")

    def test_backend_is_the_real_ffplay_plugin(self):
        with OCPPlayerHarness(backend_factory=_factory) as h:
            self.assertIsInstance(h.backend, FFPlayOCPAudioService)
            self.assertEqual(h.backend.supported_uris(),
                             ["file", "http", "https"])


if __name__ == "__main__":
    unittest.main()
