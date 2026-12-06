import ctypes
import os
import signal
import subprocess
import sys
import threading
import time
from typing import Optional, Callable

Callback = Callable[[], None]  # for typing
EndCallback = Callable[[str, Optional[int]], None]  # (media_path, exit code)


def _die_with_parent() -> None:
    """``preexec_fn`` for the ffplay child: ask the kernel to SIGKILL it if
    this process dies without a chance to kill it itself (e.g. ``kill -9``
    on the daemon) - without this, an orphaned ffplay child gets reparented
    to init and plays to completion instead of dying with its parent.

    ``PR_SET_PDEATHSIG`` (prctl arg 1) is Linux-only and best-effort: if the
    parent is itself later reparented (e.g. by a supervisor doing its own
    double-fork), the signal is not reapplied. Any failure to set it (no
    libc.so.6, non-Linux) is silently ignored rather than blocking playback
    over a defense-in-depth safety net.
    """
    try:
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        libc.prctl(1, signal.SIGKILL)  # 1 == PR_SET_PDEATHSIG
    except Exception:
        pass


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
                 on_resume: Optional[Callback] = None) -> None:
        """
        Initializes the FFPlayMediaPlayer with default values.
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
        self._callbacks_enabled = True
        self._volume = 100
        # Every play() takes a new turn. The monitor of an older turn ends
        # silently, so a late exit never touches the state of the newer track.
        self._lock = threading.Lock()
        self._turn: int = 0
        self._stopped_turn: int = 0

    @property
    def volume(self) -> int:
        """0 to 100"""
        return min(100, max(0, self._volume))

    @property
    def playback_time(self) -> int:
        """
        Returns the current playback time in milliseconds. If the media is playing,
        the time elapsed since the last start is added to the accumulated playback time.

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
        getting the duration of the audio in milliseconds
        """
        return self.playback_time + 1  # TODO - parse stdout from ffplay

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
        volume = volume or self._volume
        volume = min(100, max(0, volume))
        if start_time:
            cmd = ['ffplay', '-volume', str(volume), '-ss', str(start_time), '-nodisp', '-autoexit', '-vn', media_path]
        else:
            cmd = ['ffplay', '-volume', str(volume), '-nodisp', '-autoexit', '-vn', media_path]
        with self._lock:
            self._turn += 1
            turn = self._turn
            self._kill()
            self.media_path = media_path
            self._volume = volume
            self.end_of_media.clear()
            # Redirect stdout and stderr to /dev/null to avoid buffer overflow.
            # preexec_fn is Linux-only best-effort (see _die_with_parent); on
            # other platforms the child is spawned without it.
            process = self.process = subprocess.Popen(
                cmd,
                stdout=open(os.devnull, 'w'),  # Redirect stdout to /dev/null
                stderr=open(os.devnull, 'w'),  # Redirect stderr to /dev/null
                preexec_fn=_die_with_parent if sys.platform.startswith("linux") else None
            )
            self.is_playing.set()
            self._start_ts = time.time()
            self._playback_time_accumulator = start_time
            threading.Thread(target=self._monitor_playback,
                             args=(process, media_path, turn),
                             daemon=True).start()
        if self.on_track_start and self._callbacks_enabled:
            try:
                self.on_track_start()
            except Exception as e:
                print(f"Error in on_track_start callback: {e}")

    def _kill(self) -> None:
        """Kill the running process and reap it. The caller holds the lock."""
        if self.process:
            self.process.kill()
            self.process.wait()  # reap now, a killed child is never reaped by anyone else
            self.process = None

    def _monitor_playback(self, process, media_path: str, turn: int) -> None:
        """Wait for ``process`` to exit, then call the end-of-track callback.

        A turn that a newer play() replaced reports nothing. The exit code
        passed on is None when stop() ended the process.
        """
        returncode = process.wait()
        with self._lock:
            if turn != self._turn:
                return
            if turn == self._stopped_turn:
                returncode = None
            self.process = None
            self.is_playing.clear()
            self.end_of_media.set()
        if self.on_track_end and self._callbacks_enabled:
            try:
                self.on_track_end(media_path, returncode)
            except Exception as e:
                print(f"Error in on_track_end callback: {e}")

    def wait_for_end_of_playback(self):
        self.end_of_media.wait()

    def pause(self) -> None:
        """
        Pauses the media by sending the SIGSTOP signal to the process.
        """
        if self.is_playing.is_set():
            self.process.send_signal(signal.SIGSTOP)  # Send SIGSTOP signal to pause the process
            self.is_playing.clear()
            self._playback_time_accumulator += time.time() - self._start_ts
            self._start_ts = 0
            if self.on_pause and self._callbacks_enabled:
                try:
                    self.on_pause()
                except Exception as e:
                    print(f"Error in on_pause callback: {e}")

    def resume(self) -> None:
        """
        Resumes the media by sending the SIGCONT signal to the process.
        """
        if not self.is_playing.is_set():
            self.process.send_signal(signal.SIGCONT)  # Send SIGCONT signal to resume the process
            self.is_playing.set()
            self._start_ts = time.time()
            if self.on_resume and self._callbacks_enabled:
                try:
                    self.on_resume()
                except Exception as e:
                    print(f"Error in on_resume callback: {e}")

    def stop(self) -> bool:
        """
        Stops the media playback and kills the `ffplay` process.

        Returns:
            bool: True if a process was playing.
        """
        with self._lock:
            if not self.process:
                return False
            self._stopped_turn = self._turn
            self._kill()
            self.is_playing.clear()
            self.end_of_media.set()
            self._playback_time_accumulator = self._start_ts = 0
            return True

    def set_track_position(self, seconds: float):
        """
        go to position in seconds
          Args:
                seconds (float): number of seconds of final position
        """
        self._callbacks_enabled = False
        self.play(media_path=self.media_path,
                  start_time=seconds,
                  volume=self._volume)
        self._callbacks_enabled = True

    def set_volume(self, volume: int):
        """
        go to position in seconds
          Args:
                seconds (float): number of seconds of final position
        """
        if self.is_playing.is_set():
            self._callbacks_enabled = False
            self.play(media_path=self.media_path,
                      start_time=self.playback_time / 1000,
                      volume=volume)
            self._callbacks_enabled = True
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
