#!/usr/bin/env python3
"""pta: the only tool an Android tester uses. One persona drives one Android device or emulator.

The tester never gets raw adb: every command below builds its adb arguments as a list (no
shell strings), on the one device the persona was started on, and only for the actions listed.

    pta devices                                   list the devices adb sees
    pta start --as P --app PKG [--serial S]       apply the persona to the device, open the app, look
    pta look --as P                               screenshot + numbered elements, no action
    pta tap N --as P | pta tap X Y --as P          tap element N of the last look, or a point
    pta longpress N --as P                        long press element N
    pta type "text" --as P                        replace the focused field's text
    pta swipe up|down|left|right --as P           scroll the screen
    pta key back|home|enter|up|down|left|right|ok|menu|tab [count] --as P   (count 1-10)
    pta relaunch --as P                           close the app and open it again
    pta stop --as P                               put the device's settings back, end the run

Every command that acts ends with a new look, so the tester always sees the result.
Output goes to ./persona-testers/android/<persona>/: NNN.png, NNN.xml, log.jsonl.
Run state (device, app, settings to put back) is in ./persona-testers/android/.state/.

Partly adapted from mobile-agent-testers by Pierre Raffalli (MIT):
https://github.com/pierridotite/mobile-agent-testers/blob/c402b90/scripts/android/screen.py
https://github.com/pierridotite/mobile-agent-testers/blob/c402b90/scripts/android/type.py
https://github.com/pierridotite/mobile-agent-testers/blob/c402b90/scripts/a11y.py (the 48 dp and no-name checks)
Standard library only. Pillow, when installed, halves the screenshots (fewer tokens per look).
"""
import argparse
import datetime as dt
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PERSONAS_FILE = Path(os.environ.get("PT_PERSONAS", ROOT / "personas.json"))
OUT = Path(os.environ.get("PTA_OUT", "persona-testers")) / "android"
MAX_XML = 5_000_000
PKG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")
SERIAL_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
PERSONA_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
LOCALE_RE = re.compile(r"^[a-z]{2,3}(-[A-Z]{2})?$")
KEYS = {
    "back": "KEYCODE_BACK", "home": "KEYCODE_HOME", "enter": "KEYCODE_ENTER", "tab": "KEYCODE_TAB",
    "up": "KEYCODE_DPAD_UP", "down": "KEYCODE_DPAD_DOWN", "left": "KEYCODE_DPAD_LEFT",
    "right": "KEYCODE_DPAD_RIGHT", "ok": "KEYCODE_DPAD_CENTER", "menu": "KEYCODE_MENU",
}
MIN_TARGET_DP = 48


class PtaError(Exception):
    """A problem the tester can act on; printed without a traceback."""


# ---------- adb ----------

