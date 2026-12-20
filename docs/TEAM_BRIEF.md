# TEAM BRIEF: Road Safety Hackathon 2027 (read fully before doing anything)

## 1. The competition
IIT Madras CoERS / RBG Labs Road Safety Hackathon 2027. Free; teams of 1-4. Official page: https://coers.iitm.ac.in/road-safety-hackathon-2027/ (verify details there; you may re-read it). Dates: submission deadline 20 Dec 2026; shortlist 28 Dec; online jury first week Jan 2027; felicitation 9 Jan 2027. Prizes: Rs 2,00,000 per theme (1st Rs 1,00,000). Contact: events@rbg.iitm.ac.in.
Themes: (1) safer speeds on rural roads and highways, (2) protecting two-wheeler riders and pedestrians, (3) emergency care for crash victims. WE ARE THEME 2.
Required submissions: idea submission; proof of concept in ONE GitHub repo (source, config, sample data, models/scripts; README with problem, solution overview, how it works, setup/run steps, data, RESULTS INCLUDING FAILURE CASES, demo and pitch links, team roles); demo video <=2 min (20 s problem, 70 s working solution, 30 s impact and next steps; everything shown must run from the repo); pitch deck <=10 slides (novelty, solution, stage, impact, feasibility and adoption, scalability, team, roadmap).
JUDGING (100): road safety impact 25 | proof of concept 20 (works, realistic conditions, reproducible) | novelty 10 | solution and technical soundness 10 | problem understanding and evidence 10 | feasibility/pilot readiness 10 | demo video 10 | scalability and cost 5. Incomplete applications and ideas with no road-safety outcome are not shortlisted. Rules: original work; credit all data/models/libraries with licences; report failures honestly; explain who would deploy it and what a pilot needs.

## 2. The evidence (MoRTH Road Accidents in India 2024; use exactly)
4,87,707 crashes; 1,77,175 deaths (about 485/day); 36.3 deaths per 100 crashes; two-wheeler occupants 46.2% of deaths; pedestrians 20.6%; rural roads 62.4% of crashes but 70.8% of deaths; National Highways 31% of crashes and 36.6% of deaths; overspeeding about 70%; ages 18-45 are 66.1% of deaths; men 85.8%. Cite as "MoRTH, Road Accidents in India 2024". Do not add statistics you have not verified.

## 3. Our product (what exists)
A two-wheeler NEAR-MISS ANALYTICS ENGINE. From vehicle trajectories it computes surrogate safety measures (2D oriented-footprint time-to-collision, post-encroachment time, deceleration rate to avoid crash, two-wheeler lateral clearance), detects and classifies conflict events (severity; types: following, side_by_side, crossing, merging, opposing), ranks risky locations (hotspot grid and a profile along the road), compares sites with exposure-normalised rates, tests robustness (footprint scale, smoothing, noise, thresholds, bootstrap and split-half reliability), recommends rule-based interventions, and has a model-based counterfactual module. It is PROACTIVE: no crash history needed. Parts 1-3 of the engine are DONE and pushed to main by the team lead (Python package src/nearmiss, about 158 tests, Docker, CI, pipeline CLI, frozen JSON contract in docs/SCHEMA.md with JSON Schemas in docs/schema/, committed sample in data/sample/). READ: README.md, docs/ARCHITECTURE.md, docs/METRICS.md, docs/METHODS.md, docs/SCHEMA.md, docs/LIMITATIONS.md, docs/VALIDATION.md, docs/DATA.md.
DATA: open UAV (drone) vehicle trajectories, Delhi/Noida, six recordings (DEL2, DEL3, DEL4, DEL5, NDA_1, NDA_2), 41-67 minutes each, CC BY 4.0, from Ali, Rao, Bhaskar, Chatterjee (IIT Delhi/QUT), arXiv 2512.11898, extracted with Data from Sky. Sample drone videos (CC BY 4.0): Zenodo record 20276268 (Del2.mp4, Del4.mp4, NDA.mp4). Always credit them.

