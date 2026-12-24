# ovos-media-plugin-ffplay documentation

<!-- agent-hint
covers: the reading order of the documentation and the path of one track
source: ovos_media_plugin_ffplay/__init__.py, ovos_media_plugin_ffplay/audio.py, ovos_media_plugin_ffplay/ffplay.py
generated: no
verify: python3 docs/check_examples.py
see: configuration.md, playback.md, python.md
-->

The plugin plays OpenVoiceOS media with `ffplay`.
Each backend runs one `ffplay` process at a time.

```mermaid
flowchart LR
    M[ovos-media or ovos-audio] -->|play, pause, stop| P[plugin]
    P -->|starts and signals| F[ffplay]
    F -->|error output: clock, length, errors| P
    P -->|playback events| M
    F --> S[audio device]
```

The [README](../README.md) gives the install and configuration steps.

| Page | What you get there |
| :--- | :--- |
| [Configuration](configuration.md) | Entry points, backend names and every key that selects or tunes the plugin |
| [Playback](playback.md) | Events, position, seek, pause, volume and limits |
| [Python API](python.md) | The methods, properties and callbacks of `FFPlayAudioPlayer` |
