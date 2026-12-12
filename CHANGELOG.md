# Changelog

Releases are made by semantic-release from the commit messages on `main`; releases after
1.0.0 have their notes on the [Releases](https://github.com/SUDARSHANCHAUDHARI/PersonaTesters/releases) page.

## 1.0.0 (2026-12-12)

- One Claude Code plugin for web and Android persona testers, one shared `personas.json`.
- Web: `wat` engine adapted from web-agent-testers (c74bfbc); reads the shared personas;
  `PT_CHROMIUM_CHANNEL` runs Chromium personas in an installed Chrome.
- Android: `pta` tool for local emulators and USB devices, phone, tablet and Android TV
  (D-pad), numbered elements, measured accessibility notes, settings restored on stop.
- `merge_reports.py`: one `SUMMARY.md` across web and Android testers.
- Eight personas, a persona schema check, unit tests, CI.
