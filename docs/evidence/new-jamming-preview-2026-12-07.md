# Per-pod jamming panel validation · 7 December 2026

Source checkout: `new-jamming`, based on `1c57fed`. This records working-tree
validation before distribution. No installer, running mission, DCS process or
test-PC checkout was changed by this panel work.

## Automated PASS

`\.venv-server\Scripts\python.exe -m unittest discover -s tests -p test_native_panel_lua.py`
passes **77 tests** with the Lua 5.1 backend. The seven added behavioral cases
cover local pod selection and authoritative confirmation, band availability,
fixed deception power, mode/role restrictions, paired capability checks,
no-pod transmission blocking, pod removal, manual subtype restrictions,
unavailable controls, report omission disclosure and omitted ESM detail.
Existing native-panel, HSD, ESM and SEND TO JET behavior remains covered.
`git diff --check` passes for the panel, fixture and preview-generator changes.

The new UI stays below Lua 5.1's 60-upvalue limit by grouping helpers and
state in a table. Widget creation and action tests execute the actual Lua.

## Generated-preview inspection PASS

Regenerate from the repository root:

```powershell
.\.venv-server\Scripts\python.exe docs/render_native_ui.py --jamming --output-dir screenshots/new-jamming
```

The [14-view index](../../screenshots/new-jamming/README.md) contains Qt-generated
layout previews from the current Lua widget tree and native skins, with fictional
bounded server snapshots. These are **not live DCS screenshots or headset tests**.

All 14 images were inspected, including:

- [Barrage / ALQ-249 MID](../../screenshots/new-jamming/01-barrage-midband.png),
  [deception analysis](../../screenshots/new-jamming/02-deception-analysis.png),
  [ALQ-99 HIGH protection](../../screenshots/new-jamming/03-protect-highband.png)
  and [ALQ-99 LOW bands](../../screenshots/new-jamming/04-barrage-lowband.png).
- [Manual configuration](../../screenshots/new-jamming/05-configure-manual.png)
  and [detected pods](../../screenshots/new-jamming/06-configure-detected.png).
- [No pods](../../screenshots/new-jamming/07-no-pods.png),
  [unavailable state](../../screenshots/new-jamming/08-stale-disabled.png) and
  [update requirement](../../screenshots/new-jamming/09-update-required.png).
- [Small barrage](../../screenshots/new-jamming/10-small-barrage.png),
  [small deception](../../screenshots/new-jamming/11-small-deception.png) and
  [small configuration](../../screenshots/new-jamming/12-small-configure.png).
- [Omitted radar reports](../../screenshots/new-jamming/13-omitted-reports.png)
  and [ESM detail capacity](../../screenshots/new-jamming/14-esm-detail-capacity.png).

Normal views are 660 × 720; proportional minimum-size views are 396 × 432.
Bounds and widget-overlap assertions pass. Supported bands fit their available
width; selected and disabled states remain distinct; output and analysis text
fit without clipping. ASCII separators avoid Windows default-decoding artifacts.
An unavailable connection uses a short header badge while retaining its reason
in the context/footer. The small views require headset readability validation.

## NOT TESTED

Live desktop DCS rendering, mouse hit-testing and loading on VR PC or 4G PC;
VR PC headset readability, scaling and performance; multiplayer isolation and
actual DCS emission/missile effects. DCS version, installed adapter/hook version,
mission and LAN/external route are not applicable to this generated-preview run.
Coordinate those checks with the user before deployment or a live interruption.
