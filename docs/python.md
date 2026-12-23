# Python API

<!-- agent-hint
covers: the FFPlayAudioPlayer class, its methods, properties, callbacks and ffplay options
source: ovos_media_plugin_ffplay/ffplay.py
generated: no
verify: python3 docs/check_examples.py
see: playback.md
-->

This page is for programs that use `FFPlayAudioPlayer` to play audio without ovos-media or ovos-audio.

## Example

Replace the path with an audio file or a URL.

```python
import time

from ovos_media_plugin_ffplay.ffplay import FFPlayAudioPlayer


def ended(media_path, returncode):
    print("ended", media_path, returncode)


def failed(media_path, error):
    print("failed", media_path, error)


player = FFPlayAudioPlayer(on_track_end=ended, on_track_error=failed)
player.play("/path/to/music.mp3", volume=60)
time.sleep(5)
player.pause()
player.resume()
player.set_track_position(65)
player.set_volume(30)
print(player.playback_time, player.volume)
player.wait_for_end_of_playback()
```

## Methods

| Method | What it does |
| :--- | :--- |
| `play(media_path, start_time=0, volume=None)` | Stops the running track and plays `media_path`. `start_time` is in seconds. With no `volume`, the last volume applies. |
| `pause()` | Pauses the track. |
| `resume()` | Continues a paused track. |
| `stop()` | Kills `ffplay`. Returns the path of the stopped track, or `None` when no track ran. |
| `set_track_position(seconds)` | Moves to a position in the running track. |
| `set_volume(volume)` | Sets the volume, from 0 to 100. |
| `wait_for_end_of_playback()` | Blocks until the track ends or stops. Call it after `play()`. |

`play()` raises `OSError` when `ffplay` cannot start, for example when it is not installed.

## Properties

| Property | Value |
| :--- | :--- |
| `playback_time` | The position in milliseconds. |
| `media_length` | The length in milliseconds, `-1` for a stream, `None` when nothing plays or the media is not open. |
| `track_length` | The same length, or the position plus 1 when `media_length` gives no positive number. |
| `volume` | The volume, from 0 to 100. |

## Callbacks

Give the callbacks to the constructor. Each one is optional.

| Callback | Arguments | When |
| :--- | :--- | :--- |
| `on_track_start` | none | `play()` started `ffplay`. A seek or a volume change does not call it. |
| `on_track_end` | `media_path`, `returncode` | `ffplay` exited by itself. `stop()` does not call it. |
| `on_pause` | none | `pause()` paused the track. |
| `on_resume` | none | `resume()` continued the track. |
| `on_track_error` | `media_path`, `error` | `ffplay` could not open the track or the audio device. It replaces `on_track_end` for that track. |

Without `on_track_error`, such a track calls `on_track_end` with exit code 0.
`on_track_end` and `on_track_error` run in a thread of the player.
The player logs an exception that a callback raises.

## The ffplay command

The player runs `ffplay` with these options, and then the media path.

| ffplay option | Purpose |
| :--- | :--- |
| `-hide_banner` | No version banner. |
| `-loglevel` | Level `info`, which carries the clock and the length. |
| `-volume` | The volume. |
| `-ss` | The start position. The player adds it only for a position other than 0. |
| `-nodisp` | No window. |
| `-autoexit` | Exit at the end of the media. |
| `-vn` | No video. |

On Linux with glibc, the kernel kills `ffplay` when your program ends.

---
[← Prev](playback.md) · [Home](index.md)
