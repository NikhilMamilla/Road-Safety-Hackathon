"""The three published sample clips: where they come from and what is drawn on top of them.

All three files on Zenodo record 20276268 are screen recordings of a media player, not the
original drone files: a mouse cursor is visible and Del2.mp4 also shows the player's control bar.
The overlay rectangles below are screen-fixed pixels that must be ignored by stabilisation and
detection. Coordinates are (x0, y0, x1, y1) in the 1920 x 1080 frame.
"""

from __future__ import annotations

from dataclasses import dataclass, field

ZENODO_RECORD = 20276268


@dataclass(frozen=True)
class Clip:
    name: str
    file: str
    size: int
    md5: str
    gt_sites: tuple[str, ...]  # trajectory files that cover the area shown (one per direction)
    overlays: tuple[tuple[int, int, int, int], ...] = field(default_factory=tuple)
    shared_frame: bool = False  # True when the direction files share one coordinate frame (observed)
    note: str = ""


CLIPS: dict[str, Clip] = {
    "Del2": Clip(
        "Del2",
        "Del2.mp4",
        25102548,
        "83a9e66d1e098da4059201b1a0951bd6",
        ("DEL2", "DEL3"),
        overlays=((0, 920, 1920, 1080), (255, 140, 300, 190)),
        shared_frame=True,
        note="player bar reads 00:10:34 -> 00:10:52 of a 52:35 file titled M2_Min63",
    ),
    "Del4": Clip(
        "Del4",
        "Del4.mp4",
        22888851,
        "43074b321621efd782c95a2034318c4e",
        ("DEL4", "DEL5"),
        overlays=((255, 140, 300, 190),),
    ),
    "NDA": Clip(
        "NDA",
        "NDA.mp4",
        21353104,
        "d3fdbbc2bdd6ce218408f9d4cb7416e3",
        ("NDA_1", "NDA_2"),
        overlays=((245, 135, 290, 185),),
        shared_frame=True,
    ),
}
