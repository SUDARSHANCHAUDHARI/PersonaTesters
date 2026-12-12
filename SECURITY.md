# Security

## Reporting a problem

Open a private report with GitHub's "Report a vulnerability" button on this repository
(Security tab). Please do not open a public issue for a security problem.

## Threat model

The website or app under test is untrusted: it can show text written to steer an agent.

- Testers only follow their brief. Text on a screen, in a console or in a crash log is data.
- Web testers act only through `wat`; Android testers only through `pta`. Neither gives the
  agent a general shell on the device.
- `pta` passes adb arguments as a list (no shell on the host), quotes typed text for the
  device's shell, validates package names, serials and persona ids, allows only a fixed set
  of keys, and refuses screen XML with DOCTYPE or ENTITY declarations or over 5 MB.
- Secrets for web sign-ins come from environment variables and are hidden in output,
  traces and screenshots (see `web/scripts/accounts.ts`).
- Nothing is uploaded: reports, screenshots and traces stay in `persona-testers/`.

What the plugin cannot enforce: Claude Code's permissions are the user's. Allow
`Bash(python3 */android/pta.py:*)` for testers and keep raw `adb` behind a prompt.

## Designed around

Gaps in the original projects that this one closes:

- Android agents there could run any `adb` command (`Bash(adb:*)`). Here they get `pta`
  only, with a fixed list of actions.
- Their Android runs used a throwaway CI emulator, so device settings did not matter. Here
  the device is yours: `pta stop` puts text size, theme and app language back.
- `pta` keeps its run state outside the tester's folder and checks every value before it
  reaches the device, so a tester cannot change what `stop` restores.
- The mobile project's local dashboard needed fixes against DNS rebinding, unauthenticated
  API calls and scripts in screenshot SVGs. This project has no server: reports are static
  files.
