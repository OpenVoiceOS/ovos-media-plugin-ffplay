import ctypes
import re
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from typing import Callable, List, Optional

from ovos_utils.log import LOG

Callback = Callable[[], None]  # for typing
EndCallback = Callable[[str, int], None]  # (media_path, exit code)
ErrorCallback = Callable[[str, str], None]  # (media_path, message of ffplay)

# what ffplay writes to stderr: the header of the opened media, and a status
# line with its clock about 30 times per second ("nan" before the first sound)
_DURATION = re.compile(r"  Duration: (?:N/A|(\d+):(\d\d):(\d\d\.\d+))"
                       r"(?:, start: (-?\d+\.\d+))?")
_CLOCK = re.compile(r" *(-?\d+\.\d+) (?:M-A|A-V|M-V|   ):")


def _die_with_parent() -> None:
    """``preexec_fn`` of the ffplay child: the kernel kills it when the
    thread that started it ends, so a killed daemon leaves no ffplay behind."""
    _libc.prctl(1, signal.SIGKILL)  # 1 is PR_SET_PDEATHSIG


try:
    _libc = ctypes.CDLL("libc.so.6") if sys.platform.startswith("linux") else None
except OSError:  # a Linux with another libc
    _libc = None


class FFPlayAudioPlayer:
    """
    A simple media player class that uses `ffplay` (part of ffmpeg) to play audio or video.

    Requirements:
        - ffmpeg must be installed on your system and accessible in the PATH.
        - `ffplay` command should be available.

    Methods:
        - play(media_path: str): Starts playing the media from the specified path.
        - pause(): Pauses the media.
        - resume(): Resumes the media if it was paused.
        - stop(): Stops the media playback.
        - is_media_playing() -> bool: Checks if the media is currently playing.
        - playback_time -> int: Returns the current playback time in milliseconds.
    """

    def __init__(self,
                 on_track_start: Optional[Callback] = None,
                 on_track_end: Optional[EndCallback] = None,
                 on_pause: Optional[Callback] = None,
                 on_resume: Optional[Callback] = None,
                 on_track_error: Optional[ErrorCallback] = None) -> None:
        """
        Initializes the FFPlayMediaPlayer with default values.

        on_track_error is called in place of on_track_end for a track that
        ffplay could not open. Without it, such a track calls on_track_end
        with exit code 0, the exit code of ffplay.
        """
        self.process: Optional[subprocess.Popen] = None
        self._start_ts: float = 0.0
        self._playback_time_accumulator: float = 0.0
        self.is_playing: threading.Event = threading.Event()
        self.end_of_media: threading.Event = threading.Event()
        self.media_path: Optional[str] = None
        self.on_track_start = on_track_start
        self.on_track_end = on_track_end
        self.on_pause = on_pause
        self.on_resume = on_resume
        self.on_track_error = on_track_error
        self._volume = 100
        self._length: Optional[int] = None
        # play() and stop() each end the turn of the track before them. The
        # thread of an ended turn reports nothing, so a late exit never
        # touches the state of the track that follows.
        self._lock = threading.Lock()
        self._turn: int = 0

    @property
    def volume(self) -> int:
        """0 to 100"""
        return min(100, max(0, self._volume))

    @property
    def playback_time(self) -> int:
        """
        Returns the current playback time in milliseconds: the last clock that
        ffplay wrote, plus the time since then if the media is playing. It
        does not move until ffplay plays the first sound.

        Returns:
            int: The current playback time in milliseconds.
        """
        delta = 0
        if self._start_ts and self.is_playing.is_set():
            delta = time.time() - self._start_ts
        return int((self._playback_time_accumulator + delta) * 1000)

    @property
    def track_length(self) -> int:
        """
        The duration of the audio in milliseconds. It is a placeholder, the
        position plus 1, when media_length gives no duration.
        """
        length = self.media_length
        return length if length and length > 0 else self.playback_time + 1

    @property
    def media_length(self) -> Optional[int]:
        """
        The duration of the media in milliseconds, -1 for a stream with no
        duration, None when nothing plays or ffplay did not open it yet.
        """
        return self._length if self.process else None

    def play(self, media_path: str,
             start_time: float = 0,
             volume: Optional[int] = None) -> None:
        """
        Starts playing the media from the specified file path or URL.

        Args:
            media_path (str): The path or URL to the media file to play.
            start_time (int): position to start playback in seconds
            volume (int): volume from 1 to 100
        """
        self._start(media_path, start_time, volume, self.on_track_start)

    def _start(self, media_path: str, start_time: float, volume: Optional[int],
               on_start: Optional[Callback], paused: bool = False) -> None:
        """Start ffplay in place of the running process.

        on_start is None when the process continues the same track, for a
        seek or a volume change: the length stays known.
        """
        volume = self._volume if volume is None else volume
        volume = min(100, max(0, volume))
        cmd = ['ffplay', '-hide_banner', '-loglevel', 'info', '-volume', str(volume)]
        if start_time:
            cmd += ['-ss', str(start_time)]
        cmd += ['-nodisp', '-autoexit', '-vn', media_path]
        with self._lock:
            self._turn += 1
            turn = self._turn
            self._kill()
            self.is_playing.clear()  # stays clear when ffplay does not start
            self.media_path = media_path
            if on_start:
                self._length = None
            self._volume = volume
            self.end_of_media.clear()
            started = Future()
            announced = threading.Event()
            threading.Thread(target=self._run,
                             args=(cmd, media_path, turn, started, announced),
                             daemon=True).start()
            self.process = started.result()
            self._start_ts = 0  # until the first clock of ffplay
            self._playback_time_accumulator = start_time
            if paused:
                self.process.send_signal(signal.SIGSTOP)
            else:
                self.is_playing.set()
        try:
            # Not under the lock: the callback can call a verb. A turn that
            # another thread ended meanwhile reports no start.
            if on_start and turn == self._turn:
                on_start()
        except Exception:
            LOG.exception("on_track_start callback failed")
        finally:
            announced.set()

    def _kill(self) -> None:
        """Kill the running process and reap it. The caller holds the lock."""
        if self.process:
            self.process.kill()
            self.process.wait()  # reap now, a killed child is never reaped by anyone else
            self.process = None

    def _run(self, cmd: List[str], media_path: str, turn: int,
             started: Future, announced: threading.Event) -> None:
        """Start ffplay, wait for its exit, then call the end-of-track callback.

        One thread does both, because the child dies with the thread that
        started it. The end is reported after the start, and only while
        the turn is current.
        """
        try:
            process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.PIPE,
                                       text=True, errors="replace",
                                       preexec_fn=_die_with_parent if _libc else None)
        except Exception as e:  # play() waits for the result: hand over every failure
            started.set_exception(e)
            return
        started.set_result(process)
        # ffplay exits with code 0 when it cannot open the media or the
        # audio device; only these lines tell it. The other lines are about
        # a stream that plays, for example a damaged one.
        open_errors = (f"{media_path}: ", "Failed to open file '")
        error = None
        clock_offset = 0.0  # the clock of a broadcast stream starts anywhere
        with process.stderr as lines:
            for line in lines:
                if line.startswith(open_errors):
                    error = line.strip()
                elif match := _CLOCK.match(line):
                    self._set_clock(turn, float(match[1]) - clock_offset)
                elif match := _DURATION.match(line):
                    hours, minutes, seconds, start = match.groups()
                    clock_offset = float(start or 0)
                    with self._lock:
                        if turn == self._turn:
                            self._length = -1 if hours is None else round(1000 * (
                                int(hours) * 3600 + int(minutes) * 60 + float(seconds)))
        returncode = process.wait()
        announced.wait()
        with self._lock:
            if turn != self._turn:
                return
            self.process = None
            self.is_playing.clear()
            self.end_of_media.set()
        try:
            if error and self.on_track_error:
                self.on_track_error(media_path, error)
            elif self.on_track_end:
                self.on_track_end(media_path, returncode)
        except Exception:
            LOG.exception("end of track callback failed")

    def _set_clock(self, turn: int, seconds: float) -> None:
        with self._lock:
            if turn == self._turn and self.is_playing.is_set():
                self._playback_time_accumulator = max(0.0, seconds)
                self._start_ts = time.time()

    def wait_for_end_of_playback(self):
        self.end_of_media.wait()

    def pause(self) -> None:
        """
        Pauses the media by sending the SIGSTOP signal to the process.
        """
        with self._lock:
            if not self.is_playing.is_set():
                return
            self.process.send_signal(signal.SIGSTOP)  # Send SIGSTOP signal to pause the process
            self._playback_time_accumulator = self.playback_time / 1000
            self.is_playing.clear()
            self._start_ts = 0
        if self.on_pause:
            try:
                self.on_pause()
            except Exception:
                LOG.exception("on_pause callback failed")

    def resume(self) -> None:
        """
        Resumes the media by sending the SIGCONT signal to the process.
        """
        with self._lock:
            if not self.process or self.is_playing.is_set():
                return
            self.process.send_signal(signal.SIGCONT)  # Send SIGCONT signal to resume the process
            self.is_playing.set()  # the next clock of ffplay moves the position
            self._start_ts = time.time()
        if self.on_resume:
            try:
                self.on_resume()
            except Exception:
                LOG.exception("on_resume callback failed")

    def stop(self) -> Optional[str]:
        """Kill the `ffplay` process and reap it.

        Returns:
            the media path of the stopped track, or None if none was playing.
            The end-of-track callback is not called for it.
        """
        with self._lock:
            if not self.process:
                return None
            self._turn += 1
            self._kill()
            self.is_playing.clear()
            self.end_of_media.set()
            self._playback_time_accumulator = self._start_ts = 0
            return self.media_path

    def set_track_position(self, seconds: float):
        """
        go to position in seconds. A paused track stays paused.
          Args:
                seconds (float): number of seconds of final position
        """
        if self.process:
            self._start(self.media_path, seconds, self._volume, on_start=None,
                        paused=not self.is_playing.is_set())

    def set_volume(self, volume: int):
        """
        go to position in seconds
          Args:
                seconds (float): number of seconds of final position
        """
        if self.is_playing.is_set():
            self._start(self.media_path, self.playback_time / 1000, volume,
                        on_start=None)
        else:
            self._volume = volume

if __name__ == "__main__":
    # Example usage: playing an MP3 file from a URL
    url = "https://github.com/OpenVoiceOS/ovos-skill-easter-eggs/raw/refs/heads/dev/sounds/sing/drnimpo-robots.mp3"

    # Create player instance
    player = FFPlayAudioPlayer()

    # Play media
    player.play(url, volume=100)
    print(f"Playback time: {player.playback_time} ms")
    time.sleep(5)
    print(f"Playback time: {player.playback_time} ms")

    # Pause media
    player.pause()
    time.sleep(2)
    print(f"Playback time: {player.playback_time} ms")

    # Resume media
    player.resume()
    time.sleep(1)
    player.set_track_position(65)
    print(f"Playback time: {player.playback_time} ms")
    print(f"Volume: {player.volume}")
    time.sleep(3)
    player.set_volume(30)
    print(f"Volume: {player.volume}")
    time.sleep(6)
    player.set_volume(70)
    print(f"Volume: {player.volume}")
    player.wait_for_end_of_playback()
