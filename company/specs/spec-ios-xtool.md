# spec-ios-xtool - iOS apps through xtool

Status: draft
Owner: CEO
Class: feature

## Goal

A project that builds an iOS app with xtool (https://github.com/xtool-org/xtool,
the cross-platform Xcode replacement) gets real mechanical gates from
onboarding, an honest QA evidence path, and a client guide - without Xcode and
without a Mac.

## Requirements

- FR-IOS-01: `gates_detect.py` recognizes a SwiftPM package (`Package.swift`)
  and proposes `swift build` plus `swift test` when a `Tests/` directory exists.
- FR-IOS-02: A SwiftPM package with an `xtool.yml` beside `Package.swift` is an
  xtool iOS app. Its build gate is `xtool dev build` (unsigned), never a host
  `swift build`, which cannot build a UIKit/SwiftUI target.
- FR-IOS-03: No proposed gate signs, installs or needs an Apple login. Signing
  and device install stay owner-machine steps.
- FR-IOS-04: When `xtool` (or `swift`) is not on PATH the gate is reported as
  `detected_but_missing_tool`, the existing split_invocable rule.
- FR-IOS-05: The qa-engineer has an iOS evidence path: the unsigned build, and
  device screenshots (`xtool dev run` + `idevicescreenshot`) ONLY when a device
  is attached on the owner's machine. Absent a device it marks iOS NOT
  VERIFIED - never a substitute claim.
- FR-IOS-06: `/company-init` checks the xtool toolchain on adoption of an iOS
  repo and records anything missing as a worry, not a silent pass.
- FR-IOS-07: `docs/ios-xtool.md` covers install, project layout (logic in a
  platform-neutral target so `swift test` runs on the host), the gates, and
  what the company can and cannot verify.
- FR-IOS-08: `mobile_setup.py` classifies an xtool app as kind `xtool`,
  freezes its `xtool.yml`, and reports an `ios-device` path open when `xtool`
  is on PATH, on any OS. The device QA doctrine (feat/mobile-ios-android)
  routes xtool apps to that path instead of a simulator.

## Business rules

- BR-IOS-01: `company/gates.config` in this repo keeps its placeholders
  (BR-ASR-07). Nothing here wires real commands into it.
- BR-IOS-02: xtool, the Swift toolchain and the Darwin SDK are host tools the
  owner installs. Nothing ships them; Xcode.xip cannot be redistributed.

## Out of scope

App Store / TestFlight upload, xtool 2.0 Xcode-project builds, a simulator.
