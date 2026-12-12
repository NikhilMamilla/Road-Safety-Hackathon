# Change requests (from the dashboard)

None of these change the schema. They are about what the release contains.

## 1. Include a counterfactual run in the results release

- **What:** run `python -m nearmiss.counterfactual` for at least one site and add
  `results/<site>/counterfactual.json` to the next release zip.
- **Why:** neither the release nor the sample has one, so the Counterfactual page can only show an
  empty state. The page already renders the file if it exists.
- **Schema:** unchanged (`docs/schema/counterfactual.schema.json`).
- **Needs a decision:** which site, zone and speed cap. The dashboard does not choose them.

## 2. Align the release commit id

- **What:** the release notes say the results were produced at commit `4485c5c`;
  `results/manifest.json` inside the zip says `d3debd6`.
- **Why:** judges may check reproducibility. Either note or regenerate.
- **Schema:** unchanged.

## 3. Optional: replay-ready fields

- **What:** per-event heading and 10 Hz positions for the top events.
- **Why:** replay uses 2 Hz `tracks.json`, so heading and the live values are browser estimates.
- **Proposed (only if wanted):** new file `replay.json`:
  `{conflict_id: {"a": [[t, x, y, speed_kmh, heading_rad]], "b": [...]}}`.
