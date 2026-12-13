"""Video -> trajectories for the nearmiss engine.

Top-down (nadir) drone video is turned into the same tidy `tracks` table that `nearmiss` builds from
the published trajectory CSVs: detect road users, track them, convert pixels to metres, write the
table through `nearmiss.io.load_tracks`. The engine itself is never modified.

Modules that need OpenCV or PyTorch import them lazily, so the geometry, alignment, tracking and
table code (and their tests) run with the base `nearmiss` dependencies only.
"""

__version__ = "0.1.0"
