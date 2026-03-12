"""
config.py - Central configuration for Credit Decisioning Engine
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent

class Config:
    # LLM
    LLM_PROVIDER       = os.getenv("LLM_PROVIDER", "openai")
    OPENAI_API_KEY     = os.getenv("OPENAI_API_KEY", "")
    ANTHROPIC_API_KEY  = os.getenv("ANTHROPIC_API_KEY", "")
    LLM_MODEL          = "gpt-4o"           # swap to claude-3-5-sonnet-20241022 if using Anthropic

    # Search
    SERP_API_KEY       = os.getenv("SERP_API_KEY", "")
    USE_DUCKDUCKGO     = os.getenv("USE_DUCKDUCKGO", "true").lower() == "true"

    # Storage
    UPLOAD_DIR         = Path(os.getenv("UPLOAD_DIR", "./data/uploads"))
    OUTPUT_DIR         = Path(os.getenv("OUTPUT_DIR", "./data/outputs"))
    VECTOR_DB_DIR      = BASE_DIR / "data" / "vectordb"

    # App
    APP_HOST           = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT           = int(os.getenv("APP_PORT", 8000))
    DEBUG              = os.getenv("DEBUG", "true").lower() == "true"
    MAX_FILE_SIZE_MB   = int(os.getenv("MAX_FILE_SIZE_MB", 50))

    # Risk thresholds
    RISK_THRESHOLDS = {
        "low":    (75, 100),
        "medium": (50, 74),
        "high":   (0,  49),
    }

    INTEREST_RATES = {
        "low":    9.0,
        "medium": 11.5,
        "high":   14.0,
    }

    # Create dirs on startup
    @classmethod
    def init_dirs(cls):
        for d in [cls.UPLOAD_DIR, cls.OUTPUT_DIR, cls.VECTOR_DB_DIR]:
            d.mkdir(parents=True, exist_ok=True)

config = Config()
config.init_dirs()