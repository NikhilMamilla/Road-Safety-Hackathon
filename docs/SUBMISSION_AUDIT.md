# Submission audit

Audit of the repository against the hackathon's required items, run on 14 December 2026 against `main`. Nothing was changed to
make an item pass. **PASS** = met and checked, evidence given. **GAP** = missing or weak, and fixable inside the repository.
**BLOCKED** = needs a person, an account or a decision outside the repository.
Deadline: 20 December 2026.

## Summary

**34 PASS, 8 GAP, 4 BLOCKED** across 46 items in sections a to h and the deck slides.

The top gaps and blockers, in the order they matter:

1. Demo video not recorded (c4, BLOCKED).
2. Dashboard not deployed, so the README has no hosted link (e2, e3, BLOCKED).
3. Labeller B has not labelled the 50 events, so there is no kappa (h1, BLOCKED).
4. Idea-form feasibility and cost are PLACEHOLDER, and the Hayward and Allen citations are unverified (a5, a8).
5. Deck slide 11 is hidden but present, and the two teammates' full names are missing (d, b5).

## a. Idea form (`docs/IDEA_SUBMISSION.md`)

The file follows the official form's fields, so each answer can be pasted. The page gives no word limits; check the live Unstop form.

| # | Item | Status | Evidence and what is missing |
|---|---|---|---|
| a1 | Theme (2, two-wheeler riders) | PASS | `docs/IDEA_SUBMISSION.md`, "Theme". |
| a2 | Problem in 2-3 sentences | GAP | "Problem definition" is 4 sentences. Trim to 3 before pasting. |
| a3 | Road users and place | PASS | "Road users and place": two-wheeler riders; midblock sites in Delhi and Noida. |
| a4 | Proposed solution | PASS | "Proposed solution". |
| a5 | Novelty | GAP | Claims only the open, reproducible two-wheeler-aware pipeline, and cites SSAM (FHWA-HRT-08-051, FHWA-RD-03-050). The Hayward (TTC) and Allen (PET) citations are still PLACEHOLDER (line 75). |
| a6 | Safety impact and how it is measured | PASS | "Road safety impact": conflict rate per 1,000 two-wheelers before and after, crash comparison later; states no crash-reduction claim. |
| a7 | Evidence | PASS | "Evidence": six-site results, ranking stability, width sweep, counterfactual, labelling. All numbers trace to `results/` (see g). |
| a8 | Feasibility and rough cost | GAP | No agency named (line 136); drone, camera and extraction costs are PLACEHOLDER (lines 143, 145). Pilot sites (line 152) and timeline/budget (line 159) are PLACEHOLDER. These need facts only the team has. |

## b. Proof of concept

| # | Item | Status | Evidence |
|---|---|---|---|
| b1 | One repo with code, config, sample data, scripts | PASS | `src/`, `api/`, `config/`, `data/sample/` (1.4 MB excerpt), `scripts/`, `dashboard/`. No file over 5 MB in git. |
| b2 | README has the eight required sections | PASS | README has exactly 8 `##` sections (problem, overview, how it works, setup and run, data, results, demo and pitch, team). |
| b3 | README results include failure cases | PASS | README "Results" and "Where it fails"; `docs/failure_cases/`, `docs/video_failure_cases/`. |
| b4 | README demo and pitch links | GAP | Deck and script are linked. Hosted dashboard link (README line 254) and demo video (line 255) are PLACEHOLDER. |
| b5 | README team roles | GAP | Roles are listed. Full names of Sathwik and Mukundh are PLACEHOLDER (lines 260, 261). |
| b6 | A fresh clone runs from the README in under 15 minutes | PASS | See "Fresh clone test" below: the README quick start took about 8.5 minutes in total, from clone to a green test run (table below). |

### Fresh clone test

A new clone of `main` from GitHub on Windows, Python 3.11.9, the README's quick start (engine only, the `[dev,io,plots]` extras). Wall time per step:

| Step | Command | Time |
|---|---|---|
| Clone | `git clone https://github.com/NikhilMamilla/Road-Safety-Hackathon.git` | 12 s |
| Venv | `py -3.11 -m venv .venv` | 29 s |
| Install | `pip install -c constraints.txt -e ".[dev,io,plots]"` | 235 s |
| Sample run | `python -m nearmiss.pipeline --sample --out results/sample` | 28 s (the run reports 6 s, peak 189 MB) |
| Tests | `pytest -q` | 200 s (exit code 0, no failures) |

Total: about 504 s, or 8.4 minutes, so well inside 15. Most of it is the dependency install. Real-site runs (`scripts/download_data.py`, 28-495 MB per site) are separate and not part of this time.
The README says the tests take "about 2 minutes"; measured here: about 3.3 minutes (to be updated, task 14).

