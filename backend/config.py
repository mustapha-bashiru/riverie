"""Environment-driven provider configuration for JobShield."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME") or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash-lite"
BRAVE_SEARCH_API_KEY = os.getenv("BRAVE_SEARCH_API_KEY")
BRAVE_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"

# Decision/scoring policy is configurable without changing code. Defaults preserve
# the documented 0-30 / 31-69 / 70-100 review bands.
LOW_RISK_MAX = int(os.getenv("LOW_RISK_MAX", "30"))
HIGH_RISK_MIN = int(os.getenv("HIGH_RISK_MIN", "70"))
MATERIAL_DISAGREEMENT_THRESHOLD = int(os.getenv("MATERIAL_DISAGREEMENT_THRESHOLD", "15"))

if not 0 <= LOW_RISK_MAX < HIGH_RISK_MIN <= 100:
    raise ValueError("LOW_RISK_MAX and HIGH_RISK_MIN must define ordered thresholds within 0-100.")
if MATERIAL_DISAGREEMENT_THRESHOLD < 0:
    raise ValueError("MATERIAL_DISAGREEMENT_THRESHOLD cannot be negative.")

def missing_configuration() -> list[str]:
    missing = []
    if not LLM_API_KEY:
        missing.append("LLM_API_KEY (or legacy GEMINI_API_KEY/GROQ_API_KEY)")
    return missing