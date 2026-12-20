# HSD and friendly tracks

On the right HSD, inspect a symbol or its label using SCS Right and TDC depress. Compare the ID with the left header. A plot-only symbol can lack an assignable target record.

| Right bezel | Function |
| --- | --- |
| PB3 / PB2 | IN / OUT |
| PB12 / PB13 | NEXT / PREV contact |
| PB7 / PB8 | Fit plot / expand around focus |
| PB9 / PB10 | Change centring / cycle MIN, NORMAL, ALL |
| PB17 / PB19 | Refresh / toggle ESM guide |
| PB20 / PB4 | Change datalink scope / inspect peer info |

## Which aircraft appear?

**FLIGHT** shows eligible same-flight Growlers. **GLOBAL** widens this to eligible same-coalition Growlers. **OFF** clears peer data. The mission supplies up to four peers within the response budget. Look for F/ labels on the DDI. Use native **SA** for Link 16 and MSI. This HSD has no all-friendly-aircraft overlay.

Changing PB20 changes the view. **ESM sharing** is a separate control for cooperative collection. Check the [flight naming examples](mission.md) if a partner is missing.

[![Generated native HSD with cooperative guidance](images/36-hsd-cooperative-guide.png)](images/36-hsd-cooperative-guide.png)

A question mark on a bearing-only contact means range is unknown. Use ESM STATUS for quality and uncertainty. Guide cues describe the simulated collection task. They do not confirm a fix.
