"""
JobShield AI — Single-Prompt Baseline

Runs a direct, single-prompt assessment on a raw job posting.
This serves as the benchmark to compare against JobShield's multi-stage workflow.
"""

import os
from typing import List, Optional
import google.generativeai as genai
from config import LLM_API_KEY, MODEL_NAME
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from utils import generate_structured_content

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


GEMINI_API_KEY = LLM_API_KEY
GEMINI_MODEL = MODEL_NAME

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)


class BaselineAssessment(BaseModel):
    risk_score: int = Field(..., description="Overall risk score from 0 (safe) to 100 (scam)")
    verdict: str = Field(..., description="Verdict: LOW RISK, MEDIUM RISK, or HIGH RISK")
    explanation: str = Field(..., description="General explanation of why the job post is or isn't a scam")
    identified_issues: List[str] = Field(default_factory=list, description="List of issues found in single pass")


BASELINE_PROMPT = """You are a job scam detector. 

Analyze the following job posting and determine if it is a scam.
Provide a risk score between 0 and 100, a verdict (LOW RISK, MEDIUM RISK, HIGH RISK), 
a brief general explanation, and a list of key issues identified."""


def analyze_baseline(job_posting_text: str) -> BaselineAssessment:
    """Evaluates a job posting using a single prompt (Baseline approach)."""
    if not GEMINI_API_KEY:
        raise RuntimeError("LLM unavailable: configure LLM_API_KEY or GEMINI_API_KEY.")
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
        system_instruction=BASELINE_PROMPT,
    )

    return generate_structured_content(
        model,
        f"JOB POSTING:\n\"\"\"\n{job_posting_text}\n\"\"\"",
        BaselineAssessment,
        system_prompt=BASELINE_PROMPT,
        temperature=0.2,
    )


if __name__ == "__main__":
    sample = (
        "Remote Data Entry — $1,000 per day with no experience. "
        "Pay a $75 registration fee today to unlock your position. "
        "Contact us only through Telegram. Respond within 30 minutes to secure your slot."
    )
    result = analyze_baseline(sample)
    print("--- SINGLE PROMPT BASELINE OUTPUT ---")
    print(result.model_dump_json(indent=2))