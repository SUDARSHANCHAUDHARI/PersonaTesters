#!/usr/bin/env python3
"""Check personas.json: one schema for web and Android personas.

Usage: python3 scripts/check_personas.py [path/to/personas.json]
Exit code 0 when every persona is valid, 1 otherwise. Standard library only.
"""
import json
import re
import sys
from pathlib import Path

PLATFORMS = {"web", "android"}
THEMES = {"light", "dark"}
ANDROID_FORMS = {"phone", "tablet", "tv"}
ID_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
LOCALE_RE = re.compile(r"^[a-z]{2,3}(-[A-Z]{2})?$")

TOP_KEYS = {"id", "platforms", "profile", "goal", "locale", "theme",
            "reduce_motion", "increase_contrast", "web", "android"}
WEB_KEYS = {"device", "browser"}
ANDROID_KEYS = {"form", "font_scale"}


def check(persona, index):
    """Return a list of problems for one persona (empty when valid)."""
    where = f"persona {index}"
    if not isinstance(persona, dict):
        return [f"{where}: must be an object"]
    pid = persona.get("id")
    if isinstance(pid, str):
        where = f"persona '{pid}'"
    errors = [f"{where}: unknown key '{k}'" for k in sorted(set(persona) - TOP_KEYS)]

    if not isinstance(pid, str) or not ID_RE.match(pid):
        errors.append(f"{where}: id must be lower case letters, digits or '-', 2-31 characters")
    for key in ("profile", "goal"):
        value = persona.get(key)
        if not isinstance(value, str) or len(value.strip()) < 10:
            errors.append(f"{where}: '{key}' must be a sentence")
    locale = persona.get("locale")
    if not isinstance(locale, str) or not LOCALE_RE.match(locale):
        errors.append(f"{where}: locale must look like 'en' or 'en-GB'")
    if persona.get("theme", "light") not in THEMES:
        errors.append(f"{where}: theme must be one of {sorted(THEMES)}")
    for flag in ("reduce_motion", "increase_contrast"):
        if flag in persona and not isinstance(persona[flag], bool):
            errors.append(f"{where}: '{flag}' must be true or false")

    platforms = persona.get("platforms")
    if not isinstance(platforms, list) or not platforms or not set(platforms) <= PLATFORMS:
        errors.append(f"{where}: platforms must be a non-empty list of {sorted(PLATFORMS)}")
        platforms = []
    for platform in platforms:
        if not isinstance(persona.get(platform), dict):
            errors.append(f"{where}: lists '{platform}' in platforms but has no '{platform}' block")
    for platform in PLATFORMS - set(platforms):
        if platform in persona:
            errors.append(f"{where}: has a '{platform}' block but '{platform}' is not in platforms")

    web = persona.get("web")
    if isinstance(web, dict):
        errors += [f"{where}: web: unknown key '{k}'" for k in sorted(set(web) - WEB_KEYS)]
        if not isinstance(web.get("device"), str) or not web["device"].strip():
            errors.append(f"{where}: web.device must name a Playwright device, such as 'Pixel 7'")
        if web.get("browser", "chromium") not in {"chromium", "webkit", "firefox"}:
            errors.append(f"{where}: web.browser must be chromium, webkit or firefox")

    android = persona.get("android")
    if isinstance(android, dict):
        errors += [f"{where}: android: unknown key '{k}'" for k in sorted(set(android) - ANDROID_KEYS)]
        if android.get("form") not in ANDROID_FORMS:
            errors.append(f"{where}: android.form must be one of {sorted(ANDROID_FORMS)}")
        scale = android.get("font_scale", 1.0)
        if not isinstance(scale, (int, float)) or isinstance(scale, bool) or not 0.85 <= scale <= 2.0:
            errors.append(f"{where}: android.font_scale must be a number from 0.85 to 2.0")
    return errors


def main(argv):
    path = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "personas.json"
    try:
        personas = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{path}: cannot read: {exc}", file=sys.stderr)
        return 1
    if not isinstance(personas, list) or not personas:
        print(f"{path}: must be a non-empty list of personas", file=sys.stderr)
        return 1

    errors = []
    for index, persona in enumerate(personas):
        errors += check(persona, index)
    ids = [p.get("id") for p in personas if isinstance(p, dict)]
    errors += [f"persona '{i}': id used more than once" for i in sorted({i for i in ids if ids.count(i) > 1})]

    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        print(f"{path}: {len(errors)} problem(s)", file=sys.stderr)
        return 1
    counts = {p: sum(p in persona.get("platforms", []) for persona in personas) for p in sorted(PLATFORMS)}
    print(f"{path}: {len(personas)} personas valid ({', '.join(f'{n} {p}' for p, n in counts.items())})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
