# Numbers on the slides

Written by `build_deck.py` on 2026-12-12. Results generated 2026-12-11.

| Number | Value | Source file → path | Date |
|---|---|---|---|
| Stable tests | 59 of 60 | results/<site>/sensitivity.json → variants[].ranking_stable | 2026-12-11 |
| Kendall τ range | 0.70–0.99 | results/<site>/sensitivity.json → variants[].kendall_tau | 2026-12-11 |
| Serious-count range vs baseline | 0.42× to 2.96× | results/<site>/sensitivity.json → variants[].n_serious | 2026-12-11 |
| Split-half Spearman range | 0.68–0.95 | results/<site>/reliability.json → split_half.spearman_mean | 2026-12-11 |
| DEL2 serious+moderate from overlapping boxes | 38% | results/DEL2/conflicts.json → quality_flags (two-wheeler events) | 2026-12-11 |
| Recordings | 6 | results/sites.json → sites[] | 2026-12-11 |
| Recording length range | 41–67 min | results/sites.json → duration_s | 2026-12-11 |
| Two-wheeler tracks | 9,942 | results/sites.json → n_two_wheelers (sum) | 2026-12-11 |
| Two-wheeler share of deaths | 46.2% | MoRTH, Road Accidents in India 2024, Highlights, PDF pages 28–29 | MoRTH 2024 |
| Deaths | 1,77,175 | MoRTH, Road Accidents in India 2024, Highlights, PDF pages 28–29 | MoRTH 2024 |
| Crashes | 4,87,707 | MoRTH, Road Accidents in India 2024, Highlights, PDF pages 28–29 | MoRTH 2024 |
| Deaths per day | about 485 | MoRTH, Road Accidents in India 2024, §1.3, PDF page 34 | MoRTH 2024 |
| Pedestrian share of deaths | 20.6% | MoRTH, Road Accidents in India 2024, Highlights, PDF pages 28–29 | MoRTH 2024 |
| Rural share of crashes | 62.4% | MoRTH, Road Accidents in India 2024, §7.2, PDF page 138 | MoRTH 2024 |
| Rural share of deaths | 70.8% | MoRTH, Road Accidents in India 2024, Highlights, PDF page 30; also §7.2, PDF page 138 | MoRTH 2024 |
| Conflict detection run time, DEL5 | 72 s | docs/METRICS.md §2 (8-core laptop, 6.3 GB RAM) | 2026-12-11 |
| Peak memory, DEL5 | 393 MB | docs/METRICS.md §2 | 2026-12-11 |
| DEL5 video processed in that run | 1.11 h | docs/METRICS.md §5 | 2026-12-11 |
| Dashboard JavaScript, gzipped | 89 kB | docs/DASHBOARD.md (vite build output) | 2026-12-11 |
| DEL2 score (95% CI) | 8,782 (7,299–10,325) | results/sites.json → DEL2.risk_score, risk_score_ci95 | 2026-12-11 |
| DEL3 score (95% CI) | 1,614 (1,493–1,739) | results/sites.json → DEL3.risk_score, risk_score_ci95 | 2026-12-11 |
| DEL4 score (95% CI) | 1,193 (1,056–1,361) | results/sites.json → DEL4.risk_score, risk_score_ci95 | 2026-12-11 |
| NDA_2 score (95% CI) | 1,183 (998–1,391) | results/sites.json → NDA_2.risk_score, risk_score_ci95 | 2026-12-11 |
| NDA_1 score (95% CI) | 938 (811–1,077) | results/sites.json → NDA_1.risk_score, risk_score_ci95 | 2026-12-11 |
| DEL5 score (95% CI) | 897 (785–1,012) | results/sites.json → DEL5.risk_score, risk_score_ci95 | 2026-12-11 |

The MoRTH figures were checked against MoRTH, Road Accidents in India 2024; the page for each figure is in the source column.
Method constants on the slides (5 m cells, 0.1 s grid, 0.10 m noise) are from docs/METHODS.md.
