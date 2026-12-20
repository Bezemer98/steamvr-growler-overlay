# Cooperative fixes

TDOA uses timing observations from participating receivers in the simulation. Start with two eligible aircraft in the same numbered flight and coalition. Enable FLIGHT sharing on both. Each aircraft has two slots shared between its own and accepted requests.

[![How a timing job borrows and releases a partner slot](images/cooperation.png)](images/cooperation.png)

1. On the requesting aircraft choose the Q3 or Q4 objective first. Select a radar in ESM SETUP's TDOA slot, or inspect it and press **PB12 TD1 / PB14 TD2** on ESM.
2. Check for **Shared by** on the partner. A full partner keeps its current work. A waiting request can progress after a slot becomes available.
3. Watch **ESM → TDOA**. The objective must hold for six mission seconds with observations at most six seconds old. A gap can reset the timer. The DDI's Q5 indication for a timing job is separate from the captured completion objective.
4. At **OBJECTIVE MET**, release the job or hold it until release or its original five-minute expiry. Confirm free slots on both aircraft. Completion records a milestone. Check current quality independently.

[![Generated borrowed timing slots with Shared by labels](images/26-esm-shared-by.png)](images/26-esm-shared-by.png)

Changing defaults affects future requests. **HOLD TDOA** retains timing capacity. Track-memory HOLD concerns the estimate. On DATA, switching FLIGHT sharing off clears timing jobs and needs confirmation within four seconds.
