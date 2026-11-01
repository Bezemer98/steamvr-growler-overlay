# Overlay screenshots

[Open the current UI previews](current/README.md), including Expand selection,
Send to Jet selection, and the transfer warning overlay. The annotated originals
below are preserved.

Generated from the current native Lua widget tree and skins using sample data.
These are rendered layout previews, not captures from DCS or a VR headset.
The original PNGs are 660 x 720 pixels; overview.png shows all six views.

![Overview](overview.png)

- [OPERATE](01-operate.png)
- [EMITTERS](02-emitters.png)
- [HSD](03-hsd.png)
- [HSD EXPANDED](04-hsd-expanded.png)
- [CONFIGURE](05-configure.png)
- [DISPLAY](06-display.png)

Generate the current views with `python docs/render_native_ui.py` (requires
PySide6 and lupa). Output goes to `screenshots/current`; use `--output-dir`
to choose another folder.

## Revised UI

[Open the revised previews](revised/README.md). The annotated originals above are preserved.
