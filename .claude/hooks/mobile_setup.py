#!/usr/bin/env python3
"""mobile_setup.py - make a project ready for Android and iOS app work.

CLI (not a hook): `python3 .claude/hooks/mobile_setup.py [--write] [--maestro]`.

The standing qa-engineer drives web surfaces through the Playwright MCP. A
native app needs a different pair of hands: a simulator or emulator, and a
controller that can tap, type and screenshot on it. This CLI finds the mobile
apps in the repo, reports which device paths this machine can actually run,
and (with --write) wires the project for them.

What it reports (always):
  - mobile apps found: Expo, bare React Native, Flutter, native iOS/Android,
    SwiftPM iOS apps built with xtool (xtool.yml beside Package.swift),
    at the repo root and one level under apps/ and packages/ (monorepos)
  - host tools: node/npx, adb + emulator (Android), xcrun (iOS, macOS only),
    java + maestro, eas, agent-device
  - which device paths are open here: android-local, ios-local, ios-device
    (a real iPhone over USB through xtool, any OS), cloud (EAS Simulators).
    iOS simulators need macOS with Xcode, so a Linux or cloud session reports
    ios-local as closed and points at ios-device (xtool apps) or cloud.

What --write does (additive only, never removes or overwrites an entry):
  1. .mcp.json: adds an `agent-device` server (via npx, so no global install
     is needed). Adds a `maestro` server only when the maestro CLI is on PATH
     or --maestro is passed, because `maestro mcp` fails to launch without
     the CLI and Java 17+.
  2. company/frozen-surfaces.json: adds each detected app's native config
     (app.json, app.config.*, eas.json, pubspec.yaml, Info.plist,
     AndroidManifest.xml) to surfaces[], so bundle ids, permissions and build
     profiles change only through a change request.
  3. company/no-slop.json: created when absent, excluding locale folders
     from the no-slop hook so translated copy may use its own punctuation.
  4. company/devices.json: created when absent. The screen-size matrix the
     qa-engineer drives: phone size classes (compact, standard, large, and
     tablet when an app declares tablet support), a stress pass (smallest
     size, largest font, longest locale) and web viewport widths.

Emits a machine-readable line prefixed `MOBILE_JSON: `. Stdlib only, Python
3.8. Exits 0 in the normal case, 2 on a bad flag.
"""

import json
import os
import platform
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

AGENT_DEVICE_SERVER = {
    "command": "npx",
    "args": ["-y", "agent-device@latest", "mcp"],
}
MAESTRO_SERVER = {"command": "maestro", "args": ["mcp"]}

DEFAULT_SLOP_EXCLUDES = [
    "**/locales/**",
    "**/locale/**",
    "**/i18n/**",
    "**/translations/**",
]

# Size classes, not device models: QA boots the installed simulator nearest
# to each size, so the matrix survives Xcode and Android SDK upgrades.
# Widths and heights are approximate logical points (iOS) / dp (Android).
SIZE_CLASSES = [
    {"name": "compact", "width": 360, "height": 640,
     "ios_hint": "iPhone SE", "android_hint": "Small Phone"},
    {"name": "standard", "width": 393, "height": 852,
     "ios_hint": "iPhone (base model)", "android_hint": "Pixel (base model)"},
    {"name": "large", "width": 440, "height": 956,
     "ios_hint": "iPhone Pro Max", "android_hint": "Pixel Pro XL"},
]
TABLET_CLASS = {"name": "tablet", "width": 820, "height": 1180,
                "ios_hint": "iPad (base model)",
                "android_hint": "Pixel Tablet"}
WEB_VIEWPORTS = [360, 768, 1280, 1440]

