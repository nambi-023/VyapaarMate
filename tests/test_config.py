"""config.py is the single source of thresholds, and matcher.py must agree."""

from __future__ import annotations

from pathlib import Path

import config
import matcher

ROOT = Path(__file__).resolve().parent.parent


def test_matcher_reads_thresholds_from_config():
    source = (ROOT / "matcher.py").read_text(encoding="utf-8")
    assert "import config" in source
    # No second copy of the numbers may survive in matcher.py.
    assert "0.70" not in source
    assert "0.50" not in source


def test_matching_defaults_come_from_config():
    from services import matching

    defaults = matching.decide.__kwdefaults__ or {}
    assert defaults["match_threshold"] == config.MATCH_THRESHOLD
    assert defaults["confirm_threshold"] == config.CONFIRM_THRESHOLD
    assert defaults["margin"] == config.AMBIGUITY_MARGIN
    assert config.MATCH_THRESHOLD == 0.70
    assert config.CONFIRM_THRESHOLD == 0.50
    assert config.AMBIGUITY_MARGIN == 0.04


def test_model_and_endpoint_match_matcher():
    assert config.SIE_MODEL == matcher.MODEL == "BAAI/bge-m3"
    assert config.SIE_BASE_URL == "https://api.superlinked.com"


def test_catalogue_path_points_at_the_real_file():
    assert config.CATALOGUE_PATH == ROOT / "products.json"
    assert config.CATALOGUE_PATH.is_file()


def test_alias_file_is_present_and_covers_every_sku():
    import json

    aliases = json.loads(config.ALIASES_PATH.read_text(encoding="utf-8"))["aliases"]
    catalogue = json.loads(config.CATALOGUE_PATH.read_text(encoding="utf-8"))
    assert {product["id"] for product in catalogue} == set(aliases)
