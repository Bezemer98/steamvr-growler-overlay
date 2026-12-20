# Read MON and recover a track

Use **left PB9 MON** after transmission starts. Entering EW with TX already on also selects MON. Check station, channel, ID or AUTO, heat and effect together. **PB20** changes groups of three. **PB4 / PB3 / PB2** inspect the corresponding assigned rows.

[![Generated MON alert, retained channel, protection and DATA examples](images/mfd-detail.png)](images/mfd-detail.png)

| Indication | What to do |
| --- | --- |
| JAMMED | The simulation reports suppression for that radar. Check other radars separately. |
| JAM PENDING | Wait for emission readback. TX alone cannot confirm the effect. |
| REACQ | Allow the normal reacquisition window to finish. |
| Boxed quality issue | Check the ID in the rebuild prompt, press PB19 ESM and wait for recall. |
| Cooling or masking | Check the pod state and geometry before changing the assignment. |

**Rebuild.** Restore collection on the indicated track and check its current grade. Keep the existing binding where possible. Return with PB9 and verify the same ID. PB19 on MON recalls a degraded track. On JAM and ESM it arms a clear.

**Stop.** Press PB13 STOP on an active left page or TX ON / STOP on the native panel. Verify TX OFF. After a timeout, refresh before deciding whether another command is necessary.
