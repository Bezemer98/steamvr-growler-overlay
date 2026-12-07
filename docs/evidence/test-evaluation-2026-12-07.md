# Test evaluation — 7 December 2026

Branch: `codex/test-evaluation`

Machine: Server PC (`SERVERT`)

Base revision: `dadcce57c502e64b3c31161182b8eeae7135274d`

## Audit and removals

Reviewed test discovery, test bodies, fixture inheritance, current entry points,
installers and the native/session architecture. There were no identical test
bodies in the initial AST comparison. Similar tests at the mission, hook, worker,
relay, native widget and cockpit-export boundaries exercise different contracts
and remain in place. In particular, the inherited uploader cases in the bundled
export suite intentionally exercise the complete export path.

The external overlay is retired: `overlay/ui.py:main` rejects both `--desktop`
and `--legacy-steamvr`. The supervisor starts the native relay, and the native
installer backs up/removes the old mouse-disabling hook. Historical overlay
guides already identify that path as legacy. Removed its six test modules:

| Removed module | Tests | Former responsibility |
| --- | ---: | --- |
| `tests/test_vr_overlay.py` | 13 | External SteamVR overlay, gaze, texture submission and dragging |
| `tests/test_vr_pose.py` | 5 | World-space kneeboard placement |
| `tests/test_vr_mouse.py` | 18 | Windows mouse capture and replacement cursor |
| `tests/test_vr_hotkey.py` | 3 | Global Windows capture shortcut |
| `tests/test_dcs_input_gate.py` | 10 | Python client for the retired mouse gate |
| `tests/test_dcs_mouse_gate_lua.py` | 7 | DCS device-disabling mouse gate |
| **Total** | **56** | |

Also removed `tests/smoke_vr_gpu.py`, `tests/smoke_vr_hotkey.py` and
`tests/probe_dcs_input.lua`, which diagnose that retired input/rendering path.
Runtime files, packaged assets, historical guides and dependencies are unchanged.
The existing native installer regression now checks that migration preserves
the old gate in a backup and leaves an unrelated hook intact.

## Single-waypoint cleanup

- Removed the native relay smoke script's obsolete eight-waypoint `--batch`
  mode. Its five supported modes remain; unknown flags now fail explicitly.
- Removed multi-point invalid-data examples that only repeated the one-waypoint
  rejection. Dedicated multi-waypoint rejection tests remain in the collector,
  uploader and export suites.
- Corrected the bundled slot-59 test to submit one waypoint at 59. Its previous
  two-waypoint request could fail on count without exercising slot validation.
- Removed the worker's empty adjacent-command spacing comparison and its
  first/last timestamp comparison for a single command. The two-command manual
  setup/waypoint test still verifies real spacing against the Lua hook limiter.
- Updated batch-era test/helper names to describe the current single selection.

## Automated validation

The plain `.venv` lacks the required test dependencies; its initial discovery
attempt failed to import Lua 5.1. The repository's `.test-deps/lupa` binary is for
Python 3.12 and cannot replace the installed Lua module for Python 3.13. Validation
therefore used the existing `.venv-server`, with `.test-deps` appended to the
search path for SDL2 only, preserving installed dependency precedence.

| Check | Result |
| --- | --- |
| Baseline full discovery in `.venv-server` | PASS: 425 discovered, 424 passed, one SDL2 dependency skip |
| Focused uploader/export/transfer, worker, installer and native widget suites | PASS: 136 tests |
| Final full discovery with available SDL2 dependencies | PASS: 369 tests, zero skips |
| Native relay smoke: default, `--coordinates`, `--filter`, `--old-server`, `--jet` | PASS: all five modes |
| Removed smoke option `--batch` | Expected rejection: argparse reports an unknown argument |
| `git diff --check` | PASS |

Both full discovery counts include the seven pre-existing untracked radar-probe
tests. That file and all other pre-existing untracked work were left untouched.
The tracked suite went from 418 to 362 discovered cases.

Reproduce the full suite from the repository root in this environment:

```powershell
.\.venv-server\Scripts\python.exe -c "import sys, unittest; sys.path.append('.test-deps'); result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover('tests')); raise SystemExit(not result.wasSuccessful())"
```

Run the retained smoke script from the repository root with the repository on
the Python import path:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv-server\Scripts\python.exe tests/smoke_native_panel.py --jet
```

These are automated Lua fixtures, disposable-profile installer checks and local
Qt/UDP smoke checks with a simulated remote server. The installed DCS loader
contract checks passed, but no running DCS session was used. Live desktop,
headset, two-player and external-access checks were NOT TESTED; this cleanup
changes no runtime/UI behavior or installations. Nothing was pushed or deployed.
