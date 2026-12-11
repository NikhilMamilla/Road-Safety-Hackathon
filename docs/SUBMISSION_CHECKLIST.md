# Submission checklist

Deadline: **20 Dec 2026**. Registration and submission go through Unstop (https://unstop.com/o/tUegs73).
The requirements are taken from the official page (https://coers.iitm.ac.in/road-safety-hackathon-2027/).
Re-check that page before submitting.

Status key: **done** · **partial** · **todo** · **?** (unclear on the official page)

## 1. Registration

| Item | Status | Notes |
|---|---|---|
| Team registered on Unstop (1–4 members) | **?** | Confirm that all three members appear on the Unstop team. |

## 2. Idea submission (form)

| Field | Status | Where |
|---|---|---|
| Theme | done | [IDEA_SUBMISSION.md](IDEA_SUBMISSION.md) |
| Problem definition (2–3 sentences) | done | same |
| Road users and place | done | same |
| Proposed solution | done | same |
| Novelty | partial | SSAM is cited. The Hayward (TTC) and Allen (PET) citations are PLACEHOLDER. |
| Road safety impact (target outcome, how measured) | done | same |
| Evidence | done | The MoRTH 2024 figures were checked against the report PDF; our numbers come from VALIDATION.md. |
| Feasibility (who deploys, rough cost) | partial | No deploying agency named yet. Drone and extraction costs are PLACEHOLDER. |
| Pilot path, limitations | partial | The pilot sites and budget are PLACEHOLDER. |
| Pasted into the live form, word limits checked | todo | The page gives no limits, so check the form. |

## 3. Repository README (8 required sections)

| Required section | Status | Notes |
|---|---|---|
| Theme and problem | partial | Line 3 names the theme. The problem statement is missing; take it from IDEA_SUBMISSION.md. |
| Solution overview | partial | Intro bullets only; no section yet. |
| How it works | partial | Covered in Documentation, Modules and ARCHITECTURE.md. Needs a section. |
| Setup and run | done | "Quick start", "Install", "Get data". |
| Data or components | done | "Get data", "Data credit", docs/DATA.md. |
| Results (tests, conditions, numbers, where it fails) | done | "Results on the six sites", "Test", "Honest limits". |
| Demo and pitch links | todo | Waits on the video and deck. |
| Team (who built what) | todo | Kumar: engine. Sathwik: API, video-to-trajectory. Mukundh: dashboard, video, deck. |

## 4. Demo video

| Item | Status | Notes |
|---|---|---|
| At most 2 min: problem 20 s, demo 70 s, impact 30 s | todo | Owner: Mukundh. |
| Everything shown runs from the repository | todo | The rules require this. Record from a fresh clone. |
| Required or optional? | **?** | The page says "Optional, and it earns marks", but FAQ 9 says "must submit". Treat it as required: it is worth 10 points. |

## 5. Pitch deck

| Item | Status | Notes |
|---|---|---|
| At most 10 slides on the 8 required topics | todo | Topics: Novelty, Solution, Current stage, Impact, Feasibility and adoption, Scalability, Team, Roadmap. Owner: Mukundh. |

## 6. Proof of concept and credits

| Item | Status | Notes |
|---|---|---|
| Engine, contract JSON, sample data | done | Committed. CI runs the tests. |
| Six-site results release | done | `results-v1` is published. `results-v2` follows once the counterfactual run finishes (schema 1.1.0). |
| Counterfactual on each site's top hotspot | todo | See [COUNTERFACTUAL.md](COUNTERFACTUAL.md). |
| Two-wheeler width sweep | done | [VALIDATION.md](VALIDATION.md) |
| Manual labels: model-assisted first pass (A) | done | `data/labels/labels_A.csv`. Not ground truth. |
| Manual labels: human labeller (B) | todo | `python scripts/label_tool.py --labeller B`. Then run `scripts/score_labels.py`. |
| API (Sathwik) | ? | Not in this repository; check its status. |
| Dashboard (Mukundh) | ? | Not in this repository; check its status. |
| Code licence | done | `LICENSE` (MIT). |
| Data credit (CC BY 4.0, Ali, Rao, Bhaskar, Chatterjee, arXiv 2512.11898) | done | README "Data credit", docs/DATA.md, ATTRIBUTION.txt in the release zip. |
| Library licences | partial | Runtime dependencies are listed in pyproject. Add the licence list to docs/THIRD_PARTY.md. |
| Failures reported honestly | done | docs/LIMITATIONS.md, VALIDATION.md, failure-case gallery. |
