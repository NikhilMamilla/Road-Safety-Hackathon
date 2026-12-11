"""Label the 50-event sheet in the browser: one plot at a time, keyboard-driven, saved after every click.

    python scripts/label_tool.py --labeller B          # then open http://127.0.0.1:8765

Keys: Y = conflict, N = not a conflict, U = unsure; 1-7 = reason code; arrows or J/K = next/previous.
Each label is written immediately to data/labels/labels_<labeller>.csv (resumable; the original
label_sheet.csv is never modified). Score two finished files with scripts/score_labels.py.
Local only: the server binds to 127.0.0.1 and serves only the plots listed in the sheet.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = ("yes", "no", "unsure")
REASONS = {
    "C1": "conflict: closing or crossing, someone had to brake or swerve",
    "C2": "conflict: close pass, two-wheeler squeezed laterally at speed",
    "N1": "not a conflict: parallel riding or normal dense flow, no closing",
    "N2": "not a conflict: queue or stationary vehicle, no danger",
    "N3": "not a conflict: overlapping class-default boxes (footprint artefact)",
    "N4": "not a conflict: tracking artefact (jump, ID switch, very short track)",
    "U1": "cannot judge from the plot",
}
FIELDS = ["event_id", "site", "severity", "conflict_type", "plot_path", "label", "reason_code", "note", "labeller",
          "labelled_at"]
MAX_NOTE = 1000


def read_sheet(sheet: Path) -> list[dict]:
    with sheet.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def out_path(labels_dir: Path, labeller: str) -> Path:
    if not labeller.isalnum() or len(labeller) > 20:
        raise ValueError("labeller must be short and alphanumeric, e.g. A or B")
    return labels_dir / f"labels_{labeller}.csv"


def load_labels(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {r["event_id"]: r for r in csv.DictReader(f)}


def save_label(path: Path, sheet: list[dict], labeller: str, event_id: str, label: str, reason: str,
               note: str = "") -> dict:
    """Validate one label and rewrite the labeller's file atomically (sheet order). Returns the stored row."""
    by_id = {r["event_id"]: r for r in sheet}
    if event_id not in by_id:
        raise ValueError(f"unknown event_id {event_id!r}")
    if label not in LABELS:
        raise ValueError(f"label must be one of {LABELS}")
    if reason not in REASONS:
        raise ValueError(f"reason_code must be one of {sorted(REASONS)}")
    if label == "yes" and reason[0] != "C" or label == "no" and reason[0] != "N":
        raise ValueError("reason code does not match the label (C* for yes, N* for no)")
    ev = by_id[event_id]
    row = {k: ev.get(k, "") for k in ("event_id", "site", "severity", "conflict_type", "plot_path")} | {
        "label": label,
        "reason_code": reason,
        "note": " ".join(note.split())[:MAX_NOTE],
        "labeller": labeller,
        "labelled_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    rows = load_labels(path) | {event_id: row}
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows[r["event_id"]] for r in sheet if r["event_id"] in rows)
    os.replace(tmp, path)
    return row


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Label sheet</title>
<link rel="icon" href="data:,"><style>
body{font:15px/1.4 system-ui,sans-serif;margin:0;color:#191919;background:#fff}
header{display:flex;gap:16px;align-items:center;padding:10px 16px;border-bottom:1px solid #e6e6e6}
main{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:16px;padding:16px}
img{max-width:100%;border:1px solid #e6e6e6}
button{font:inherit;padding:8px 12px;margin:2px;border:1px solid #999;background:#fff;border-radius:4px;cursor:pointer}
button.on{background:#191919;color:#fff}
button:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #257de0;outline-offset:2px}
.meta{color:#666;font-size:13px} textarea{width:100%;min-height:90px;font:inherit}
#status{font-size:13px;color:#666} .reasons button{display:block;width:100%;text-align:left}
</style></head><body>
<header><strong>Label sheet</strong><span id="who"></span><span id="prog"></span>
<button id="prev" aria-label="previous event">&larr; prev</button>
<button id="next" aria-label="next event">next &rarr;</button>
<span id="status" role="status" aria-live="polite"></span></header>
<main><div><img id="plot" alt=""><p class="meta" id="meta"></p></div>
<div><h2 style="font-size:16px;margin:0 0 6px">Is this a conflict?</h2>
<div role="group" aria-label="label"><button data-l="yes">Y: yes</button><button data-l="no">N: no</button>
<button data-l="unsure">U: unsure</button></div>
<h2 style="font-size:16px;margin:12px 0 6px">Reason</h2><div class="reasons" id="reasons"></div>
<label for="note"><h2 style="font-size:16px;margin:12px 0 6px">Note (what you saw)</h2></label>
<textarea id="note"></textarea><button id="save">Save (Enter)</button>
<p class="meta">Keys: Y/N/U, 1-7 reason, Enter save, arrows or J/K move. Saved after every change.</p></div></main>
<script>
const S = __DATA__;
let i = 0, cur = {};
const $ = id => document.getElementById(id);
const codes = Object.keys(S.reasons);
codes.forEach((c, k) => { const b = document.createElement('button'); b.dataset.r = c;
  b.textContent = (k + 1) + ' ' + c + ': ' + S.reasons[c]; $('reasons').append(b); });
function show() {
  const e = S.sheet[i], l = S.labels[e.event_id] || {};
  cur = {label: l.label || '', reason_code: l.reason_code || ''};
  $('plot').src = '/plot/' + encodeURIComponent(e.event_id);
  $('plot').alt = 'event ' + e.event_id + ' plot';
  $('meta').textContent = e.site + ' | ' + e.severity + ' | ' + e.conflict_type + ' | ' + e.event_id;
  $('note').value = l.note || '';
  $('who').textContent = 'labeller ' + S.labeller;
  $('prog').textContent = (i + 1) + ' / ' + S.sheet.length + ' (' + Object.keys(S.labels).length + ' labelled)';
  paint();
}
function paint() {
  document.querySelectorAll('[data-l]').forEach(b => b.classList.toggle('on', b.dataset.l === cur.label));
  document.querySelectorAll('[data-r]').forEach(b => b.classList.toggle('on', b.dataset.r === cur.reason_code));
}
async function save() {
  if (!cur.label || !cur.reason_code) { $('status').textContent = 'pick a label and a reason'; return; }
  const e = S.sheet[i];
  const r = await fetch('/label', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({event_id: e.event_id, label: cur.label, reason_code: cur.reason_code,
                          note: $('note').value})});
  const j = await r.json();
  if (r.ok) { S.labels[e.event_id] = j; $('status').textContent = 'saved ' + e.event_id; show(); }
  else $('status').textContent = 'not saved: ' + j.error;
}
function move(d) { i = Math.max(0, Math.min(S.sheet.length - 1, i + d)); $('status').textContent = ''; show(); }
document.addEventListener('click', ev => {
  const b = ev.target.closest('button'); if (!b) return;
  if (b.dataset.l) { cur.label = b.dataset.l; paint(); }
  else if (b.dataset.r) { cur.reason_code = b.dataset.r; paint(); }
  else if (b.id === 'save') save(); else if (b.id === 'next') move(1); else if (b.id === 'prev') move(-1);
});
document.addEventListener('keydown', ev => {
  if (ev.target === $('note')) { if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); save(); } return; }
  const k = ev.key.toLowerCase();
  if (k === 'y') cur.label = 'yes'; else if (k === 'n') cur.label = 'no'; else if (k === 'u') cur.label = 'unsure';
  else if (k >= '1' && k <= String(codes.length)) cur.reason_code = codes[+k - 1];
  else if (k === 'enter') return save();
  else if (k === 'arrowright' || k === 'j') return move(1); else if (k === 'arrowleft' || k === 'k') return move(-1);
  else return;
  paint();
});
show();
</script></body></html>"""


def make_handler(sheet: list[dict], labels_dir: Path, labeller: str):
    path = out_path(labels_dir, labeller)
    plots = {r["event_id"]: (labels_dir / r["plot_path"]).resolve() for r in sheet}

    class H(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if self.path == "/":
                data = {"sheet": sheet, "labels": load_labels(path), "reasons": REASONS, "labeller": labeller}
                # </ is escaped so no value in the sheet can close the script element
                page = PAGE.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
                return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            if self.path.startswith("/plot/"):
                p = plots.get(self.path.removeprefix("/plot/"))  # only plots named in the sheet
                if p and p.is_file():
                    return self._send(200, p.read_bytes(), "image/png")
            self._send(404, b"not found", "text/plain")

        def do_POST(self):  # noqa: N802
            if self.path != "/label":
                return self._send(404, b"not found", "text/plain")
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n > 10_000:
                    raise ValueError("request too large")
                req = json.loads(self.rfile.read(n))
                row = save_label(path, sheet, labeller, str(req.get("event_id", "")), str(req.get("label", "")),
                                 str(req.get("reason_code", "")), str(req.get("note", "")))
                self._send(200, json.dumps(row).encode(), "application/json")
            except (ValueError, json.JSONDecodeError) as e:
                self._send(400, json.dumps({"error": str(e)}).encode(), "application/json")

        def log_message(self, *a):  # keep the terminal quiet
            pass

    return H


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labeller", required=True, help="short id, e.g. B; writes data/labels/labels_<id>.csv")
    ap.add_argument("--labels-dir", type=Path, default=ROOT / "data" / "labels")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args(argv)
    sheet = read_sheet(args.labels_dir / "label_sheet.csv")
    out = out_path(args.labels_dir, args.labeller)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(sheet, args.labels_dir, args.labeller))
    print(f"labelling {len(sheet)} events as {args.labeller} -> {out}")
    print(f"open http://127.0.0.1:{args.port} (Ctrl+C stops)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
