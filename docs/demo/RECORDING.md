# Recording guide

## Setup (once)

```powershell
pip install -e ".[dev,io,plots]"
cd dashboard
npm install
npm run build:release
npm run preview          # leave running: http://localhost:4173
```

## Capture settings

- 1920×1080, 30 fps, H.264 MP4. Record with OBS (display capture) or Windows Game Bar.
- Browser: one window, full screen (F11), zoom **125%**, light theme, no bookmarks bar, no extensions.
- Terminal: second window, font 20 pt or larger, short prompt (`function prompt { "> " }` in
  PowerShell), cleared with `cls`, virtual environment already active.
- Fonts ship with the site, so no installation is needed and it looks the same offline.
- Cursor: normal size, highlight clicks if the recorder can. Move slowly and stop on what you name.
- Audio: record narration separately, in a quiet room, then lay it over the screen capture. This
  makes retakes cheap.

## Take the screen in segments

Record each row of `SHOTLIST.md` as its own clip with 2 s of stillness at both ends, then cut
together. Load each page once before recording it, so no "Loading data…" is on camera.

## Checklist before every take

- [ ] Badge reads **SIX-SITE RESULTS**, not SAMPLE.
- [ ] Notifications off (Focus assist on). Chat and mail closed.
- [ ] No personal names, email, tokens or other tabs visible; terminal path does not show a user name.
- [ ] `results/sample` run works (do one dry run, then `cls`).
- [ ] Replay opens on the 7:26 event (reload `/sites/DEL3` with no query string).
- [ ] Narration matches `SCRIPT.md`; no unplanned claims.
- [ ] Final file is 2:00 or shorter, checked in the file properties, not by feel.
- [ ] Watch once with the sound off (is it still clear?) and once with it only.
- [ ] Data credit visible: footer of the first dashboard shot or an end card:
      "Data: Ali, Rao, Bhaskar, Chatterjee, Zenodo, CC BY 4.0".

## Rehearsal timing

Fill in during two read-throughs. Re-cut if any section is more than 3 s over.

| Section | Budget | Planned words | Rehearsal 1 | Rehearsal 2 | Final |
|---|---|---|---|---|---|
| Problem | 20 s | about 40 | | | |
| Product working | 70 s | about 150 | | | |
| Impact and next steps | 25 s (max 30) | about 60 | | | |
| **Total** | **115 s (max 120)** | about 250 | | | |
