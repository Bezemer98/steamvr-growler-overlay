# HARM IDs in Emitters

The native Emitters page appends three-digit DCS HARM/ALIC IDs after the group
designation, for example `SA-10 [103/104/110]`. Separate radar types in a
battery contribute separate IDs; repeated IDs appear once in numeric order.
Only live units contribute. Selection, range, bearing and coordinates still
use the original group identity. Discovery continues with transmission off.

The mission adapter uses exact unit type names, never a mission author's group
name or a guessed system family. Unmapped types, including custom mod radars,
show `[---]`. Older servers without the new metadata also show `[---]` until
their embedded mission adapter is updated. A tooltip preserves the full name
and explains the bracketed IDs.

The displayed name is now the primary transmitter's system designation, for
example `SA-10 [103/104/110]`, rather than a mission editor group name such as
`sam123`. The same designation appears on HSD labels and jammer cards.
Unknown/modded systems fall back to the DCS type's display name or type name.
The mission group name remains the internal selection/report identity, so
multiple sites of the same system stay independently selectable. Old servers
without designation metadata retain their existing labels until updated.

The lookup covers the current DCS shared HARM table's named units and the
available legacy ground/naval types, including the newer CHAP Tor-M2,
Pantsir-S1, IRIS-T SLM and Project 22160 variants. It does not assign the unused
legacy wsType IDs to hypothetical units. This is a game reference, not a claim
that an emitter is radiating or that a HARM will successfully engage it.

## Sources and maintenance

The authoritative game data inspected for this update is the installed DCS
file `Scripts/Aircrafts/_Common/Cockpit/AN_ALR_HarmIDs.lua`, together with
`wsTypes_SAM.lua`, `wsTypes_Ship.lua` and the unit database definitions.
Explicit string IDs take precedence over legacy inherited wsTypes: notably,
Arleigh Burke uses 412 rather than the inherited Ticonderoga wsType ID 315.
The 1L13 and 55G6 early-warning IDs (101 and 102) are documented in the
[Eagle Dynamics Hornet manual's ALIC appendix](https://www.digitalcombatsimulator.com/upload/iblock/8d7/2s3e89jqknz7xmti8hrhe1bjt2uw1s3e/DCS%20FA-18C%20Early%20Access%20Guide%20EN.pdf).

Keep the exact lookup in the appended VR adapter in `dcs/Growler_AEA_Script.lua`
aligned with the game's table when DCS adds emitters. Preserve the original
gameplay script as an unchanged byte prefix. No cockpit script loading,
mission sandbox desanitization or external lookup is needed at runtime.