# Native config per app kind, relative to the app directory. Each becomes a
# surfaces[] pattern: these files carry bundle ids, signing, permissions and
# build profiles, which have exactly one legitimate writer (the owner).
NATIVE_SURFACES = {
    "expo": ["app.json", "app.config.*", "eas.json"],
    "react-native": [
        "app.json",
        "ios/*/Info.plist",
        "android/app/src/main/AndroidManifest.xml",
    ],
    "flutter": [
        "pubspec.yaml",
        "ios/Runner/Info.plist",
        "android/app/src/main/AndroidManifest.xml",
    ],
    "native": [
        "ios/*/Info.plist",
        "android/app/src/main/AndroidManifest.xml",
    ],
    # xtool.yml carries the bundle id and entitlements (docs/ios-xtool.md).
    "xtool": ["xtool.yml"],
}

TOOLS = [
    "node", "npx", "adb", "emulator", "xcrun", "java", "maestro", "eas",
    "agent-device", "xtool", "idevicescreenshot",
]


def project_dir():
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def candidate_dirs(root):
    """The root, plus one level under apps/ and packages/ (monorepos)."""
    out = [""]
    for parent in ("apps", "packages"):
        base = os.path.join(root, parent)
        if not os.path.isdir(base):
            continue
        try:
            names = sorted(os.listdir(base))
        except Exception:
            continue
        for name in names:
            if name.startswith("."):
                continue
            if os.path.isdir(os.path.join(base, name)):
                out.append(parent + "/" + name)
    return out


def classify(root, rel):
    """App kind for one directory, or None."""
    d = os.path.join(root, rel) if rel else root
    pkg = read_json(os.path.join(d, "package.json"))
    if isinstance(pkg, dict):
        deps = {}
        for key in ("dependencies", "devDependencies"):
            v = pkg.get(key)
            if isinstance(v, dict):
                deps.update(v)
        if "expo" in deps:
            return "expo"
        if "react-native" in deps:
            return "react-native"
    pubspec = os.path.join(d, "pubspec.yaml")
    if os.path.isfile(pubspec) and re.search(
        r"^\s*flutter\s*:", read_text(pubspec), re.MULTILINE
    ):
        return "flutter"
    if os.path.isfile(os.path.join(d, "Package.swift")) and os.path.isfile(
        os.path.join(d, "xtool.yml")
    ):
        return "xtool"
    has_ios = False
    ios = os.path.join(d, "ios")
    if os.path.isdir(ios):
        try:
            has_ios = any(n.endswith(".xcodeproj") for n in os.listdir(ios))
        except Exception:
            has_ios = False
    has_android = any(
        os.path.isfile(os.path.join(d, "android", n))
        for n in ("build.gradle", "build.gradle.kts", "settings.gradle",
                  "settings.gradle.kts")
    )
    if has_ios or has_android:
        return "native"
    return None


def detect_apps(root):
    apps = []
    for rel in candidate_dirs(root):
        kind = classify(root, rel)
        if kind:
            apps.append({"path": rel or ".", "kind": kind})
    return apps


def java_major():
    """Major version of the java on PATH, or None."""
    if not shutil.which("java"):
        return None
    try:
        r = subprocess.run(
            ["java", "-version"], capture_output=True, text=True, timeout=10
        )
    except Exception:
        return None
    m = re.search(r'version "(\d+)(?:\.(\d+))?', r.stderr + r.stdout)
    if not m:
        return None
    major = int(m.group(1))
    if major == 1 and m.group(2):  # 1.8 style
        major = int(m.group(2))
    return major


