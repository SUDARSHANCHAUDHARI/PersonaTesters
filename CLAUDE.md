# PersonaTesters: notes for Claude Code

A Claude Code plugin: persona testers for websites (`web/scripts/wat.ts`, Playwright) and
Android apps (`android/pta.py`, adb). The plugin root is the repo root.

## Verify

```bash
npm run check                               # tsc + persona schema
python3 -m unittest discover -s tests       # pta and merge_reports, no device needed
```

## Rules

- `android/pta.py` stays standard-library only; every adb call is an argument list.
- Testers get no raw adb and no shell beyond their tool. Do not widen that in the briefs.
- `web/scripts/` is adapted from web-agent-testers: keep the attribution headers, and keep
  changes small so upstream fixes can be compared.
- Never commit `persona-testers/`, `.pt-home/`, screenshots or traces from a real app.
