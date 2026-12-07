"""MediaBackend v2 conformance of FFPlayOCPAudioService, with ovoscope's harness.

The ffplay process is a fake that runs until the test ends it.
"""
import threading

from ovos_utils.fakebus import FakeBus
from ovoscope.media_backend import MediaBackendConformanceHarness

from ovos_plugin_manager.templates.media import PlaybackEvent

from fake_ffplay import FakePopen
from ovos_media_plugin_ffplay import FFPlayOCPAudioService


class TestFFPlayConformance(MediaBackendConformanceHarness):
    SUPPORTS_PAUSE = True
    SUPPORTS_FAILED_START = True
    SUPPORTS_LATE_EVENT = True
    CHECK_FAILED_START_ORDER = True
    CHECK_RESUME_NO_TRACK_START = True
    CHECK_FAILED_START_WHILE_PLAYING = True
    CHECK_STOP_WHILE_PAUSED = True
    CHECK_REPLAY = True
    REQUIRE_STOPPED = True

    def setUp(self):
        self.popen = FakePopen()
        self._first_track_ends_in_switch = False
        self.addCleanup(self.popen.patch().stop)
        super().setUp()
        # after setUp, so that it runs before the shutdown of the backend
        self.addCleanup(self.popen.end_all)

    def make_backend(self):
        return FFPlayOCPAudioService({}, bus=FakeBus())

    def finish_track(self):
        self.popen.processes[-1].exit(0)

    def fail_track(self):
        self.popen.processes[-1].exit(1)

    def fail_next_start(self):
        self.popen.fail_next = FileNotFoundError("ffplay")

    def start(self, uri):
        """Track A ends by itself while track B is about to start.

        The monitor of A has seen the exit and waits before it reports;
        late_event_from() releases it.
        """
        if self._first_track_ends_in_switch and uri == self.uri_b:
            first = self.popen.processes[-1]
            first.hold = threading.Event()
            first.exit(0)
            assert first.at_hold.wait(self.event_timeout), "monitor A did not wait"
        return super().start(uri)

    def late_event_from(self, uri):
        self.popen.processes[0].hold.set()

    def settle(self):
        self.popen.settle()

    def test_late_event_carries_earlier_uri(self):
        self._first_track_ends_in_switch = True
        super().test_late_event_carries_earlier_uri()

    def test_stop_after_late_end_stops_current_track(self):
        self._first_track_ends_in_switch = True
        self.start(self.uri_a)
        self.start(self.uri_b)
        self.late_event_from(self.uri_a)
        self.settle()
        stopped = self.backend.stop()
        self.assertTrue(stopped and not self.popen.processes[-1].running,
                        f"stop() returned {stopped}; the player of track B "
                        f"runs: {self.popen.processes[-1].running}")

    def test_late_end_does_not_take_stop_of_current_track(self):
        self._first_track_ends_in_switch = True
        self.start(self.uri_a)
        self.start(self.uri_b)
        mark = self.recorder.mark()
        self.backend.stop()
        self.late_event_from(self.uri_a)
        self.settle()
        events = self.recorder.since(mark)
        self.assertEqual([(e, d.get("uri")) for e, d in events],
                         [(PlaybackEvent.STOPPED, self.uri_b)],
                         self._describe(self.recorder.since(0)))

    def test_stop_reports_stopped_before_it_returns(self):
        """ovos-media reads a STOPPED as a stop of the current track, so it
        must never follow the start of the next one."""
        self.start(self.uri_a)
        mark = self.recorder.mark()
        self.assertTrue(self.backend.stop())
        self.assertEqual([(e, d.get("uri")) for e, d in self.recorder.since(mark)],
                         [(PlaybackEvent.STOPPED, self.uri_a)])
        self.start(self.uri_b)
        self.settle()
        self.assertEqual([(e, d.get("uri")) for e, d in self.recorder.since(mark)],
                         [(PlaybackEvent.STOPPED, self.uri_a),
                          (PlaybackEvent.TRACK_START, self.uri_b)])

    def test_stop_names_the_playing_track_not_the_loaded_one(self):
        self.start(self.uri_a)
        self.backend.load_track(self.uri_b)
        mark = self.recorder.mark()
        self.backend.stop()
        self.assertEqual([(e, d.get("uri")) for e, d in self.recorder.since(mark)],
                         [(PlaybackEvent.STOPPED, self.uri_a)])

    def test_end_is_reported_after_the_start(self):
        """ffplay exits before play() has reported the start."""
        report_start = self.backend.ffplay.on_track_start

        def slow_start():
            self.popen.processes[-1].exit(0)
            self.popen.processes[-1].wait()
            # the thread of the track has the exit: give it time to report
            self.recorder.wait_for(PlaybackEvent.END_OF_MEDIA, mark, 0.3)
            report_start()

        self.backend.ffplay.on_track_start = slow_start
        mark = self.recorder.mark()
        self.backend.load_track(self.uri_a)
        self.backend.play()
        self.wait_event(PlaybackEvent.END_OF_MEDIA, mark)
        self.assertEqual([e for e, _ in self.recorder.since(mark)],
                         [PlaybackEvent.TRACK_START, PlaybackEvent.END_OF_MEDIA])

    def test_resume_after_stop_does_nothing(self):
        self.start(self.uri_a)
        self.backend.stop()
        self.settle()
        mark = self.recorder.mark()
        self.backend.resume()
        self.assertEqual(self.recorder.since(mark), [])

    def test_stop_before_play_does_not_stop_next_track(self):
        self.assertTrue(self.backend.load_track(self.uri_a))
        self.assertFalse(self.backend.stop())
        mark = self.start(self.uri_a)
        self.finish_track()
        self.assertEqual(self.wait_event(PlaybackEvent.END_OF_MEDIA, mark),
                         {"uri": self.uri_a})
