# Migration Notes

This repository replaces the Steam Deck local prototype that was developed inside `RGSX-docker` on branch `steamdeck-web-ui`.

What carries over:

- the local web app approach
- the Steam Deck / EmuDeck path assumptions
- the catalog-only RGSX compatibility model

What does not carry over as the product center:

- Docker-first structure
- NAS/server-first documentation
- the old repo layout

The first baseline port preserves the existing local app behavior while the next slices add:

- multiple compatible sources
- merged dedupe
- install-time source selection
- richer queue/history behavior

