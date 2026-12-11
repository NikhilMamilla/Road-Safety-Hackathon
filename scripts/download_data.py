#!/usr/bin/env python
"""Download an open Delhi/Noida UAV trajectory site from Zenodo into data/raw/<site>/.

    python scripts/download_data.py --list
    python scripts/download_data.py DEL5            # CSV + readme only
    python scripts/download_data.py NDA1 --all      # also the figure PNGs

Downloads are resumable (<file>.part + HTTP Range), verified by size and MD5.
Stdlib only, so it runs before `pip install -e .`.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://zenodo.org/api/records/{id}"
CHUNK = 1 << 20
TIMEOUT = 60
PAPER = "arXiv:2512.11898"

# site -> (Zenodo record id, exact file name or None for "every CSV in the record")
SITES: dict[str, tuple[int, str | None]] = {
    "DEL2": (17745348, None),
    "DEL3": (17845856, None),
    "DEL4": (17948345, None),
    "DEL5": (19699751, None),
    "NDA1": (19699810, "NDA_1.csv"),
    "NDA2": (19699810, "NDA_2.csv"),
}


def fetch_record(rec_id: int) -> dict:
    req = urllib.request.Request(API.format(id=rec_id), headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.load(resp)


def wanted_files(record: dict, only: str | None, everything: bool) -> list[dict]:
    files = record["files"]
    if only:
        files = [f for f in files if f["key"] == only]
    elif not everything:
        files = [f for f in files if f["key"].lower().endswith((".csv", ".txt"))]
    return files


def citation(record: dict) -> str:
    m = record["metadata"]
    authors = "; ".join(c["name"] for c in m.get("creators", []))
    year = str(m.get("publication_date", ""))[:4]
    return f"{authors} ({year}). {m['title']}. Zenodo. https://doi.org/{m['doi']} (paper: {PAPER})"


def md5_of(path: Path) -> str:
    h = hashlib.md5()  # noqa: S324 - integrity check against Zenodo's published checksum
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def download_file(entry: dict, dest_dir: Path) -> Path:
    name, size = entry["key"], int(entry["size"])
    final, part = dest_dir / name, dest_dir / (name + ".part")
    expected_md5 = str(entry.get("checksum", "")).removeprefix("md5:")

    if final.exists() and final.stat().st_size == size:
        print(f"  {name}: already complete ({size:,} B)")
        return final

    have = part.stat().st_size if part.exists() else 0
    if have > size:  # corrupt leftovers; start over
        part.unlink()
        have = 0
    if have < size:
        headers = {"Range": f"bytes={have}-"} if have else {}
        req = urllib.request.Request(entry["links"]["self"], headers=headers)
        tty, last = sys.stdout.isatty(), -1
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            if have and resp.status != 206:  # server ignored Range; restart cleanly
                have = 0
            with part.open("ab" if have else "wb") as out:
                while chunk := resp.read(CHUNK):
                    out.write(chunk)
                    have += len(chunk)
                    pct = int(100 * have / size)
                    if tty:
                        print(f"\r  {name}: {pct:3d}% of {size:,} B", end="", flush=True)
                    elif pct // 10 != last // 10:  # piped output: one line per 10 %
                        print(f"  {name}: {pct}%", flush=True)
                    last = pct
        if tty:
            print()

    got = part.stat().st_size
    if got != size:
        raise RuntimeError(f"{name}: size {got:,} != expected {size:,} (re-run to resume)")
    if expected_md5 and md5_of(part) != expected_md5:
        part.unlink()
        raise RuntimeError(f"{name}: MD5 mismatch, partial file deleted (re-run to download again)")
    part.replace(final)
    return final


def cmd_list() -> int:
    for site, (rec_id, only) in SITES.items():
        try:
            rec = fetch_record(rec_id)
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"{site:5s} record {rec_id}: unreachable ({exc})")
            continue
        files = wanted_files(rec, only, everything=False)
        desc = ", ".join(f"{f['key']} ({int(f['size']) / 1e6:.1f} MB)" for f in files)
        print(f"{site:5s} record {rec_id}  {desc}")
        print(f"      cite as: {html.unescape(re.sub(r'<[^>]+>', '', citation(rec)))}")
    return 0


def cmd_download(site: str, out_root: Path, everything: bool) -> int:
    rec_id, only = SITES[site]
    record = fetch_record(rec_id)
    files = wanted_files(record, only, everything)
    if not files:
        print(f"No matching files in record {rec_id}", file=sys.stderr)
        return 1
    dest = out_root / site
    dest.mkdir(parents=True, exist_ok=True)
    print(f"{site}: record {rec_id} -> {dest}")
    for entry in files:
        download_file(entry, dest)
    lic = (record["metadata"].get("license") or {}).get("id", "unknown")
    print(f"\nLicence : {lic} (credit the authors when using this data)")
    print(f"Cite as : {html.unescape(re.sub(r'<[^>]+>', '', citation(record)))}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("site", nargs="?", choices=sorted(SITES), help="site to download")
    ap.add_argument("--list", action="store_true", help="list sites and their files, then exit")
    ap.add_argument("--all", action="store_true", help="also download non-CSV files (PNGs)")
    ap.add_argument("--out", type=Path, default=Path("data/raw"), help="output root (default data/raw)")
    args = ap.parse_args()
    if args.list:
        return cmd_list()
    if not args.site:
        ap.error("give a site name or --list")
    try:
        return cmd_download(args.site, args.out, args.all)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        print(f"\nNetwork error: {exc}. Partial data is kept; re-run to resume.", file=sys.stderr)
    except RuntimeError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nInterrupted. Partial data is kept; re-run to resume.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
