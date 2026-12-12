# Change requests (from the dashboard)

None of these change the schema. They are about what the release contains.

Requests 1 (a counterfactual run in the release) and 2 (the release commit id) were met by `results-v2`, whose notes and manifest
name the same commit.

## 1. Optional: replay-ready fields

- **What:** per-event heading and 10 Hz positions for the top events.
- **Why:** replay uses 2 Hz `tracks.json`, so heading and the live values are browser estimates.
- **Proposed (only if wanted):** new file `replay.json`:
  `{conflict_id: {"a": [[t, x, y, speed_kmh, heading_rad]], "b": [...]}}`.
