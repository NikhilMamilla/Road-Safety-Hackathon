# Idea submission

Fields follow the idea items on the official page (https://coers.iitm.ac.in/road-safety-hackathon-2027/). The page gives no word or character limits, so each answer below is kept short
(character counts are shown). Check the live Unstop form before pasting. Nothing here is estimated: where a fact is unknown it says "not estimated" or "to be confirmed".

Live dashboard: https://nearmiss-dashboard.vercel.app. Repository: https://github.com/NikhilMamilla/Road-Safety-Hackathon.

---

## Copy-paste version

### Theme  (82 characters)

Theme 2: Safer two-wheeler riders (protecting two-wheeler riders and pedestrians).

### Problem definition  (401 characters)

Two-wheeler riders are 46.2% of road deaths in India, the largest share of any road-user group (MoRTH, Road Accidents in India 2024). Crash records arrive too late and too sparsely to show which spot on a road is dangerous, because a location needs years of crashes before it stands out. Engineers need a faster, repeatable way to rank where two-wheelers get into conflicts, before the crashes happen.

### Road users and place  (289 characters)

Two-wheeler riders in conflict with cars, buses, trucks, autos and other two-wheelers. Tested on six urban midblock sites in Delhi/NCR, recorded from a drone (41-67 minutes each, daytime). There are very few pedestrians in this data, so the pedestrian half of the theme is not covered yet.

### Proposed solution  (780 characters)

An open pipeline that turns vehicle trajectories (from drone or camera video) into a stability-tested, ranked list of two-wheeler conflict hotspots. It finds conflicts with standard surrogate measures (TTC, PET, DRAC) plus a lateral-clearance check for riders squeezing past, divides by exposure (conflict events per 1,000 two-wheelers), grids the road and ranks the cells. Every ranking is stress-tested (box size, thresholds, noise, resampling) before it is shown. A dashboard shows the top 3 hotspots per site with uncertainty, replayable events and a model-based 'what if speeds were capped' estimate. Live dashboard: https://nearmiss-dashboard.vercel.app  Code: https://github.com/NikhilMamilla/Road-Safety-Hackathon  Suggested measures are recommendations, not model-proven.

### Novelty  (637 characters)

We do not claim new safety metrics. TTC (Hayward, 1972), PET (Allen, Shin and Cooper, 1978) and DRAC are established, and FHWA's Surrogate Safety Assessment Model (Gettman and Head, 2003; Gettman, Pu, Sayed and Shelby, 2008) already extracts conflicts from trajectories. Our contribution is the open, reproducible combination: two-wheeler-aware detection on mixed Indian traffic, and the whole chain to ranked hotspots in which every ranking ships with its sensitivity and resampling results, so users can see which conclusions hold. One public repository: code, tests, a frozen JSON contract, and a sample that a fresh clone reproduces.

### Road safety impact and how it is measured  (437 characters)

Target: road agencies use the ranked hotspots to choose where to inspect and fix first (speed management, markings, median openings, signal timing). Measured by the conflict rate per 1,000 two-wheelers at a treated hotspot, before and after, on the same pipeline and settings, counted only when the intervals separate; later by crash records against untreated control spots. We make no crash-reduction claim: no crash data is linked yet.

### Evidence  (641 characters)

On six sites the hotspot ranking held in 59 of 60 assumption variants (Kendall tau 0.70-0.99), and every site's top 3 cells stayed in the top 10. Absolute counts moved 0.42x to 2.96x with box size, so counts are not the headline and only the top 3 hotspots are reported. DEL2 and DEL3 can be told apart from the other four sites, which are statistically tied. The score is conflict events per 1,000 two-wheelers, not a probability. Not yet validated against crashes; the 50-event manual check awaits a second, human labeller. A speed-cap counterfactual (model-based first-order estimate, not an observed effect) is in docs/COUNTERFACTUAL.md.

### Feasibility and rough cost  (870 characters)

Likely users: a city traffic-police road-safety cell or a state PWD / municipal roads unit, with a consultant or academic partner (to be confirmed; no agency has been approached). Pilot: validate on the six dataset sites, then one real site chosen with the agency, a busy midblock stretch with many two-wheelers (to be confirmed). Plan (proposed): Phase 1, set thresholds on the agency's own labelled sample. Phase 2, record and rank several sites and review them with engineers. Phase 3, re-record one treated site and compare conflict rates on the same pipeline. Known: the six-site data is open (CC BY 4.0); software is open source (MIT, no licence fees); conflict detection runs on a laptop (1.1 h of traffic in 72 s, 393 MB peak); video-to-trajectory work used a GPU laptop (RTX 3050 Ti). Not estimated: drone or camera hire, extraction cost per hour, total budget.

---

## Supporting detail (not for the form)

### Pilot path

1. Validate on the six dataset sites (done in this repository).
2. With an agency (to be confirmed), pick one real site: a busy midblock stretch with many two-wheelers.
3. Record about an hour at peak by drone or pole camera, extract trajectories, run the pipeline.
4. Hand over the top 3 hotspots with uncertainty and event plots; the agency chooses a low-cost fix.
5. After the fix, re-record and compare conflict rates on the same pipeline.

Timeline and budget: three phases as above, with no dates or costs estimated.

## Evidence

**The problem (MoRTH, *Road Accidents in India 2024*):**
- 4,87,707 road crashes killed 1,77,175 people in 2024 (about 485 per day): 36.3 deaths per 100
  crashes. 4,71,441 people were injured.
- Two-wheeler riders were 46.2% of deaths, the highest share of any road-user group. Pedestrians were
  20.6%.
- Over-speeding accounted for 70.3% of persons killed.
- Rural areas had 70.8% of deaths. National Highways had 31.0% of crashes and 36.6% of deaths.
- People aged 18–45 were 66.1% of deaths. Men were 85.8%.

**Our results** (six sites; details in [VALIDATION.md](VALIDATION.md)):
- **Hotspot ranking.** It holds in 59 of 60 site × assumption variants (Kendall τ 0.70–0.99). Every
  site's baseline top 3 cells stay inside the top 10 in every variant. Absolute counts move 0.42–2.96×,
  so they are not the headline.
- **Top hotspot under resampling.** Each site's top cell is in the resampled top 10 in 100% of block
  bootstraps. The exact top-10 *order* is not reproducible from a 41–67 min recording, so we report
  the top 3.
- **Site ranking.** DEL2 and DEL3 are separable from the other four sites. Those four are statistically
  tied. DEL2's magnitude is inflated by box overlap: 38% of its score comes from footprint-overlap
  events.
- **Two-wheeler width.** Shrinking only the two-wheeler width to 0.6 of the default lowers the score to
  75–89% of its default value. The hotspot ranking stays stable (τ ≥ 0.83, top 3 always in the
  top 10). The site order does not change, apart from one swap between two sites that were already
  tied. No width is claimed as the correct size.
- **Manual check.** A model-assisted first pass labelled 22 of 50 sampled events as conflicts, 23 as
  not, and 5 as unsure. This is **not** independent ground truth. The human labels are pending.
- **Speed-cap counterfactual.** See [COUNTERFACTUAL.md](COUNTERFACTUAL.md). It is a model-based
  first-order estimate, not an observed effect. Replaying each site's top hotspot cell with speeds capped at 80%, 60% and 40% of
  its observed 85th percentile, serious + moderate two-wheeler events in that cell fall consistently at four sites, only at the
  strongest cap at one, and are unstable at one (the sign changes). Counted over the whole zone they rise at the 60% and 40%
  caps at every site, because the model has no driver reaction. No crash reduction is claimed.

## Citations

- Hayward, J. C. (1972). Near-miss determination through use of a scale of danger. *Highway Research Record* 384, 24-34 (TRID 115323). Bibliographic details checked against the TRID and SWOV records; the full text was not read.
- Allen, B. L., Shin, B. T., Cooper, P. J. (1978). Analysis of traffic conflicts and collisions. *Transportation Research Record* 667, 67-74 (TRID 85806). Bibliographic details checked against the TRID record; the full text was not read.
- Gettman, D., Head, L. (2003). *Surrogate Safety Measures from Traffic Simulation Models*. FHWA-RD-03-050.
- Gettman, D., Pu, L., Sayed, T., Shelby, S. (2008). *Surrogate Safety Assessment Model and Validation: Final Report*. FHWA-HRT-08-051.
- MoRTH, *Road Accidents in India 2024*.

## Limitations

- **No crash validation.** Conflicts are a surrogate. Nothing here shows they predict crashes at these
  sites.
- **Box sizes are class defaults,** not measured. Absolute counts depend on them; only rankings are
  tested for stability.
- **Short, single recordings.** Each site is one daytime recording of 41–67 minutes. The exact top-10
  is unstable, and there are no night, weather or seasonal conditions.
- **Very few pedestrians.** The sites have 0–80 pedestrian tracks, so theme 2's pedestrian half is not covered yet.
- **Two of six sites separable.** Only DEL2 and DEL3 can be told apart from the rest.
- **Precision unmeasured.** The manual labels are not finished. Recall cannot be measured from detected
  events at all.
- **First-order counterfactual.** The speed-cap estimate models no driver reaction, so it can even show
  more conflicts. It is a model-based estimate, not an observed effect.