def host_report():
    tools = {t: bool(shutil.which(t)) for t in TOOLS}
    system = platform.system()
    jm = java_major()
    paths = {
        "android-local": tools["adb"],
        "ios-local": system == "Darwin" and tools["xcrun"],
        # A real iPhone over USB, driven by xtool: no Mac needed, but only on
        # the owner's machine (a cloud session has no USB).
        "ios-device": tools["xtool"],
        "cloud": tools["npx"] or tools["eas"],
    }
    notes = []
    if system != "Darwin":
        notes.append(
            "iOS simulators need macOS with Xcode: run iOS QA on a Mac, "
            "through EAS cloud simulators (eas simulator:start), or, for a "
            "SwiftPM app built with xtool, on a real iPhone over USB "
            "(docs/ios-xtool.md)."
        )
    elif not tools["xcrun"]:
        notes.append("macOS without Xcode command line tools: install Xcode "
                     "to open the ios-local path.")
    if not tools["adb"]:
        notes.append("No adb on PATH: install the Android SDK platform-tools "
                     "and an emulator image to open the android-local path.")
    if tools["maestro"] and (jm is None or jm < 17):
        notes.append("maestro is installed but needs Java 17+ (found: {})."
                     .format(jm if jm is not None else "none"))
    return {
        "os": system,
        "tools": tools,
        "java_major": jm,
        "device_paths": paths,
        "notes": notes,
    }


def merge_mcp(root, want_maestro):
    """Add mobile servers to .mcp.json. Returns the list of names added."""
    path = os.path.join(root, ".mcp.json")
    data = read_json(path) if os.path.exists(path) else {}
    if not isinstance(data, dict):
        # An unreadable .mcp.json is the owner's to fix; never clobber it.
        return None
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers
    added = []
    if "agent-device" not in servers:
        servers["agent-device"] = dict(AGENT_DEVICE_SERVER)
        added.append("agent-device")
    if want_maestro and "maestro" not in servers:
        servers["maestro"] = dict(MAESTRO_SERVER)
        added.append("maestro")
    if added:
        c.write_json_atomic(path, data, indent=2)
    return added


def surface_patterns(apps):
    out = []
    for app in apps:
        prefix = "" if app["path"] == "." else app["path"] + "/"
        for rel in NATIVE_SURFACES.get(app["kind"], []):
            out.append(prefix + rel)
    return out


def merge_surfaces(root, apps):
    """Add native config patterns to surfaces[]. Returns patterns added."""
    path = os.path.join(root, "company", "frozen-surfaces.json")
    data = read_json(path) if os.path.exists(path) else None
    if data is None and os.path.exists(path):
        return None  # unreadable: leave it alone
    if not isinstance(data, dict):
        data = {"version": 1, "surfaces": [], "always": []}
    surfaces = data.get("surfaces")
    if not isinstance(surfaces, list):
        surfaces = []
        data["surfaces"] = surfaces
    have = set()
    for s in surfaces:
        if isinstance(s, dict) and s.get("pattern"):
            have.add(s["pattern"])
        elif isinstance(s, str):
            have.add(s)
    added = []
    for pat in surface_patterns(apps):
        if pat in have:
            continue
        surfaces.append({
            "pattern": pat,
            "why": "native app config: bundle id, permissions, build "
                   "profiles (added by mobile_setup.py)",
            "change_via": "CR",
        })
        have.add(pat)
        added.append(pat)
    if added:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        c.write_json_atomic(path, data, indent=2)
    return added


def ensure_slop_excludes(root):
    """Create company/no-slop.json when absent. True when written."""
    path = os.path.join(root, "company", "no-slop.json")
    if os.path.exists(path):
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c.write_json_atomic(path, {
        "$comment": "Paths the no_slop hook skips (fnmatch globs against "
                    "the repo-relative path). For translated product copy, "
                    "which may use its own quotes and dashes.",
        "exclude": list(DEFAULT_SLOP_EXCLUDES),
    }, indent=2)
    return True


def supports_tablet(root, apps):
    """True when an app.json sets ios.supportsTablet (Expo writes it there).
    Best effort; False on any doubt - a project adds the tablet class to
    company/devices.json by hand otherwise."""
    for app in apps:
        d = root if app["path"] == "." else os.path.join(root, app["path"])
        cfg = read_json(os.path.join(d, "app.json"))
        if isinstance(cfg, dict):
            expo = cfg.get("expo") if isinstance(cfg.get("expo"), dict) \
                else cfg
            ios = expo.get("ios") if isinstance(expo, dict) else None
            if isinstance(ios, dict) and ios.get("supportsTablet") is True:
                return True
    return False


