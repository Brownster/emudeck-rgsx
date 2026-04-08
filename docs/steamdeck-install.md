# Steam Deck Install

Desktop Mode install:

```bash
curl -fsSL https://raw.githubusercontent.com/Brownster/emudeck-rgsx/main/install.sh | bash
```

That installs the app under:

- `~/.local/share/emudeck-rgsx`
- `~/.config/emudeck-rgsx`

And creates:

- `~/.local/bin/emudeck-rgsx`
- `~/.local/share/applications/emudeck-rgsx.desktop`

The app is intended to run locally in Steam Deck Desktop Mode and download directly into your EmuDeck ROM root.

Default UI URL:

- `http://127.0.0.1:5000`

Update command for v1:

```bash
emudeck-rgsx update
```

