"""Position, length and seek of the ffplay backends.

The stderr lines are the ones that ffplay 5.1.9 and n9.1 write: the header of
the opened media, then a status line with the clock about 30 times per second.
"""
import signal
import time

import pytest
from ovos_plugin_manager.templates.media import PlaybackEvent
from ovos_utils.fakebus import FakeBus

from fake_ffplay import TIMEOUT, FakePopen
from ovos_media_plugin_ffplay import FFPlayOCPAudioService
from ovos_media_plugin_ffplay.audio import FFPlayAudioService

A = "http://example.com/a.mp3"


@pytest.fixture
def popen():
    fake = FakePopen()
    patcher = fake.patch()
    yield fake
    fake.end_all()
    patcher.stop()


@pytest.fixture
def backend(popen):
    backend = FFPlayOCPAudioService({})
    backend.events = []
    backend.bind_event_reporter(
        lambda event, **data: backend.events.append((event, data.get("uri"))))
    backend.load_track(A)
    backend.play()
    return backend


def write(popen, *lines):
    """Write to the stderr of the last process, and wait until it is read."""
    stderr = popen.processes[-1].stderr
    for line in lines:
        stderr.write(line)
    deadline = time.monotonic() + TIMEOUT
    while not stderr.drained() and time.monotonic() < deadline:
        time.sleep(0.005)
    assert stderr.drained()


def header(duration="00:03:20.50", start="0.025057"):
    return (f"Input #0, mp3, from '{A}':\n",
            f"  Duration: {duration}, start: {start}, bitrate: 128 kb/s\n")


def clock(seconds):
    return f"{seconds:7.2f} M-A:  0.000 fd=   0 aq=    8KB vq=    0KB sq=    0B \n"


NAN = "    nan M-A:    nan fd=   0 aq=    8KB vq=    0KB sq=    0B \n"


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_length_and_position_of_a_track(popen, backend):
    write(popen, *header(), NAN, clock(12.0))
    assert backend.get_track_length() == 200500
    assert 11900 <= backend.get_track_position() < 13000
    assert backend.can_seek


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_position_stays_zero_until_ffplay_plays(popen, backend):
    write(popen, *header(), NAN)
    time.sleep(0.05)
    assert backend.get_track_position() == 0


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_position_starts_at_zero_for_a_stream_with_a_clock_offset(popen, backend):
    write(popen, *header(start="5001.389089"), clock(5003.4))
    assert 1900 <= backend.get_track_position() < 3000


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_stream_has_a_position_and_no_length(popen, backend):
    write(popen, *header(duration="N/A", start="0.000000"), clock(7.0))
    assert backend.get_track_length() == -1
    assert backend.get_track_position() >= 7000
    assert not backend.can_seek
    backend.set_track_position(3000)
    assert len(popen.processes) == 1


def test_nothing_is_known_when_nothing_plays(popen, backend):
    write(popen, *header(), clock(1.0))
    backend.stop()
    assert backend.get_track_length() is None
    assert backend.get_track_position() is None
    assert not backend.can_seek


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_seek_restarts_ffplay_and_reports_nothing(popen, backend):
    write(popen, *header(), clock(1.0))
    backend.set_track_position(60000)
    first, second = popen.processes
    assert not first.running
    assert second.cmd[second.cmd.index("-ss") + 1] == "60.0"
    assert backend.get_track_position() == 60000
    assert backend.get_track_length() == 200500
    second.exit(0)
    popen.settle()
    assert backend.events == [(PlaybackEvent.TRACK_START, A),
                              (PlaybackEvent.END_OF_MEDIA, A)]


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_seek_of_a_paused_track_stays_paused(popen, backend):
    write(popen, *header(), clock(1.0))
    backend.pause()
    backend.set_track_position(60000)
    second = popen.processes[-1]
    assert second.signals == [signal.SIGSTOP]
    time.sleep(0.05)
    assert backend.get_track_position() == 60000
    backend.resume()
    assert second.signals == [signal.SIGSTOP, signal.SIGCONT]


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_volume_change_continues_at_the_clock_of_ffplay(popen, backend):
    write(popen, *header(), clock(30.0))
    backend.lower_volume()
    cmd = popen.processes[-1].cmd
    assert 29.9 <= float(cmd[cmd.index("-ss") + 1]) < 31
    assert backend.get_track_length() == 200500


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_legacy_service_reports_the_length(popen):
    service = FFPlayAudioService({}, FakeBus())
    service.load_track(A)
    service.play()
    write(popen, *header(), clock(1.0))
    assert service.get_track_length() == 200500


@pytest.mark.xfail(strict=True, raises=(AssertionError, TypeError, ValueError),
                   reason="ovos-media-plugin-ffplay#16")
def test_seek_with_the_real_ffplay(monkeypatch, tmp_path):
    """A seek near the end of a 30 s track: it ends soon after."""
    import wave
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    path = str(tmp_path / "silence.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(2 * 8000 * 30))
    backend = FFPlayOCPAudioService({})
    events = []
    backend.bind_event_reporter(lambda event, **data: events.append(event))

    def wait_for(condition):
        deadline = time.monotonic() + 10
        while not condition() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert condition()

    backend.load_track(path)
    backend.play()
    wait_for(lambda: backend.get_track_position())
    assert backend.get_track_length() == 30000
    backend.set_track_position(28500)
    wait_for(lambda: backend.get_track_position() > 28600)
    wait_for(lambda: PlaybackEvent.END_OF_MEDIA in events)
    assert events == [PlaybackEvent.TRACK_START, PlaybackEvent.END_OF_MEDIA]
