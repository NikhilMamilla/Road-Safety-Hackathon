"""Sample ~50 detected events stratified by site and severity, plot each, and write an empty label sheet.

    python scripts/make_label_sheet.py --sites DEL5 NDA_1 --n 50

Writes data/labels/label_sheet.csv (event_id, site, severity, conflict_type, plot_path, label, labeller) and
data/labels/plots/*.png. Each labeller fills a COPY of the sheet (label = yes | no | unsure, plus their name);
score two copies with scripts/score_labels.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, site_data  # noqa: E402
from nearmiss.validation import plot_event, stratified_sample  # noqa: E402


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sites", nargs="+", default=["DEL5", "NDA_1"])
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--seed", type=int, default=20270104)
    ap.add_argument("--results", type=Path, default=ROOT / "results")
    ap.add_argument("--data-root", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "labels")
    args = ap.parse_args(argv)
    data = {s: site_data(s, args.results, args.data_root) for s in args.sites}
    events = pd.concat([ev for _, ev in data.values()], ignore_index=True)
    sample = stratified_sample(events, args.n, args.seed)
    rows = []
    for _, e in sample.iterrows():
        rel = Path("plots") / f"{e['site']}_{e['conflict_id']}.png"
        plot_event(data[e["site"]][0], e.to_dict(), args.out / rel)
        rows.append(
            {
                "event_id": e["conflict_id"],
                "site": e["site"],
                "severity": e["severity"],
                "conflict_type": e["conflict_type"],
                "plot_path": rel.as_posix(),
                "label": "",
                "labeller": "",
            }
        )
    pd.DataFrame(rows).to_csv(args.out / "label_sheet.csv", index=False)
    print(f"{len(rows)} events -> {args.out / 'label_sheet.csv'}")


if __name__ == "__main__":
    main()
