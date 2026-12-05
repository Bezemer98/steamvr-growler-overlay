# ESM flight guide previews

Generated Qt layout previews from the native Lua widgets and synthetic track data. The purple dashed arrow shows a lateral baseline for the focused fresh track. Guide OFF is the default. Native DCS terrain and headset checks remain pending.

- [01-guide-off](01-guide-off.png)
- [02-guide-on](02-guide-on.png)
- [03-heading-up](03-heading-up.png)
- [04-expanded-own-outside](04-expanded-own-outside.png)
- [05-bearing-only](05-bearing-only.png)
- [06-stale-guide-hidden](06-stale-guide-hidden.png)
- [07-dense-guide](07-dense-guide.png)
- [08-small](08-small.png)
- [09-large](09-large.png)
- [10-empty](10-empty.png)
- [11-disconnected](11-disconnected.png)

Regenerate with `python docs/render_native_ui.py --esm-guide --output-dir screenshots/esm-guide`.
