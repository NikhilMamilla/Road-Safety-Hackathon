# Idea submission draft

This draft follows the idea items on the official page (https://coers.iitm.ac.in/road-safety-hackathon-2027/):
- Theme
- Problem definition
- Road users and place
- Proposed solution
- Novelty
- Road safety impact
- Evidence
- Feasibility

Pilot path and limitations follow as their own fields. If the form has no box for them, fold them into Feasibility.

The page gives no word limits. Check the live form on Unstop before pasting. Anything not yet verified is
marked **PLACEHOLDER**.

---

## Theme

Theme 2: protecting two-wheeler riders and pedestrians.

## Problem definition

Two-wheeler riders account for 46.2% of road deaths in India, the largest share of any road-user group
(MoRTH, *Road Accidents in India 2024*). Crash records arrive too late and too sparsely to show *which
spot* on a road is dangerous: a location needs years of crashes before it stands out. Engineers need a
faster, repeatable way to find where two-wheelers get into conflicts and to rank those spots, before the
crashes happen.

## Road users and place

**Who.** Two-wheeler riders, in conflicts with cars, buses, trucks, autos and other two-wheelers.
Pedestrians are not in the current data; see Limitations.

**Where.** Six urban arterial and intersection sites in Delhi and Noida, recorded from a drone. Each
recording is 41–67 minutes of daytime traffic.

**When.** A conflict is a moment when two road users come close to colliding:
- time-to-collision under the threshold;
- a short post-encroachment time;
- a two-wheeler passing with little lateral clearance.

## Proposed solution

An open pipeline from vehicle trajectories to a stability-tested, ranked list of two-wheeler conflict
hotspots.

1. **Input.** Trajectories (position, speed, class per frame), from a drone or a fixed camera after
   video-to-trajectory extraction.
2. **Detection.** The pipeline finds conflicts with standard surrogate safety measures (2-D TTC, PET,
   DRAC). It adds a lateral-clearance check for two-wheelers squeezing past.
3. **Exposure.** It divides by exposure, giving conflict events per 1,000 two-wheelers. This is a rate
   for comparison, not a crash probability.
4. **Hotspots.** It grids the road and ranks cells.
5. **Testing.** Every ranking is tested before it is shown:
   - against changed assumptions (box size, thresholds, position noise, two-wheeler width);
   - against resampling of the recording (block bootstrap, split-half).
6. **Output.** A versioned JSON contract feeds a dashboard. An engineer sees the top 3 hotspots per
   site with uncertainty, example event plots, and a model-based "what if speeds were capped here"
   estimate.

Any intervention shown is a recommendation, not a model-proven result.

## Novelty

We do **not** claim new safety metrics. TTC, PET and DRAC are established surrogate measures. FHWA's
Surrogate Safety Assessment Model (SSAM) already extracts conflicts from vehicle trajectories:
- Gettman & Head, *Surrogate Safety Measures from Traffic Simulation Models*, FHWA-RD-03-050, 2003;
- Gettman, Pu, Sayed & Shelby, *Surrogate Safety Assessment Model and Validation: Final Report*,
  FHWA-HRT-08-051, 2008.

The measures themselves are older. TTC is usually credited to Hayward (1972) and PET to Allen et
al. (1978): **PLACEHOLDER, both citations to be verified.**

Our contribution is the combination, made open and reproducible:
- two-wheeler-aware conflict detection (a lateral-clearance check, class-specific footprints) on mixed
  Indian traffic;
- the whole chain from trajectories to *stability-tested* ranked hotspots. Every ranking ships with
  its sensitivity and resampling results, so a user can see which conclusions hold and which do not;
- one public repository: code, tests, a frozen JSON contract and a sample that a fresh clone reproduces.

## Road safety impact

**Target outcome.** Road agencies use the ranked hotspots to choose and check low-cost fixes (speed
management, lane marking, median openings, signal timing) at the riskiest spots first.

**How we measure it.**
- **Primary measure.** The serious+moderate conflict rate per 1,000 two-wheelers at a treated hotspot,
  before vs after, on the same pipeline and settings. A rate counts only if its bootstrap interval
  separates.
- **Long-term check.** Crash records for the treated locations, compared with untreated control spots,
  once enough years exist.

We make **no crash-reduction claim**. No crash data is linked yet, so the link from conflict rate to crash
rate is an assumption this project does not test.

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

## Feasibility

**Who deploys it.** A city traffic police or municipal road department, a state PWD, or an NHAI
project-implementation unit, with a road-safety consultant or an academic partner running the analysis.
**PLACEHOLDER:** no agency has been approached yet.

**Rough cost:**
- **Data.**
  - The six study sites use an open dataset (CC BY 4.0) at no cost.
  - A new site needs one drone or fixed-camera recording of about an hour, plus video-to-trajectory
    extraction.
  - Drone hire or camera cost: **PLACEHOLDER**.
  - Extraction can use a commercial service (the open dataset used Data from Sky) or the team's
    open-source path: **PLACEHOLDER**, cost per hour not measured.
- **Compute.** A laptop is enough. DEL5, 1.1 h of traffic, runs conflict detection in 72 s at 393 MB
  peak memory. The full robustness suite takes longer but needs no GPU.
- **Software.** Open source (MIT), with no licence fees.

## Pilot path

1. Pick 3–5 locations with a partner agency: **PLACEHOLDER**.
2. Record each for about an hour at peak, by drone or pole camera.
3. Extract the trajectories and run the pipeline.
4. Hand over the top 3 hotspots per site, with uncertainty and event plots. The agency chooses a
   low-cost fix.
5. After the fix, re-record and compare conflict rates on the same pipeline.

Timeline and budget: **PLACEHOLDER**.

## Limitations

- **No crash validation.** Conflicts are a surrogate. Nothing here shows they predict crashes at these
  sites.
- **Box sizes are class defaults,** not measured. Absolute counts depend on them; only rankings are
  tested for stability.
- **Short, single recordings.** Each site is one daytime recording of 41–67 minutes. The exact top-10
  is unstable, and there are no night, weather or seasonal conditions.
- **No pedestrians.** The dataset has none, so theme 2's pedestrian half is not covered yet.
- **Two of six sites separable.** Only DEL2 and DEL3 can be told apart from the rest.
- **Precision unmeasured.** The manual labels are not finished. Recall cannot be measured from detected
  events at all.
- **First-order counterfactual.** The speed-cap estimate models no driver reaction, so it can even show
  more conflicts. It is a model-based estimate, not an observed effect.
