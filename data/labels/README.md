# Manual labels for 50 detected events

`label_sheet.csv` holds 50 events sampled from DEL5, NDA_1 and NDA_2, stratified by site and severity
(seed 20270104, `scripts/make_label_sheet.py`). Each event has a plot in `plots/`. It covers all
road-user pairs, not only two-wheelers. The labels therefore measure the detector's overall precision.

| File | Who | Status |
|---|---|---|
| `labels_A.csv` | **Labeller A: model-assisted, independent first pass.** Written with the help of a language model that looked at each plot and the event's metrics. A short reason for each event is in `note`. | done: 50 of 50 |
| `labels_B.csv` | **Labeller B: a human team member**, labelling independently without looking at `labels_A.csv` first. | empty: header only |

**Labeller A is not independent ground truth.**
- A saw the detector's own TTC, PET, clearance and severity, both in the plot titles and in the event
  table.
- The same toolchain was used to build the detector.
- A was not blind to the hypothesis.

Treat A as a structured first opinion that a human checks, never as a measured precision.

**Labelling B:**
1. Run `python scripts/label_tool.py --labeller B` and open http://127.0.0.1:8765.
2. For each event, choose:
   - **Y**: a conflict a road-safety analyst would count;
   - **N**: not a conflict;
   - **U**: unsure.
3. Then pick a reason code and optionally add a note.
4. Every click is saved to `labels_B.csv`, so you can stop and resume.

**Reason codes:**
- **C1**: closing or crossing; someone had to brake or swerve.
- **C2**: close pass; a two-wheeler squeezed laterally at speed.
- **N1**: parallel riding or normal flow.
- **N2**: queue or stationary vehicle.
- **N3**: an artefact of the class-default boxes.
- **N4**: a tracking artefact.
- **U1**: cannot judge from the plot.

**Scoring (only once both files are complete):**
`python scripts/score_labels.py data/labels/labels_A.csv data/labels/labels_B.csv`. It reports:
- precision (yes / (yes + no)) per labeller and by consensus;
- raw agreement;
- Cohen's κ.

These figures are precision only. Events the detector missed never reach the sheet, so recall cannot be
measured this way.
