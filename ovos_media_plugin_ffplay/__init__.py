from typing import List, Optional

from ovos_media_plugin_ffplay.ffplay import FFPlayAudioPlayer
from ovos_plugin_manager.templates.media import AudioPlayerBackend, PlaybackEvent


class FFPlayOCPAudioService(AudioPlayerBackend):
    """
        FFPlay Audio backend
    """
    can_pause = True

    def __init__(self, config, bus=None):
        super().__init__(config, bus)
        self.ffplay = FFPlayAudioPlayer(on_track_start=self.on_track_start,
                                        on_track_end=self.on_track_end,
                                        on_track_error=self.on_track_error)
        self.normal_volume = self.config.get('initial_volume', 100)
        self.low_volume = self.config.get('low_volume', 50)
        self._loaded_uri = None

    @property
    def can_seek(self) -> bool:
        """True when the length of the track is known: ffplay cannot seek in
        a live stream."""
        return (self.get_track_length() or -1) > 0

    def supported_uris(self) -> List[str]:
        """List of supported uri types.

        Returns:
            list: Supported uri's
        """
        return ['file', 'http', 'https']

    def on_track_start(self, uri: str = ""):
        # not _loaded_uri: the host can load the next track during play()
        self.report(PlaybackEvent.TRACK_START, uri=self.ffplay.media_path)

    def on_track_end(self, uri: str, returncode: int):
        """Called from the thread of the track when ffplay exits by itself."""
        if returncode:
            self.report(PlaybackEvent.ERROR, uri=uri,
                        error=f"ffplay exited with code {returncode}")
        else:
            self.report(PlaybackEvent.END_OF_MEDIA, uri=uri)

    def on_track_error(self, uri: str, error: str):
        """Called from the thread of the track when ffplay cannot open it."""
        self.report(PlaybackEvent.ERROR, uri=uri, error=error)

    def load_track(self, uri: str, metadata: dict = None) -> bool:
        """Load a track for playback.

        ffplay has no separate load step - spawning *is* playing - so this
        just records the uri to play and reports nothing; the daemon owns
        the LOADED_MEDIA transition on the True return.
        """
        self._loaded_uri = uri
        return True

    def play(self):
        try:
            self.ffplay.play(self._loaded_uri)
        except (OSError, ValueError) as e:  # no ffplay binary, or a uri that is no argument
            self.report(PlaybackEvent.ERROR, error=str(e), uri=self._loaded_uri)

    def _stop(self) -> bool:
        """The process is dead and reaped when the player returns, so STOPPED
        is reported here: it can never follow the start of a later track."""
        uri = self.ffplay.stop()
        if uri is None:
            return False
        self.report(PlaybackEvent.STOPPED, uri=uri)
        return True

    def pause(self):
        self.ffplay.pause()

    def resume(self):
        self.ffplay.resume()

    def get_track_length(self) -> Optional[int]:
        """Milliseconds, -1 for a stream, None when nothing plays or ffplay
        did not open the track yet."""
        return self.ffplay.media_length

    def get_track_position(self) -> Optional[int]:
        """Milliseconds, None when nothing plays."""
        return self.ffplay.playback_time if self.ffplay.process else None

    def set_track_position(self, milliseconds: int):
        if self.can_seek:
            self.ffplay.set_track_position(milliseconds / 1000)

    def lower_volume(self):
        self.ffplay.set_volume(self.low_volume)

    def restore_volume(self):
        self.ffplay.set_volume(self.normal_volume)


if __name__ == "__main__":
    from ovos_utils.fakebus import FakeBus

    url = "https://github.com/OpenVoiceOS/ovos-skill-easter-eggs/raw/refs/heads/dev/sounds/sing/drnimpo-robots.mp3"

    ffplay = FFPlayOCPAudioService({}, bus=FakeBus())
    ffplay.bind_event_reporter(lambda event, **data: print(event, data))
    ffplay.load_track(url)
    ffplay.play()
    from ovos_utils import wait_for_exit_signal

    wait_for_exit_signal()
