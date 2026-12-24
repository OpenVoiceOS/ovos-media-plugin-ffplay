# Playback

<!-- agent-hint
covers: playback events, position, length, seek, pause, volume and limits
source: ovos_media_plugin_ffplay/__init__.py, ovos_media_plugin_ffplay/audio.py, ovos_media_plugin_ffplay/ffplay.py
generated: no
verify: python3 docs/check_examples.py
see: configuration.md, python.md
-->

This page tells you what the plugin does while a track plays, and where its limits are.

## Events in ovos-media

Each event carries the URI of its track.

| Event | When |
| :--- | :--- |
| `TRACK_START` | The `ffplay` process started. The event does not wait until `ffplay` opens the media. |
| `END_OF_MEDIA` | `ffplay` played the track to its end. |
| `STOPPED` | ovos-media stopped the track. |
| `ERROR` | `ffplay` did not start, could not open the track, or failed. |

The `error` text of `ERROR` depends on the cause:

- `ffplay` cannot open the media or the audio device: the message of `ffplay`. `ffplay` exits with code 0 in this case, so the plugin reads its error output.
- `ffplay` exits with another code: `ffplay exited with code <code>`.
- `ffplay` does not start, for example because it is not installed: the message of the system.

The plugin reports no pause or resume event.
A seek and a volume change report no event.
When a new track replaces a running track, the old track reports no event.

## Position and length

The plugin reads the position and the length from the error output of `ffplay`.

- The position is the clock of `ffplay`. It stays at the start until `ffplay` plays the first sound.
- In ovos-media, the length is unknown until `ffplay` opens the media. A live stream has the length `-1`.
- In the legacy service, an unknown length reads as the position plus 1 millisecond.

## Seek

A seek starts `ffplay` again at the new position, so you can hear a short silence.
A paused track stays paused.

- In ovos-media, a seek works only when the length is known. A seek in a live stream does nothing.
- The legacy service makes no such check. It starts `ffplay` again for a live stream too.

## Pause

Pause and resume send the signals `SIGSTOP` and `SIGCONT` to `ffplay`.
Windows has no such signals.

## Volume

The audio service tells the plugin when to lower the volume to `low_volume`, and when to set `initial_volume` again.

- ovos-media lowers the volume while OpenVoiceOS speaks. While OpenVoiceOS listens, it pauses the track.
- The legacy service lowers the volume while OpenVoiceOS listens or speaks.

The volume behaves in this way:

- A volume change during playback starts `ffplay` again at the same position.
- The plugin keeps the last volume for the next track.
- The legacy service also sets `initial_volume` when it stops a track. It does the same when a play request replaces a track or follows its end. The next track then starts at `initial_volume`. A skip to the next or previous track keeps the last volume.
- The first track plays at volume 100, whatever `initial_volume` is. See [issue 24](https://github.com/OpenVoiceOS/ovos-media-plugin-ffplay/issues/24).
- A volume change in a pause does not apply at the resume. The track keeps the old volume until the next volume change, seek or track. See [issue 22](https://github.com/OpenVoiceOS/ovos-media-plugin-ffplay/issues/22).

## Limits of the legacy service

- The service gets only the track start and the track end from the plugin.
- A track that `ffplay` cannot open, or that ends with an error code, counts as a track end and not as an error. See [issue 23](https://github.com/OpenVoiceOS/ovos-media-plugin-ffplay/issues/23).
- A legacy backend is single-track by design, and OCP handles the playlists. When a track ends, the backend thus does not start the next track of its list.
- For the same reason, the backend ignores the repeat flag.

---
[← Prev](configuration.md) · [Home](index.md) · [Next →](python.md)
