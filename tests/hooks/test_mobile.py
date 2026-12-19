#!/usr/bin/env python3
"""Tests for mobile support: mobile_setup.py, the no_slop exclusions, and the
Supabase pgTAP gate in gates_detect.py.

Tool presence (adb, xcrun, maestro) is machine-dependent, so assertions
target what is deterministic: app detection, the additive --write merges,
idempotency, and the parsed MOBILE_JSON / GATES_JSON lines.
"""

import json
import os
import unittest

from test_hooks import Base, run_cli, run_hook


def last_json(stdout, prefix):
    line = None
    for ln in stdout.splitlines():
        if ln.startswith(prefix):
            line = ln[len(prefix):]
    return json.loads(line) if line is not None else None


class TestMobileSetup(Base):
    def setup_json(self, args):
        r = run_cli("mobile_setup.py", args, self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        obj = last_json(r.stdout, "MOBILE_JSON: ")
        self.assertIsNotNone(obj, "no MOBILE_JSON line in:\n" + r.stdout)
        return obj, r

    def read(self, rel):
        with open(os.path.join(self.root, rel)) as f:
            return json.load(f)

    def expo_monorepo(self):
        self.write("package.json", json.dumps({"workspaces": ["apps/*"]}))
        self.write("apps/mobile/package.json", json.dumps(
            {"dependencies": {"expo": "~54.0.0", "react-native": "0.81"}}))
        self.write("apps/web/package.json", json.dumps(
            {"dependencies": {"next": "16"}}))

    def test_no_app_reports_and_exits_zero(self):
        obj, _ = self.setup_json([])
        self.assertEqual(obj["apps"], [])
        self.assertFalse(obj["wrote"])
        self.assertIn("device_paths", obj["host"])
        for key in ("android-local", "ios-local", "cloud"):
            self.assertIn(key, obj["host"]["device_paths"])

    def test_expo_app_in_monorepo_detected(self):
        self.expo_monorepo()
        obj, _ = self.setup_json([])
        self.assertEqual(obj["apps"], [{"path": "apps/mobile",
                                        "kind": "expo"}])

    def test_other_kinds_detected(self):
        self.write("package.json", json.dumps(
            {"dependencies": {"react-native": "0.81"}}))
        self.write("packages/flutter_app/pubspec.yaml",
                   "name: x\ndependencies:\n  flutter:\n    sdk: flutter\n")
        self.write("apps/native/android/build.gradle", "// gradle\n")
        obj, _ = self.setup_json([])
        kinds = {a["path"]: a["kind"] for a in obj["apps"]}
        self.assertEqual(kinds, {".": "react-native",
                                 "packages/flutter_app": "flutter",
                                 "apps/native": "native"})

    def test_xtool_app_detected(self):
        # FR-IOS-08: a SwiftPM package with xtool.yml is an xtool iOS app,
        # at the root or under apps/.
        self.write("apps/ios/Package.swift", "// swift-tools-version: 6.0\n")
        self.write("apps/ios/xtool.yml", "version: 1\n")
        self.write("Package.swift", "// swift-tools-version: 6.0\n")
        obj, _ = self.setup_json([])
        kinds = {a["path"]: a["kind"] for a in obj["apps"]}
        # A bare Package.swift without xtool.yml is not a mobile app.
        self.assertEqual(kinds, {"apps/ios": "xtool"})
        self.assertIn("ios-device", obj["host"]["device_paths"])
        self.assertIn("xtool", obj["host"]["tools"])

    def test_write_freezes_xtool_config(self):
        self.write("Package.swift", "// swift-tools-version: 6.0\n")
        self.write("xtool.yml", "version: 1\nbundleID: com.example.App\n")
        self.write("company/frozen-surfaces.json", json.dumps(
            {"version": 1, "surfaces": [], "always": []}))
        obj, _ = self.setup_json(["--write"])
        cfg = self.read("company/frozen-surfaces.json")
        pats = [s["pattern"] for s in cfg["surfaces"]]
        self.assertEqual(pats, ["xtool.yml"])

    def test_report_only_writes_nothing(self):
        self.expo_monorepo()
        self.setup_json([])
        self.assertFalse(os.path.exists(os.path.join(self.root, ".mcp.json")))
        self.assertFalse(os.path.exists(
            os.path.join(self.root, "company", "no-slop.json")))

    def test_write_merges_mcp_and_keeps_existing(self):
        self.expo_monorepo()
        self.write(".mcp.json", json.dumps({"mcpServers": {
            "playwright": {"command": "npx",
                           "args": ["-y", "@playwright/mcp@latest"]}}}))
        obj, _ = self.setup_json(["--write", "--maestro"])
        servers = self.read(".mcp.json")["mcpServers"]
        self.assertIn("playwright", servers)
        self.assertEqual(servers["agent-device"]["args"][-1], "mcp")
        self.assertEqual(servers["maestro"],
                         {"command": "maestro", "args": ["mcp"]})
        self.assertIn("agent-device", obj["mcp_added"])

    def test_write_freezes_native_config(self):
        self.expo_monorepo()
        self.write("company/frozen-surfaces.json", json.dumps(
            {"version": 1, "surfaces": [], "always": [".env"]}))
        obj, _ = self.setup_json(["--write"])
        cfg = self.read("company/frozen-surfaces.json")
        pats = [s["pattern"] for s in cfg["surfaces"]]
        self.assertEqual(pats, ["apps/mobile/app.json",
                                "apps/mobile/app.config.*",
                                "apps/mobile/eas.json"])
        self.assertEqual(cfg["always"], [".env"])
        self.assertEqual(obj["surfaces_added"], pats)

    def test_write_is_idempotent(self):
        self.expo_monorepo()
        self.setup_json(["--write"])
        first_mcp = self.read(".mcp.json")
        first_frozen = self.read("company/frozen-surfaces.json")
        obj, _ = self.setup_json(["--write"])
        self.assertFalse(obj["wrote"])
        self.assertEqual(self.read(".mcp.json"), first_mcp)
        self.assertEqual(self.read("company/frozen-surfaces.json"),
                         first_frozen)

    def test_slop_config_written_once_and_never_overwritten(self):
        obj, _ = self.setup_json(["--write"])
        self.assertTrue(obj["slop_config_written"])
        self.assertIn("**/locales/**",
                      self.read("company/no-slop.json")["exclude"])
        self.write("company/no-slop.json", json.dumps({"exclude": ["x/**"]}))
        obj, _ = self.setup_json(["--write"])
        self.assertFalse(obj["slop_config_written"])
        self.assertEqual(self.read("company/no-slop.json"),
                         {"exclude": ["x/**"]})

    def test_devices_config_written_with_size_classes(self):
        self.expo_monorepo()
        obj, _ = self.setup_json(["--write"])
        self.assertTrue(obj["devices_config_written"])
        cfg = self.read("company/devices.json")
        names = [d["name"] for d in cfg["mobile"]]
        self.assertEqual(names, ["compact", "standard", "large"])
        widths = [d["width"] for d in cfg["mobile"]]
        self.assertEqual(widths, sorted(widths))
        self.assertEqual(cfg["stress"]["size"], "compact")
        self.assertIn(cfg["full_states_on"], names)
        self.assertIn(360, cfg["web"])

    def test_tablet_class_added_when_app_supports_tablet(self):
        self.expo_monorepo()
        self.write("apps/mobile/app.json", json.dumps(
            {"expo": {"ios": {"supportsTablet": True}}}))
        self.setup_json(["--write"])
        names = [d["name"] for d in self.read("company/devices.json")["mobile"]]
        self.assertIn("tablet", names)

    def test_devices_config_never_overwritten(self):
        self.expo_monorepo()
        self.write("company/devices.json", json.dumps({"mobile": []}))
        obj, _ = self.setup_json(["--write"])
        self.assertFalse(obj["devices_config_written"])
        self.assertEqual(self.read("company/devices.json"), {"mobile": []})

    def test_no_app_writes_no_devices_config(self):
        obj, _ = self.setup_json(["--write"])
        self.assertFalse(obj["devices_config_written"])
        self.assertFalse(os.path.exists(
            os.path.join(self.root, "company", "devices.json")))

    def test_invalid_mcp_json_left_untouched(self):
        self.write(".mcp.json", "{ not json")
        obj, _ = self.setup_json(["--write"])
        self.assertEqual(obj["mcp_added"], [])
        with open(os.path.join(self.root, ".mcp.json")) as f:
            self.assertEqual(f.read(), "{ not json")

    def test_unknown_flag_exits_two(self):
        r = run_cli("mobile_setup.py", ["--wrtie"], self.root)
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown flag", r.stderr)


class TestNoSlopExclusions(Base):
    def payload(self, rel, text):
        return {"tool_name": "Write",
                "tool_input": {"file_path": os.path.join(self.root, rel),
                               "content": text}}

    QUOTED = "Hindi copy \u201cnamaste\u201d \u2014 done"

    def test_catalog_extension_skipped(self):
        r = run_hook("no_slop.py", self.payload("ios/hi.lproj/x.strings",
                                                self.QUOTED), self.root)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_locale_json_blocked_without_config(self):
        r = run_hook("no_slop.py", self.payload("apps/mobile/locales/hi.json",
                                                self.QUOTED), self.root)
        self.assertEqual(r.returncode, 2)

    def test_config_exclude_allows_locale_json(self):
        self.write("company/no-slop.json",
                   json.dumps({"exclude": ["**/locales/**"]}))
        for rel in ("apps/mobile/locales/hi.json", "locales/mr.json"):
            r = run_hook("no_slop.py", self.payload(rel, self.QUOTED),
                         self.root)
            self.assertEqual(r.returncode, 0, rel + ": " + r.stderr)

    def test_config_exclude_does_not_reach_other_paths(self):
        self.write("company/no-slop.json",
                   json.dumps({"exclude": ["**/locales/**"]}))
        r = run_hook("no_slop.py", self.payload("docs/readme.md",
                                                self.QUOTED), self.root)
        self.assertEqual(r.returncode, 2)

    def test_broken_config_fails_closed_to_scanning(self):
        self.write("company/no-slop.json", "{ nope")
        r = run_hook("no_slop.py", self.payload("apps/mobile/locales/hi.json",
                                                self.QUOTED), self.root)
        self.assertEqual(r.returncode, 2)


class TestGatesDetectSupabase(Base):
    def test_pgtap_tests_proposed(self):
        self.write("supabase/tests/rls_test.sql", "select plan(1);\n")
        r = run_cli("gates_detect.py", [], self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        obj = last_json(r.stdout, "GATES_JSON: ")
        self.assertIn("supabase", obj["stacks"])
        cmds = [g["command"] for g in obj["proposed"] + obj["skipped"]]
        self.assertIn("supabase test db", cmds)

    def test_supabase_without_tests_not_a_stack(self):
        self.write("supabase/config.toml", "project_id = 'x'\n")
        r = run_cli("gates_detect.py", [], self.root)
        obj = last_json(r.stdout, "GATES_JSON: ")
        self.assertNotIn("supabase", obj["stacks"])


if __name__ == "__main__":
    unittest.main()
