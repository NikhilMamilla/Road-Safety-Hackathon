"""Read-only access to a results folder written by the engine (results/ or data/sample/results/).

Site names are never joined into a path before they are checked against the allow-list of folders
that actually hold a site.json, so a request cannot reach outside the results folder.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

SITE_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
SITE_DOCS = ("site", "conflicts", "hotspots", "tracks", "closepass", "sensitivity", "reliability", "quality")
OPTIONAL_DOCS = ("interventions", "counterfactual")


class NotFound(LookupError):
    pass


class ResultsStore:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self._lock = threading.Lock()
        self._cache: dict[Path, tuple[tuple[int, int], bytes, object]] = {}

    def sites(self) -> list[str]:
        """Allow-list: sub-folders with a valid name that contain site.json."""
        if not self.root.is_dir():
            return []
        return sorted(
            p.name for p in self.root.iterdir() if p.is_dir() and SITE_RE.match(p.name) and (p / "site.json").is_file()
        )

    def _read(self, path: Path) -> tuple[bytes, object]:
        st = path.stat()
        key = (st.st_mtime_ns, st.st_size)
        with self._lock:
            hit = self._cache.get(path)
            if hit and hit[0] == key:
                return hit[1], hit[2]
        raw = path.read_bytes()
        obj = json.loads(raw)
        with self._lock:
            self._cache[path] = (key, raw, obj)
        return raw, obj

    def top(self, name: str) -> tuple[bytes, object]:
        if name not in ("sites", "manifest"):
            raise NotFound(name)
        p = self.root / f"{name}.json"
        if not p.is_file():
            raise NotFound(f"{name}.json not found in the results folder")
        return self._read(p)

    def doc(self, site: str, name: str) -> tuple[bytes, object]:
        if name not in SITE_DOCS + OPTIONAL_DOCS:
            raise NotFound(name)
        if site not in self.sites():  # allow-list check before any path is built
            raise NotFound(f"unknown site {site!r}")
        p = self.root / site / f"{name}.json"
        if not p.is_file():
            raise NotFound(f"{name}.json not available for site {site}")
        return self._read(p)
