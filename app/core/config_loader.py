
import json
import math
from pathlib import Path
from typing import Any


# Locate the project root independently of the terminal's working directory.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "pricing_rules.json"


def validate_discount_rule(rule: Any) -> None:
    """Validate the structure and values of one discount rule."""

    if not isinstance(rule, dict):
        raise ValueError("Each discount rule must be a JSON object.")

    required_fields = [
        "id",
        "name",
        "type",
        "value",
        "priority",
        "is_active",
        "is_exclusive",
        "conditions",
    ]

    for field in required_fields:
        if field not in rule:
            raise ValueError(
                f"Missing required discount rule field: '{field}'."
            )

    if not isinstance(rule["id"], str) or not rule["id"].strip():
        raise ValueError("Discount rule 'id' must be a non-empty string.")

    if not isinstance(rule["name"], str) or not rule["name"].strip():
        raise ValueError("Discount rule 'name' must be a non-empty string.")

    if rule["type"] not in ("percentage", "fixed_amount"):
        raise ValueError(
            "Discount type must be 'percentage' or 'fixed_amount'."
        )

    value = rule["value"]

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Discount value must be a number.")

    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Discount value must be a positive finite number.")

    if value <= 0:
        raise ValueError("Discount value must be a positive finite number.")

    if rule["type"] == "percentage" and value > 100:
        raise ValueError("Percentage discount cannot exceed 100.")

    priority = rule["priority"]

    if isinstance(priority, bool) or not isinstance(priority, int):
        raise ValueError("Discount priority must be an integer.")

    if priority < 0:
        raise ValueError("Discount priority cannot be negative.")

    if not isinstance(rule["is_active"], bool):
        raise ValueError("'is_active' must be a boolean.")

    if not isinstance(rule["is_exclusive"], bool):
        raise ValueError("'is_exclusive' must be a boolean.")

    if not isinstance(rule["conditions"], dict):
        raise ValueError("'conditions' must be a JSON object.")


def validate_coupon_rule(rule: Any) -> None:
    """Validate the structure and values of one coupon rule."""

    if not isinstance(rule, dict):
        raise ValueError("Each coupon rule must be a JSON object.")

    required_fields = [
        "id",
        "code",
        "name",
        "type",
        "value",
        "is_active",
        "conditions",
    ]

    for field in required_fields:
        if field not in rule:
            raise ValueError(
                f"Missing required coupon rule field: '{field}'."
            )

    if not isinstance(rule["id"], str) or not rule["id"].strip():
        raise ValueError("Coupon rule 'id' must be a non-empty string.")

    if not isinstance(rule["code"], str) or not rule["code"].strip():
        raise ValueError("Coupon code must be a non-empty string.")

    if not isinstance(rule["name"], str) or not rule["name"].strip():
        raise ValueError("Coupon rule 'name' must be a non-empty string.")

    if rule["type"] not in ("percentage", "fixed_amount"):
        raise ValueError(
            "Coupon type must be 'percentage' or 'fixed_amount'."
        )

    value = rule["value"]

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Coupon value must be a number.")

    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Coupon value must be a positive finite number.")

    if value <= 0:
        raise ValueError("Coupon value must be a positive finite number.")

    if rule["type"] == "percentage" and value > 100:
        raise ValueError("Percentage coupon cannot exceed 100.")

    if not isinstance(rule["is_active"], bool):
        raise ValueError("'is_active' must be a boolean.")

    if not isinstance(rule["conditions"], dict):
        raise ValueError("'conditions' must be a JSON object.")


def validate_gst_slab(slab: Any) -> None:
    """Validate the structure and values of one GST slab."""

    if not isinstance(slab, dict):
        raise ValueError("Each GST slab must be a JSON object.")

    required_fields = ["id", "rate"]

    for field in required_fields:
        if field not in slab:
            raise ValueError(
                f"Missing required GST slab field: '{field}'."
            )

    if not isinstance(slab["id"], str) or not slab["id"].strip():
        raise ValueError("GST slab 'id' must be a non-empty string.")

    rate = slab["rate"]

    if isinstance(rate, bool) or not isinstance(rate, (int, float)):
        raise ValueError("GST rate must be a number.")

    if isinstance(rate, float) and not math.isfinite(rate):
        raise ValueError("GST rate must be between 0 and 100.")

    if rate < 0 or rate > 100:
        raise ValueError("GST rate must be between 0 and 100.")


def validate_pricing_config(config: Any) -> None:
    """Validate the overall pricing configuration."""

    if not isinstance(config, dict):
        raise ValueError("Pricing configuration must be a JSON object.")

    required_sections = [
        "schema_version",
        "discount_rules",
        "coupon_rules",
        "gst_slabs",
    ]

    for section in required_sections:
        if section not in config:
            raise ValueError(
                f"Missing required configuration section: '{section}'."
            )

    version = config["schema_version"]

    if isinstance(version, bool) or not isinstance(version, int):
        raise ValueError("'schema_version' must be an integer.")

    if version != 1:
        raise ValueError(f"Unsupported schema version: {version}.")

    list_sections = [
        "discount_rules",
        "coupon_rules",
        "gst_slabs",
    ]

    for section in list_sections:
        if not isinstance(config[section], list):
            raise ValueError(
                f"'{section}' must be a JSON array."
            )

    # Validate discount rules and prevent duplicate IDs.
    discount_ids = set()

    for rule in config["discount_rules"]:
        validate_discount_rule(rule)

        rule_id = rule["id"]

        if rule_id in discount_ids:
            raise ValueError(
                f"Duplicate discount rule ID: '{rule_id}'."
            )

        discount_ids.add(rule_id)

    # Validate coupon rules and prevent duplicate IDs.
    coupon_ids = set()

    for rule in config["coupon_rules"]:
        validate_coupon_rule(rule)

        coupon_id = rule["id"]

        if coupon_id in coupon_ids:
            raise ValueError(
                f"Duplicate coupon rule ID: '{coupon_id}'."
            )

        coupon_ids.add(coupon_id)

    # Validate GST slabs and prevent duplicate IDs.
    gst_ids = set()

    for slab in config["gst_slabs"]:
        validate_gst_slab(slab)

        slab_id = slab["id"]

        if slab_id in gst_ids:
            raise ValueError(
                f"Duplicate GST slab ID: '{slab_id}'."
            )

        gst_ids.add(slab_id)


def load_pricing_config(
    config_path: Path = DEFAULT_CONFIG_PATH,
) -> dict[str, Any]:
    """Load and validate pricing configuration from a JSON file."""

    with config_path.open("r", encoding="utf-8") as file:
        config = json.load(file)

    validate_pricing_config(config)

    return config