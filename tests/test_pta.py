"""Unit tests for android/pta.py that need no device. Run: python3 -m unittest discover -s tests"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("pta", ROOT / "android" / "pta.py")
pta = importlib.util.module_from_spec(spec)
sys.modules["pta"] = pta
spec.loader.exec_module(pta)

TREE = b"""warning: something first
<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>
<hierarchy rotation="0">
  <node class="android.widget.FrameLayout" bounds="[0,0][1080,1920]" clickable="false" text="" content-desc="">
    <node class="android.widget.TextView" text="Welcome" content-desc="" bounds="[100,100][980,200]" clickable="false"/>
    <node class="android.widget.EditText" text="" content-desc="" bounds="[100,300][980,400]" clickable="true" focused="true"/>
    <node class="android.widget.Button" text="Next" content-desc="" bounds="[100,500][980,640]" clickable="true"/>
    <node class="android.widget.ImageButton" text="" content-desc="" bounds="[10,10][60,60]" clickable="true"/>
    <node class="android.widget.LinearLayout" text="" content-desc="" bounds="[0,700][1080,800]" clickable="true">
      <node class="android.widget.TextView" text="Network" content-desc="" bounds="[20,710][500,790]" clickable="false"/>
    </node>
    <node class="android.widget.TextView" text="Off screen" content-desc="" bounds="[100,3000][980,3100]" clickable="false"/>
  </node>
</hierarchy>"""


class ParseXml(unittest.TestCase):
    def test_skips_leading_warning(self):
        self.assertIsNotNone(pta.parse_xml(TREE))

    def test_refuses_doctype_and_entities(self):
        bomb = b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa">]><hierarchy>&a;</hierarchy>'
        self.assertIsNone(pta.parse_xml(bomb))

    def test_refuses_oversized_and_nul(self):
        self.assertIsNone(pta.parse_xml(b"<a>" + b"x" * (pta.MAX_XML + 1) + b"</a>"))
        self.assertIsNone(pta.parse_xml(b"<a>\x00</a>"))

    def test_no_xml(self):
        self.assertIsNone(pta.parse_xml(b"ERROR: null root node returned by UiTestAutomationBridge."))


class Elements(unittest.TestCase):
    def setUp(self):
        self.items = pta.elements(pta.parse_xml(TREE), 1080, 1920)

    def test_kinds_labels_and_off_screen(self):
        got = [(e["kind"], e["label"]) for e in self.items]
        self.assertIn(("text", "Welcome"), got)
        self.assertIn(("field", ""), got)
        self.assertIn(("button", "Next"), got)
        self.assertNotIn(("text", "Off screen"), got)

    def test_row_named_by_its_texts(self):
        got = [(e["kind"], e["label"]) for e in self.items]
        self.assertIn(("button", "Network"), got)
        self.assertNotIn(("text", "Network"), got)  # not listed a second time under its own number

    def test_focus_and_centre(self):
        field = next(e for e in self.items if e["kind"] == "field")
        self.assertTrue(field["focused"])
        self.assertEqual(field["centre"], [540, 350])

    def test_a11y_notes(self):
        notes = " ".join(pta.a11y_notes(self.items, 160))
        self.assertIn("with no name", notes)          # the icon button and the field
        self.assertNotIn("under 48 dp", notes)         # the 50x50 px icon at 160 dpi is 50 dp: big enough
        notes_hd = " ".join(pta.a11y_notes(self.items, 480))  # 50 px at 480 dpi = 16.7 dp: too small
        self.assertIn("under 48 dp", notes_hd)


NESTED = b"""<hierarchy>
  <node class="android.widget.FrameLayout" text="" content-desc="" bounds="[0,0][1920,1080]" clickable="false">
    <node class="android.widget.LinearLayout" text="" content-desc="" bounds="[100,100][900,300]" focusable="true">
      <node class="android.widget.LinearLayout" text="" content-desc="" bounds="[110,110][890,290]" clickable="true" focused="true">
        <node class="android.widget.TextView" text="Device name" content-desc="" bounds="[120,120][600,180]"/>
      </node>
    </node>
    <node class="android.widget.LinearLayout" text="" content-desc="" bounds="[100,400][900,500]" clickable="true">
      <node class="android.widget.TextView" text="Device name" content-desc="" bounds="[120,410][600,490]"/>
    </node>
  </node>
