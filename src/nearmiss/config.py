"""Typed configuration loaded from config/default.yaml."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from nearmiss.schema import VType

# repo layout: <root>/src/nearmiss/config.py and <root>/config/default.yaml
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "default.yaml"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ResampleCfg(_Model):
    dt: float = Field(0.1, gt=0)
    min_track_s: float = Field(1.0, ge=0)


class HeadingCfg(_Model):
    half_window: int = Field(3, ge=1)
    min_disp_m: float = Field(0.3, gt=0)


class Footprint(_Model):
    w: float = Field(gt=0)
    l: float = Field(gt=0)  # noqa: E741 - matches the tidy-table column name


class QualityCfg(_Model):
    max_speed_ms: float = Field(40.0, gt=0)
    edge_margin_m: float = Field(10.0, ge=0)
    time_margin_s: float = Field(1.0, ge=0)
    id_switch_max_gap_s: float = Field(1.0, gt=0)
    id_switch_max_dist_m: float = Field(5.0, gt=0)
    max_gap_s: float = Field(0.5, gt=0)
    duplicate_dist_m: float = Field(0.3, gt=0)
    duplicate_min_frames: int = Field(10, ge=1)


class KinematicsCfg(_Model):
    method: str = Field("savgol", pattern="^(savgol|moving_average)$")
    window_s: float = Field(0.7, gt=0)
    polyorder: int = Field(2, ge=1)
    min_moving_speed_ms: float = Field(0.5, ge=0)


class PairsCfg(_Model):
    pair_radius_m: float = Field(25.0, gt=0)
    all_pairs: bool = False
    exclude_unreliable_heading: bool = True
    exclude_id_switch_tracks: bool = True
    chunk_s: float = Field(600.0, gt=0)
    batch_size: int = Field(200_000, ge=1000)


class PetCfg(_Model):
    cell_m: float = Field(0.5, gt=0)
    max_s: float = Field(5.0, gt=0)
    window_pad_s: float = Field(3.0, ge=0)
    following_angle_deg: float = Field(10.0, ge=0)
    include_following: bool = False
    sample_correction: bool = True


class LateralCfg(_Model):
    same_direction_max_deg: float = Field(30.0, gt=0)
    lat_long_window_m: float = Field(2.0, ge=0)
    close_pass_lateral_m: float = Field(0.5, gt=0)


class MetricsCfg(_Model):
    footprint_scale: float = Field(1.0, gt=0)
    ttc_horizon_s: float = Field(6.0, gt=0)
    min_gap_m: float = Field(0.1, gt=0)
    min_closing_speed_ms: float = Field(0.5, ge=0)
    pet: PetCfg = PetCfg()
    lateral: LateralCfg = LateralCfg()


class SeverityCfg(_Model):
    serious_ttc_s: float = 1.5
    serious_pet_s: float = 1.0
    moderate_ttc_s: float = 3.0
    moderate_pet_s: float = 2.0


class TypesCfg(_Model):
    same_direction_max_deg: float = 30.0
    merging_max_deg: float = 60.0
    crossing_max_deg: float = 150.0


class ConflictsCfg(_Model):
    ttc_minor_s: float = Field(3.0, gt=0)
    pet_minor_s: float = Field(2.0, gt=0)
    drac_threshold_ms2: float = Field(3.35, gt=0)
    merge_gap_s: float = Field(0.5, ge=0)
    short_track_s: float = Field(3.0, ge=0)
    severity: SeverityCfg = SeverityCfg()
    percentiles: tuple[float, float] = (5.0, 15.0)
    types: TypesCfg = TypesCfg()


class Config(_Model):
    resample: ResampleCfg = ResampleCfg()
    heading: HeadingCfg = HeadingCfg()
    footprint_fallback: dict[str, Footprint]
    quality: QualityCfg = QualityCfg()
    kinematics: KinematicsCfg = KinematicsCfg()
    pairs: PairsCfg = PairsCfg()
    metrics: MetricsCfg = MetricsCfg()
    conflicts: ConflictsCfg = ConflictsCfg()

    def with_overrides(self, overrides: dict) -> Config:
        """A copy with nested values replaced, e.g. cfg.with_overrides({"metrics": {"footprint_scale": 1.2}})."""
        return Config.model_validate(_deep_update(self.model_dump(), overrides))

    @field_validator("footprint_fallback")
    @classmethod
    def _all_classes(cls, v: dict[str, Footprint]) -> dict[str, Footprint]:
        missing = {t.value for t in VType} - set(v)
        unknown = set(v) - {t.value for t in VType}
        if missing or unknown:
            raise ValueError(f"footprint_fallback needs all vtypes: missing={sorted(missing)}, extra={sorted(unknown)}")
        return v


def _deep_update(base: dict, new: dict) -> dict:
    out = dict(base)
    for k, v in new.items():
        out[k] = _deep_update(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_config(path: str | Path | None = None) -> Config:
    """Load a config file: `path`, else $NEARMISS_CONFIG, else the repo's config/default.yaml."""
    p = Path(path or os.environ.get("NEARMISS_CONFIG") or DEFAULT_CONFIG_PATH)
    with p.open(encoding="utf-8") as fh:
        return Config.model_validate(yaml.safe_load(fh) or {})
