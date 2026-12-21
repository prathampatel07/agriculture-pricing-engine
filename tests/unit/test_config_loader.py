
import json

import pytest

from app.core.config_loader import (
    load_pricing_config,
    validate_pricing_config,
)


@pytest.fixture
def valid_config():
    return {
        "schema_version": 1,
        "discount_rules": [],
        "coupon_rules": [],
        "gst_slabs": [],
    }


def test_load_valid_configuration():
    config = load_pricing_config()

    assert config["schema_version"] == 1
    assert config["discount_rules"] == []
    assert config["coupon_rules"] == []
    assert config["gst_slabs"] == []


def test_valid_configuration_passes_validation(valid_config):
    validate_pricing_config(valid_config)


def test_missing_schema_version_is_rejected(valid_config):
    del valid_config["schema_version"]

    with pytest.raises(ValueError, match="schema_version"):
        validate_pricing_config(valid_config)


def test_missing_discount_rules_is_rejected(valid_config):
    del valid_config["discount_rules"]

    with pytest.raises(ValueError, match="discount_rules"):
        validate_pricing_config(valid_config)


def test_discount_rules_must_be_a_list(valid_config):
    valid_config["discount_rules"] = {}

    with pytest.raises(ValueError, match="discount_rules"):
        validate_pricing_config(valid_config)


def test_unsupported_schema_version_is_rejected(valid_config):
    valid_config["schema_version"] = 2

    with pytest.raises(ValueError, match="Unsupported schema version"):
        validate_pricing_config(valid_config)


def test_boolean_schema_version_is_rejected(valid_config):
    valid_config["schema_version"] = True

    with pytest.raises(ValueError, match="schema_version"):
        validate_pricing_config(valid_config)


def test_invalid_json_is_rejected(tmp_path):
    config_file = tmp_path / "invalid.json"
    config_file.write_text("{ invalid json }", encoding="utf-8")

    with pytest.raises(json.JSONDecodeError):
        load_pricing_config(config_file)


def test_missing_config_file_is_rejected(tmp_path):
    config_file = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError):
        load_pricing_config(config_file)