## c. Demo video (2 minutes at most)

| # | Item | Status | Evidence |
|---|---|---|---|
| c1 | Script in the 20 s / 70 s / 30 s shape | PASS | `docs/demo/SCRIPT.md`: problem 0:00-0:20, product working 0:20-1:30, impact and next steps 1:30-1:55. |
| c2 | Every shown step is reproducible from the repo | PASS | `docs/demo/SHOTLIST.md` uses only `python -m nearmiss.pipeline --sample` and the dashboard pages built by `npm run build:release` from the pinned `results-v2` release. The replay opens on the DEL3 event at 7:26 (TTC 0.50 s), checked against `conflicts.json`. |
| c3 | Claims in the narration are sourced | PASS | The script has a claims table (MoRTH, `sites.json`, `sensitivity.json`) and a never-say list. |
| c4 | Video recorded, 2:00 or shorter, uploaded | BLOCKED | Not recorded (README line 255). Needs narration and a screen capture by a person; `docs/demo/RECORDING.md` has the settings. |

## d. Pitch deck (10 slides at most; `docs/pitch/deck.pptx`)

Generated by `docs/pitch/build_deck.py`; every number is listed with its source in `docs/pitch/NUMBERS.md`.

| Slide | Content | Status |
|---|---|---|
| 1 | Title (theme 2) | PASS |
| 2 | Problem | PASS |
| 3 | Why now | PASS (enforcement-camera column removed earlier) |
| 4 | Solution | PASS |
| 5 | Product | PASS |
| 6 | Architecture | PASS |
| 7 | What we add (novelty) | PASS |
| 8 | Evidence | PASS |
| 9 | Feasibility | PASS (states cost and video accuracy are not measured) |
| 10 | Team and roadmap | GAP: now names Nikhil Mamilla; Sathwik and Mukundh appear by first name only, pending full names |
| 11 | References | GAP: present but hidden (`show="0"`). It is a risk against "10 slides or fewer". Remove it or move the references into slide notes. |

The deck was last rendered with PowerPoint before the name change on slide 10; render it again and check for overflow.

## e. Dashboard on Vercel

| # | Item | Status | Evidence |
|---|---|---|---|
| e1 | Builds from the repo | PASS | `dashboard/vercel.json` (`npm run build:release`, output `dist`); the build fetches `results-v2` and checks its SHA-256 (verified from GitHub). 20 tests, `tsc`, build and contrast pass. |
| e2 | Deployed URL works | BLOCKED | No deployment exists. Needs the team's Vercel account (`docs/DASHBOARD.md`, "Deploy on Vercel"). |
| e3 | Link in the README | BLOCKED | README line 254 is PLACEHOLDER until e2 is done. |

## f. Licences and credits

| # | Item | Status | Evidence |
|---|---|---|---|
| f1 | Dataset attribution | PASS | Ali, Rao, Bhaskar, Chatterjee, arXiv:2512.11898, CC BY 4.0: README, `docs/DATA.md`, the release `ATTRIBUTION.txt`, the dashboard footer. |
| f2 | `THIRD_PARTY.md` complete | PASS | Data, Python packages with licences and pinned versions (`constraints.txt`), npm and deck tooling, video and API stack, methods credited, components rejected for licence reasons. Lists direct dependencies, not the whole npm tree. |
| f3 | Project licence and owner | PASS | MIT; `LICENSE` names Nikhil Mamilla. |
| f4 | Placeholders remaining | GAP | Listed below. |

Placeholders that remain in the submission-facing files:

- `README.md`: hosted dashboard link (254), demo video (255), Sathwik's full name (260), Mukundh's full name (261).
- `docs/IDEA_SUBMISSION.md`: Hayward and Allen citations (75), partner agency (136), drone or camera cost (143), extraction cost (145), pilot locations (152), timeline and budget (159).
- Deck: first names only for Sathwik and Mukundh on slide 10 (not marked PLACEHOLDER).
- `docs/SUBMISSION_CHECKLIST.md` repeats the same items. `DECISIONS.md` and `TEAM_BRIEF.md` mention the word only in text about the rule.

## g. Honest claims

