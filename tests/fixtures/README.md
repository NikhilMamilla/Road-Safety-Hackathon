# Test fixtures — SYNTHETIC

Everything here is hand-made, tiny and **synthetic**. None of it is real traffic data or an excerpt of
the Zenodo datasets. Values are analytic (constant velocity) so tests can compare to exact numbers.

- `SYNTHETIC_semicolon_extra_cols.csv` — NDA-style header (`;` separated, size + angle columns) plus
  two extra columns (`Entry Gate`, `Exit Gate`) holding `NA`/blanks, one corrupt row and one row with a
  missing time. Track 1: motorcycle +x at 10 m/s. Track 2: car -x at 5 m/s (heading pi). Track 3: a
  0.4 s pedestrian track that must be dropped as too short.
- `SYNTHETIC_comma_no_angle.csv` — DEL5-style header (`,` separated, no size/angle columns, leading
  space before the type). Track 1: motorcycle +y that stops (heading must be held). Track 2: tuk-tuk -x.