</hierarchy>"""


class NestedWrappers(unittest.TestCase):
    def test_wrappers_with_one_name_listed_once(self):
        items = pta.elements(pta.parse_xml(NESTED), 1920, 1080)
        rows = [e for e in items if e["label"] == "Device name"]
        self.assertEqual(len(rows), 2)  # the nested pair collapses; the separate row below stays
        self.assertTrue(rows[0]["focused"])
        self.assertEqual(rows[0]["kind"], "button")


class Targets(unittest.TestCase):
    state = {"elements": [{"centre": [10, 20], "label": "OK", "id": "x"}], "screen": [100, 200]}

    def test_element_number(self):
        self.assertEqual(pta.target(self.state, ["1"])[0], [10, 20])

    def test_bad_number_and_off_screen_point(self):
        with self.assertRaises(pta.PtaError):
            pta.target(self.state, ["2"])
        with self.assertRaises(pta.PtaError):
            pta.target(self.state, ["500", "5"])
        with self.assertRaises(pta.PtaError):
            pta.target(self.state, ["a;b"])


class Typing(unittest.TestCase):
    def test_strips_accents_and_controls(self):
        lines, changed = pta.type_lines("Café\x07 ok\nline2")
        self.assertEqual(lines, ["Cafe ok", "line2"])
        self.assertTrue(changed)

    def test_device_shell_quoting(self):
        calls = []
        with mock.patch.object(pta, "load_state", return_value={"serial": "emulator-5554", "app": "a.b"}), \
             mock.patch.object(pta, "adb", side_effect=lambda *a, **k: calls.append(a) or ""), \
             mock.patch.object(pta, "look"), mock.patch.object(pta, "log"), mock.patch.object(pta.time, "sleep"):
            pta.cmd_type(type("A", (), {"as_": "maya", "text": "a'b; id $(x)"})())
        typed = [c for c in calls if c[1:4] == ("shell", "input", "text")]
        self.assertEqual(len(typed), 1)
        arg = typed[0][4]
        self.assertTrue(arg.startswith("'") and arg.endswith("'"), arg)  # one quoted word for the device shell
        self.assertNotIn(" ", arg)


class Validation(unittest.TestCase):
    def test_package_and_persona_patterns(self):
        self.assertTrue(pta.PKG_RE.match("com.example.app"))
        for bad in ("x;id", "com.example app", "-p", "com..x"):
            self.assertFalse(pta.PKG_RE.match(bad), bad)
        with self.assertRaises(pta.PtaError):
            pta.persona("Bad Id")

    def test_web_only_persona_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "p.json"
            f.write_text(json.dumps([{"id": "webby", "platforms": ["web"]}]))
            with mock.patch.object(pta, "PERSONAS_FILE", f):
                with self.assertRaises(pta.PtaError):
                    pta.persona("webby")

    def test_keys_are_an_allowlist(self):
        with self.assertRaises(SystemExit):
            with mock.patch("sys.stderr"):
                pta.main(["key", "power", "--as", "raj"])

    def test_key_count_bounded(self):
        for bad in ("0", "11", "x"):
            with self.assertRaises(SystemExit):
                with mock.patch("sys.stderr"):
                    pta.main(["key", "down", bad, "--as", "raj"])

    def test_key_count_presses(self):
        calls = []
        with mock.patch.object(pta, "load_state", return_value={"serial": "s", "app": "a.b"}), \
             mock.patch.object(pta, "adb", side_effect=lambda *a, **k: calls.append(a) or ""), \
             mock.patch.object(pta, "look"), mock.patch.object(pta, "log"), mock.patch.object(pta.time, "sleep"):
            self.assertEqual(pta.main(["key", "down", "3", "--as", "raj"]), 0)
        self.assertEqual(calls.count(("s", "shell", "input", "keyevent", "KEYCODE_DPAD_DOWN")), 3)


GOOD_STATE = {"persona": "raj", "serial": "emulator-5554", "app": "com.example.app", "form": "tv", "step": 3,
              "density": 320, "screen": [1920, 1080], "elements": [{"centre": [10, 20], "label": "OK", "id": ""}],
              "before": {"font_scale": "1.0", "night": "Night mode: no"}}


class StateTampering(unittest.TestCase):
    """The tester has a Write tool: a state file it changed must never reach the device shell."""

    def check(self, **change):
        state = json.loads(json.dumps(GOOD_STATE))
        state.update(change)
        return pta.check_state("raj", state)

    def test_good_state_passes(self):
        self.assertEqual(self.check()["app"], "com.example.app")

    def test_injected_values_refused(self):
        for change in ({"app": "a.b;reboot"}, {"serial": "x;id"}, {"persona": "maya"}, {"form": "car"},
                       {"elements": [{"centre": ["1;reboot", 2]}]}, {"elements": [{"centre": [1, True]}]},
                       {"screen": ["1920", 1080]}, {"before": {"font_scale": 2}}, {"step": "3"}):
            with self.assertRaises(pta.PtaError, msg=change):
                self.check(**change)

    def test_unreadable_state_refused(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pta, "OUT", Path(d)):
            pta.state_file("raj").write_text("{not json")
            with self.assertRaises(pta.PtaError):
                pta.load_state("raj")

    def test_start_refuses_open_run(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pta, "OUT", Path(d)), \
             mock.patch.object(pta, "devices", return_value=[["emulator-5554", "device", ""]]), \
             mock.patch.object(pta, "persona", return_value={"id": "raj", "android": {"form": "tv"}}), \
             mock.patch.object(pta, "adb", return_value="package:com.example.app\n"):
            pta.state_file("raj").write_text(json.dumps(GOOD_STATE))
            with self.assertRaises(pta.PtaError) as ctx:
                pta.cmd_start(type("A", (), {"as_": "raj", "app": "com.example.app", "serial": None})())
            self.assertIn("already started", str(ctx.exception))


class StopAfterTampering(unittest.TestCase):
    def test_stop_restores_only_checked_values(self):
        bad = dict(GOOD_STATE, app="a.b;id", before={"font_scale": "2;id", "night": "Night mode: no"})
        calls = []
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pta, "OUT", Path(d)), \
             mock.patch.object(pta, "devices", return_value=[["emulator-5554", "device", ""]]), \
             mock.patch.object(pta, "adb", side_effect=lambda *a, **k: calls.append(a) or ""), \
             mock.patch.object(pta, "log"):
            pta.state_file("raj").write_text(json.dumps(bad))
            pta.cmd_stop(type("A", (), {"as_": "raj"})())
            self.assertFalse(pta.state_file("raj").exists())
        flat = " ".join(" ".join(map(str, c)) for c in calls)
        self.assertNotIn(";", flat)                                   # nothing injected reached adb
        self.assertIn("settings delete system font_scale", flat)      # unknown scale -> device default
        self.assertIn("uimode night no", flat)                        # valid value still restored
        self.assertNotIn("set-app-locales", flat)                     # bad app: no locale reset


class DeviceSettings(unittest.TestCase):
    def record(self, fn, *args):
        calls = []
        with mock.patch.object(pta, "adb", side_effect=lambda *a, **k: calls.append(a) or "34"):
            result = fn(*args)
        return calls, result

    def test_bad_locale_or_scale_refused_before_any_change(self):
        for persona in ({"id": "x", "locale": "en;id", "android": {}},
                        {"id": "x", "locale": "en", "android": {"font_scale": "2;id"}}):
            calls = []
            with mock.patch.object(pta, "adb", side_effect=lambda *a, **k: calls.append(a) or ""):
                with self.assertRaises(pta.PtaError):
                    pta.apply_persona("s", persona, "com.example.app")
            self.assertFalse([c for c in calls if "put" in c or "night" in c[2:4]], calls)

    def test_unset_font_scale_is_deleted_back(self):
        calls, _ = self.record(pta.restore, "s", {"font_scale": "null", "night": "Night mode: no"}, "com.example.app")
        self.assertIn(("s", "shell", "settings", "delete", "system", "font_scale"), calls)

    def test_installed_check_is_exact(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pta, "OUT", Path(d)), \
             mock.patch.object(pta, "devices", return_value=[["emulator-5554", "device", ""]]), \
             mock.patch.object(pta, "persona", return_value={"id": "raj", "android": {"form": "tv"}}), \
             mock.patch.object(pta, "adb", return_value="package:com.example.application\n"):
            with self.assertRaises(pta.PtaError) as ctx:
                pta.cmd_start(type("A", (), {"as_": "raj", "app": "com.example.app", "serial": None})())
            self.assertIn("not installed", str(ctx.exception))

    def test_non_ascii_digits_refused(self):
        with self.assertRaises(pta.PtaError):
            pta.target(GOOD_STATE, ["²"])


if __name__ == "__main__":
    unittest.main()
