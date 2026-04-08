# EmuDeck RGSX Design

Date: 2026-04-08

Status: Draft plan for migration and implementation

Target repository: `Brownster/emudeck-rgsx`

## Summary

Build a self-contained local Steam Deck Desktop Mode app that uses the RGSX catalog format directly, treats RGSX as the default source, allows additional compatible sources, installs into EmuDeck folders, and persists queue and history across restarts.

This replaces the current narrow `deckapp` prototype with a product-oriented app that can be installed with a single command and updated in place without a git checkout.

## Goals

- One-command local install on Steam Deck Desktop Mode.
- Self-contained installed app under the user's home directory.
- Exact compatibility with the RGSX catalog format.
- RGSX included as the default catalog source.
- Support multiple additional compatible sources.
- Merge duplicate titles into one browseable entry.
- Prompt for source selection only when the user installs a deduped title with multiple variants.
- Persist queue, install history, and source sync state across app restarts.
- Download directly into EmuDeck ROM and BIOS paths.
- Support local catalog refresh from the UI.
- Support app update from the CLI for v1.

## Non-goals For V1

- Reproducing the full upstream RGSX desktop UI.
- Docker-first deployment.
- In-app application self-update UI.
- Fuzzy cross-title matching beyond deterministic filename normalization.
- Full provider plugin support beyond the URLs already present in the compatible catalogs.

## Source Compatibility Contract

V1 must use the format that upstream RGSX already consumes.

Supported source inputs:

- ZIP URL pointing to a compatible catalog archive
- Local ZIP file
- Local extracted directory
- Existing local RGSX cache directory

Compatible catalog structure:

- `systems_list.json`
- `games/<platform>.json`
- optional `images/`

Expected upstream fields:

- In `systems_list.json`:
  - `platform_name`
  - `folder`
  - `platform_image`
- Legacy tolerated on import:
  - `system_image`
  - `dossier`
  - `folder_name`

Expected game entry formats:

- Primary format: list tuples like `[name, url, size]`
- Also tolerate upstream-compatible dict entries and strings during normalization

Internal rule:

- Preserve the raw imported catalog on disk for transparency and debugging.
- Normalize imported entries into a stable internal model for browsing, dedupe, queueing, and history.

## Product Shape

The installed application is a local web app backed by a local service.

User-facing product behavior:

- Browse one merged catalog library.
- Search and filter by platform and game.
- Sync all sources or a single source from the UI.
- Install a game into the correct EmuDeck destination.
- Show progress, queue state, and install history.
- If multiple compatible sources contain the same title, collapse them into one browseable title and ask the user which source to install from when they click install.

## Install And Update Model

V1 install command:

```bash
curl -fsSL https://raw.githubusercontent.com/Brownster/emudeck-rgsx/main/install.sh | bash
```

Installer responsibilities:

- create app directories
- download the current release bundle
- install launcher script
- install Desktop Mode `.desktop` entry and icon
- preserve user data on reinstall

V1 update command:

```bash
emudeck-rgsx update
```

Recommended install layout:

- `~/.local/share/emudeck-rgsx/releases/<version>/`
- `~/.local/share/emudeck-rgsx/current`
- `~/.local/share/emudeck-rgsx/data/`
- `~/.config/emudeck-rgsx/config.json`
- `~/.local/bin/emudeck-rgsx`
- `~/.local/share/applications/emudeck-rgsx.desktop`

Release updates should:

- download a new release into a versioned directory
- switch the `current` symlink atomically
- leave `data/` and config untouched

## Proposed Repository Layout

The new repository should be product-shaped rather than Docker-shaped.

```text
emudeck-rgsx/
  emudeck_rgsx/
    server/
    sources/
    storage/
    platforms/
    static/
    cli.py
  scripts/
  install.sh
  README.md
  docs/
    source-format.md
    steamdeck-install.md
    migration.md
    plans/
```

Migration note:

- Carry over the useful `deckapp` prototype ideas and Steam Deck assumptions.
- Do not carry over Docker-first structure as the main product shape.

## Data Model

### Source Config

Each configured source should include:

- `id`
- `name`
- `kind`
- `location`
- `enabled`
- `sync_strategy`
- `last_sync_at`
- `last_sync_status`
- `last_error`

Definitions:

- `kind`: `rgsx_default`, `zip_url`, `zip_file`, `directory`, `rgsx_cache`
- `location`: URL or local path
- `sync_strategy`: `replace`

V1 ships with one built-in source:

- `RGSX`
- kind `rgsx_default`
- location set to the standard upstream `games.zip`

### Normalized Platform

- `source_id`
- `platform_name`
- `folder`
- `platform_image`

### Normalized Game Variant

- `source_id`
- `source_name`
- `platform_name`
- `platform_folder`
- `raw_name`
- `display_name`
- `canonical_name`
- `url`
- `size`
- `metadata`

### Merged Game Entry

- `platform_folder`
- `canonical_name`
- `display_name`
- `variants[]`

