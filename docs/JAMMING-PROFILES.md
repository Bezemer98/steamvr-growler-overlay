# Jamming profile library v1

`dcs/Growler_JammingProfiles.lua` defines the initial pod and emitter simulation
library. Its Lua 5.1 table is embedded in the integrated mission script so a DCS
mission still needs only the existing `Growler_AEA_Script.lua` DO SCRIPT FILE.
The standalone library is the authoring source; do not install it as a separate
mission dependency. Keep the embedded copy synchronized when editing it.

The inventory assesses all **70 exact type names in the current mission's
HARM/ALIC catalog**: 36 radar profiles, two unsupported launcher/optical entries,
and 32 ship hulls. This is the current supported inventory, not a claim to cover
every stock DCS release or third-party mod. Every other type has an explicit
UNKNOWN profile with effects disabled. ALIC membership alone never grants a
radar effect.

## Public information and simulation choices

The [NAVAIR ALQ-99 description](https://www.navair.navy.mil/alq-99) identifies
radar and communications targets, selectable transmitter modules and a modular
architecture tailored to frequency ranges. This supports representing distinct
pod coverage; it does not establish this mod's band boundaries or simultaneous
target capacities.

The [NAVAIR Next Generation Jammer description](https://www.navair.navy.mil/product/Next-Generation-Jammer)
identifies ALQ-249 as the mid-band increment and describes electronic attack
against air-defense and ground communication systems. The mod uses that role
to define a mid-band pod. The public description does not establish precise
operating frequencies, guaranteed suppression ranges or performance against
individual SAMs.

The following are **gameplay conventions**, informed by broad public roles and
the design brief: band bins, individual emitter assignments, ECCM tiers, channel
counts and 15/30-second analysis requirements. None is measured DCS waveform
telemetry or a real-world ALQ performance claim. The five band identifiers are
`VHF_UHF`, `L_S`, `C`, `X` and `KU`; `UNKNOWN` and `COMPOSITE` are deliberately
outside the selectable bands.

| Pod | Selectable simulation bands | Barrage channels | Deception channels |
| --- | --- | --- | --- |
| ALQ-99 LOW | VHF/UHF, L/S | 2 | 1 |
| ALQ-99 HIGH | C, X, Ku/High | 2 | 1 |
| ALQ-249 MID | L/S, C, X | 2 | 2 |

Modes are alternatives per pod. A pod does not receive both capacities at once.
The runtime allocator enforces the confirmed Q3 barrage minimum, Q4 deception
minimum, observation analysis, power division, thermal behavior and live channel
availability. The library only describes capabilities. Power does not change
these bands or deception capacities. Ground communications/datalinks remain
outside this radar-only effect model.

Pod type comes from a payload identifier or an explicitly labeled simulation
convention. The current CJS mission CLSIDs contain `ALQ_99_HI_BAND`,
`ANALQ_99_LO_BAND` and `ALQ_249_MID_BAND`. ALQ-99 live draw-argument values and
aggregate pod counts alone do not prove LOW versus HIGH. Live detection uses a
disclosed station convention: wing ALQ-99 pods are simulated HIGH, and a
centerline ALQ-99 is simulated LOW. This is not a measured live subtype; the
loadout description reports the inference. Confirmed empty stations never gain
manual capacity. Manual fallback supports explicit LOW/HIGH selection.

## Radar inventory

The table gives the **simulation band**, not a measured frequency assignment.
Simple/older profiles use 15 seconds of usable analysis; complex/modern profiles
use 30 seconds. The runtime must accumulate usable observations rather than
advance analysis merely because a target is selected.

| Exact DCS type name | Simulation role | Band | ECCM tier | Analysis seconds |
| --- | --- | --- | --- | --- |
| `1L13 EWR` | Surveillance | VHF/UHF | 1 | 15 |
| `55G6 EWR` | Surveillance | VHF/UHF | 2 | 30 |
| `Dog Ear radar` | Acquisition | L/S | 1 | 15 |
| `S-300PS 64H6E sr` | Acquisition | L/S | 3 | 30 |
| `S-300PS 40B6MD sr` | Acquisition | X | 3 | 30 |
| `S-300PS 40B6M tr` | Fire control | X | 3 | 30 |
| `S-300PS 5H63C 30H6_tr` | Fire control; exact alias of preceding profile | X | 3 | 30 |
| `RLS_19J6` | Acquisition | L/S | 2 | 30 |
| `S-300PS 40B6MD sr_19J6` | Acquisition; exact alias of preceding profile | L/S | 2 | 30 |
| `SA-11 Buk SR 9S18M1` | Acquisition | C | 2 | 30 |
| `SA-11 Buk LN 9A310M1` | Fire control | X | 2 | 30 |
| `Hawk sr` | Acquisition | C | 1 | 15 |
| `Hawk cwar` | Acquisition | X | 1 | 15 |
| `Hawk tr` | Fire control | X | 1 | 15 |
| `Patriot str` | Multifunction | C | 3 | 30 |
| `NASAMS_Radar_MPQ64F1` | Multifunction | X | 2 | 30 |
| `p-19 s-125 sr` | Acquisition | VHF/UHF | 1 | 15 |
| `snr s-125 tr` | Fire control | X | 1 | 15 |
| `SNR_75V` | Fire control | C | 1 | 15 |
| `RPC_5N62V` | Fire control | C | 1 | 15 |
| `SON_9` | Fire control | L/S | 1 | 15 |
| `Roland Radar` | Acquisition | L/S | 1 | 15 |
| `rapier_fsa_blindfire_radar` | Fire control | X | 1 | 15 |
| `HQ-7_STR_SP` | Acquisition | L/S | 1 | 15 |
| `HQ-7_LN_SP` | Fire control | X | 1 | 15 |
| `CHAP_IRISTSLM_STR` | Multifunction | C | 3 | 30 |
| `Kub 1S91 str` | Whole-unit multifunction approximation | C | 1 | 15 |
| `Osa 9A33 ln` | Whole-unit multifunction approximation | X | 1 | 15 |
| `Tor 9A331` | Whole-unit multifunction approximation | X | 2 | 30 |
| `CHAP_TorM2` | Whole-unit multifunction approximation | X | 3 | 30 |
| `CHAP_PantsirS1` | Whole-unit multifunction approximation | X | 3 | 30 |
| `2S6 Tunguska` | Whole-unit multifunction approximation | X | 2 | 30 |
| `Gepard` | Whole-unit multifunction approximation | Ku/High | 1 | 15 |
| `ZSU-23-4 Shilka` | Whole-unit multifunction approximation | Ku/High | 1 | 15 |
| `Roland ADS` | Whole-unit multifunction approximation | X | 1 | 15 |
| `Vulcan` | Ranging | Ku/High | 1 | 15 |

The multifunction ground approximations deliberately choose one dominant
simulation band. Suppression acts on the **whole DCS unit** and can affect
several internal functions. These profiles must not be presented as independent
antenna control or guaranteed real-world matching. Exact aliases share profile
metadata; mission unit identities and ESM track identities remain separate.

`Strela-10M3` is recorded as optical/IR and `rapier_fsa_launcher` as a launcher;
both have effects disabled and no assigned band. They may occur in ALIC data
without providing the supported radar function represented by the standalone
radar profiles.

## Ship inventory and unsupported profiles

Every following hull has `role=NAVAL`, `band=COMPOSITE`, no selectable band,
`effects=false`, and reason `COMPOSITE UNIT`:

| Exact DCS type names | Assessment |
| --- | --- |
| `ALBATROS`, `BDK-775` | Whole hull; internal functions unmodeled |
| `CHAP_Project22160`, `CHAP_Project22160_TorM2KM` | Whole hull; internal functions unmodeled |
| `CVN_71`, `CVN_72`, `CVN_73`, `CVN_75` | Whole hull; internal functions unmodeled |
| `CV_1143_5`, `KUZNECOW` | Whole hull; internal functions unmodeled |
| `CastleClass_01`, `LHA_Tarawa`, `La_Combattante_II` | Whole hull; internal functions unmodeled |
| `MOLNIYA`, `MOSCOW`, `NEUSTRASH`, `PERRY`, `PIOTR`, `REZKY` | Whole hull; internal functions unmodeled |
| `Stennis`, `TICONDEROG`, `USS_Arleigh_Burke_IIa`, `VINSON` | Whole hull; internal functions unmodeled |
| `Type_052B`, `Type_052C`, `Type_054A`, `Type_071` | Whole hull; internal functions unmodeled |
| `leander-gun-achilles`, `leander-gun-andromeda`, `leander-gun-ariadne`, `leander-gun-condell`, `leander-gun-lynch` | Whole hull; internal functions unmodeled |

This restriction prevents a single matched band from disabling every radar
function on a ship. Existing unit-level Type 052B evidence does not establish
independent internal-radar behavior. Passive identification remains available;
the profile is not permission to hide or drop existing ESM tracks.

## Consumer contract and DCS limits

`lookup(typeName)` uses exact DCS names and the two declared aliases. It returns
the shared UNKNOWN profile for missing, invalid, differently cased or modified
names. No substring such as `Patriot` or `S-300` grants a supported profile.
`supports(podId, band)` returns a boolean and rejects unknown pods/bands. Treat
all returned tables as read-only; keep per-aircraft heat, channel, analysis and
assignment state elsewhere.

Supported records expose `label`, `role`, `band`, `bands`, `tier`,
`analysisSeconds`, `effects`, `scope`, `composite` and `validation`. `typeName`
is the canonical profile name, not a mission unit identity. `effects=true`
permits this simulation's unit-emission backend after all runtime gates; it
does not certify live DCS behavior. `validation=PENDING` explicitly retains that
distinction. Unsupported records include a bounded `reason`.

DCS does not expose a generic receiver-noise or range/velocity gate-pull-off
backend here. Offensive effects use the existing unit-emission approximation;
missile removal, if enabled by the runtime, is a separate defensive simulation.
Live DCS readback, radar recovery, neighboring units and actual engagement
behavior require test evidence. The ALQ-249/SA-10 60–18 NM goal is a calibration
target, not a promise established by this table.

Run the focused automated checks from the repository root with the project's
Lua 5.1/Lupa environment:

```powershell
.\.venv-server\Scripts\python.exe -m unittest discover -s tests -p test_jamming_profiles.py -v
```

These checks cover capacity and band boundaries, the independent SA-10 units,
inventory coverage, exact aliases, unsupported hulls/non-radar entries and
conservative unknown handling. They do not prove live DCS or headset behavior.
