# EmuDeck RGSX

Local Steam Deck / EmuDeck downloader built around the RGSX catalog format.

## Current Status

This repository is the new home for the Steam Deck-focused local app that started in `RGSX-docker`.

The initial scaffold provides:

- a local web app entrypoint
- persistent config paths under the user's home directory
- persistent download queue/history storage
- direct compatibility with the existing RGSX catalog layout
- a one-command installer skeleton for Steam Deck Desktop Mode

The next implementation slices are:

- multiple compatible sources
- merged catalog dedupe
- install-time source picker
- richer queue controls and history UI

## Install

The intended install path is:

```bash
curl -fsSL https://raw.githubusercontent.com/Brownster/emudeck-rgsx/main/install.sh | bash
```

## Run Locally

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
emudeck-rgsx run
```

The app defaults to:

- config: `~/.config/emudeck-rgsx`
- data: `~/.local/share/emudeck-rgsx`
- ROM root: `~/Emulation/roms`
- local UI: `http://127.0.0.1:5000`

## Commands

```bash
emudeck-rgsx run
emudeck-rgsx sync
emudeck-rgsx doctor
emudeck-rgsx update
```

## Docs

- [Steam Deck Install](docs/steamdeck-install.md)
- [Source Format](docs/source-format.md)
- [Migration Notes](docs/migration.md)
- [Design Plan](docs/plans/2026-04-08-emudeck-rgsx-design.md)