def ensure_devices_config(root, apps):
    """Create company/devices.json when absent. True when written."""
    path = os.path.join(root, "company", "devices.json")
    if os.path.exists(path):
        return False
    mobile = [dict(x) for x in SIZE_CLASSES]
    if supports_tablet(root, apps):
        mobile.append(dict(TABLET_CLASS))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c.write_json_atomic(path, {
        "$comment": "Screen-size matrix for the qa-engineer. Size classes, "
                    "not models: QA boots the installed simulator nearest "
                    "to each width x height (logical pt / dp). Loaded and "
                    "after-action run on every class; empty and error on "
                    "full_states_on only. Edit freely.",
        "mobile": mobile,
        "full_states_on": "standard",
        "stress": {"size": "compact", "font_scale": "largest",
                   "locale": "longest"},
        "orientation": ["portrait"],
        "web": list(WEB_VIEWPORTS),
    }, indent=2)
    return True


def print_report(apps, host):
    print("Mobile apps:")
    if apps:
        for a in apps:
            print("  {:<28} {}".format(a["path"], a["kind"]))
    else:
        print("  (none found at the root, apps/* or packages/*)")
    print("")
    print("Host: {}{}".format(
        host["os"],
        "" if host["java_major"] is None
        else ", java {}".format(host["java_major"])))
    for t in TOOLS:
        print("  {:<14} {}".format(t, "yes" if host["tools"][t] else "-"))
    print("")
    print("Device paths open on this machine:")
    for name, ok in host["device_paths"].items():
        print("  {:<14} {}".format(name, "open" if ok else "closed"))
    for n in host["notes"]:
        print("  note: " + n)
    print("")


def main(argv):
    args = argv[1:]
    known = {"--write", "--maestro", "--help", "-h"}
    bad = [a for a in args if a not in known]
    if bad:
        print("unknown flag(s): " + " ".join(bad), file=sys.stderr)
        return 2
    if "--help" in args or "-h" in args:
        print(__doc__)
        return 0
    write = "--write" in args
    root = project_dir()

    apps = detect_apps(root)
    host = host_report()
    print_report(apps, host)

    result = {
        "apps": apps,
        "host": host,
        "wrote": False,
        "mcp_added": [],
        "surfaces_added": [],
        "slop_config_written": False,
        "devices_config_written": False,
        "status": "reported",
    }

    if write:
        want_maestro = "--maestro" in args or host["tools"]["maestro"]
        mcp_added = merge_mcp(root, want_maestro)
        if mcp_added is None:
            print(".mcp.json is not valid JSON - left untouched.")
            mcp_added = []
        surfaces_added = merge_surfaces(root, apps) if apps else []
        if surfaces_added is None:
            print("company/frozen-surfaces.json is not valid JSON - left "
                  "untouched.")
            surfaces_added = []
        slop = ensure_slop_excludes(root)
        devices = ensure_devices_config(root, apps) if apps else False
        result.update({
            "wrote": bool(mcp_added or surfaces_added or slop or devices),
            "devices_config_written": devices,
            "mcp_added": mcp_added,
            "surfaces_added": surfaces_added,
            "slop_config_written": slop,
            "status": "written",
        })
        for name in mcp_added:
            print("added MCP server: " + name)
        for pat in surfaces_added:
            print("froze surface:    " + pat)
        if slop:
            print("wrote company/no-slop.json (locale folders excluded)")
        if devices:
            print("wrote company/devices.json (screen-size matrix for QA)")
        if not result["wrote"]:
            print("nothing to change - already set up.")
        if not want_maestro:
            print("maestro not on PATH: skipped its MCP server (pass "
                  "--maestro to add it anyway).")
        print("Restart the Claude Code session so new MCP servers load.")

    print("MOBILE_JSON: " + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
