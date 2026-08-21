"""
JobShield AI — Node 5: Adversarial Reviewer

Acts as a self-critique agent. Instructed to aggressively challenge and attempt
to disprove the findings of Node 4 before generating the final synthesis.
"""

import os
import json
from typing import List, Optional
import google.generativeai as genai
from config import LLM_API_KEY, MODEL_NAME
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from utils import generate_structured_content

from extractor import ClaimExtraction
from signal_engine import SignalAnalysisResult
from scorer import RiskAssessment
from consistency import ConsistencyAssessment

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

GEMINI_API_KEY = LLM_API_KEY
GEMINI_MODEL = MODEL_NAME

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)


class CounterArgument(BaseModel):
    point: str = Field(..., description="The signal or claim being challenged")
    plausible_legitimate_explanation: str = Field(
        ..., description="A reasonable non-scam explanation for this signal, if any exists"
    )
    validity_score: int = Field(
        ..., ge=1, le=5, description="How strong is this counter-argument? (1=weak/unlikely, 5=very strong)"
    )


class AdversarialReview(BaseModel):
    challenge_result: str = Field("HUMAN REVIEW", description="UPHELD, WEAKENED, REJECTED, or HUMAN REVIEW")
    arguments_against: List[str] = Field(default_factory=list)
    arguments_supporting: List[str] = Field(default_factory=list)
    missing_evidence: List[str] = Field(default_factory=list)
    recommended_adjustment: str = Field("")
    confidence: float = Field(0.5, ge=0, le=1)
    initial_verdict_challenged: str = Field(..., description="Summary of the assessment being stress-tested")
    counter_arguments: List[CounterArgument] = Field(
        default_factory=list, description="Plausible alternative explanations for identified flags"
    )
    verdict_upheld: bool = Field(
        ..., description="True if initial verdict stands after challenge; False if score should be adjusted"
    )
    adjusted_risk_score: Optional[int] = Field(
        None, ge=0, le=100, description="Revised score if adjusted, or null if upheld"
    )
    final_synthesis: str = Field(
        ..., description="Final nuanced statement explaining why the risk assessment held up or changed"
    )


ADVERSARIAL_PROMPT = """You are the Adversarial Reviewer for JobShield AI.

Your job is NOT to agree with previous stages. Your job is to stress-test and try to DISPROVE the risk assessment from Node 4.

Instructions:
1. Examine the initial Risk Score and signals.
2. Formulate counter-arguments: Is there ANY legitimate business reason why a standard employer might make these claims or use these channels?
3. Evaluate whether these counter-arguments actually invalidate the risk finding.
4. Decide whether a legitimate explanation weakens confidence or supports a small score adjustment.
5. Provide a final synthesis that reflects both the primary risk signals and the stress test result.
Return challenge_result as UPHELD, WEAKENED, REJECTED, or HUMAN REVIEW. Explicitly list arguments against and supporting the assessment, missing evidence, recommended adjustment, and confidence.

Be rigorous. Missing external verification may weaken confidence, but it does not negate literal evidence in the posting. Never remove a directly quoted high-severity financial or identity signal. Any proposed score change must be modest and specifically justified. If an upfront fee is requested, can it be justified as a standard licensing fee? If pay is high, could it be project-based instead of daily? If after questioning, the risk remains overwhelming (e.g. asking for $75 via Telegram), uphold the verdict but explicitly state why the defense failed."""


def run_adversarial_review(
    claims: ClaimExtraction, signals: SignalAnalysisResult, initial_assessment: RiskAssessment,
    consistency: ConsistencyAssessment | None = None,
) -> AdversarialReview:
    """Executes Node 5 adversarial stress testing on Node 4 output."""
    if not GEMINI_API_KEY:
        raise RuntimeError("LLM unavailable: configure LLM_API_KEY or GEMINI_API_KEY.")
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
        system_instruction=ADVERSARIAL_PROMPT,
    )

    payload = {
        "claims": claims.model_dump(),
        "signals": signals.model_dump(),
        "initial_assessment": initial_assessment.model_dump(),
        "employer_role_consistency": consistency.model_dump() if consistency else None,
    }

    return generate_structured_content(
        model,
        f"INITIAL ANALYSIS TO CHALLENGE:\n{json.dumps(payload, indent=2)}",
        AdversarialReview,
        system_prompt=ADVERSARIAL_PROMPT,
        temperature=0.2,
    )


if __name__ == "__main__":
    from extractor import extract_claims
    from signal_engine import analyze_signals
    from scorer import calculate_risk

    sample_post = (
        "Remote Data Entry — $1,000 per day with no experience required. "
        "Pay a $75 registration fee today to unlock your position. "
        "Contact us only through Telegram. Respond within 30 minutes to secure your slot."
    )

    claims = extract_claims(sample_post)
    signals = analyze_signals(claims)
    assessment = calculate_risk(claims, signals)
    review = run_adversarial_review(claims, signals, assessment)

    print("--- NODE 5: ADVERSARIAL REVIEW OUTPUT ---")
    print(review.model_dump_json(indent=2))