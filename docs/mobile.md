# Building iOS and Android apps

The company builds web apps and mobile apps with the same process: a spec, parallel lanes in worktrees, gates that block merges, and a QA engineer who drives the running product and brings back screenshots. The difference is the device. A web screen is driven in a browser; a native screen has to be driven on an iOS simulator or an Android emulator. This guide sets that up.

> New here? Read [Getting started](getting-started.md) first. Terms are in the [Glossary](glossary.md).

## One command

From the project root, after the app exists:

```bash
python3 .claude/hooks/mobile_setup.py           # report only
python3 .claude/hooks/mobile_setup.py --write   # wire the project
```

The report lists every mobile app it finds (Expo, bare React Native, Flutter, native iOS or Android) at the root and one level under `apps/` and `packages/`, which tools this machine has, and which device paths are open:

| Device path | Needs | Covers |
|---|---|---|
| `android-local` | Android SDK platform-tools (`adb`) and an emulator image | Android, on this machine |
| `ios-local` | macOS with Xcode (`xcrun`) | iOS, on this machine |
| `ios-device` | `xtool` and a USB-connected iPhone | iOS apps built with xtool, on a real phone, from Linux, Windows or macOS |
| `cloud` | `npx` (EAS CLI runs through it) and an Expo account | iOS and Android on Expo's cloud simulators |

`--write` changes four things, and only adds, never removes:

1. **`.mcp.json`** gains an `agent-device` server, so QA can tap, type, swipe, screenshot and read logs on a device. A `maestro` server is added too when the Maestro CLI is installed (or you pass `--maestro`); it needs Java 17 or newer.
2. **`company/frozen-surfaces.json`** gains each app's native config (`app.json`, `app.config.*`, `eas.json`, `Info.plist`, `AndroidManifest.xml`, `pubspec.yaml`). Bundle ids, permissions and build profiles then change only through a change request.
3. **`company/no-slop.json`** is created with locale folders excluded, so translated copy can use its own quotes and dashes. Add your own paths to its `exclude` list.

4. **`company/devices.json`** is created with the screen-size matrix QA tests against (see [Screen sizes](#screen-sizes)).

Restart the Claude Code session afterwards so the new MCP servers load.

## How QA drives a phone

For a mobile surface, the qa-engineer boots a simulator or emulator, installs the development or preview build named in its task order, and captures the same four states per changed screen as on the web (loaded, empty, error, after-action), once per platform and screen size: `<flow>--<state>--ios-compact.png`, `--android-large.png` and so on. On top of the web unhappy paths it tries denied permissions, airplane mode mid-action, backgrounding and resuming, the Android back button, the largest font size and dark mode.

A platform it cannot run on the current machine is reported as NOT VERIFIED, never as passed. The tech lead treats that as open work.

**iOS simulators need a Mac.** A Linux machine or a cloud session cannot start an iOS simulator. A SwiftPM app built with [xtool](ios-xtool.md) skips the simulator: it builds on Linux and QA drives a real iPhone over USB on your machine. For Expo, React Native or Flutter, either run the session on a Mac with Xcode, or let QA use Expo's cloud simulators (`eas simulator:start --platform ios --type agent-device`). QA stops every cloud session it starts, since an idle one keeps billing.

**Commit replayable flows.** QA's screenshots prove a change once. To keep proving it, have developers commit Maestro flows under `.maestro/` and run them in CI on an emulator. They are a poor merge gate on a laptop without a booted device, so keep them in CI rather than in `company/gates.config`.

## Screen sizes

Each changed screen is checked on several phone sizes, because a layout that fits one simulator can clip, overlap or scroll sideways on another. `company/devices.json` sets the matrix:

| Size class | About (pt / dp) | Example devices |
|---|---|---|
| `compact` | 360 x 640 | iPhone SE, Android Small Phone |
| `standard` | 393 x 852 | base iPhone, base Pixel |
| `large` | 440 x 956 | iPhone Pro Max, large Pixel |
| `tablet` | 820 x 1180 | added only when the app sets `supportsTablet` |

The matrix lists sizes, not models: QA boots whichever installed simulator is nearest, so it keeps working after Xcode or Android SDK updates. To keep the cost down, loaded and after-action states run on every size, and empty and error states run on `standard` only.

One extra **stress pass** per screen combines the worst cases: the compact size, the largest system font size and the longest language the app ships. Hindi or Marathi labels are often longer than English, so this one pass catches most truncation.

QA reports a grid of screens against platform and size, each cell OK, a numbered finding, or NOT VERIFIED. It looks for clipped or overlapping text, sideways scrolling, buttons pushed off screen or under the keyboard or home indicator, tap targets smaller than about 44 pt / 48 dp, and stretched images. The `web` list in the same file sets the browser widths for a web dashboard (default 360, 768, 1280, 1440).

Developers are told to build for the whole matrix: flexible layouts instead of fixed sizes, safe-area insets, scrolling where content can outgrow a small screen, and support for system font scaling.

## A typical monorepo

```
apps/mobile/        Expo app (patients, families)
apps/web/           Next.js dashboard (staff)
supabase/           migrations, RLS policies, edge functions, tests/
packages/shared/    types, design tokens, i18n strings
```

Install claude-company at the root. Both apps share one spec, one schema and one set of contracts, which the company builds first and then freezes, so later lanes cannot silently change the data model.

## Gates for a mobile stack

`python3 .claude/hooks/gates_detect.py --write` reads the root `package.json` scripts and now also proposes `supabase test db` when a `supabase/tests/` folder holds pgTAP tests. A hand-written ladder for the layout above looks like this:

```json
{
  "gates": [
    { "name": "models", "command": "python3 .claude/hooks/guard_models.py --check", "blocking": true },
    { "name": "lint", "command": "npm run lint --workspaces", "blocking": true },
    { "name": "typecheck", "command": "npm run typecheck --workspaces", "blocking": true },
    { "name": "tests-mobile", "command": "npm test -w apps/mobile", "blocking": true },
    { "name": "tests-web", "command": "npm test -w apps/web", "blocking": true },
    { "name": "db-tests", "command": "supabase test db", "blocking": true },
    { "name": "trace", "command": "python3 .claude/hooks/trace_check.py", "blocking": true }
  ]
}
```

Use `jest-expo` for the app's unit tests and Vitest or Jest for the web app. `supabase test db` needs the local stack running (`supabase start`, which needs Docker). Order the ladder cheap to expensive.

## Before the first build

Parallel lanes build on fallbacks wherever the spec leaves a question open, so settle the questions that are expensive to undo first: third-party providers (an avatar or voice service, say), supported languages, and any formula the product shows to users.

Then decide these, once:

- **Models.** Every role runs on `opus` by default, in parallel, which makes a large program expensive. To cut cost, set `developer` and `qa-engineer` to `sonnet` in `company/models.json` and keep `opus` for the architect and auditor. See [Change the team](customizing.md#change-the-team).
- **Personal data.** The hooks block secrets in commits but know nothing about patient, financial or children's data. If the app stores any, add the opt-in privacy-reviewer role from [`company/EXTENDING.md`](../company/EXTENDING.md) and write your legal regime and data-residency decisions into it. Keep agents on seed data and away from production projects and keys.
- **Releases stay manual.** The company merges to `main` and never deploys. App store submissions, EAS production builds and production database changes remain owner steps.
