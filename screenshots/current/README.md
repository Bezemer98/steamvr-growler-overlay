# Current UI previews

Generated from the current native Lua widget tree and skins using fictional sample data. These are Qt-rendered layout previews, not live DCS or headset captures. Each panel is 660 × 720 pixels.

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

Regenerate from the repository root with `python docs/render_native_ui.py` (requires PySide6 and lupa). Use `--output-dir` to choose another folder.
