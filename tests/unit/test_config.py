"""E01-REQ-09: config hash over canonical JSON."""

import pytest

from substituterank.common.config import config_sha256

pytestmark = pytest.mark.unit


def test_config_hash_is_key_order_independent():
    expected = "d3626ac30a87e6f7a6428233b3c68299976865fa5508e4267c5415c76af7a772"
    assert config_sha256({"b": 1, "a": 2}) == expected
    assert config_sha256({"a": 2, "b": 1}) == expected
    cfg = {"seed": 13, "locale": "us", "conflict_rule": "majority"}
    assert config_sha256(cfg) == "faffc998c9d66fc0b6051e47cfe198400c4d21bb68c317a4b34e8613f84e8c85"
    assert config_sha256({**cfg, "seed": 14}) != config_sha256(cfg)


@pytest.mark.parametrize("config", [{"conflict_rule": "vote"}, {}])
def test_conflict_rule_must_be_drop_or_majority(config):
    from substituterank.data_processing.preprocess import ConfigError, validate_config

    with pytest.raises(ConfigError, match=r"conflict_rule.*drop, majority"):
        validate_config(config)
