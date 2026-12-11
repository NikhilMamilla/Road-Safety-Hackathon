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


class Config(_Model):
    resample: ResampleCfg = ResampleCfg()
    heading: HeadingCfg = HeadingCfg()
    footprint_fallback: dict[str, Footprint]
    quality: QualityCfg = QualityCfg()

    @field_validator("footprint_fallback")
    @classmethod
    def _all_classes(cls, v: dict[str, Footprint]) -> dict[str, Footprint]:
        missing = {t.value for t in VType} - set(v)
        unknown = set(v) - {t.value for t in VType}
        if missing or unknown:
            raise ValueError(f"footprint_fallback needs all vtypes: missing={sorted(missing)}, extra={sorted(unknown)}")
        return v


def load_config(path: str | Path | None = None) -> Config:
    """Load a config file: `path`, else $NEARMISS_CONFIG, else the repo's config/default.yaml."""
    p = Path(path or os.environ.get("NEARMISS_CONFIG") or DEFAULT_CONFIG_PATH)
    with p.open(encoding="utf-8") as fh:
        return Config.model_validate(yaml.safe_load(fh) or {})
