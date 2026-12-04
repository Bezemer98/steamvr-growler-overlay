# Faster track progression

Generated Qt layout previews using actual Lua estimator output for a continuously emitting stationary radar and the test mission northbound flight at 220.97 m/s, followed by two cooperating receivers separated by 40 km and using synthetic TDOA. Times are simulation seconds since the first observation. These are synthetic inputs and Qt rendering. Live DCS and headset timing remains pending.

- [cooperative-000s](cooperative-000s.png)
- [cooperative-008s](cooperative-008s.png)
- [cooperative-024s](cooperative-024s.png)
- [cooperative-076s](cooperative-076s.png)
- [cooperative-150s](cooperative-150s.png)
- [track-000s](track-000s.png)
- [track-006s](track-006s.png)
- [track-020s](track-020s.png)
- [track-090s](track-090s.png)
- [track-240s-expanded](track-240s-expanded.png)
- [track-240s](track-240s.png)

Regenerate with `python docs/render_native_ui.py --track-progress --output-dir screenshots/track-speed`.
