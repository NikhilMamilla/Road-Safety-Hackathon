# Limitations

These limits apply to every number the engine produces. The dashboard should link to this page.

1. **Not validated against crashes.** Every measure is a surrogate. No crash or injury records were
   linked, so we do not know how many detected conflicts correspond to real crash risk. The manual
   label sheet (VALIDATION.md) measures only whether events look like genuine conflicts to a person.
   That gives precision, not recall, and not crash prediction.
2. **Vehicle boxes are class defaults, not measurements.** NDA, DEL2 and DEL3 carry size columns, but
   they hold one constant per class. DEL4 and DEL5 have no size columns, so the config defaults are
   used. Fitting the boxes to those columns would be circular. Gaps, TTC and lateral clearance are
   measured between these boxes. Serious counts change by a factor of about 2-4 for ±20% box size
   (METRICS.md §6). **Absolute counts are therefore never a headline;** comparisons and rankings under
   identical assumptions are. In packed queues the default boxes overlap: the gap and TTC are then 0, and
   the event counts as serious. This makes up 38% of DEL2's serious+moderate two-wheeler events, against
   4-25% at the other sites. DEL2 stays rank 1 without these events (VALIDATION.md, footprint-overlap
   check), but its magnitude is inflated.
3. **Short, single recordings.** Each site is one recording of 41-67 minutes: NDA about 41 min, DEL2/DEL3
   about 63 min, DEL4/DEL5 about 67 min. The time of day is unknown and there are no repeat days, so no
   peak/off-peak or day-to-day variation is captured. Bootstrap intervals describe only the sampling
   noise within one recording. DEL2/DEL3 and DEL4/DEL5 may be simultaneous parts of one recording
   (DATA.md), so they may not be independent sites.
4. **Midblock sites in Delhi/NCR only.** There are no intersections, no signals, no rural roads and no
   other cities. Conflict types that are typical of junctions (left/right-turn conflicts) are absent or
   rare. DEL5 is one-direction traffic.
5. **Few pedestrians and cyclists.** The sites have 0-80 pedestrian tracks and 0-39 bicycle tracks, so
   vulnerable-road-user results rest on very few events.
6. **Constant-velocity TTC.** TTC extrapolates the current velocities in a straight line for up to 6 s.
   It ignores braking, swerving and anticipation, which are normal in weaving traffic. PET does not
   extrapolate, but it needs paths that cross.
7. **Uncalibrated thresholds.** These are literature-style or analyst choices, not calibrated to Indian
   mixed traffic:
   - TTC 1.5 / 3 s and PET 1 / 2 s.
   - DRAC 3.35 m/s².
   - Close pass 0.5 m and 1.0 m.
   - The hotspot severity weights 3 / 2 / 1.
   - The rule thresholds in interventions.yaml.
   - The stability rule (tau ≥ 0.6, top-10 overlap ≥ 0.7).

   Changing them changes the counts. The sensitivity suite shows how much.
8. **Tracking artefacts.** Undetected ID switches, short tracks and stationary vehicles produce false
   conflicts. They are flagged (`quality_flags`) but not removed. The failure-case gallery shows
   examples.
9. **Heading from motion.** On DEL4 and DEL5, heading is derived from motion, and it is held while a
   vehicle is stationary.
10. **Interventions are recommendations, not model-proven.** The rule table maps patterns to candidate
    measures for a site visit. No measure's effect is estimated. The counterfactual module is a
    first-order speed-cap model in which other road users do not react.
11. **Exposure is crude.** "Per 1,000 two-wheelers" counts track ids. An ID switch inflates the count,
    and the denominator ignores how long each rider was exposed or how dense the traffic was.
12. **Event placement.** An event is placed at the midpoint of the two vehicle centres at the reference
    time, on a 5 m grid. Hotspots smaller than a cell, or events split across a cell border, blur.
