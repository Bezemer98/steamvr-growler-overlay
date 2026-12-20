# Transfer one waypoint

Use the receiver's **estimated** position. Check a located Q2 or better track aged at most 15 seconds, within 100 NM and visible through the emitter filters. A bearing alone cannot populate a waypoint. Choose an expendable destination in **51–58**. Slot 59 is reserved.

> **Overwrite warning.** Existing waypoint data can be replaced. Coordinate with the pilot before entry. Leave the right DDI and UFC untouched until entry has stopped.

## From EMIT

[![Generated destination selection, confirmation and transfer](images/emit-waypoint.png)](images/emit-waypoint.png)

1. Press **PB16 EMIT**. PB7 / PB9 page by three. PB4 / PB3 / PB2 inspect a row. Check the exact track ID.
2. Cycle the destination with **PB12 WPT**. Press **PB15 SEND F18**, read the overwrite prompt and press **PB15 CONFIRM** within five seconds.
3. Right HSD closes for entry. **PB14 CANCEL** disarms the prompt or requests a stop during entry. Changing track or slot requires fresh confirmation.

## From the native panel

On EMITTERS press **SEND TO JET**, select the destination, choose one radar and verify **TO JET**. Press **SEND 1 TO JET**. Use **CANCEL TRANSFER** on the overlay if necessary.

[![Generated transfer list with a bearing-only row unavailable](images/47-bearing-only-transfer-disabled.png)](images/47-bearing-only-transfer-disabled.png)

**Verify on WYPT.** ENTERED confirms the input sequence only. Compare coordinates and elevation. A cancelled entry may be partial. No designation occurs. Restore RDR ATTK main and press left PB6 to reopen HSD.
