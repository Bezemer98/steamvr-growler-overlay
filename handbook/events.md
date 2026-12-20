# Read the receiver history

Open **ESM → EVENTS**. Use the track ID to follow one emitter when several radars have the same name. Select an event to inspect the corresponding live track if it still exists.

[![Generated event list with track IDs and timestamps](images/33-esm-events.png)](images/33-esm-events.png)

**TRANSMISSION LOST** means more than 15 seconds without usable observations. Range, line of sight or receiver availability can cause a gap. It cannot confirm destruction. **REACQUIRED** records resumed observations. **POSSIBLE RELOCATION** reflects inconsistent measurements after a qualified location.

## Manage interruptions

In **OPTIONS**, choose OFF, FOCUSED & TDOA or ALL TRACKS for fix-ready alerts. The default limits notifications to focused and timing work. OFF suppresses notices while retaining relevant history.

[![Generated options for fix alerts, sound and automatic release](images/34-esm-options.png)](images/34-esm-options.png)
