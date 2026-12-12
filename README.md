# PersonaTesters

[![Claude Code](https://img.shields.io/badge/Claude%20Code-plugin-D97757)](.claude-plugin/plugin.json)
[![Platforms](https://img.shields.io/badge/platforms-web%20%7C%20Android%20%7C%20Android%20TV-34A853)](personas.json)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue)](LICENSE)

**What would a real person trip over in your website or Android app?**

Scripted tests check what someone thought to check. PersonaTesters starts AI testers that
each play one persona — a careful office manager on a laptop, a delivery driver on a small
iPhone, a pharmacist who reads Arabic right to left, a retired driver at 200% text size, a
shop owner with only a TV remote — and lets each one use your product toward a goal. Each
writes a report with numbered screenshots of what got in the way.

Local-first: runs in your own Claude Code on your own Claude plan. No API key, no cloud
runner, no server, no telemetry. Based on
[mobile-agent-testers](https://github.com/pierridotite/mobile-agent-testers) and
[web-agent-testers](https://github.com/pierridotite/web-agent-testers) by Pierre Raffalli —
see [Credits](#credits).

---

## Table of Contents

- [Features](#features)
- [Tech Stack](#tech-stack)
- [Setup](#setup)
- [Usage](#usage)
- [What Was Tested](#what-was-tested)
- [Status](#status)
- [Documentation](#documentation)
- [Credits](#credits)
- [License](#license)
- [About](#about)

## Features

- **One plugin, two platforms** — `/persona-testers:test-site` for websites,
  `/persona-testers:test-app` for Android phones, tablets and TVs, one shared
  `personas.json` and one merged `SUMMARY.md`
- **Personas applied to the device** — browser device, language, dark mode, reduced motion
  and contrast on the web; text size, dark mode and app language on Android
- **Android TV** — a TV persona drives the app with the remote's arrows, OK and Back only,
  and reports where focus is lost or invisible
- **Numbered elements** — every look lists what is on the screen as `[N] button "label"`, so
  a tester acts on element 7, not on a guessed pixel
- **Measured accessibility** — missing names, small targets, contrast, 200% zoom and focus
  are measured on the screen, not guessed from a screenshot
- **Paths become tests** — every web path is saved as a Playwright test that replays with no
  model, and a recorded bug shows as `known bug` until it is fixed
- **No raw `adb` for the agent** — Android testers get one tool, `pta`, with an allowlist of
  actions; every adb call is an argument list, every input validated
- **Settings put back** — `pta stop` restores the device's text size, theme and app
  language, even when the run state was tampered with
- **Installed Chrome fallback** — `PT_CHROMIUM_CHANNEL=chrome` runs Chromium personas in a
  Chrome already on the machine, for networks that block Playwright's browser download

## Tech Stack

- **Plugin**: Claude Code — two skills, two tester agents
- **Web**: TypeScript on Node.js 22.18+, Playwright 1.63 (Chromium, WebKit, Firefox)
- **Android**: Python 3.10+ standard library and `adb`; Pillow optional, halves screenshots
- **Reports**: Markdown and JSON per persona, merged by a standard-library Python script
- **Testing**: Python `unittest` — no device, browser or network needed; `tsc` typecheck
- **CI**: GitHub Actions — typecheck, persona schema, unit tests, manifest check

## Setup

### Prerequisites

- Claude Code, signed in with your Claude plan
- Node.js 22.18 or newer (web), Python 3.10 or newer (Android)
- Android platform-tools (`adb`) and an emulator or a phone with USB debugging (Android)

### Installation

1. Add the marketplace
   ```
   /plugin marketplace add SUDARSHANCHAUDHARI/PersonaTesters
   ```
2. Install the plugin
   ```
   /plugin install persona-testers@persona-testers
   ```
3. Run it once on a site: the first web run checks the browsers and offers to install
   Playwright and its browsers before any tester starts
   ```
   /persona-testers:test-site http://localhost:3000
   ```

To load a clone for one session instead: `claude --plugin-dir /path/to/PersonaTesters`.

For development:

```bash
npm install
npm run check                               # typecheck + persona schema
python3 -m unittest discover -s tests       # pta and merge_reports, no device needed
```

## Usage

Test a website:

```
/persona-testers:test-site http://localhost:3000
/persona-testers:test-site https://staging.example.com maya omar felix
```

Test an Android app (install it on the device first, `adb install app.apk`):

```
/persona-testers:test-app com.example.app
/persona-testers:test-app com.example.tvapp raj
```

One device runs one persona at a time, because the persona changes its settings. With
several devices, testers run in parallel, one device each.

What a web tester sees after one command, on the [demo shop](demo/README.md):

```
maya opened http://127.0.0.1:4173/ on Desktop Chrome in chromium 160.0.8195.19, en-GB
screenshot: persona-testers/runs/maya/001.png (1280x720; read it to see the screen)
[1] link "Pebble Tea"
[2] link "Cart (0)"
...
[13] combobox "Bag size" value "50 g" options: 50 g | 100 g
[14] button "Add Assam to cart"
...
[21] textbox "you@example.com" (no label: only a placeholder)
[22] button "Subscribe"
accessibility: 1 field(s) with only a placeholder: [21]
```

What an Android TV tester sees, on the emulator's Settings app:

```
raj on emulator-5554 (tv): font scale 1.0, dark mode, app language en-IN
screenshot: persona-testers/android/raj/001.png (screen 1920x1080, full size; read it to see the screen)
[1] text "Settings"
[5] button "Network and Internet / Ethernet connected" FOCUSED
[6] button "Accounts and sign-in / No accounts"
[7] button "Apps"
[8] button "Device Preferences"
TV persona: use only  pta key up|down|left|right|ok|back|home [count]  and  pta relaunch  (no taps)
```

When the testers are done, every `findings.json` is merged (four of the seven rows from that
run shown):

```bash
python3 scripts/merge_reports.py persona-testers
```

```
| Severity | Issue | Seen by |
|---|---|---|
| major | Header cart count stays at Cart (0) after adding a tea (cart page shows 1) | maya (web, 003) |
| minor | Newsletter email field has only a placeholder, no label | maya (web, 001) |
| minor | No visible focus on first Settings screen; first Down lands on second item | raj (android, 003, 004) |
| cosmetic | Focus highlight low contrast on dark theme | raj (android, 017, 022, 031) |
```

That is the good case: both bugs planted in the demo shop were found, with screenshots, and
the web path was saved as `tests/maya-buy-assam.spec.ts`.

The bad case is just as real. In the same run the Android tester's first finding was that
the app had opened on a Google sign-in screen — a leftover from an earlier test, not a bug in
Settings. It reported it as **major**, honestly and wrongly. A tester only knows what is on
the screen: a stale dialog, a slow network or a keyboard from the emulator all look like
the product. Read the screenshots before filing anything.

Settings, all optional:

| Variable | What it does |
|---|---|
| `WAT_HOME` | Where `wat setup` installs Playwright (default `~/.persona-testers`) |
| `PLAYWRIGHT_BROWSERS_PATH` | Where Playwright keeps its browsers |
| `PT_CHROMIUM_CHANNEL` | `chrome` or `chrome-beta`: Chromium personas in an installed Chrome |
| `PT_PERSONAS` | Another personas file, same format as `personas.json` |
| `WAT_OUT`, `PTA_OUT` | Output folder for web and Android runs (default `persona-testers`) |

Eight personas ship in [personas.json](personas.json):

| Persona | Web | Android | Who |
|---|---|---|---|
| maya | Desktop Chrome | phone | careful office manager, en-GB |
| omar | iPhone SE | phone | delivery driver, two minutes at most |
| noor | Pixel 7 | phone, 115% text | pharmacist, Arabic, right to left |
| walter | Desktop Chrome | phone, 200% text | low vision, high contrast |
| hana | iPhone 15 Pro Max | phone | Japanese, dark mode, one hand |
| felix | Desktop Firefox | — | keyboard only, German, reduced motion |
| sofia | — | tablet | Spanish, family tablet |
| raj | — | TV | shop owner with a remote, D-pad only |

## What Was Tested

Before the first release, on one Mac:

| Check | Result |
|---|---|
| Unit tests (`pta` parsing, safety, state tampering, report merge) | 30 pass |
| Typecheck and persona schema | pass |
| `claude plugin validate` | pass, with warnings (no icon) |
| Web tester agent, `maya`, demo shop | found both planted bugs, saved one replayable test |
| Android TV tester agent, `raj`, emulator Settings app | goal reached in 31 screens, remote only |
| `pta` with a tampered run state | refused; `pta stop` still restored 200% text to 1.0 |

### What these results do not tell you

- **Two runs is not a benchmark.** One web persona and one TV persona, on one demo shop and
  one system app. There is no measured hit rate across many apps yet.
- **WebKit and Firefox personas have not run.** The network used for testing blocked
  Playwright's browser download, so `omar`, `hana` and `felix` are unproven. Chromium ran
  through an installed Chrome Beta.
- **No phone or tablet persona has run end to end.** The Android tool was exercised on an
  Android TV emulator; touch, typing and the phone personas are covered by unit tests only.
- **Findings come from a model reading screenshots.** It can misread a screen, mistake a
  leftover dialog for the product, or report the same problem twice in different words —
  `SUMMARY.md` merges identical titles only.
- **Two runs never take the same path.** Expect the same kinds of problems, not the same
  list. Keep scripted tests for regressions; the saved Playwright paths help there.
- **Each tester uses your plan.** Two personas is a sensible default; several at once can
  use up a usage window quickly.

## Status

Built: web and Android testers, Android TV, the shared persona file, the merged summary, and
the safety work on `pta`. Not built yet: iOS, the dashboard map and model-free crawling of the
original projects, and replaying Android paths as Maestro flows. Use the original projects
for those.

## Documentation

| | |
|---|---|
| [Demo shop](demo/README.md) | Serve it locally, and the bugs planted in it |
| [Security](SECURITY.md) | Threat model, what `pta` refuses, how to report a problem |
| [Privacy](PRIVACY.md) | What is read, written and sent |
| [Contributing](CONTRIBUTING.md) | Set-up, layout and rules |
| [Changelog](CHANGELOG.md) | |
| [Notice](NOTICE) | Credits and adapted files |

## Credits

PersonaTesters is based on two MIT-licensed projects by **Pierre Raffalli**, and contains
code adapted from them:

- [mobile-agent-testers](https://github.com/pierridotite/mobile-agent-testers) — persona
  testers for iOS and Android apps on GitHub Actions. The persona idea, the agent brief and
  the Android screen reading come from there.
- [web-agent-testers](https://github.com/pierridotite/web-agent-testers) — persona testers
  for websites, with every path compiled into a Playwright test. The `wat` engine in
  `web/scripts/` and the demo shop come from it.
- The trace format is Explore-Compile-Replay (ECR) —
  [paper](https://doi.org/10.5281/zenodo.24565285).

Adapted source files keep a header naming the original. See [NOTICE](NOTICE).

## License

MIT — see [LICENSE](LICENSE). Portions copyright (c) 2026 Pierre Raffalli.

---

Built by **Sudarshan Chaudhari** — SudarshanTechLabs. [@SUDARSHANCHAUDHARI](https://github.com/SUDARSHANCHAUDHARI)

---

## About

I'm Sudarshan Kishor Chaudhari, a Senior Quality Engineer, Test Automation specialist, and AI systems builder based in Bangkok, Thailand.

I have 13+ years of experience in software quality engineering, working across SaaS, fintech, gaming, web, mobile, cloud, and digital signage platforms. My background combines hands-on test automation with QA leadership, test strategy, CI/CD, release quality, production investigation, and cross-platform validation.

Alongside my professional QA career, I run [SudarshanTechLabs](https://sudarshantechlabs.com/), my independent engineering and product lab where I design, build, test, and ship software across Android, web, AI, cybersecurity, developer tooling, and cross-platform applications.

### What I work on

- ⚙️ **Quality Engineering & Test Automation** — Playwright, Selenium, Cypress, Appium, API testing, automation frameworks, end-to-end testing, CI/CD, release gates, GitHub Actions, risk-based testing, and production validation
- 🤖 **AI Systems & Automation** — AI agents, multi-agent orchestration, MCP servers, AI-assisted QA, prompt tooling, developer workflows, automation systems, and Claude Code plugins
- 📱 **Mobile & Cross-Platform Applications** — Android applications built with Kotlin and Jetpack Compose, Google Play releases, automated build and publishing pipelines, and cross-platform development spanning iOS, web, Windows, and macOS
- 🌐 **Web Applications & Platforms** — Full-stack applications using Next.js, TypeScript, Firebase, Cloudflare, REST APIs, and modern web infrastructure
- 🛠️ **Developer Tooling & CLI Engineering** — Rust, Python, TypeScript, CLI utilities, multi-repository tooling, build automation, release tooling, and engineering productivity systems
- 🛡️ **Cybersecurity & Observability** — Threat detection, log analysis, security auditing, vulnerability assessment, monitoring, and security-focused developer tools
- 📺 **Digital Signage & Device Platforms** — Content validation, playback testing, device compatibility, production investigation, monitoring, and QA across diverse hardware and operating-system environments

My work sits at the intersection of quality engineering, automation, AI, and software development. I approach products with a QA mindset from the beginning: understanding failure modes, designing for testability, automating repetitive work, and building release confidence into the engineering process.

Through SudarshanTechLabs, I also build products and tools from idea to production, covering architecture, development, testing, CI/CD, release automation, monitoring, and ongoing maintenance.

🌐 [sudarshantechlabs.com](https://sudarshantechlabs.com/) · 💼 [LinkedIn](https://linkedin.com/in/sudarshan-chaudhari) · 🐙 [GitHub](https://github.com/SUDARSHANCHAUDHARI) · ✉️ [sunny.sudarshan@gmail.com](mailto:sunny.sudarshan@gmail.com)