def adb(serial, *args, raw=False, timeout=60, check=False):
    """Run adb on one device with an argument list. Never through a shell on this machine."""
    if not shutil.which("adb"):
        raise PtaError("adb is not on PATH: install Android platform-tools")
    cmd = ["adb", *(["-s", serial] if serial else []), *args]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise PtaError(f"adb timed out after {timeout}s: {' '.join(args[:3])}")
    if check and r.returncode != 0:
        raise PtaError(f"adb {' '.join(args[:3])} failed: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return r.stdout if raw else r.stdout.decode("utf-8", "replace")


def devices():
    lines = adb(None, "devices", "-l").splitlines()[1:]
    return [line.split()[0:2] + [" ".join(line.split()[2:])] for line in lines if line.strip()]


# ---------- personas and state ----------

def persona(pid):
    if not PERSONA_RE.match(pid or ""):
        raise PtaError("--as needs a persona id (lower case letters, digits, '-')")
    try:
        data = json.loads(PERSONAS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PtaError(f"cannot read {PERSONAS_FILE}: {exc}")
    for p in data:
        if isinstance(p, dict) and p.get("id") == pid:
            if "android" not in p.get("platforms", []):
                raise PtaError(f"persona '{pid}' is not an Android persona (platforms: {p.get('platforms')})")
            return p
    raise PtaError(f"no persona '{pid}' in {PERSONAS_FILE}")


def run_dir(pid):
    d = OUT / pid
    d.mkdir(parents=True, exist_ok=True)
    return d


def state_file(pid):
    # Kept apart from the tester's own folder (android/<persona>/), where the tester writes its report
    d = OUT / ".state"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{pid}.json"


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check_state(pid, state):
    """Refuse a state file changed outside pta. Every value that reaches adb is checked here,
    because the tester has a Write tool and the app under test may try to steer it."""
    bad = PtaError(f"the run state of '{pid}' was changed outside pta: run  pta stop --as {pid}  and start again")
    if not isinstance(state, dict) or state.get("persona") != pid:
        raise bad
    if not isinstance(state.get("app"), str) or not PKG_RE.match(state["app"]):
        raise bad
    if not isinstance(state.get("serial"), str) or not SERIAL_RE.match(state["serial"]):
        raise bad
    if state.get("form") not in {"phone", "tablet", "tv"} or not _is_int(state.get("step")) or not _is_int(state.get("density")):
        raise bad
    screen = state.get("screen", [1, 1])
    if not (isinstance(screen, list) and len(screen) == 2 and all(_is_int(v) and 0 < v < 20000 for v in screen)):
        raise bad
    for e in state.get("elements", []):
        c = e.get("centre") if isinstance(e, dict) else None
        if not (isinstance(c, list) and len(c) == 2 and all(_is_int(v) and 0 <= v <= 20000 for v in c)):
            raise bad
    before = state.get("before", {})
    if not isinstance(before, dict) or not all(isinstance(v, str) for v in before.values()):
        raise bad
    if not _is_int(state.get("log_since", 0)):
        raise bad
    return state


def load_state(pid):
    f = state_file(pid)
    if not f.exists():
        raise PtaError(f"'{pid}' is not started: run  pta start --as {pid} --app <package>")
    try:
        state = json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        state = None
    return check_state(pid, state)


def save_state(pid, state):
    state_file(pid).write_text(json.dumps(state, indent=2), encoding="utf-8")


def log(pid, entry):
    entry = {"time": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **entry}
    with open(run_dir(pid) / "log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ---------- the screen ----------

def parse_xml(data):
    """Parse a uiautomator dump, refusing DOCTYPE/ENTITY declarations and oversized input."""
    idx = data.find(b"<")
    if idx < 0:
        return None
    data = data[idx:]
    if len(data) > MAX_XML or b"\x00" in data:
        return None
    upper = data.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        return None
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        return None


def bounds(node):
    b = re.findall(r"-?\d+", node.get("bounds", ""))
    return tuple(map(int, b)) if len(b) == 4 else None


def elements(root, w, h):
    """Visible elements worth acting on or reading, in document order."""
    out = []
    named_by_row = set()  # texts already read out as part of a row's name: not listed again
    for n in root.iter("node"):
        if id(n) in named_by_row:
            continue
        text = " ".join((n.get("text") or "").split())
        desc = " ".join((n.get("content-desc") or "").split())
        if not (text or desc) and (n.get("clickable") == "true" or n.get("focusable") == "true"):
            # A row or card with no name of its own is read out by its texts (as TalkBack does)
            children = [c for c in n.iter("node") if c is not n]
            inner = [" ".join((c.get("text") or c.get("content-desc") or "").split()) for c in children]
            desc = " / ".join(t for t in inner if t)[:80]
            if desc:
                named_by_row.update(id(c) for c in children
                                    if c.get("clickable") != "true" and c.get("focusable") != "true"
                                    and not c.get("class", "").endswith("EditText"))
        cls = n.get("class", "")
        edit = cls.endswith("EditText")
        clickable = n.get("clickable") == "true" or n.get("long-clickable") == "true"
        focusable = n.get("focusable") == "true"
        b = bounds(n)
        if not b or not (text or desc or edit or clickable):
            continue
        x1, y1, x2, y2 = b
        if x2 <= x1 or y2 <= y1:
            continue
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        if not (0 <= cx <= w and 0 <= cy <= h):
            continue
        kind = "field" if edit else "button" if clickable else "text"
        item = {
            "kind": kind, "label": (text or desc)[:80], "text_len": len(text), "centre": [cx, cy], "size": [x2 - x1, y2 - y1],
            "focused": n.get("focused") == "true", "focusable": focusable, "bounds": [x1, y1, x2, y2],
            "id": n.get("resource-id") or "", "checked": n.get("checked") == "true" if n.get("checkable") == "true" else None,
        }
        prev = out[-1] if out else None
        if prev and item["label"] and item["label"] == prev["label"] and inside(item["bounds"], prev["bounds"]):
            # A wrapper inside a wrapper with the same name: one row on screen, listed once.
            # Keep the innermost (the one that takes the tap or the focus), with the strongest kind.
            item["focused"] = item["focused"] or prev["focused"]
            if prev["kind"] == "button" and item["kind"] == "text":
                item["kind"] = "button"
            out[-1] = item
            continue
        out.append(item)
    return out


def inside(inner, outer):
    return outer[0] <= inner[0] and outer[1] <= inner[1] and inner[2] <= outer[2] and inner[3] <= outer[3]


def a11y_notes(items, density):
    """Controls with no name, touch targets under 48 dp. Measured, not guessed."""
    scale = (density or 160) / 160
    no_name = [i for i, e in enumerate(items, 1) if e["kind"] != "text" and not e["label"]]
    small = [i for i, e in enumerate(items, 1)
             if e["kind"] != "text" and min(e["size"]) / scale < MIN_TARGET_DP]
    notes = []
    if no_name:
        notes.append(f"accessibility: {len(no_name)} control(s) with no name: " + ", ".join(f"[{i}]" for i in no_name))
    if small:
        notes.append(f"accessibility: {len(small)} touch target(s) under {MIN_TARGET_DP} dp: " + ", ".join(f"[{i}]" for i in small))
    return notes


def screenshot(serial, path):
    png = adb(serial, "exec-out", "screencap", "-p", raw=True)
    start = png.find(b"\x89PNG")
    if start < 0:
        raise PtaError("no screenshot: is the device awake and unlocked?")
    png = png[start:]
    w = int.from_bytes(png[16:20], "big")
    h = int.from_bytes(png[20:24], "big")
    try:
        from PIL import Image  # optional
        img = Image.open(io.BytesIO(png)).convert("RGB")
        img.resize((max(1, w // 2), max(1, h // 2))).save(path)
        return w, h, 2
    except ImportError:
        path.write_bytes(png)
        return w, h, 1


def look(pid, state, note=""):
    serial = state["serial"]
    d = run_dir(pid)
    state["step"] = state.get("step", 0) + 1
    nn = f"{state['step']:03d}"
    png_path = d / f"{nn}.png"
    w, h, factor = screenshot(serial, png_path)
    adb(serial, "shell", "uiautomator", "dump", "/data/local/tmp/pta-ui.xml")
    xml = adb(serial, "exec-out", "cat", "/data/local/tmp/pta-ui.xml", raw=True)
    root = parse_xml(xml)
    if root is not None:
        (d / f"{nn}.xml").write_bytes(xml[xml.find(b"<"):])
    items = elements(root, w, h) if root is not None else []
    state["elements"] = items
    state["screen"] = [w, h]
    save_state(pid, state)

    if note:
        print(note)
    shown = f"half size: multiply points read on it by {factor}" if factor == 2 else "full size"
    print(f"screenshot: {png_path} (screen {w}x{h}, {shown}; read it to see the screen)")
    app = state["app"]
    top = adb(serial, "shell", "dumpsys", "window", "displays")
    focus = re.search(r"mCurrentFocus=Window\{[^ ]+ [^ ]+ ([^}/ ]+)", top) or re.search(r"mFocusedApp=.*? ([A-Za-z0-9_.]+)/", top)
    current = focus.group(1) if focus else "unknown"
    if current != app and current != "unknown":
        print(f"NOTE: the app in front is {current}, not {app}")
    if root is None:
        print("(no element list: the screen tree could not be read; use the screenshot and tap X Y)")
    for i, e in enumerate(items, 1):
        extra = []
        if e["focused"]:
            extra.append("FOCUSED")
        if e["checked"] is not None:
            extra.append("checked" if e["checked"] else "not checked")
        label = f'"{e["label"]}"' if e["label"] else "(no name)"
        print(f"[{i}] {e['kind']} {label}{' ' + ' '.join(extra) if extra else ''}")
    tv = state.get("form") == "tv"
    if tv and items and not any(e["focused"] for e in items):
        print("FOCUS: no element reports the focus: look for a highlight on the screenshot; if there is none, that is a finding")
    for line in a11y_notes(items, state.get("density")):
        if tv and "touch target" in line:
            continue  # a remote has no touch targets
        print(line)
    # Read the device log from the last look on, without clearing it (it is the user's phone's log too)
    since = ["-T", f"{state['log_since']}.000"] if state.get("log_since") else []
    crash = (adb(serial, "logcat", "-d", *since, "-b", "crash")
             + adb(serial, "logcat", "-d", *since, "AndroidRuntime:E", "*:S"))
    now = adb(serial, "shell", "date", "+%s").strip()
    if now.isascii() and now.isdigit():
        state["log_since"] = int(now)
        save_state(pid, state)
    lines = [x for x in crash.splitlines() if x.strip() and not x.startswith("-----")]
    if lines:
        print("CRASH OR ERROR SINCE THE LAST LOOK:\n" + "\n".join(lines[-15:]))
    log(pid, {"action": "look", "screenshot": png_path.name, "elements": len(items), "app_in_front": current})
    return current


def target(state, words):
    """Element N of the last look, or an X Y point."""
    if len(words) == 1 and re.fullmatch(r"[0-9]{1,4}", words[0]):
        n = int(words[0])
        items = state.get("elements", [])
        if not 1 <= n <= len(items):
            raise PtaError(f"no element [{n}] on the last look ({len(items)} listed): look again")
        e = items[n - 1]
        return e["centre"], {"element": n, "label": e["label"], "id": e["id"]}
    if len(words) == 2 and all(re.fullmatch(r"-?[0-9]{1,5}", w) for w in words):
        x, y = map(int, words)
        w, h = state.get("screen", [10**5, 10**5])
        if not (0 <= x <= w and 0 <= y <= h):
            raise PtaError(f"({x},{y}) is off the {w}x{h} screen")
        return [x, y], {"point": [x, y]}
    raise PtaError("give an element number from the last look, or X Y in real screen pixels")


# ---------- persona settings on the device ----------

def apply_persona(serial, p, app):
    """Font scale, dark mode, app language. Returns what to put back at stop."""
    before = {
        "font_scale": adb(serial, "shell", "settings", "get", "system", "font_scale").strip(),
        "night": adb(serial, "shell", "cmd", "uimode", "night").strip(),
    }
    android = p.get("android", {})
    done = []
    scale = android.get("font_scale", 1.0)
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0.85 <= scale <= 2.0:
        raise PtaError(f"persona '{p['id']}': android.font_scale must be a number from 0.85 to 2.0")
    locale = p.get("locale")
    if locale is not None and (not isinstance(locale, str) or not LOCALE_RE.match(locale)):
        raise PtaError(f"persona '{p['id']}': locale must look like 'en' or 'en-GB'")
    adb(serial, "shell", "settings", "put", "system", "font_scale", str(float(scale)))
    done.append(f"font scale {scale}")
    night = "yes" if p.get("theme") == "dark" else "no"
    adb(serial, "shell", "cmd", "uimode", "night", night)
    done.append("dark mode" if night == "yes" else "light mode")
    if locale:
        sdk = adb(serial, "shell", "getprop", "ro.build.version.sdk").strip()
        if sdk.isdigit() and int(sdk) >= 33:
            r = adb(serial, "shell", "cmd", "locale", "set-app-locales", app, "--locales", locale)
            done.append(f"app language {locale}" if "Exception" not in r else f"app language {locale} refused by the device")
        else:
            done.append(f"app language not set (needs Android 13+, device is API {sdk or '?'}): the app runs in the device language")
    return before, done


def restore(serial, before, app):
    fs = before.get("font_scale", "")
    if re.fullmatch(r"[0-9]{1,2}(\.[0-9]{1,6})?", fs):
        adb(serial, "shell", "settings", "put", "system", "font_scale", fs)
    elif fs == "null":  # never set before the run: remove ours so the device default applies again
        adb(serial, "shell", "settings", "delete", "system", "font_scale")
    night = before.get("night", "")
    m = re.search(r"Night mode: (yes|no|auto)", night)
    if m:
        adb(serial, "shell", "cmd", "uimode", "night", m.group(1))
    if app and PKG_RE.match(app):
        adb(serial, "shell", "cmd", "locale", "set-app-locales", app, "--locales", "")


def launch(serial, app):
    """Open the app from its launcher entry: phone and tablet apps, then TV (leanback) apps."""
    for category in ("android.intent.category.LAUNCHER", "android.intent.category.LEANBACK_LAUNCHER"):
        out = adb(serial, "shell", "cmd", "package", "resolve-activity", "--brief",
                  "-a", "android.intent.action.MAIN", "-c", category, app)
        component = out.strip().splitlines()[-1].strip() if out.strip() else ""
        if re.fullmatch(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+", component):
            adb(serial, "shell", "am", "start", "-W", "-a", "android.intent.action.MAIN",
                "-c", category, "-n", component, timeout=30)
            return
    raise PtaError(f"{app} has no launcher entry (phone or TV): it cannot be opened like a user would")


# ---------- commands ----------

def cmd_devices(_args):
    found = devices()
    if not found:
        print("no device: start an emulator or plug in a phone with USB debugging on")
    for serial, status, info in found:
        print(f"{serial}  {status}  {info}")


def cmd_start(args):
    p = persona(args.as_)
    if not PKG_RE.match(args.app or ""):
        raise PtaError("--app needs an Android package name, such as com.example.app")
    ready = [d for d in devices() if d[1] == "device"]
    if args.serial:
        if not SERIAL_RE.match(args.serial) or args.serial not in [d[0] for d in ready]:
            raise PtaError(f"device '{args.serial}' is not connected and ready: pta devices")
        serial = args.serial
    elif len(ready) == 1:
        serial = ready[0][0]
    else:
        raise PtaError(f"{len(ready)} devices ready: choose one with --serial (pta devices)")
    if state_file(p["id"]).exists():
        raise PtaError(f"'{p['id']}' is already started (or did not stop): run  pta stop --as {p['id']}  first, "
                       f"so the device's own settings are put back before new ones are saved")
    installed = {line.strip() for line in adb(serial, "shell", "pm", "list", "packages", args.app).splitlines()}
    if f"package:{args.app}" not in installed:
        raise PtaError(f"{args.app} is not installed on {serial}: install it first (adb install app.apk)")
    density = re.findall(r"\d+", adb(serial, "shell", "wm", "density"))
    before, done = apply_persona(serial, p, args.app)
    # A second run of the same persona adds to its screenshots, never overwrites them
    taken = [int(f.stem) for f in run_dir(p["id"]).glob("[0-9][0-9][0-9].png")]
    state = {"persona": p["id"], "serial": serial, "app": args.app, "before": before, "step": max(taken, default=0),
             "density": int(density[-1]) if density else 160, "form": p["android"].get("form", "phone")}
    adb(serial, "shell", "am", "force-stop", args.app)
    adb(serial, "shell", "input", "keyevent", "KEYCODE_HOME")  # leave whatever was on top
    launch(serial, args.app)
    time.sleep(3)
    log(p["id"], {"action": "start", "serial": serial, "app": args.app, "settings": done})
    front = look(p["id"], state, note=f"{p['id']} on {serial} ({state['form']}): {', '.join(done)}")
    if front not in (args.app, "unknown"):
        # A screen left over from before the run (a sign-in, a dialog) can cover the app: one more try
        adb(serial, "shell", "input", "keyevent", "KEYCODE_BACK")
        launch(serial, args.app)
        time.sleep(3)
        front = look(p["id"], state, note=f"retried: {front} was in front of {args.app}")
        if front not in (args.app, "unknown"):
            print(f"START PROBLEM: {front} stays in front of {args.app}. Report it, and do not sign in or "
                  f"accept anything on that screen.")
    if state["form"] == "tv":
        print("TV persona: use only  pta key up|down|left|right|ok|back|home [count]  and  pta relaunch  (no taps)")


def cmd_look(args):
    look(args.as_, load_state(args.as_))


def cmd_tap(args, long=False):
    state = load_state(args.as_)
    (x, y), what = target(state, args.where)
    if state.get("form") == "tv":
        print("NOTE: a TV has no touch screen: a TV persona uses  pta key  only")
    if long:
        adb(state["serial"], "shell", "input", "swipe", str(x), str(y), str(x), str(y), "800")
    else:
        adb(state["serial"], "shell", "input", "tap", str(x), str(y))
    log(args.as_, {"action": "longpress" if long else "tap", **what, "at": [x, y]})
    time.sleep(1.0)
    look(args.as_, state)


def type_lines(text):
    """Strip what adb cannot type (accents, control characters); split on newlines."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    cleaned = "".join(ch for ch in ascii_text.replace("\r\n", "\n").replace("\t", " ") if ch == "\n" or 32 <= ord(ch) < 127)
    return cleaned.split("\n"), cleaned != text.replace("\r\n", "\n").replace("\t", " ")


def cmd_type(args):
    state = load_state(args.as_)
    serial = state["serial"]
    lines, changed = type_lines(args.text)
    # Clear the field: as many deletes as the focused field's text, 40 when it cannot be read
    focused = next((e for e in state.get("elements", []) if e.get("focused") and e.get("kind") == "field"), None)
    current = focused.get("text_len", 0) if focused else 0
    deletes = min(max(current + 5, 40), 500)
    adb(serial, "shell", "input", "keyevent", "KEYCODE_MOVE_END")
    adb(serial, "shell", "input", "keyevent", *(["KEYCODE_DEL"] * deletes))
    for i, line in enumerate(lines):
        if i:
            adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
        if line:
            # `input text` runs in the device's /bin/sh: quote it, and %s stands for a space
            adb(serial, "shell", "input", "text", shlex.quote(line.replace(" ", "%s")))
    log(args.as_, {"action": "type", "chars": len(args.text)})
    if changed:
        print("NOTE: adb cannot type accents or symbols outside ASCII: they were left out")
    time.sleep(0.8)
    look(args.as_, state)


def cmd_swipe(args):
    state = load_state(args.as_)
    w, h = state.get("screen", [1080, 1920])
    cx, cy = w // 2, h // 2
    dx, dy = int(w * 0.3), int(h * 0.3)
    vectors = {"up": (cx, cy + dy, cx, cy - dy), "down": (cx, cy - dy, cx, cy + dy),
               "left": (cx + dx, cy, cx - dx, cy), "right": (cx - dx, cy, cx + dx, cy)}
    x1, y1, x2, y2 = vectors[args.direction]
    adb(state["serial"], "shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), "400")
    log(args.as_, {"action": "swipe", "direction": args.direction})
    time.sleep(1.0)
    look(args.as_, state)


def cmd_key(args):
    state = load_state(args.as_)
    for i in range(args.count):
        if i:
            time.sleep(0.35)  # one press at a time, as a person on a remote
        adb(state["serial"], "shell", "input", "keyevent", KEYS[args.key])
    log(args.as_, {"action": "key", "key": args.key, "count": args.count})
    time.sleep(0.8)
    look(args.as_, state)


def cmd_relaunch(args):
    state = load_state(args.as_)
    adb(state["serial"], "shell", "am", "force-stop", state["app"])
    launch(state["serial"], state["app"])
    log(args.as_, {"action": "relaunch"})
    time.sleep(3)
    look(args.as_, state)


def salvage(pid):
    """For stop only: the values of a changed state file that still pass their own check, so the
    device's settings can still be put back. Nothing that fails a check is used."""
    try:
        raw = json.loads(state_file(pid).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    serial = raw.get("serial") if isinstance(raw.get("serial"), str) and SERIAL_RE.match(raw["serial"]) else None
    app = raw.get("app") if isinstance(raw.get("app"), str) and PKG_RE.match(raw["app"]) else None
    before = raw.get("before") if isinstance(raw.get("before"), dict) else {}
    before = {k: v for k, v in before.items() if k in ("font_scale", "night") and isinstance(v, str)}
    if not re.fullmatch(r"[0-9]{1,2}(\.[0-9]{1,6})?", before.get("font_scale", "")):
        before["font_scale"] = "null"  # unknown: fall back to the device default rather than keep the persona's
    return serial, app, before


def cmd_stop(args):
    try:
        state = load_state(args.as_)
        serial, app, before, note = state["serial"], state["app"], state.get("before", {}), ""
    except PtaError:
        if not state_file(args.as_).exists():
            raise
        serial, app, before = salvage(args.as_)
        note = " (the run state had been changed: only the values that passed their checks were used)"
        if not serial or serial not in [d[0] for d in devices()]:
            state_file(args.as_).unlink(missing_ok=True)
            raise PtaError(f"the run state of '{args.as_}' was changed and names no connected device: settings were "
                           f"NOT put back. Check text size, dark mode and app language on the device by hand.")
    restore(serial, before, app)  # restore() only passes values that match their own patterns
    log(args.as_, {"action": "stop", "tampered": bool(note)})
    state_file(args.as_).unlink(missing_ok=True)
    print(f"stopped {args.as_}: device settings put back{note}, screens in {run_dir(args.as_)}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pta", description="Android tool for one persona tester")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("devices")
    for name in ("start", "look", "tap", "longpress", "type", "swipe", "key", "relaunch", "stop"):
        sp = sub.add_parser(name)
        sp.add_argument("--as", dest="as_", required=True, help="persona id")
        if name == "start":
            sp.add_argument("--app", required=True)
            sp.add_argument("--serial")
        elif name in ("tap", "longpress"):
            sp.add_argument("where", nargs="+")
        elif name == "type":
            sp.add_argument("text")
        elif name == "swipe":
            sp.add_argument("direction", choices=["up", "down", "left", "right"])
        elif name == "key":
            sp.add_argument("key", choices=sorted(KEYS))
            sp.add_argument("count", nargs="?", type=int, default=1, choices=range(1, 11),
                            metavar="count", help="presses, 1 to 10 (default 1)")
    args = ap.parse_args(argv)
    handlers = {
        "devices": cmd_devices, "start": cmd_start, "look": cmd_look, "tap": cmd_tap,
        "longpress": lambda a: cmd_tap(a, long=True), "type": cmd_type, "swipe": cmd_swipe,
        "key": cmd_key, "relaunch": cmd_relaunch, "stop": cmd_stop,
    }
    try:
        handlers[args.cmd](args)
    except PtaError as exc:
        print(f"pta: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
