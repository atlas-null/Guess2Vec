"""Shared defaults for the local training pipeline."""

from pathlib import Path

TRAINING_DIR = Path(__file__).resolve().parent
DATA_DIR = TRAINING_DIR / "data"
WIKIPEDIA_DIR = DATA_DIR / "wikipedia"
ORIGINAL_DIR = WIKIPEDIA_DIR / "original"
TOKENIZED_DIR = WIKIPEDIA_DIR / "tokenized"
METADATA_DIR = WIKIPEDIA_DIR / "metadata"
MODEL_DIR = TRAINING_DIR / "models"
EXPORT_DIR = TRAINING_DIR.parent / "static" / "data"

CORPORA = ("agriculture", "general")
SEED = 42
PROJECT_BUDGET_BYTES = 40_000_000_000  # Planning target, not an enforced quota.
WIKIPEDIA_DATASET = "wikimedia/wikipedia"
WIKIPEDIA_CONFIG = "20231101.en"
AGRICULTURE_ROOT = "Category:Agriculture"
WIKIPEDIA_REVISION = "b04c8d1ceb2f5cd4588862100d08de323dccfbaa"

WORD2VEC_DEFAULTS = dict(vector_size=150, window=5, min_count=5, negative=5,
                         epochs=10, workers=4, seed=SEED, sample=1e-4)
