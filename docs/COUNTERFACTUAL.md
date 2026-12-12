# Speed-cap counterfactual on each site's top hotspot

**Model-based first-order estimate, not an observed effect.** Nothing here says what a speed limit, a hump or any other measure
would do on the road. It says what this detector counts if the recorded tracks were replayed with slower speeds inside one
zone and nothing else changed. No crash reduction is claimed.

## What was run

For each of the six sites, the rank-1 hotspot cell (5 m by 5 m, ranked as in the main results) and a zone made of that
cell padded by 10 m on every side.

- **Cap definition.** cap = fraction × the 85th percentile of instantaneous speed over every vehicle position (all classes, every
  0.1 s frame) inside the top-ranked 5 m cell. Fractions: **80 %, 60 % and 40 %**. The cap applies to every vehicle inside the zone.
- **Model.** Paths are unchanged. Speeds above the cap inside the zone are reduced to the cap, and the rest of each track is delayed
  by the time that was lost. Other road users do not react, volumes are unchanged, and the model is not validated.
- **Counted.** Serious + moderate two-wheeler conflict events (the same definition as the hotspot score), re-detected on the capped
  tracks with the same detector and thresholds.
- **Footprint scale.** Every scenario is repeated with the vehicle boxes at 0.8, 1.0 and 1.2 times their default size, in both
  the observed and the modelled run, because the counts depend on the box size (see `docs/VALIDATION.md`).
- **Interval.** Paired block bootstrap: 60 s blocks by event start, 500 resamples, seed 20270102; the same blocks are drawn for
  the observed and the modelled count. The interval covers the sampling of time blocks only. It does not cover model error,
  which this work does not quantify.
- **Shortcut and its check.** Detection is re-run only on tracks that pass within 30 m of the zone. For each site, the subset's
  baseline count in the cell was compared with the full run's: it matches at all six sites (see the per-site lines below).
- **Reproduce.** `python -m nearmiss.pipeline --site <SITE> --with-robustness --with-counterfactual`; the data is in
  `results/<SITE>/counterfactual.json` (schema 1.1.0, fields added without breaking 1.0.0). The tables below come from
  `python scripts/counterfactual_tables.py results`.

## How to read it (read this first)

1. **The top cell drops, the zone does not.** The model slows vehicles abruptly at the zone edge. Vehicles behind them are not
   modelled as reacting, so they arrive at full speed and close on the slowed vehicle. Counted over the whole zone,
   serious + moderate events usually **rise** as the cap tightens. The cell figures alone would overstate the benefit; the
   zone figures show the conflicts moving upstream into the zone. This is a property of the first-order model. It is not a
   finding about the road, and it does not show that caps make conflicts worse either. A model in which drivers brake earlier
   would be needed to say anything about that.
2. **The effect is not the same everywhere.** DEL5, DEL4 and DEL3 show a clear drop in the top cell at every cap and
   every footprint scale. NDA_1 shows one only at the 40 % cap. NDA_2 shows none: the sign changes between caps and
   every interval includes zero.
3. **The size of the drop depends on the box size.** The direction does not change within a site, but the counts do. Report
   the 0.8–1.2 range, not a single number.
4. **A cap of 40 % of p85 is 15–18 km/h at five sites and 7 km/h at DEL2.** It is a stress test of the model, not a proposal.
5. **Bold in the tables** means the 95 % interval excludes zero. That is a statement about time-block sampling in the model,
   not about the road.

## Summary across the six sites

Change in the top cell's serious + moderate two-wheeler events, as a range over the three footprint scales; in brackets, how many
of the three scales have a 95 % interval that excludes zero.

| site | p85 in top cell (km/h) | cap 80%: top-cell change | cap 60% | cap 40% | top-cell reading |
|---|---|---|---|---|---|
| DEL2 | 17.0 | −21% to −18% (3/3) | −30% to −27% (3/3) | −47% to −42% (3/3) | consistent drop |
| DEL3 | 38.7 | −47% to −44% (3/3) | −74% to −73% (3/3) | −91% to −90% (3/3) | consistent drop |
| DEL4 | 41.7 | −44% to −40% (3/3) | −86% to −78% (3/3) | −96% to −93% (3/3) | consistent drop |
| DEL5 | 43.7 | −31% to −21% (3/3) | −70% to −60% (3/3) | −88% to −85% (3/3) | consistent drop |
| NDA_1 | 39.3 | −7% to −4% (0/3) | −18% to −9% (0/3) | −43% to −35% (3/3) | small and unclear; clear only at the 40% cap |
| NDA_2 | 44.9 | −10% to −3% (0/3) | 5% to 7% (0/3) | 9% to 21% (0/3) | unstable: sign changes, no interval excludes zero |

