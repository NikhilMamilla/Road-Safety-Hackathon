"""Download the sample drone clips (Zenodo record 20276268, CC BY 4.0) into data/raw/videos/.

    python -m nearmiss_video.download            # all three, ~69 MB
    python -m nearmiss_video.download Del4

Resumable (HTTP Range) and checked against the size and MD5 pinned in nearmiss_video.clips.
Standard library only. The videos never go into git.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

from nearmiss_video.clips import CLIPS, ZENODO_RECORD

ROOT = Path(__file__).resolve().parents[2]
URL = "https://zenodo.org/records/{rec}/files/{name}?download=1"
CHUNK = 1 << 20


def md5_of(path: Path) -> str:
    h = hashlib.md5()  # noqa: S324 - integrity check against Zenodo's published checksum
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def fetch(name: str, out_dir: Path) -> Path:
    clip = CLIPS[name]
    out_dir.mkdir(parents=True, exist_ok=True)
    final, part = out_dir / clip.file, out_dir / (clip.file + ".part")
    if final.exists() and final.stat().st_size == clip.size and md5_of(final) == clip.md5:
        print(f"{clip.file}: already present, checksum OK")
        return final
    have = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(URL.format(rec=ZENODO_RECORD, name=clip.file))
    if have:
        req.add_header("Range", f"bytes={have}-")
    with (
        urllib.request.urlopen(req, timeout=60) as resp,
        part.open("ab" if have and resp.status == 206 else "wb") as fh,
    ):
        while chunk := resp.read(CHUNK):
            fh.write(chunk)
    if part.stat().st_size != clip.size or md5_of(part) != clip.md5:
        part.unlink()
        raise RuntimeError(f"{clip.file}: size/MD5 mismatch; partial file removed, run again")
    part.replace(final)
    print(f"{clip.file}: downloaded, checksum OK")
    return final


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("clips", nargs="*", help=f"any of {', '.join(CLIPS)}; default: all three")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "raw" / "videos")
    args = ap.parse_args(argv)
    bad = [c for c in args.clips if c not in CLIPS]
    if bad:  # validated here: argparse rejects an empty list when nargs="*" is combined with choices
        ap.error(f"unknown clip(s) {bad}; choose from {list(CLIPS)}")
    try:
        for c in args.clips or list(CLIPS):
            fetch(c, args.out)
    except (OSError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print("Licence: CC BY 4.0. Credit: Ali, Rao, Bhaskar, Chatterjee, Zenodo record 20276268.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
