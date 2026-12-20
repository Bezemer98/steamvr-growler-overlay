# First flight with the native panel

Use a training mission with an active simulated radar, an eligible aircraft and a compatible attack pod. Leave TX off initially. This lesson works without the experimental DDI pages.

1. **Connect.** Join the slot and open **Ctrl+Shift+J**. Check **READY** and the installed pods. If the panel says **NO GROWLER SLOT**, check the [unit name](mission.md).
2. **Find a track.** Open **EMITTERS** and inspect one radar. Write down its ID and band. Two radars in the same battery can have different tracks.
3. **Collect.** In **ESM → SETUP**, choose FOCUS and put the radar in a focus slot. Choose Q3 for barrage. Fly a changing bearing in the training scenario. Follow the estimate under **STATUS**.
4. **Assign.** In **OPERATE**, select an ATTACK pod with the matching band and BARRAGE. Click a target channel, choose the fresh Q3 or better track and wait for its ID on the card.
5. **Observe.** Click **TX OFF / START** once. Check for **TX ON / STOP**, then read the channel result and heat. TX confirms transmission. The individual channel reports the effect.
6. **Finish.** Press **TX ON / STOP** and confirm TX is off. Open the channel picker and clear the practice assignment.

[![Generated channel picker on the P3 pod](images/03-channel-picker.png)](images/03-channel-picker.png)

**Check yourself.** Before clearing, inspect a different emitter and return to OPERATE. The original ID should remain assigned. If the first ID disappears, check its freshness, pod and role before issuing another command. See [faults](faults.md).
