
import json
from pathlib import Path
from typing import Any


# Locate the project root independently of the terminal's working directory.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "pricing_rules.json"


def validate_pricing_config(config: Any) -> None:
    """
    Validate the basic structure of the pricing configuration.
    """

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


def load_pricing_config(
    config_path: Path = DEFAULT_CONFIG_PATH,
) -> dict[str, Any]:
    """
    Load the pricing configuration from a JSON file
    and validate its basic structure.
    """

    with config_path.open("r", encoding="utf-8") as file:
        config = json.load(file)

    validate_pricing_config(config)

    return config