- **Top cell:** a consistent drop at DEL2, DEL3, DEL4 and DEL5; small and mostly within the interval at NDA_1; unstable at NDA_2.
  So the effect in the model is large at some sites, small at one, and absent at one, and the data do not say which kind of
  site a new one would be.
- **Whole zone:** the count rises in 18 of 18 scenarios at the 60 % and 40 % caps (the interval excludes zero in all 18), and in
  13 of 18 at the 80 % cap (in 10 of those the interval excludes zero). Read the cell drop together with this.
- **DEL2:** the p85 in its top cell is only 17 km/h (51,707 position samples), so even the 80 % cap is 14 km/h and the 40 % cap 7 km/h.
  Its drop of about 20–47 % comes from a cell that is already slow; the label "cap" means something different there than at
  the other sites, where the p85 is 39–45 km/h.

## Per-site tables

Cell = top-ranked 5 m hotspot cell. Zone = the cell padded by 10 m. Values: observed → modelled count (change; 95 % interval).

### DEL2

Top cell x -65–-60 m, y 5–10 m. p85 speed 17.0 km/h from 51,707 position samples. 6,934 tracks re-simulated. Subset check: 1557 events in the cell against 1557 in the full run (match).

Top cell, serious + moderate two-wheeler events, observed → modelled (change; 95% CI):

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (14 km/h) | **1,398 → 1,152 (−246; −314 to −186)** | **1,557 → 1,267 (−290; −379 to −212)** | **1,584 → 1,253 (−331; −447 to −235)** |
| 60% of p85 (10 km/h) | **1,398 → 1,018 (−380; −474 to −297)** | **1,557 → 1,104 (−453; −562 to −353)** | **1,584 → 1,106 (−478; −600 to −373)** |
| 40% of p85 (7 km/h) | **1,398 → 746 (−652; −763 to −530)** | **1,557 → 842 (−715; −848 to −587)** | **1,584 → 923 (−661; −800 to −534)** |

Whole zone (the cell padded by 10 m), same events:

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (14 km/h) | **3,960 → 5,193 (+1,233; +807 to +1,693)** | **4,777 → 6,306 (+1,529; +1,005 to +2,099)** | **5,443 → 7,113 (+1,670; +1,097 to +2,321)** |
| 60% of p85 (10 km/h) | **3,960 → 5,985 (+2,025; +1,385 to +2,686)** | **4,777 → 7,167 (+2,390; +1,631 to +3,161)** | **5,443 → 8,186 (+2,743; +1,853 to +3,624)** |
| 40% of p85 (7 km/h) | **3,960 → 8,103 (+4,143; +3,225 to +5,059)** | **4,777 → 9,610 (+4,833; +3,708 to +5,924)** | **5,443 → 11,031 (+5,588; +4,356 to +6,873)** |

Stated by the run: model-based first-order estimate, not an observed effect. cap 80% of p85: change in top cell -21% to -18% (consistent in sign, CI excludes zero at every footprint scale); cap 60% of p85: change in top cell -30% to -27% (consistent in sign, CI excludes zero at every footprint scale); cap 40% of p85: change in top cell -47% to -42% (consistent in sign, CI excludes zero at every footprint scale).

### DEL3

Top cell x 100–105 m, y 20–25 m. p85 speed 38.7 km/h from 17,735 position samples. 8,282 tracks re-simulated. Subset check: 567 events in the cell against 567 in the full run (match).

Top cell, serious + moderate two-wheeler events, observed → modelled (change; 95% CI):

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (31 km/h) | **419 → 221 (−198; −230 to −162)** | **567 → 303 (−264; −316 to −210)** | **759 → 423 (−336; −390 to −283)** |
| 60% of p85 (23 km/h) | **419 → 107 (−312; −355 to −271)** | **567 → 153 (−414; −477 to −352)** | **759 → 196 (−563; −634 to −492)** |
| 40% of p85 (15 km/h) | **419 → 41 (−378; −428 to −329)** | **567 → 52 (−515; −589 to −447)** | **759 → 76 (−683; −778 to −595)** |

