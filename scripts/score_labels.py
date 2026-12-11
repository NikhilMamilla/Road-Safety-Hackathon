"""Score two labellers' filled copies of data/labels/label_sheet.csv: precision and Cohen's kappa.

    python scripts/score_labels.py data/labels/sheet_alice.csv data/labels/sheet_bob.csv

label = yes (a genuine near miss) | no (not a conflict) | unsure. Precision = yes / (yes + no) among
detected events; recall cannot be measured from detected events. Prints JSON.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from nearmiss.validation import score_labels


def main(argv: list[str] | None = None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sheet_a", type=Path)
    ap.add_argument("sheet_b", type=Path)
    args = ap.parse_args(argv)
    read = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)  # noqa: E731
    out = score_labels(read(args.sheet_a), read(args.sheet_b))
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    main()
