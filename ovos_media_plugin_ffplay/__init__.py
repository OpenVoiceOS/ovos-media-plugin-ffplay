from typing import List, Optional

from ovos_media_plugin_ffplay.ffplay import FFPlayAudioPlayer
from ovos_plugin_manager.templates.media import AudioPlayerBackend, PlaybackEvent


class FFPlayOCPAudioService(AudioPlayerBackend):
    """
        FFPlay Audio backend
    """
    can_seek = False
    can_pause = True

    def __init__(self, config, bus=None):
        super().__init__(config, bus)
        self.ffplay = FFPlayAudioPlayer(on_track_start=self.on_track_start,
                                        on_track_end=self.on_track_end)
        self.normal_volume = self.config.get('initial_volume', 100)
        self.low_volume = self.config.get('low_volume', 50)
        self._loaded_uri = None

    def supported_uris(self) -> List[str]:
        """List of supported uri types.

        Returns:
            list: Supported uri's
        """
        return ['file', 'http', 'https']

    def on_track_start(self, uri: str = ""):
        self.report(PlaybackEvent.TRACK_START, uri=self._loaded_uri)

    def on_track_end(self, uri: str, returncode: Optional[int]):
        """Called from the monitor thread of FFPlayAudioPlayer when the
        process of the current track exits: at its natural end, after a
        stop(), or because the uri was bad or unreachable.

        ``returncode`` is None when stop() ended the process. A nonzero code
        is an ERROR, never an end of media. report_track_end() is the only
        place that tells STOPPED from END_OF_MEDIA, so never call it from
        _stop().
        """
        error = f"ffplay exited with code {returncode}" if returncode else None
        self.report_track_end(uri=uri, error=error)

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
        except OSError as e:
            self.report(PlaybackEvent.ERROR, error=str(e), uri=self._loaded_uri)

    def _stop(self) -> bool:
        return self.ffplay.stop()

    def pause(self):
        self.ffplay.pause()

    def resume(self):
        self.ffplay.resume()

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
