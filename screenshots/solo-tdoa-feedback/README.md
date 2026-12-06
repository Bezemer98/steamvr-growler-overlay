# Current UI previews

Generated from the current native Lua widget tree and skins using fictional sample data. These are Qt-rendered layout previews, not live DCS or headset captures. Normal panels are 660 × 720 pixels; the small, stale and empty cases use 396 × 720. The harness disables native terrain; any MAP unavailable line is a fixture limitation, not live terrain evidence.

![Overview](overview.png)

- [OPERATE](01-operate.png)
- [EMITTERS](02-emitters.png)
- [HSD](03-hsd.png)
- [HSD expanded](04-hsd-expanded.png)
- [CONFIGURE](05-configure.png)
- [DISPLAY](06-display.png)
- [Choose entity to expand](07-hsd-expand-select.png)
- [Choose emitters for jet](08-send-to-jet.png)
- [Transfer in progress](09-transfer-overlay.png)
- [Pending and unavailable emission control](10-emission-pending.png)
- [Dense radar cluster](11-dense-radars.png)
- [Radar names and selection](12-radar-labels.png)
- [Radar names at small width](13-radar-labels-small.png)
- [Stale data](14-stale-radars.png)
- [Empty discovery list](15-empty-radars.png)

Regenerate from the repository root with `python docs/render_native_ui.py` (requires PySide6 and lupa). Use `--output-dir` to choose another folder. The [ESM tab previews](ESM-README.md) include all three sections and request/retention states.
