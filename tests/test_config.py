import pytest
import yaml
from pydantic import ValidationError

from nearmiss.config import DEFAULT_CONFIG_PATH, load_config
from nearmiss.schema import VType


def test_default_config_loads():
    c = load_config()
    assert c.resample.dt == 0.1 and c.resample.min_track_s == 1.0
    assert set(c.footprint_fallback) == {v.value for v in VType}
    assert c.quality.max_speed_ms == 40.0


def test_overrides_and_validation(tmp_path):
    base = yaml.safe_load(DEFAULT_CONFIG_PATH.read_text())
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump({**base, "resample": {"min_track_s": 2.5}}))
    assert load_config(p).resample.min_track_s == 2.5
    p.write_text(yaml.safe_dump({**base, "resample": {"dt": -1}}))
    with pytest.raises(ValidationError):
        load_config(p)
    p.write_text(yaml.safe_dump({**base, "typo_key": 1}))
    with pytest.raises(ValidationError):
        load_config(p)
    base["footprint_fallback"].pop("bus")
    p.write_text(yaml.safe_dump(base))
    with pytest.raises(ValidationError, match="bus"):
        load_config(p)
