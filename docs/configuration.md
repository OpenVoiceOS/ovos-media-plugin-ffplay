# Configuration

<!-- agent-hint
covers: entry points, backend names, configuration keys and URI schemes
source: pyproject.toml, ovos_media_plugin_ffplay/__init__.py, ovos_media_plugin_ffplay/audio.py
generated: no
verify: python3 docs/check_examples.py
see: playback.md
-->

This page tells you how each service finds the plugin, and which keys select or tune it.

## Entry points

The package has one entry point for each service.

| Group | Name | Target | Service |
| :--- | :--- | :--- | :--- |
| `opm.media.audio` | `ovos-media-audio-plugin-ffplay` | `ovos_media_plugin_ffplay:FFPlayOCPAudioService` | ovos-media |
| `mycroft.plugin.audioservice` | `ovos_ffplay` | `ovos_media_plugin_ffplay.audio` | legacy audio service of ovos-audio |

Both accept these URIs:

| URI scheme |
| :--- |
| `file` |
| `http` |
| `https` |

## ovos-media

Turn off the legacy audio service with `"enable_old_audioservice": false`, then run `ovos-media`.
ovos-media loads each installed local backend, so the plugin needs no entry.
It has the names `ovos-media-audio-plugin-ffplay` and `ffplay`.

When more than one audio backend is installed, name the one that you want in `media.preferred_audio_services`.

To set the volume keys, add an entry under `media.audio_players`:

```json
{
  "enable_old_audioservice": false,
  "media": {
    "preferred_audio_services": ["ffplay"],
    "audio_players": {
      "ffplay": {
        "module": "ovos-media-audio-plugin-ffplay",
        "initial_volume": 100,
        "low_volume": 50
      }
    }
  }
}
```

ovos-media reads `module`, `aliases` and `active` in the entry.
The [ovos-media configuration page](https://github.com/OpenVoiceOS/ovos-media/blob/dev/docs/configuration.md) describes them.

## Legacy audio service

ovos-audio loads the plugin only for an entry under `Audio.backends`.
Without an entry, the plugin logs a warning and adds no backend.

| Entry key | Default | Effect |
| :--- | :--- | :--- |
| `type` | none | Must be `ovos_ffplay` or `ffplay`. |
| `active` | `true` | `false` skips the entry. |

The name of the entry is the name of the backend.
`Audio.default-backend` selects a backend by that name.

```json
{
  "Audio": {
    "default-backend": "ffplay",
    "backends": {
      "ffplay": {
        "type": "ovos_ffplay",
        "active": true,
        "initial_volume": 100,
        "low_volume": 50
      }
    }
  }
}
```

## Volume keys

Put these keys in the entry of the plugin, for one service or the other.

| Key | Default | Effect |
| :--- | :--- | :--- |
| `initial_volume` | `100` | The volume that comes back after the plugin lowers it. It does not set the volume of the first track. |
| `low_volume` | `50` | The volume while OpenVoiceOS speaks. The legacy service also uses it while OpenVoiceOS listens. |

A volume is a number from 0 to 100.
The [volume section](playback.md#volume) tells when a volume applies.

---
[Home](index.md) · [Next →](playback.md)
