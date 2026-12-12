# Design notes: dashboard and deck

Follows `DESIGN_UI.md` and `DECK_DESIGN.md`. This file records the choices those two leave open.

## Story

One sentence a judge should keep: **"We can rank where two-wheeler conflicts concentrate before any
crash is recorded, and we show how far that ranking can be trusted."** Every page answers either
"where?" or "how far can you trust it?".

## Decisions

| Decision | Reason |
|---|---|
| Site ranking on a **log scale** with every CI and a tie bracket | One site is far above the rest; a linear axis hides the tie among the other four. Same choice as `docs/figures/site_ranking.png`. |
| Data is pre-built into small files (`scripts/build-data.mjs`) | The largest conflicts file is about 40 MB. The browser never sees it. |
| Table holds the **2,000 most severe two-wheeler events** per site, in 4 pages | Enough to explore; totals shown beside it come from all events. Clean-footprint events are listed before overlap-flagged ones, so replay does not open on a box artefact. |
| Replay clips are cut from the 2 Hz tracks, one file per table page | A clip downloads only when its page is used. |
| Live replay readout is labelled **estimate**; engine values sit beside it | Replay positions are 2 Hz, the engine used 10 Hz smoothed ones. The two must not be confused. |
| No chart or state library; hand-written SVG, canvas and virtual table | The chart set is small and each needs its own honesty marks (ties, thresholds, scale notes). |
| Severity ramp: light `#C99882 #D44A1E #7A2208`, dark `#8C5A48 #E8572A #FFC2A8` | Both pass an ordinal-ramp check (monotone lightness, single hue). Severity is also written as text. |
| DEL2 notice is **data-driven** | Shown on any site where more than 30% of serious+moderate events have overlapping boxes. |
| Tie groups are computed from `adjacent_overlapping_pairs` | No site name or rank is typed into the code. |
| No count-up animation on numbers | A number that is briefly wrong is a poor trade for decoration. |

## Alternatives rejected

1. **Map-first landing page** (full-bleed hotspot map). Looks impressive, but local metric
   coordinates have no basemap, and it opens on the least certain layer (exact cell positions)
   instead of the ranking and its trust level.
2. **KPI-card dashboard** (big event counts per site). Absolute counts are the one thing that is not
   stable across assumptions, so it would headline the weakest numbers.
3. **A server with a query API** for all events. Allows any filter over every event, but adds hosting,
   cold starts and a failure mode during judging. A static site with a stated top-N is enough.

## Measured quality

See `docs/DASHBOARD.md` for Lighthouse numbers and bundle size.

## Token changes from DESIGN_UI.md

The contrast script found two pairs under their floor on `--surface` in the light theme:

- `--accent-text` `#B8421A` was 4.48:1 (needs 4.5), now `#B5401A`.
- `--accent` `#E8572A` was 2.95:1 (needs 3). The token is unchanged; brand orange is not used as a
  mark on `--surface` (the replay canvas draws on `--bg`), so the script checks it on `--bg` only.
