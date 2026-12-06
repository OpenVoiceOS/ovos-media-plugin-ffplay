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
        self.popen.fail_next = True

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

    def test_stop_reported_after_the_next_start_is_stopped(self):
        """The monitor of A reports its stop after B started and cleared
        the stop flag of the template."""
        gate, at_gate = threading.Event(), threading.Event()
        self.addCleanup(gate.set)
        report_end = self.backend.ffplay.on_track_end

        def held_end(uri, returncode, stopped):
            at_gate.set()
            assert gate.wait(self.event_timeout), "the end of A was not released"
            report_end(uri, returncode, stopped)

        self.backend.ffplay.on_track_end = held_end
        self.start(self.uri_a)
        self.assertTrue(self.backend.stop())
        self.assertTrue(at_gate.wait(self.event_timeout), "monitor A did not report")
        self.backend.ffplay.on_track_end = report_end
        self.start(self.uri_b)
        mark = self.recorder.mark()
        gate.set()
        self.settle()
        self.assertEqual([(e, d.get("uri")) for e, d in self.recorder.since(mark)],
                         [(PlaybackEvent.STOPPED, self.uri_a)],
                         self._describe(self.recorder.since(0)))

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
