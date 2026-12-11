# Demo narration (2:00 hard limit, target 1:55)

Plain speech, about 140 words a minute. Say the numbers slowly. If a take runs long, cut the
sentences marked *(cut first)*. Screen directions are in `SHOTLIST.md`.

## Problem (0:00 – 0:20)

| Time | Narration |
|---|---|
| 0:00 | In India, one lakh seventy-seven thousand people died in road crashes in 2024. |
| 0:07 | Forty-six percent of them were on two-wheelers. |
| 0:12 | Crash records tell us where people already died. We look for the near misses, before that. |

## Product working (0:20 – 1:30)

| Time | Narration |
|---|---|
| 0:20 | Our engine takes vehicle paths from drone video. This one command runs it on a sample in our repository. |
| 0:29 | It measures how close road users come: time to collision, time between crossings, braking needed, and side clearance. These are established measures. |
| 0:40 | Here are six recordings from Delhi and Noida. Two sites stand apart. The other four are tied, and we show them as tied. |
| 0:52 | Open one site. The map shows where conflicts concentrate. We read the top three, not an exact order. |
| 1:02 | Pick a conflict and replay it. Two riders, side by side. Time to collision: half a second. |
| 1:14 | The vehicle boxes are standard sizes for each class, not measurements. So treat single events with care. *(cut first)* |
| 1:21 | We changed box size, smoothing, noise and thresholds. The hotspot ranking held in fifty-nine of sixty tests. The raw counts did not. |

## Impact, feasibility, next steps (1:30 – 1:55)

| Time | Narration |
|---|---|
| 1:30 | A road agency can use this to choose which location to inspect first, without waiting for a crash history. |
| 1:38 | The suggested measures are recommendations. We have not shown that they reduce crashes. |
| 1:45 | Next: label events by hand to check the detector, pilot with one new drone flight, and feed it from fixed cameras. |
| 1:52 | Rank the places, test the ranking, and go look. |

## Claims check (do not improvise beyond this)

| Said | Source |
|---|---|
| 1,77,175 deaths; 46.2% two-wheeler occupants | MoRTH, Road Accidents in India 2024 |
| Two apart, four tied | `results/sites.json` → `site_ranking` |
| Two riders, side by side, TTC 0.50 s, at 7:26 | DEL3 `conflicts.json`, the event the replay opens on |
| 59 of 60 | DEL2…NDA_2 `sensitivity.json` → `variants[].ranking_stable` |

Never say: "predicts crashes", "reduces accidents", "accurate to", any event count as a headline, or
that DEL2 has a real number of conflicts.