| # | Check | Status | Evidence |
|---|---|---|---|
| g1 | README results table matches `results/` | PASS | All six rows checked by script against `sites.json` and `reliability.json`: minutes, events per hour with interval, risk score with interval, split-half rho. All 36 values match. |
| g2 | No wording that implies a probability or a crash effect | PASS | Search of README, dashboard, deck script, idea form, demo script and `COUNTERFACTUAL.md`: every hit is a negation ("not a probability", "no crash-reduction claim", "never say"). |
| g3 | Deck numbers trace to files | PASS | 25 numbers in `docs/pitch/NUMBERS.md`, each with its `results/` source. |
| g4 | Dashboard numbers come from the data | PASS | Numbers are read from the release JSON. The fixed ones are the MoRTH figures, checked against the report earlier. The dashboard text states "not a probability". |
| g5 | Absolute counts are not shown as exact or as a headline | PASS, with a note | The README table has events per hour as a column with intervals, and `Where it fails` says counts move 0.42x to 2.96x. DEL2's 38 % box-overlap share is stated. Consider moving the events-per-hour column out of the README table so no count looks like a headline. |
| g6 | Model-assisted labels are not presented as ground truth | PASS | `docs/VALIDATION.md` section (e) and `IDEA_SUBMISSION.md` say they are not independent ground truth. |
| g7 | Counterfactual is labelled | PASS | `docs/COUNTERFACTUAL.md` and the dashboard page carry "model-based first-order estimate, not an observed effect". |

## h. Still pending from the earlier task list

| # | Item | Status | Evidence |
|---|---|---|---|
| h1 | 50-event labelling and kappa | BLOCKED | `data/labels/labels_A.csv` is done (model-assisted). `labels_B.csv` is the empty template; labeller B must be a human who has not seen A. `score_labels.py` has not run, so there is no kappa. |
| h2 | Release zip | PASS | `results-v2` is published with SHA-256 `2eb91bc3...984b46`; the dashboard pins it. |
| h3 | Counterfactual on each top hotspot | PASS | `docs/COUNTERFACTUAL.md`, six `counterfactual.json` files, schema 1.1.0. |

## Other items checked

| Item | Status | Evidence |
|---|---|---|
| CI on every push to `main` | PASS | `.github/workflows/ci.yml`; a push-triggered run passed. |
| Tests | PASS | 243 passed, 1 skipped on the merged tree (full suite with extras). |
| Repository state | PASS | `main`, no open pull requests, all three branches merged. |
| API (`api/`) | PASS | Merged from PR #2; 37 tests; `docs/API.md`. |
| Video pipeline accuracy | PASS | Measured and reported with its failures in `docs/VIDEO_EVALUATION.md`. Not claimed to work on unseen sites. |

## To-do list, 14 to 20 December

Priority order. Owners: Nikhil, Sathwik, Mukundh, Claude Code. Effort is a rough estimate.

| # | Task | Owner | Effort | By |
|---|---|---|---|---|
| 1 | Deploy the dashboard on Vercel; send the URL | Nikhil | 30 min | 15 Dec |
| 2 | Put the URL in the README and the deck; check the hosted site against e1 | Claude Code | 20 min | 15 Dec |
| 3 | Label the 50 events as labeller B, blind to A (`python scripts/label_tool.py --labeller B`) | Nikhil or a teammate who has not seen A | 2-3 h | 16 Dec |
| 4 | Run `score_labels.py`; write kappa and the precision estimate into `VALIDATION.md` and the idea form | Claude Code | 45 min | 16 Dec |
| 5 | Send full names for Sathwik and Mukundh | Nikhil | 5 min | 15 Dec |
| 6 | Update README, deck slide 10 and the dashboard credits with those names | Claude Code | 20 min | 15 Dec |
| 7 | Record the 2-minute video from `SCRIPT.md` and `SHOTLIST.md` (narration and capture) | Mukundh | 3-4 h | 17 Dec |
| 8 | Review the video against the claims table; upload it; send the link | Nikhil | 45 min | 17 Dec |
| 9 | Fill the idea-form PLACEHOLDERs: partner agency, pilot sites, timeline, budget | Nikhil | 1 h | 16 Dec |
| 10 | Give a measured or quoted drone and extraction cost, or state "not estimated" | Sathwik | 1 h | 16 Dec |
| 11 | Verify the Hayward (TTC) and Allen (PET) citations from sources; fix or remove them | Claude Code | 45 min | 16 Dec |
| 12 | Trim the problem definition to 3 sentences; check the live Unstop form for limits and paste-ready format | Claude Code, then Nikhil | 40 min | 17 Dec |
| 13 | Remove hidden slide 11 (references to slide notes); re-render the deck and check overflow | Claude Code, Mukundh checks | 45 min | 17 Dec |
| 14 | Update the README test-time figure; move the events-per-hour column out of the results table (g5) | Claude Code | 20 min | 17 Dec |
| 15 | Register the team and submit on Unstop; keep the confirmation | Nikhil | 1 h | 19 Dec |
| 16 | Feature freeze (18 Dec). Final fresh-clone run, link check, CI green, every placeholder search | Claude Code | 1 h | 19 Dec |
| 17 | Final read of README, idea form and deck against the claims rules | Nikhil | 1 h | 19 Dec |
| 18 | Spare day for re-takes and fixes | All | | 20 Dec |

Tasks 1, 3, 5, 7 and 9 block most of the rest; start them first.
