# Privacy

PersonaTesters collects no data. There is no server, no analytics and no account.

- The plugin is instructions and scripts that run in your own Claude Code, on your machine.
- The testers' turns go to Anthropic through your own Claude Code login, under your plan's
  terms. That includes the screenshots and screen text the testers read.
- Reports, screenshots, screen trees, traces and logs are written to `persona-testers/` on
  your machine and nowhere else.
- `scripts/merge_reports.py` calls no model and makes no network request.
- `wat setup` downloads Playwright from npm and browsers from Playwright's servers, once.

Do not point testers at screens that show real people's personal data.
