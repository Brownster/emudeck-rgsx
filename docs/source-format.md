# Source Format

EmuDeck RGSX v1 uses the same catalog structure that upstream RGSX already consumes.

Supported source inputs:

- ZIP URL
- local ZIP file
- local extracted directory
- existing local RGSX cache directory

Compatible layout:

- `systems_list.json`
- `games/<platform>.json`
- optional `images/`

`systems_list.json` is expected to be a JSON list containing entries with:

- `platform_name`
- `folder`
- `platform_image`

The importer also tolerates upstream legacy keys such as:

- `system_image`
- `dossier`
- `folder_name`

`games/<platform>.json` may contain:

- list tuples like `[name, url, size]`
- dict entries with equivalent fields
- plain strings, which are treated as name-only entries

The internal app normalizes these entries for browsing and queue/history state, while keeping the raw imported source data on disk.

