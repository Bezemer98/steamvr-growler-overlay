# One-client TDOA mission

Use `missions/Marianas Growler Solo TDOA Test.miz` from branch `Tracks`.
Adapter **1.18** and the current server hook, relay and native panel are required.
The mission has one human test pilot in **[EA-18G]1-1** and a stock F-16C AI
receiver named **[EA-18G]1-4**. The second existing client slot can stay empty.
The CJS Growler requirement for the human slot is preserved from the template.

The AI flies an actual DCS route and supplies the same noisy observations and
TDOA measurements as a cooperating human receiver. A mission-only flag permits
this one named AI to receive while the test owner is occupied. It never grants
pilot-command access to the AI. Its jammer stays off. Normal missions have no
AI receiver exemption. This is a mission-side cooperation test, not a second
network client or a second headset test.

## Prepare the two machines

Close the relevant DCS server/client before installing updates. In each checkout,
check for local changes, select `Tracks`, then pull without resetting anything:

```powershell
git status --short
git switch Tracks
git pull --ff-only
git rev-parse HEAD
```

Stop if local edits prevent switching or pulling. Both machines should report
the same intended revision.

On Server PC, copy the committed `.miz` into the actual dedicated server profile's
Missions folder. For the existing `DCS.release_server` profile, that destination
is `C:\Users\koenb\Saved Games\DCS.release_server\Missions\Marianas Growler Solo TDOA Test.miz`.
Keep production missions and the original template unchanged. Update that copy
with the repository installer:

```powershell
.\autoinstall-server.bat -DcsProfile 'C:\Users\koenb\Saved Games\DCS.release_server' -Mission 'C:\Users\koenb\Saved Games\DCS.release_server\Missions\Marianas Growler Solo TDOA Test.miz'
```

Select this separate mission in the dedicated server UI and start/reload it.
Verify the server log reports adapter **1.18** loaded and the mission API
round-trip check succeeds. On the pilot PC, run **autoinstall.bat** after pulling,
then start DCS normally and join. Installer success alone does not establish
which embedded Lua the running mission loaded.

No installed mission or running process was changed while building this file.
To roll back, select the previous mission and use the installer's matching
hook/source backups if reverting the adapter too.

## ESM workflow checks (adapter 1.16)

1. In ESM OPTIONS leave alerts at FOCUSED & TDOA and auto release OFF. Select
   Q3 or Q4 in SETUP before requesting a fix. Each request captures that goal.
2. Fly the useful baseline with a TDOA target selected. After six seconds of
   stable goal quality, expect a unit-specific FIX READY message even with the
   panel closed. Open TDOA: OBJECTIVE MET should offer HOLD TDOA / RELEASE and
   show live quality separately from the captured goal and completion time.
3. HOLD retains the slots within the original five-minute lifetime. RELEASE
   frees the matching simulated partner slot. The last completed estimated
   coordinates/ellipse remain as a timestamped snapshot; live quality can fall.
4. Repeat with new-request AUTO RELEASE ON, or turn the owned request's policy
   on before completion. Both matching slots should clear at completion.
5. In EVENTS, inspect NEW EMITTER, FIX READY and the earlier silent/reacquired
   transitions. Dropping/replacing a track makes historical rows informational;
   selecting an unavailable old track should reject safely.
6. Temporarily disable the simulated partner. Expect cooperative advice to
   become LOCAL BASELINE. Poor live separation/crossing should produce specific
   guidance once it has persisted; GUIDE OFF hides the helper without disabling
   collection. Partner loss alone does not mean the emitting radar is silent.
7. Optionally enable CHIME on VR PC and verify the intended headset/default
   audio output. Reopen the panel/rejoin: an old fix should not play again.

The simulated receiver cannot prove two-client isolation or network behaviour.
Actual two-client request ownership, reconnect/slot changes, native cursor and
headset audio/readability need separate live validation. The repository mission
is refreshed; installed Saved Games mission copies are not updated by Git pull.

## Flight conditions

Enter **[EA-18G]1-1**. Start airborne at approximately **32,800 ft**, **428 KTAS**,
heading along the northbound 35 km route leg. The AI starts 40 km (**21.6 NM**)
to your right, at the same altitude and commanded speed. Three SA-10 radar
vehicles are near 30 NM ahead; the template contains no SAM launchers.

Keep **TX OFF**, fly level and maintain the starting route/speed. Use the first
150–180 seconds for the main quality check. Later changes in separation,
crossing angle, AI turns or pilot manoeuvring can stop timing contribution.
Do not treat the suggested HSD guide as a formation command for this test.

