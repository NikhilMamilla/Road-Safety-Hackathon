# Sample data for the API and dashboard (real data, labelled)

**Derived from NDA_1, CC BY 4.0, Ali et al.** (Ali, Rao, Bhaskar, Chatterjee; Zenodo; paper arXiv:2512.11898).

- `NDA_1_first120s.csv`: the first 120 s of `NDA_1.csv`, rows copied unchanged
  (14,747 of 320,860 rows, every row with `Time [s] <= 120`). Nothing is synthetic or edited.
- `results/`: the full JSON contract produced from that excerpt by
  `python -m nearmiss.pipeline --sample --with-robustness`, written as site `NDA_1_sample`.
  The format is described in `docs/SCHEMA.md` and `docs/schema/*.schema.json`.

Two minutes of video is enough to build against, but its rates, rankings and confidence intervals mean
nothing. Do not quote them. `run_log.json` (timings) is not part of the contract.
