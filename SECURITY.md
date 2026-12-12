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

Known upstream issues this project designed around are listed in the README, section
"What is different from the original projects".
