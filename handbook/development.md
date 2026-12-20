# Development and testing

Use a Windows checkout and an isolated Python environment. Run from the repository root. The optional CJS installation is unnecessary for the simulated panel renderer. Keep local credentials, mission backups and generated test logs out of Git.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-test.txt
python -m unittest tests.test_mfd_test tests.test_pod_channel_assignments
python -m unittest discover -s tests
```

| Subsystem | Focused tests under tests/ |
| --- | --- |
| Control and transport | test_dcs_session, test_local_frames, test_worker |
| ESM and identities | test_esm_tracks, test_esm_workflow, test_emitter_tracks |
| Effects and pods | test_new_jamming, test_radar_jamming, test_jamming_profiles |
| Presentation | test_native_panel_lua, test_tactical_map, test_mfd_test |
| Transfer and setup | test_jet_transfer, test_native_installer, test_server_update |

## Refresh UI evidence

```powershell
python docs/render_native_ui.py --output-dir build/book/base
python docs/render_native_ui.py --pod-cards --output-dir build/book/pods
python docs/render_native_ui.py --mfd-test --output-dir build/book/mfd
python scripts/build_handbook.py --refresh
```

Install [documentation dependencies](publishing.md) before the final command. Review the selected previews under **handbook/images**. The renderer exercises simulated data and layout assertions. Record live outcomes separately in **docs/evidence** with the commit, environment and remaining gaps.

## Contribute

Create a focused branch, preserve existing work and inspect the diff. Maintain Lua 5.1 compatibility. Add a failing case and verify the fix. For mission changes bump the adapter stamp and update **docs/MISSION-SCRIPT-VERSIONS.md**. Keep the original gameplay baseline unchanged. Open a draft pull request and include test results and changed screenshots.
