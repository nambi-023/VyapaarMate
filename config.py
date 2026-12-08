"""Single source of configuration for VyapaarMate.

`matcher.py` and `order_engine.py` now read these values, so the duplicate
thresholds from S0 are gone. `tests/test_config.py` still guards the numbers.
"""

from __future__ import annotations

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Decision thresholds.
MATCH_THRESHOLD = 0.70
CONFIRM_THRESHOLD = 0.50
# When the top two candidates are this close, the desk asks instead of guessing.
AMBIGUITY_MARGIN = 0.04
# A confirmed alias or exact catalogue name is worth this much extra similarity.
ALIAS_BONUS = 0.05
# When exactly one SKU matches an alias (a local name the shop taught the desk),
# that is stronger evidence than a cosine score, so it gets this floor.
ALIAS_FLOOR = 0.78

# Superlinked SIE.
SIE_MODEL = "BAAI/bge-m3"
SIE_BASE_URL = "https://api.superlinked.com"

# Input limits (guard layer).
MAX_MESSAGE_CHARS = 600
MAX_QUANTITY = 1000
MAX_ITEMS = 12

# Data locations.
CATALOGUE_PATH = BASE_DIR / "products.json"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "vyapaarmate.db"
EMBEDDING_CACHE_PATH = DATA_DIR / "embeddings.json"
ALIASES_PATH = DATA_DIR / "aliases.json"

# Benchmark artefacts.
BENCHMARK_DIR = BASE_DIR / "benchmarks"
BENCHMARK_DATASET_PATH = BENCHMARK_DIR / "dataset.json"
BENCHMARK_REPORT_PATH = BENCHMARK_DIR / "reports" / "report.json"

# Seeded demo fixtures. These are labelled as demo data in the UI and the docs.
DEMO_BUSINESS_NAME = "Sri Lakshmi Stores"
DEMO_BUSINESS_TYPE = "retailer"
DEMO_USER_NAME = "Owner"
DISTRIBUTOR_TYPE = "distributor"