Whole zone (the cell padded by 10 m), same events:

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (31 km/h) | 1,422 → 1,403 (−19; −82 to +44) | 1,989 → 1,958 (−31; −115 to +61) | 2,544 → 2,608 (+64; −27 to +158) |
| 60% of p85 (23 km/h) | **1,422 → 2,759 (+1,337; +1,229 to +1,457)** | **1,989 → 3,552 (+1,563; +1,421 to +1,714)** | **2,544 → 4,372 (+1,828; +1,652 to +2,009)** |
| 40% of p85 (15 km/h) | **1,422 → 5,463 (+4,041; +3,728 to +4,389)** | **1,989 → 6,816 (+4,827; +4,418 to +5,225)** | **2,544 → 8,096 (+5,552; +5,100 to +6,002)** |

Stated by the run: model-based first-order estimate, not an observed effect. cap 80% of p85: change in top cell -47% to -44% (consistent in sign, CI excludes zero at every footprint scale); cap 60% of p85: change in top cell -74% to -73% (consistent in sign, CI excludes zero at every footprint scale); cap 40% of p85: change in top cell -91% to -90% (consistent in sign, CI excludes zero at every footprint scale).

### DEL4

Top cell x 185–190 m, y 0–5 m. p85 speed 41.7 km/h from 10,372 position samples. 3,052 tracks re-simulated. Subset check: 153 events in the cell against 153 in the full run (match).

Top cell, serious + moderate two-wheeler events, observed → modelled (change; 95% CI):

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (33 km/h) | **115 → 64 (−51; −68 to −33)** | **153 → 87 (−66; −88 to −44)** | **214 → 129 (−85; −108 to −61)** |
| 60% of p85 (25 km/h) | **115 → 16 (−99; −125 to −75)** | **153 → 31 (−122; −151 to −95)** | **214 → 48 (−166; −204 to −133)** |
| 40% of p85 (17 km/h) | **115 → 5 (−110; −139 to −84)** | **153 → 10 (−143; −179 to −114)** | **214 → 11 (−203; −251 to −164)** |

Whole zone (the cell padded by 10 m), same events:

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (33 km/h) | 277 → 254 (−23; −48 to +2) | 403 → 377 (−26; −51 to +1) | 534 → 507 (−27; −59 to +6) |
| 60% of p85 (25 km/h) | **277 → 491 (+214; +169 to +265)** | **403 → 679 (+276; +224 to +335)** | **534 → 859 (+325; +263 to +389)** |
| 40% of p85 (17 km/h) | **277 → 1,206 (+929; +792 to +1,060)** | **403 → 1,515 (+1,112; +953 to +1,269)** | **534 → 1,779 (+1,245; +1,060 to +1,426)** |

Stated by the run: model-based first-order estimate, not an observed effect. cap 80% of p85: change in top cell -44% to -40% (consistent in sign, CI excludes zero at every footprint scale); cap 60% of p85: change in top cell -86% to -78% (consistent in sign, CI excludes zero at every footprint scale); cap 40% of p85: change in top cell -96% to -93% (consistent in sign, CI excludes zero at every footprint scale).

### NDA_2

Top cell x 105–110 m, y 25–30 m. p85 speed 44.9 km/h from 4,857 position samples. 2,026 tracks re-simulated. Subset check: 43 events in the cell against 43 in the full run (match).

Top cell, serious + moderate two-wheeler events, observed → modelled (change; 95% CI):

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (36 km/h) | 38 → 37 (−1; −8 to +7) | 43 → 39 (−4; −11 to +4) | 48 → 43 (−5; −16 to +4) |
| 60% of p85 (27 km/h) | 38 → 40 (+2; −8 to +13) | 43 → 46 (+3; −6 to +13) | 48 → 51 (+3; −7 to +14) |
| 40% of p85 (18 km/h) | 38 → 46 (+8; −4 to +20) | 43 → 47 (+4; −6 to +14) | 48 → 56 (+8; −3 to +19) |

Whole zone (the cell padded by 10 m), same events:

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (36 km/h) | **196 → 222 (+26; +14 to +38)** | **249 → 276 (+27; +13 to +45)** | **303 → 360 (+57; +39 to +79)** |
| 60% of p85 (27 km/h) | **196 → 326 (+130; +103 to +159)** | **249 → 432 (+183; +147 to +219)** | **303 → 525 (+222; +185 to +262)** |
| 40% of p85 (18 km/h) | **196 → 604 (+408; +347 to +478)** | **249 → 714 (+465; +402 to +540)** | **303 → 881 (+578; +492 to +668)** |

Stated by the run: model-based first-order estimate, not an observed effect. cap 80% of p85: change in top cell -10% to -3% (CI excludes zero at 0 of 3 footprint scales); cap 60% of p85: change in top cell +5% to +7% (CI excludes zero at 0 of 3 footprint scales); cap 40% of p85: change in top cell +9% to +21% (CI excludes zero at 0 of 3 footprint scales).

