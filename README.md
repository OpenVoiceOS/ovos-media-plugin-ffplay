# ovos-media-plugin-ffplay

<!-- agent-hint
covers: what the plugin does, install, configuration for ovos-media and ovos-audio, one Python example
source: pyproject.toml, ovos_media_plugin_ffplay/__init__.py, ovos_media_plugin_ffplay/audio.py, ovos_media_plugin_ffplay/ffplay.py
generated: no
verify: python3 docs/check_examples.py
see: docs/index.md
-->

This [OpenVoiceOS](https://github.com/OpenVoiceOS) plugin plays audio with `ffplay`, the player of FFmpeg.
It is a playback backend for [ovos-media](https://github.com/OpenVoiceOS/ovos-media) and for the legacy audio service of [ovos-audio](https://github.com/OpenVoiceOS/ovos-audio).
It plays sound only. For a video file, you hear the audio track.

## Install

```bash
uv pip install --prerelease=allow ovos-media-plugin-ffplay
```

The plugin needs a prerelease of `ovos-plugin-manager`, so the command needs `--prerelease=allow`.

1. Run the command in the environment that runs ovos-media or ovos-audio.
2. Install FFmpeg. The `ffplay` command must be on the `PATH`.
3. Restart ovos-media or ovos-audio.

The plugin needs `ovos-plugin-manager` 3.2.4a1 or later, below 4.
Use a release of ovos-media or ovos-audio that accepts that range.

## Configuration

ovos-media loads the plugin with no configuration.
To make it the preferred audio player, add this to `mycroft.conf`:

```json
{
  "enable_old_audioservice": false,
  "media": {
    "preferred_audio_services": ["ffplay"]
  }
}
```

The legacy audio service of ovos-audio needs a backend entry:

```json
{
  "Audio": {
    "default-backend": "ffplay",
    "backends": {
      "ffplay": {"type": "ovos_ffplay", "active": true}
    }
  }
}
```

The plugin reads two keys from its entry:

| Key | Default | Effect |
| :--- | :--- | :--- |
| `initial_volume` | `100` | The volume that comes back after the plugin lowers it. It does not set the volume of the first track. |
| `low_volume` | `50` | The volume while OpenVoiceOS speaks. The legacy service also uses it while OpenVoiceOS listens. |

## Example

The player class also works without OpenVoiceOS services.
Replace the path with an audio file or a URL.

```python
from ovos_media_plugin_ffplay.ffplay import FFPlayAudioPlayer

player = FFPlayAudioPlayer()
player.play("/path/to/music.mp3", volume=60)
player.wait_for_end_of_playback()
```

## Documentation

| Page | What you get there |
| :--- | :--- |
| [Configuration](docs/configuration.md) | Entry points, backend names and every key that selects or tunes the plugin |
| [Playback](docs/playback.md) | Events, position, seek, pause, volume and limits |
| [Python API](docs/python.md) | The methods, properties and callbacks of `FFPlayAudioPlayer` |
| [OVOS technical manual: media plugins](https://openvoiceos.github.io/beta-technical-manual/media-plugins/) | The other playback plugins |

## License

Apache License 2.0. See [LICENSE](LICENSE).
