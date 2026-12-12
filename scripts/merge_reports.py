#!/usr/bin/env python3
"""Merge every tester's findings.json into one SUMMARY.md, web and Android together.

Usage: python3 scripts/merge_reports.py [persona-testers]
Reads  <dir>/runs/*/findings.json        (web testers)
       <dir>/android/*/findings.json     (Android testers)
Writes <dir>/SUMMARY.md: personas, then issues grouped by title across personas, most
severe first. Grouping is by a normalised title only: no model is called, nothing leaves
the machine. Standard library only.
"""
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

SEVERITIES = ["blocker", "major", "minor", "cosmetic"]


def normalise_severity(value):
    s = str(value or "").strip().lower()
    aliases = {"critical": "blocker", "high": "major", "medium": "minor", "low": "cosmetic", "trivial": "cosmetic"}
    s = aliases.get(s, s)
    return s if s in SEVERITIES else "minor"


def key_of(title):
    return re.sub(r"[^a-z0-9 ]", "", str(title).lower()).strip()


def load(base):
    runs = []
    for pattern in ("runs/*/findings.json", "android/*/findings.json"):
        for f in sorted(base.glob(pattern)):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                print(f"skipped {f}: {exc}", file=sys.stderr)
                continue
            if not isinstance(data, dict):
                print(f"skipped {f}: not an object", file=sys.stderr)
                continue
            data.setdefault("persona", f.parent.name)
            data.setdefault("platform", "android" if f.parent.parent.name == "android" else "web")
            data["_dir"] = f.parent
            runs.append(data)
    return runs


def esc(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def build(runs):
    groups = OrderedDict()
    for run in runs:
        issues = run.get("issues") if isinstance(run.get("issues"), list) else []
        for issue in issues:
            if not isinstance(issue, dict) or not issue.get("title"):
                continue
            k = key_of(issue["title"])
            g = groups.setdefault(k, {"title": str(issue["title"]), "severity": "cosmetic", "seen": []})
            sev = normalise_severity(issue.get("severity"))
            if SEVERITIES.index(sev) < SEVERITIES.index(g["severity"]):
                g["severity"] = sev
            screens = issue.get("screens") if isinstance(issue.get("screens"), list) else []
            g["seen"].append(f"{run['persona']} ({run['platform']}{', ' + ', '.join(map(str, screens)) if screens else ''})")

    lines = ["# PersonaTesters summary", "", "## Personas", "",
             "| Persona | Platform | Goal reached | Score | Issues | Report |", "|---|---|---|---|---|---|"]
    for run in runs:
        n = len(run.get("issues") or [])
        reached = {True: "yes", False: "no"}.get(run.get("goal_reached"), "?")
        report = run["_dir"] / "report.md"
        lines.append(f"| {esc(run['persona'])} | {esc(run['platform'])} | {reached} | {esc(run.get('score', '?'))} | {n} | {report.as_posix() if report.exists() else '-'} |")
    ordered = sorted(groups.values(), key=lambda g: (SEVERITIES.index(g["severity"]), -len(g["seen"])))
    lines += ["", f"## Issues ({len(ordered)} distinct)", ""]
    if not ordered:
        lines.append("No issue reported.")
    else:
        lines += ["| Severity | Issue | Seen by |", "|---|---|---|"]
        lines += [f"| {g['severity']} | {esc(g['title'])} | {esc('; '.join(g['seen']))} |" for g in ordered]
    lines += ["", "Issues with the same title are merged; similar titles worded differently are not.",
              "Check each one against its screenshots before filing it."]
    return "\n".join(lines) + "\n"


def main(argv):
    base = Path(argv[1] if len(argv) > 1 else "persona-testers")
    runs = load(base)
    if not runs:
        print(f"no findings.json under {base}/runs/ or {base}/android/", file=sys.stderr)
        return 1
    out = base / "SUMMARY.md"
    out.write_text(build(runs), encoding="utf-8")
    print(f"{out}: {len(runs)} persona(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