### NDA_1

Top cell x 125–130 m, y 50–55 m. p85 speed 39.3 km/h from 3,553 position samples. 2,294 tracks re-simulated. Subset check: 53 events in the cell against 53 in the full run (match).

Top cell, serious + moderate two-wheeler events, observed → modelled (change; 95% CI):

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (31 km/h) | 44 → 41 (−3; −10 to +4) | 53 → 51 (−2; −12 to +8) | 65 → 62 (−3; −15 to +7) |
| 60% of p85 (24 km/h) | 44 → 36 (−8; −20 to +2) | 53 → 48 (−5; −17 to +7) | 65 → 58 (−7; −22 to +7) |
| 40% of p85 (16 km/h) | **44 → 25 (−19; −33 to −4)** | **53 → 32 (−21; −36 to −5)** | **65 → 42 (−23; −40 to −7)** |

Whole zone (the cell padded by 10 m), same events:

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (31 km/h) | **224 → 284 (+60; +42 to +80)** | **266 → 344 (+78; +55 to +103)** | **333 → 424 (+91; +69 to +114)** |
| 60% of p85 (24 km/h) | **224 → 385 (+161; +123 to +198)** | **266 → 474 (+208; +164 to +249)** | **333 → 576 (+243; +197 to +296)** |
| 40% of p85 (16 km/h) | **224 → 566 (+342; +283 to +403)** | **266 → 695 (+429; +365 to +499)** | **333 → 841 (+508; +440 to +584)** |

Stated by the run: model-based first-order estimate, not an observed effect. cap 80% of p85: change in top cell -7% to -4% (CI excludes zero at 0 of 3 footprint scales); cap 60% of p85: change in top cell -18% to -9% (CI excludes zero at 0 of 3 footprint scales); cap 40% of p85: change in top cell -43% to -35% (consistent in sign, CI excludes zero at every footprint scale).

### DEL5

Top cell x 185–190 m, y 5–10 m. p85 speed 43.7 km/h from 5,848 position samples. 2,442 tracks re-simulated. Subset check: 72 events in the cell against 72 in the full run (match).

Top cell, serious + moderate two-wheeler events, observed → modelled (change; 95% CI):

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (35 km/h) | **61 → 42 (−19; −30 to −9)** | **72 → 56 (−16; −27 to −6)** | **96 → 76 (−20; −34 to −6)** |
| 60% of p85 (26 km/h) | **61 → 24 (−37; −55 to −23)** | **72 → 29 (−43; −61 to −29)** | **96 → 29 (−67; −85 to −51)** |
| 40% of p85 (17 km/h) | **61 → 9 (−52; −71 to −35)** | **72 → 11 (−61; −80 to −43)** | **96 → 12 (−84; −104 to −64)** |

Whole zone (the cell padded by 10 m), same events:

| cap | footprint ×0.8 | footprint ×1.0 | footprint ×1.2 |
|---|---|---|---|
| 80% of p85 (35 km/h) | 223 → 233 (+10; −16 to +33) | **294 → 329 (+35; +8 to +62)** | 388 → 413 (+25; −7 to +57) |
| 60% of p85 (26 km/h) | **223 → 465 (+242; +194 to +289)** | **294 → 605 (+311; +261 to +362)** | **388 → 735 (+347; +297 to +405)** |
| 40% of p85 (17 km/h) | **223 → 996 (+773; +679 to +878)** | **294 → 1,198 (+904; +792 to +1,028)** | **388 → 1,363 (+975; +853 to +1,106)** |

Stated by the run: model-based first-order estimate, not an observed effect. cap 80% of p85: change in top cell -31% to -21% (consistent in sign, CI excludes zero at every footprint scale); cap 60% of p85: change in top cell -70% to -60% (consistent in sign, CI excludes zero at every footprint scale); cap 40% of p85: change in top cell -88% to -85% (consistent in sign, CI excludes zero at every footprint scale).

## Limitations

- First-order model: no behavioural response, no change in route or mode, no queueing, no change in volumes.
- One cell and one zone per site, chosen because they ranked first. The ranking itself is only separable from the others at some
  sites (see `docs/VALIDATION.md`); a different top cell would give different numbers.
- The cap is defined from the observed speeds in the same cell, which sets how strong each cap is at each site.
- The intervals cover time-block sampling only.
- Detection thresholds and box size are modelling choices; the three footprint scales show the sensitivity to the second.
- The counts are conflict events from a surrogate-safety detector, not crashes. The link between the two is not established by this work.
- The recommendation for any road measure is still a recommendation, not something this model proves.