## 4. Results so far (real, from our pipeline; numbers in results/<site>/*.json and the release zip are the source of truth)
Site | video | serious+moderate per 1,000 two-wheelers (95% CI) | site rank
DEL2 | 63 min | 8,782 (7,299-10,325) | 1
DEL3 | 63 min | 1,614 (1,493-1,739) | 2
DEL4 | 67 min | 1,193 (1,056-1,361) | 3-6 tied
NDA_2 | 41 min | 1,183 (998-1,391) | 3-6 tied
NDA_1 | 41 min | 938 (811-1,077) | 3-6 tied
DEL5 | 67 min | 897 (785-1,012) | 3-6 tied
Robustness: hotspot rankings are stable (Kendall tau 0.70-0.99 in 59 of 60 site x assumption combinations) and each site's top 3 cells always stay inside the top 10. Absolute counts are NOT stable: serious events range from 0.42x to 2.96x of baseline across assumptions.

## 5. CLAIMS DISCIPLINE (violating this loses credibility with judges)
- Never quote absolute event counts as headline numbers. The headline is the RANKING of places/sites and its STABILITY, plus how it was tested.
- Vehicle boxes are class defaults, not measured. DEL2's score is inflated by overlapping boxes in dense traffic (38% of its serious+moderate events): never present DEL2's size as a real count.
- Only DEL2 and DEL3 are clearly separate; the other four sites are TIED within confidence intervals. Say so.
- Present the top 3 hotspots, or the top 10 as a set with rank intervals, never an exact top-10 order (split-half reliability is moderate).
- The "per 1,000 two-wheelers" score can exceed 1,000 because one rider can appear in several events. It is NOT a probability. Name it "conflict events per 1,000 two-wheelers".
- No crash validation exists. We never claim crash reduction. The counterfactual is labelled "model-based first-order estimate, not an observed effect".
- Sites are midblock, Delhi/NCR, short single recordings; few pedestrians; DEL2/DEL3 and DEL4/DEL5 may not be independent recordings.
- Interventions are "recommendation, not model-proven"; guideline references stay "to be verified" until verified.
- Never fabricate numbers, accuracy, references, or user quotes. Any placeholder is marked PLACEHOLDER in the UI/deck and listed in your report.

## 6. THE TEAM AND WORKING RULES (every Claude Code session follows these)
Team: Nikhil (lead, engine, integration, merges to main), Sathwik (API and video-to-trajectory), Mukundh (dashboard, video script, pitch deck), Hasa (records the demo video, submits).
- You act as the human developer you work for, in their voice. At the very start ask your human ONCE for their full name and GitHub email and run `git config user.name` / `user.email` for THIS repo only. Never mention Claude, AI, assistants or tools in commit messages, PR text, README, code comments or docs. NEVER add "Co-Authored-By", "Generated with" or session links. Commit messages are conventional commits in the developer's own voice.
- Clone https://github.com/NikhilMamilla/Road-Safety-Hackathon first and read the docs listed above before writing code. Verify the repo state yourself (git log, tests, run the sample pipeline) and report anything that does not match this brief.
- Work ONLY on your own branch (given in your task) and push only to that branch. NEVER push to main, never force-push, never rewrite shared history, never delete branches. Nikhil merges.
- Own only your folders. Do not edit src/nearmiss, docs/schema, docs/SCHEMA.md, results contract, CI or Docker unless your task says so. If you need a contract change, write it in docs/CHANGE_REQUESTS.md (what, why, exact proposed schema) and continue with a workaround; Nikhil decides.
- Commit small and often; push your branch after each finished milestone (at least daily). Every new function gets tests; run tests and linters before every push; keep CI green.
- Secrets in environment variables only; commit .env.example; never commit raw data or large results (data/raw, results/ stay out of git). Keep dependencies few and record licences of everything you add in docs/THIRD_PARTY.md (name, version, licence, use).
- Think like an expert in your field: before building, spend time on the design, challenge this brief, look for better options, and include a SUGGESTIONS section in your reports. If something is ambiguous and the answer changes your work a lot, ask your human; otherwise decide, document the decision in docs/DECISIONS.md in your area, and move on.
- Report format at each milestone: what you built (files), commands you ran and real outputs, tests, limitations/failures, decisions, questions, next steps.

## 7. Schedule (today is 11-12 Dec 2026)
12-16 Dec build your task; 16 Dec first integration (Nikhil merges branches); 17 Dec integration fixes and README; 18 Dec FREEZE (no new features); 19 Dec demo video, deck and final checks; 20 Dec submit (buffer for failures). Deadline is 20 Dec 2026; submit on 19 Dec if possible.