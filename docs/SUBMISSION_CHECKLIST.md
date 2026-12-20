# Submission checklist

Registration and submission go through Unstop (https://unstop.com/o/tUegs73). The requirements come from the official page
(https://coers.iitm.ac.in/road-safety-hackathon-2027/); re-check it before submitting. Team: **Team Abhyudaya**, four members
(Nikhil Mamilla, Yagna Sri Hasa Telu, Sesha Sai Sathwik Poduri, Mukundh Dubasi), all shown as verified on Unstop. The detailed
check against each requirement, with evidence, is in [SUBMISSION_AUDIT.md](SUBMISSION_AUDIT.md).

Status: **done** · **partial** (works, something small is left) · **todo** · **hand** (a person must do it; not doable from the repo).

## Idea form

| Item | Status | Link or what is left |
|---|---|---|
| Theme, problem (3 sentences), road users and place, solution | done | [IDEA_SUBMISSION.md](IDEA_SUBMISSION.md), copy-paste section |
| Novelty | done | SSAM, Hayward (1972) and Allen, Shin and Cooper (1978) cited; bibliographic details checked against TRID records. |
| Road safety impact and how it is measured | done | Same file. No crash-reduction claim. |
| Evidence | done | [VALIDATION.md](VALIDATION.md), [COUNTERFACTUAL.md](COUNTERFACTUAL.md). |
| Feasibility, rough cost, pilot path | partial | Written with "to be confirmed" for the agency and pilot site and "not estimated" for drone, extraction and budget. The team can add real figures if it has them. |
| Pasted into the live form, limits checked | hand | The page gives no word limits; check the form. |

## Repository

| Item | Status | Link |
|---|---|---|
| One repo with code, config, sample data, scripts | done | [README.md](../README.md), `src/`, `api/`, `data/sample/`, `scripts/` |
| README, 8 required sections | done | [README.md](../README.md) |
| Results with failure cases | done | README "Results" and "Where it fails"; [LIMITATIONS.md](LIMITATIONS.md); [failure_cases/](failure_cases/) |
| Fresh clone runs from the README in under 15 minutes | done | About 8.5 minutes measured; [SUBMISSION_AUDIT.md](SUBMISSION_AUDIT.md) |
| Tests and lint | done | CI runs on every push to `main` and is green. |
| Demo and pitch links in README | partial | Deck, script and the live dashboard are linked. The video link is PLACEHOLDER until the video is uploaded. |
| Team (who built what) | done | README "Team". |
| Code licence | done | [LICENSE](../LICENSE) (MIT, Nikhil Mamilla) |
| Dataset credit (CC BY 4.0, Ali, Rao, Bhaskar, Chatterjee, arXiv 2512.11898) | done | README, [DATA.md](DATA.md), `ATTRIBUTION.txt` in the release |
| Third-party licences | done | [THIRD_PARTY.md](THIRD_PARTY.md); pins in `constraints.txt` |

## Components

| Item | Status | Link |
|---|---|---|
| Engine, contract JSON, sample data | done | [SCHEMA.md](SCHEMA.md), `data/sample/results/` |
| Six-site results release (schema 1.1.0) | done | https://github.com/NikhilMamilla/Road-Safety-Hackathon/releases/tag/results-v2 |
| Counterfactual on each top hotspot | done | [COUNTERFACTUAL.md](COUNTERFACTUAL.md) |
| Two-wheeler width sweep | done | [VALIDATION.md](VALIDATION.md) |
| API | done | [API.md](API.md); starts and answers on its endpoints; 37 tests |
| Video-to-trajectory | done | [VIDEO_PIPELINE.md](VIDEO_PIPELINE.md), [VIDEO_EVALUATION.md](VIDEO_EVALUATION.md) |
| Dashboard builds | done | `dashboard/`, [DASHBOARD.md](DASHBOARD.md) |
| Dashboard on Vercel | done | https://nearmiss-dashboard.vercel.app (deployed 20 Dec from the built `dashboard/dist` with the `results-v2` data; all pages load, no console errors). |
| Manual labels, model-assisted first pass (A) | done | `data/labels/labels_A.csv`; not ground truth |
| Manual labels, human labeller (B) and kappa | hand | `python scripts/label_tool.py --labeller B`, then `python scripts/score_labels.py data/labels/labels_A.csv data/labels/labels_B.csv` |

## Demo video (2 minutes at most)

| Item | Status | Link |
|---|---|---|
| Script and shot list | done | [demo/SCRIPT.md](demo/SCRIPT.md), [demo/SHOTLIST.md](demo/SHOTLIST.md), [demo/RECORDING.md](demo/RECORDING.md) |
| Video recorded and uploaded | hand | Not recorded yet. Treat it as required. |

## Pitch deck (10 slides at most)

| Item | Status | Link |
|---|---|---|
| 10 slides, no hidden slide, no PLACEHOLDER text | done | [pitch/deck.pptx](pitch/deck.pptx); every number listed in [pitch/NUMBERS.md](pitch/NUMBERS.md) |

## Remaining work, split by person

Everything that is left, divided about equally (a few hours each). Dates are for the team to set.

| Person | Task | Effort |
|---|---|---|
| Nikhil | Read and confirm the idea form (agency and pilot site are "to be confirmed"; put real ones in if known); final read of README, form and deck | 1 h |
| Sathwik | Give a drone and extraction cost if known (otherwise it stays "not estimated"); run the README quick start once more on a clean machine | 2 h |
| Mukundh | Label the 50 events as labeller B without opening `labels_A.csv`; then run `score_labels.py` and add kappa to VALIDATION.md; check the deck in PowerPoint | 3 h |
| Hasa | Record the 2-minute video from [demo/HASA_SCRIPT.md](demo/HASA_SCRIPT.md), upload it, send the link; paste the idea form into Unstop and submit | 3.5 h |
