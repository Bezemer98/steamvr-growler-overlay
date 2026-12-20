# Troubleshooting by symptom

Work from the client toward the mission. Record the displayed message, build and time before changing anything. Use the affected profile's `Logs/dcs.log`.

| Symptom | First check | Expected result |
| --- | --- | --- |
| No panel | Correct Saved Games profile, then Ctrl+Shift+J | Native window opens |
| RELAY OFFLINE | Installed checkout still present, scheduled task under pilot account | Local link returns |
| NO GROWLER SLOT | Occupied aircraft, exact unit prefix and loaded mission adapter | READY |
| Missing EW | Left HSI main in NAV or A/G. Check ACL and UPDT | [PB1 or PB7](cockpit.md) |
| HSD stays closed | Right RDR ATTK main, then **left** PB6 | HSD boxed |
| No peer | PB20 scope, flight number, active friendly Growler | Friendly label |
| No assignment | Check quality, age, band, ATTACK role and duplicate IDs | Compatible picker row |
| TX unavailable | Check pause, manual targeting, loadout and cooling | Start control enabled |
| JET EXPORT OFFLINE | Check installed export component and local relay | Transfer available on eligible track |
| TIMEOUT | Refresh state and compare with the original request | Confirm the actual result before another change |

[![Generated ESM page with unavailable controls](images/25-esm-offline.png)](images/25-esm-offline.png)

**Still blocked?** Compare the server's loaded adapter with [this edition](revisions.md). Tell the maintainer which display, button, expected result and actual result you saw. Remove credentials, player identifiers, addresses and private paths from shared evidence.
