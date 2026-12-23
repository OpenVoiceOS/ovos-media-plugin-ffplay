# ovos-media-plugin-ffplay

This plugin adds ffplay as an audio backend for [ovos-audio](https://github.com/OpenVoiceOS/ovos-audio) and [ovos-media](https://github.com/OpenVoiceOS/ovos-media). It plays media through the `ffplay` command from FFmpeg.

## Install

`pip install ovos-media-plugin-ffplay`

## Configuration

Edit your `mycroft.conf` file to expose the ffplay backend.

```javascript
{
  "Audio": {
    "backends": {
      "ffplay": {
        "type": "ovos_ffplay",
        "active": true
      }
    }
  }
}
```

## Playback events

ovos-media gets these events from the plugin. Each event carries the uri of its track.

| Event | When |
| :--- | :--- |
| `TRACK_START` | The `ffplay` process started. ffplay opens the media after this event. |
| `END_OF_MEDIA` | ffplay played the track to its end. |
| `STOPPED` | ovos-media stopped the track. |
| `ERROR` | ffplay cannot open the media or the audio device, or the process failed. The `error` text is the message of ffplay. |

ffplay exits with code 0 when it cannot open a track. The plugin reads the error output of ffplay to find this case.

## Position, length and seek

The plugin reads the position and the length from the output of ffplay.

- The position is the clock of ffplay. It stays at the start until ffplay plays the first sound.
- The length is `None` until ffplay opens the media, and `-1` for a live stream.
- A seek starts ffplay again at the new position, so a short silence is normal. A paused track stays paused.
- `can_seek` is `True` only when the length is known. A seek in a live stream does nothing.

## Python usage

The `FFPlayAudioPlayer` class gives direct access to ffplay.

```python
import time
from ovos_media_plugin_ffplay.ffplay import FFPlayAudioPlayer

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

```

## Related projects

- [OpenVoiceOS/ovos-audio](https://github.com/OpenVoiceOS/ovos-audio): the audio service that loads this plugin
- [OpenVoiceOS/ovos-media](https://github.com/OpenVoiceOS/ovos-media): the media service that loads this plugin