## Test sequence

1. Open ESM. Set **BALANCED**, **ALL**, **ALL ROUND**, **FLIGHT**.
   Leave both TDOA slots empty initially. Expect one available partner and,
   when geometry supports it, **COOPERATIVE AOA / 2 contributors**. There
   should be **no TDOA ACTIVE** indication without manual selection.
2. Select **Big Bird** in **TDOA SLOT 1**. Select that track on STATUS too.
   Expect **TDOA ACTIVE / 2 contributors** once usable timing is accepted.
   Its ellipse should refine with useful observations, without an instant
   exact fix. Q3/Q4/Q5 reference times are roughly 24/75/150 seconds of usable
   cooperative evidence, subject to accuracy. AoA evidence can accumulate
   before you press the TDOA selector, so these are not button countdowns.
3. Select **Clam Shell** or **Flap Lid** in **TDOA SLOT 2**. In F10, use
   **ESM TEST - SIMULATED PARTNER / Print partner slot usage**. Expect two
   PARTNER jobs and **2 / 2** partner slots. The remaining radar should receive
   no timing input. Only two timing slots are available to the human too.
4. Choose **Partner slots BUSY (2 of 2)**. Wait at least two seconds and print
   usage again. Expect two BUSY entries. Your requests should wait, without
   displacing those reservations or continuing TDOA. AoA sharing can continue.
5. Choose **Partner slots FREE**. Wait two to four seconds. The AI should
   auto-accept the waiting requests and TDOA should resume if geometry remains
   useful. No manual acceptance on a second PC is needed.
6. Choose **Partner DISABLED**. Wait eight seconds. Expect zero available
   partners, one current contributor and no active TDOA. Previously measured
   positions remain estimates and age normally. Re-enable the partner to test
   recovery while the original requests are still within their five-minute lease.

To test **incoming sharing labels with one client**, clear your own two TDOA
slots, select a radar using the ESM STATUS track dropdown, and wait two seconds.
Choose **Partner requests your selected track** in the F10 test menu. The AI
requests that emitter if it has a free slot and can observe it. Your aircraft
auto-accepts if you have space, and the borrowed slot should read **Shared by
Springfield14** (or **Springfield14 (SIM)** when the callsign API is unavailable).
The HSD shows the same origin. Use Print partner slot usage for a failed
request's reason. The AI remains passive and cannot authenticate as a player.

If the test takes too long, restart this test mission and repeat. For comparison,
WIDE can build ten tracks at 0.75x; BALANCED five at 1x; FOCUS two selected
tracks at 2x. Accepted TDOA jobs take collection priority within those limits.

Record the actual revision, adapter log version, connection (LAN or external),
elapsed time, selected emitter, contributor/fusion readout and ellipse size.
Live AI flight behaviour, native dropdown hit-testing and VR checks still need
your run. Generated previews and fixture tests are not evidence of those checks.

## Rebuild

From the project root, choose a new output filename to preserve existing files:

```powershell
.\.venv-server\Scripts\python.exe scripts\build-solo-tdoa-mission.py 'missions\Marianas Growler HSD Test.miz' 'missions\Another Solo TDOA Test.miz'
```

The builder preserves the template resources, embeds the current stable-name
adapter, adds a separate test helper before the adapter trigger, and verifies
the generated archive and mission table. F10 test controls change only the
explicit test configuration. The normal gameplay reference remains unchanged.

## F10 test feedback in EW (adapter 1.18 / helper 2)

The ESM footer now reports SIM ON / OFF / BUSY, actual simulated partner slot
usage, receiver availability and local TDOA usage on every ESM view. TDOA adds
a SIM PARTNER header with the requested mode, APPLYING / APPLIED and the last
F10 action or reverse-request failure reason. Allow two seconds for service
application and the next status poll. Full-state snapshots survive reopening
the panel; this is not a transient F10 text message.

BUSY occupies the AI timing slots; it does not disable automatic cooperative
AoA. Existing quality need not fall immediately. Allow eight seconds when
checking that old timing/contributor evidence has expired. DISABLED stops the
receiver. APPLIED means the test mode took effect, not that triangulation
succeeded. Manual selection and useful geometry are still required.

The current repository test mission is refreshed from the user's named
Marianas Growler Solo TDOA T222222est.miz, preserving its routes, slots, triggers
and six radar units. The farther battery can have poor crossing geometry at
the start; use STATUS/HSD geometry feedback to distinguish that from full slots.
The updater refreshes an existing recognized test helper alongside the adapter
and preserves its configuration prefix. Ordinary missions receive no helper.
