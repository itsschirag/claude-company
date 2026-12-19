# iOS apps with xtool

[xtool](https://github.com/xtool-org/xtool) is a cross-platform replacement for
Xcode. It builds a Swift package into an iPhone app on Linux, Windows (through
WSL) or macOS, then signs it and installs it on a phone over USB. claude-company
works with an xtool project like any other stack: onboarding finds it, wires
real gates, and QA brings back evidence from the device.

This guide covers what you install once, how to lay the project out so the
company can test it, and what the company can and cannot check for you.

## What you install (once, on your own machine)

None of this ships with claude-company. Each piece needs your own machine, and
the iOS SDK needs your own Apple ID.

1. **Swift toolchain.** The version the
   [xtool Linux install guide](https://xtool.sh/documentation/xtooldocs/installation-linux)
   names, from swift.org. Check with `swift --version`.
2. **usbmuxd** (Linux only) so the machine can talk to a phone:
   `sudo apt-get install usbmuxd libimobiledevice-utils`. The second package
   gives `idevicescreenshot`, which QA uses for device screenshots.
3. **Xcode.xip.** Download the version the xtool guide names from
   developer.apple.com in a browser. It needs an Apple ID login, which is why
   no script can fetch it for you.
4. **xtool itself.** The release AppImage on Linux, or the macOS install
   guide on a Mac. Check with `xtool --help`.
5. **`xtool setup`.** Logs you in to Apple and builds the iOS SDK from
   `Xcode.xip`. Check with `swift sdk list`, which must show `darwin`.

On Windows, run all of this inside WSL and pass the phone through with USBIPD.

## Start a project

```bash
xtool new MyApp
```

```bash
cd MyApp && npx claude-company install .
```

Then `/company-init` adopts it. It sees `xtool.yml` next to `Package.swift`,
checks the three tools above, and wires the gates below into
`company/gates.config`. Any tool that is missing becomes a line in
`company/state/WORRIES.md` naming the step above, rather than a gate that
silently passes.

Then run `python3 .claude/hooks/mobile_setup.py --write` once, as the
[mobile guide](mobile.md) describes. For an xtool app it freezes `xtool.yml`
(it holds the bundle id, so it changes only through a change request) and
writes the screen-size matrix QA reports against.

## Lay it out so the company can test it

The app target imports SwiftUI or UIKit, which only build for iOS. Tests run on
the machine itself, which is not iOS. So keep logic out of the app target:

```text
Package.swift
xtool.yml
Sources/
  MyAppCore/      models, rules, networking - plain Swift, no UIKit/SwiftUI
  MyApp/          views only; depends on MyAppCore
Tests/
  MyAppCoreTests/ tests for MyAppCore
```

`swift test` then runs the core tests on Linux or macOS, and every rule the app
depends on is covered by a gate. Tests that import `MyApp` itself will not
build on the host, so do not write them.

## The gates

| Gate | Command | Proposed when |
|---|---|---|
| `tests` | `swift test` | a `Tests/` directory exists |
| `ios-build` | `xtool dev build` | `xtool.yml` sits next to `Package.swift` |

`xtool dev build` cross-compiles the app with the iOS SDK and produces an
unsigned `.app`. It needs no Apple login, so it runs on any machine that
finished `xtool setup`, including a CI box with the SDK installed. No gate
signs, installs or logs in. A gate is only proposed when its tool is on your
PATH; otherwise `gates_detect.py` reports it as `detected_but_missing_tool`.

A plain Swift package without `xtool.yml` gets `swift build` instead of
`ios-build`.

## What QA can and cannot see

There is no iOS simulator outside macOS, and the company does not use one.

- **Always:** the unsigned build succeeds or fails, with its output.
- **When your phone is plugged in:** QA runs `xtool dev run` to sign, install
  and launch the app, drives the changed screens, and captures each state with
  `idevicescreenshot`. This only happens on your own machine, because a cloud
  session has no USB.
- **When no phone is attached:** the report says "device evidence: not
  captured". It never fills the gap with a preview or a description.

## What stays with you

- `xtool setup` and `xtool auth`. They need your Apple ID, and an agent never
  types it.
- Signing with a paid developer account, TestFlight and App Store upload. xtool
  does not cover the upload, and deploying is an owner-only step in
  claude-company anyway.
- Trusting the developer profile on the phone the first time you install
  (Settings, General, VPN and Device Management).
