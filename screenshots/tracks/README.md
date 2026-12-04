# ESM track previews

Generated Qt layout previews from the native Lua widgets using fictional track snapshots. Amber outlines show simulated 95% uncertainty. Dimensions are full major/minor diameters. A question mark identifies a bearing-only contact with unknown range. These images cover normal, expanded, heading-up, stale, dense, resized, bearing-only, empty and disconnected views. Live DCS terrain and headset checks are pending.

- [01-tracks](01-tracks.png)
- [02-track-expanded](02-track-expanded.png)
- [03-tracks-heading-up](03-tracks-heading-up.png)
- [04-stale-tracks](04-stale-tracks.png)
- [05-dense-tracks](05-dense-tracks.png)
- [06-dense-small](06-dense-small.png)
- [07-dense-large](07-dense-large.png)
- [08-bearing-only](08-bearing-only.png)
- [09-empty-tracks](09-empty-tracks.png)
- [10-disconnected](10-disconnected.png)

Regenerate with `python docs/render_native_ui.py --tracks --output-dir screenshots/tracks`.
