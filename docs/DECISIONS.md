# Decisions

Each entry gives the choice, the reason, and what it costs.

## 2026-12-11: new analysis parameters are module constants, not config

**Choice.** The two-wheeler width factors and the counterfactual settings are constants in their modules,
not keys in `config/default.yaml`:
- the cap fractions and footprint scales;
- zone padding and the subset radius.

**Reason.** The sensitivity cache is keyed on a hash of the whole config. Adding a key would invalidate
about 65 MB of cached variants across the six sites. Re-running them costs hours.

**Cost.**
- These settings are not overridable from the CLI.
- The cache key is fragile: any config change re-runs everything.

## 2026-12-11: counterfactual definition

| Setting | Value |
|---|---|
| Cell | Rank 1 of each site's hotspot table. |
| Speed sample | The 85th-percentile speed of all vehicle positions in that cell, all classes. |
| Caps | 0.8, 0.6 and 0.4 × that p85. Every vehicle's speed is capped while it is inside the cell padded by 10 m. |
| Re-run scope | Detection re-runs only on tracks within 30 m of that zone. A `subset_check` compares the subset's in-cell count with the full run's. |
| Footprint scales | 0.8, 1.0 and 1.2. |
| Interval | Paired 60 s block bootstrap, 500 resamples. |

**Reason.**
- A fraction of the observed p85 adapts to each site's speeds.
- The subset keeps DEL2 tractable.
- The check proves the subset loses no in-cell events.

**Cost.**
- The model is first-order. It has no driver reaction, and upstream platoons are unchanged.
- It is a model-based estimate, not an observed effect.

## 2026-12-11: schema 1.1.0 is additive

**Choice.** Every schema accepts `schema_version` "1.0.0" or "1.1.0". The counterfactual fields are
optional additions.

**Reason.** The dashboard and API keep reading 1.0.0 files unchanged.

## 2026-12-11: model-assisted labels are disclosed by name

**Choice.** `labels_A.csv` is labelled "model-assisted". This is an exception to the rule of not
mentioning tools in docs, made at the project lead's request.

**Reason.** Precision computed from those labels would otherwise read as independent human ground truth.

## 2026-12-11: CI runs on pull requests and on demand only

The workflow has no push trigger, so `main` is checked with a manual `workflow_dispatch` run. Dependency
versions are pinned in `constraints.txt`, which CI, the Docker image, the Makefile and the README use.

## 2026-12-12: the dashboard PR was merged into main by the project lead

**Choice.** PR #1 (dashboard, demo plan, pitch deck) was merged into `main` with a merge commit, so the
author's commits stay under their own name. `feat/validation-idea` then merged `main` in. The branch itself
is not merged into `main`.

**Reason.** The project lead asked for it. TEAM_BRIEF says never to push to `main`; this was an explicit
exception for this one merge. The PR's own checks and a local test and build passed first.

## 2026-12-12: deck placeholders removed, not filled

**Choice.** The enforcement-camera comparison column on slide 3 was removed, and the two PLACEHOLDER lines on
slide 9 now say what is true ("not yet studied", "no cost estimate yet"). The footer names the event and theme.

**Reason.** No verified source exists for camera accuracy or cost, and a comparison column we cannot support
is worse than none. The deck should show no PLACEHOLDER text.

## 2026-12-12: the release manifest, not HEAD, names the commit

**Choice.** The release attribution text takes the commit from `manifest.json` inside the release.

**Reason.** The results-v1 release notes cited a different commit from its manifest. A reader who wants to
reproduce the results should find one commit id in both places.
