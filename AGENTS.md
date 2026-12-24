# AGENTS.md

`ovos-media-plugin-ffplay` is an OpenVoiceOS audio backend that plays media with `ffplay`.
It ships a backend for ovos-media and one for the legacy audio service of ovos-audio.

## Map

| Path | Content |
| :--- | :--- |
| `ovos_media_plugin_ffplay/ffplay.py` | `FFPlayAudioPlayer`: the `ffplay` process, its output, signals and callbacks |
| `ovos_media_plugin_ffplay/__init__.py` | `FFPlayOCPAudioService`, the ovos-media backend |
| `ovos_media_plugin_ffplay/audio.py` | `FFPlayAudioService` and `load_service`, the legacy backend |
| `ovos_media_plugin_ffplay/version.py` | Version block that the release workflows write. Do not edit it. |
| `pyproject.toml` | Metadata, dependencies and both entry points |
| `test/fake_ffplay.py` | A fake `ffplay` process for tests |
| `docs/` | User documentation, and `check_examples.py` |

## Test and lint

`.github/workflows/build_tests.yml` installs the `test` extra and `ffmpeg`, and runs `pytest` on `test/`.
It sets `SDL_AUDIODRIVER=dummy`, because some tests run the real `ffplay`.

```bash
uv venv
uv pip install --python .venv/bin/python --prerelease=allow -e '.[test]'
SDL_AUDIODRIVER=dummy .venv/bin/pytest test -v
```

`.github/workflows/lint.yml` runs `ruff check`.

```bash
uvx ruff check .
```

`.github/workflows/opm-check.yml` reports whether `ovos-plugin-manager` finds the plugin and can import it.
The job does not fail when the import fails or the plugin is not found, so read the report.

Check the documentation against the source:

```bash
python3 docs/check_examples.py
```

## Enforced rules

- `test/test_backends.py`: `pyproject.toml` declares both entry points, and `load_service` builds only active entries of type `ffplay` or `ovos_ffplay`.
- `test/test_conformance.py`: the ovos-media backend passes the ovoscope media backend conformance checks.
- `test/test_backends.py`: the ovos-media backend emits no `ovos.common_play.*` state message. It reports events.
- `test/test_reap.py`: no `ffplay` process stays as a zombie, and `ffplay` outlives the thread that calls `play()`.
