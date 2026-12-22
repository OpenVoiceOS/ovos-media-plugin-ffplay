"""The events of FFPlayOCPAudioService for a track that does not open, a start
that fails over a playing track, and a verb of another thread during play().

The stderr lines are the ones that ffplay 5.1.9 and n9.1 write.
"""
import threading
import time

import pytest
from ovos_plugin_manager.templates.media import PlaybackEvent
from ovos_utils.fakebus import FakeBus

from fake_ffplay import FakePopen
from ovos_media_plugin_ffplay import FFPlayOCPAudioService
from ovos_media_plugin_ffplay.audio import FFPlayAudioService

A = "http://example.com/a.mp3"
B = "http://example.com/b.mp3"


@pytest.fixture
def popen():
    fake = FakePopen()
    patcher = fake.patch()
    yield fake
    fake.end_all()
    patcher.stop()


def make_backend():
    backend = FFPlayOCPAudioService({})
    events = []
    backend.bind_event_reporter(
        lambda event, **data: events.append((event, data.get("uri"))))
    return backend, events


def start(backend, uri):
    backend.load_track(uri)
    backend.play()


class AfterFirstRelease:
    """The lock of the player. `action` runs once, right after the first
    release: a verb of another thread that waited for the lock."""

    def __init__(self, lock, action):
        self._lock = lock
        self._action = action

    def __enter__(self):
        return self._lock.__enter__()

    def __exit__(self, *exc):
        self._lock.__exit__(*exc)
        action, self._action = self._action, None
        if action:
            action()


def play_with(backend, action):
    """play() of track A, with `action` between its spawn and its report."""
    backend.load_track(A)
    backend.ffplay._lock = AfterFirstRelease(backend.ffplay._lock, action)
    backend.play()


# a track that does not open: ffplay writes the reason and exits with code 0

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="ovos-media-plugin-ffplay#15")
@pytest.mark.parametrize("line", [
    f"{A}: Server returned 404 Not Found\n",
    f"Failed to open file '{A}' or configure filtergraph\n",
], ids=["not-opened", "no-audio-device"])
def test_track_that_does_not_open_reports_error(popen, line):
    backend, _ = make_backend()
    events = []
    backend.bind_event_reporter(lambda event, **data: events.append((event, data)))
    start(backend, A)
    popen.processes[-1].stderr.write("[tcp @ 0x7f5f] a line of a protocol\n")
    popen.processes[-1].stderr.write(line)
    popen.processes[-1].exit(0)
    popen.settle()
    assert events[1:] == [(PlaybackEvent.ERROR, {"uri": A, "error": line.strip()})]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="ovos-media-plugin-ffplay#15")
def test_missing_file_reports_error_with_the_real_ffplay(monkeypatch, tmp_path):
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    uri = f"file://{tmp_path}/missing.mp3"
    backend, events = make_backend()
    start(backend, uri)
    deadline = time.monotonic() + 10
    while len(events) < 2 and time.monotonic() < deadline:
        time.sleep(0.05)
    assert events == [(PlaybackEvent.TRACK_START, uri), (PlaybackEvent.ERROR, uri)]


def test_damaged_track_that_plays_reports_its_end(popen):
    backend, events = make_backend()
    start(backend, A)
    popen.processes[-1].stderr.write("[mp3float @ 0x7f51] Header missing\n")
    popen.processes[-1].exit(0)
    popen.settle()
    assert events[1:] == [(PlaybackEvent.END_OF_MEDIA, A)]


# a start that fails over a playing track

@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason="ovos-media-plugin-ffplay#17")
def test_pause_after_a_failed_start_does_nothing(popen):
    backend, events = make_backend()
    start(backend, A)
    popen.fail_next = FileNotFoundError("ffplay")
    start(backend, B)
    backend.pause()
    assert events[-1] == (PlaybackEvent.ERROR, B)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="ovos-media-plugin-ffplay#17")
def test_failed_volume_change_does_not_silence_the_next_track(popen):
    backend, events = make_backend()
    start(backend, A)
    popen.fail_next = OSError("no memory")
    with pytest.raises(OSError):
        backend.lower_volume()
    start(backend, B)
    popen.processes[-1].exit(0)
    popen.settle()
    assert events[1:] == [(PlaybackEvent.TRACK_START, B),
                          (PlaybackEvent.END_OF_MEDIA, B)]


def test_end_after_a_volume_change(popen):
    backend, events = make_backend()
    start(backend, A)
    backend.lower_volume()
    assert len(popen.processes) == 2
    popen.processes[-1].exit(0)
    popen.settle()
    assert events == [(PlaybackEvent.TRACK_START, A), (PlaybackEvent.END_OF_MEDIA, A)]


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="ovos-media-plugin-ffplay#17")
def test_legacy_stop_without_a_callback(popen):
    service = FFPlayAudioService({}, FakeBus())
    service.load_track(A)
    service.play()
    service.stop()
    assert not popen.processes[-1].running


# a verb of another thread between the spawn and the report of the start

def test_stop_during_play_ends_with_stopped(popen):
    backend, events = make_backend()
    play_with(backend, backend.stop)
    assert events == [(PlaybackEvent.STOPPED, A)]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="ovos-media-plugin-ffplay#19")
def test_switch_during_play_reports_one_start(popen):
    backend, events = make_backend()
    play_with(backend, lambda: start(backend, B))
    assert events == [(PlaybackEvent.TRACK_START, B)]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="ovos-media-plugin-ffplay#19")
def test_load_during_play_does_not_rename_the_start(popen):
    backend, events = make_backend()
    play_with(backend, lambda: backend.load_track(B))
    assert events == [(PlaybackEvent.TRACK_START, A)]