## Dedupe And Conflict Rules

The merged library should dedupe only at browse time.

Browse-time rule:

- one visible title per `platform_folder + canonical_name`

Install-time rule:

- if one variant exists, install immediately
- if multiple variants exist, show a source picker

Canonicalization rules for v1:

- case-insensitive comparison
- normalize repeated whitespace
- strip leading path segments from game names
- compare using basename of the game path
- preserve region and revision markers
- do not perform fuzzy matching across different filenames

Examples:

- `Nintendo - Nintendo Entertainment System/Zelda II - The Adventure of Link (USA).zip`
- `Zelda II - The Adventure of Link (USA).zip`

These collapse into one merged title.

- `Zelda II - The Adventure of Link (USA).zip`
- `Zelda II - The Adventure of Link (Europe).zip`

These remain separate titles.

Optional later enhancement:

- per-title preferred source memory

## EmuDeck Path Handling

The application should be centered on EmuDeck folder mapping.

Required behavior:

- store a default EmuDeck ROM root
- support BIOS as a sibling `bios` directory when appropriate
- allow install-time override of the target ROM root
- support internal storage and SD card paths

V1 settings:

- default ROM root
- optional preferred install target
- overwrite behavior
- concurrent download limit

## Queue And History

V1 requires durable queue and durable history.

Queue persistence must survive:

- app restart
- service restart
- Steam Deck logout

History must record:

- title
- platform
- source used
- destination path
- started time
- finished time
- status
- error if failed

Queue item fields:

- `id`
- `status`
- `source_id`
- `platform_folder`
- `display_name`
- `variant`
- `destination_dir`
- `destination_path`
- `progress`
- `downloaded_bytes`
- `total_bytes`
- `created_at`
- `started_at`
- `finished_at`
- `error`

V1 queue states:

- `queued`
- `downloading`
- `completed`
- `failed`
- `cancelled`

Recommended storage:

- JSON state files first for speed of delivery
- one queue state file
- one history file
- source sync cache metadata files

SQLite is acceptable later if JSON becomes too fragile or slow.

## Source Sync Behavior

Each source sync should:

1. fetch or read the source
2. validate the RGSX-compatible structure
3. unpack or copy into a per-source cache directory
4. normalize platforms and games into internal indexed data
5. update merged catalog indexes
6. record sync status and any errors

UI actions:

- `Sync all sources`
- `Sync this source`
- `Import from local RGSX cache`

The app must allow using an already-downloaded local RGSX list without forcing a fresh network sync.

## UI Scope For V1

Primary screens:

- library view
- platform view
- game list view
- install source picker for deduped titles
- queue view
- history view
- source management view
- settings view

Required source management actions:

- add source
- edit source
- disable source
- remove source
- sync source
- sync all

Required install interactions:

- install immediately when a title has one variant
- show source picker when a title has multiple variants
- show destination path before install
- show queue progress and completed history

## CLI Surface

V1 CLI commands:

- `emudeck-rgsx run`
- `emudeck-rgsx update`
- `emudeck-rgsx sync`
- `emudeck-rgsx doctor`

`doctor` should check:

- app paths
- config readability
- source cache validity
- write access to ROM target
- launcher and desktop entry presence

## Migration Plan

### Phase 1: Bootstrap New Repository

- initialize `Brownster/emudeck-rgsx`
- copy over the useful local prototype pieces
- reshape package layout
- add initial docs and packaging skeleton

### Phase 2: Persistence Layer

- implement config storage
- implement queue storage
- implement history storage
- move current in-memory downloads into persistent state

### Phase 3: Source Layer

- implement RGSX-compatible source ingestion
- support ZIP URL, local ZIP, local directory, local RGSX cache
- ship default RGSX source

### Phase 4: Merge Layer

- normalize platform and game data
- implement deterministic dedupe
- implement install-time source picker

### Phase 5: EmuDeck Installer

- create release packaging
- write `install.sh`
- add launcher and desktop integration
- implement `emudeck-rgsx update`

### Phase 6: QA

- test against a real local RGSX cache
- test with at least one extra compatible custom source
- test queue persistence and restart recovery
- test Steam Deck Desktop Mode install flow

## Acceptance Criteria

- app installs with one command on Steam Deck Desktop Mode
- app appears in the desktop launcher
- app updates in place with `emudeck-rgsx update`
- RGSX source sync works using real upstream-compatible data
- existing local RGSX catalog can be imported
- duplicate titles across sources collapse into one browseable title
- source choice appears at install time for duplicate titles
- queue and history survive restart
- installs land in the expected EmuDeck ROM and BIOS paths

## Immediate Next Steps

1. Create and clone `Brownster/emudeck-rgsx` locally.
2. Scaffold the new package layout.
3. Port the current `deckapp` prototype into the new package.
4. Replace the current single-source catalog logic with a per-source cache model.
5. Implement persistent queue and history before expanding the UI surface.
