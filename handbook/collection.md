# Build an ESM track

An emitter can be audible before its position is known. A bearing gives a direction. The receiver combines measurements over time to estimate a location. Check the age and uncertainty ellipse alongside the grade.

| SETUP mode | Building tracks | Analysis rate |
| --- | --- | --- |
| WIDE | 10 | 0.75× |
| BALANCED | 5 | 1× |
| FOCUS | 2 | 2× |

Priority and sector affect which tracks enter collection. A faster rate cannot replace missing geometry. Passive collection continues with TX off. Silence earns no new observations.

[![Generated focus slots with individual radar selections](images/18-esm-focus.png)](images/18-esm-focus.png)

## On the left DDI

1. Inspect the radar on HSD. Press **PB7 ESM**, then **PB20** to select the mode. Choose FOCUS to work the two manual slots.
2. Set **PB17** to Q3 or Q4. Use **PB4 / PB2** for F1 / F2. Assigning a slot leaves the mode unchanged.
3. Compare the central grade with the goal. Check STATUS for observation age. An old estimate may be retained after its usefulness for a fresh assignment has expired.
4. Select **PB8 JAM** when eligible. To free a focus slot, arm **PB19 CLR** and press that slot within six seconds. Press CLR again to cancel.

**PB10 DATA** groups threat plan, sector, sharing, watchlist, category, range and refresh. **PB16 RTN** restores the primary page. Use [cooperative timing](timing.md) for TD1 and TD2.
