# Cockpit reference

| Term | Meaning in this project |
| --- | --- |
| DDI / AMPCD | Left or right digital display / centre multifunction display |
| PB | Bezel pushbutton. Always identify which display owns it. |
| SCS / TDC | Sensor Control Switch / Throttle Designator Controller |
| HSI | Horizontal Situation Indicator, host for optional left EW |
| HSD | Growler tactical plot hosted over right radar main |
| SA / MSI | Native Situation Awareness / Multi-Sensor Integration |
| ESM | Electronic support measures, the passive collection page |
| F1 / F2 | Manual focus collection slots |
| TDOA | Time difference of arrival, a cooperative timing method |
| TD1 / TD2 | Two timing slots shared with partner requests |
| Q | Receiver estimate grade. Age and band remain separate checks. |
| ID | Local track identifier. Another pilot can see a different ID. |
| TX | Aircraft transmission state |
| CH | Pod channel, identified together with station |
| AUTO | Automatic protection on the relevant monitor row |
| REACQ | Normal radar reacquisition interval |
| CLR | Arm release of a slot or channel |
| WPT / UFC | Waypoint / Up-Front Controller |

## Quick threshold check

[![Grade and freshness checks before each action](images/channel.png)](images/channel.png)

Q2 is the minimum location grade for a waypoint. Q3 and Q4 are the minimum attack grades for barrage and deception respectively. A retained or completed fix can still be stale. Review [collection](collection.md) before assuming eligibility.
