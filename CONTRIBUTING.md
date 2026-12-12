# Contributing

Thanks for helping. Small, focused pull requests are easiest to review.

## Set up

```bash
npm install
npm run check
python3 -m unittest discover -s tests
```

All three must pass before a pull request. CI runs the same.

## Where things are

| Path | What |
|---|---|
| `personas.json` | The personas, web and Android. Check with `npm run personas` |
| `web/scripts/` | `wat`, the web engine (adapted from web-agent-testers) |
| `android/pta.py` | `pta`, the Android tool. Standard library only |
| `agents/` | The tester briefs |
| `skills/` | `test-site` and `test-app`, which start and merge the testers |
| `scripts/` | Persona check and report merge |
| `tests/` | Unit tests that need no device and no browser |

## Rules

- Keep `pta` standard-library only, and every adb call an argument list.
- A new `pta` action needs an allowlisted form and a unit test.
- Files adapted from another project keep a header naming the original file and licence.
- No telemetry, no network calls outside `wat setup`.
- New personas: real-sounding but made-up people, with a goal a tester can reach.
