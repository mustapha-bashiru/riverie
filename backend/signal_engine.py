"""
JobShield AI — Node 3: Scam Signal Engine

Takes extracted structured claims from Node 2 (ClaimExtraction) and categorizes
specific risk signals, evaluating severity and evidence tags.
"""

import os
from urllib.parse import urlparse
from typing import List, Optional
from enum import Enum
import google.generativeai as genai
from config import LLM_API_KEY, MODEL_NAME
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from utils import generate_structured_content
from extractor import ClaimExtraction

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

GEMINI_API_KEY = LLM_API_KEY
GEMINI_MODEL = MODEL_NAME

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)


class SignalCategory(str, Enum):
    FINANCIAL = "Financial"
    IDENTITY = "Identity/Security"
    BEHAVIORAL = "Behavioral"
    PLATFORM = "Communication"
    COMPENSATION = "Compensation"
    EMPLOYER = "Employer Verification"
    URGENCY = "Urgency/Pressure"


class SignalSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ScamSignal(BaseModel):
    category: SignalCategory = Field(..., description="Category of the detected signal")
    signal_name: str = Field(..., description="Short title for the signal, e.g., 'Upfront Registration Fee'")
    description: str = Field(..., description="Detailed explanation of why this claim constitutes a scam signal")
    severity: SignalSeverity = Field(..., description="Severity of the detected signal")
    evidence_quote: str = Field(..., description="Exact quote from extracted evidence supporting this signal")
    reason: str = Field("", description="Why this evidence raises concern without claiming proof")
    confidence: float = Field(0.5, ge=0, le=1, description="Confidence that the signal is supported")


class SignalAnalysisResult(BaseModel):
    signals: List[ScamSignal] = Field(default_factory=list, description="All detected scam signals")
    total_signals_detected: int = Field(0, description="Count of detected scam signals")
    has_critical_signals: bool = Field(False, description="True if any signal is rated CRITICAL")


SIGNAL_ENGINE_PROMPT = """You are the Scam Signal Engine for JobShield AI.

Your role is to analyze structured claims extracted from a job posting and detect scam signals across these categories:
1. Financial (upfront fees, equipment purchases, gift cards, crypto requests)
2. Identity (excessive ID requests, banking/credential collection early in process)
3. Behavioral (unrealistic urgency, extreme pressure, 'limited slots', no interview required)
4. Platform (moving communications off-platform to Telegram/WhatsApp, suspicious channels)
5. Compensation (unrealistic pay rate relative to effort/experience required)
6. Employer Verification (missing/inconsistent employer, suspicious or mismatched domain)
7. Urgency/Pressure (artificial deadlines, guaranteed employment/income)

For every signal detected:
- Pinpoint the exact evidence quote from the extracted claims.
- Classify the category and severity (LOW, MEDIUM, HIGH, CRITICAL).
- Explain the reason cautiously and provide confidence from 0 to 1.

If a claim is standard or benign (e.g., standard work-from-home remote location, normal application via company site), do NOT flag it as a scam signal."""


FREE_EMAIL_DOMAINS = {
    "gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com",
    "aol.com", "proton.me", "protonmail.com",
}


def _host(value: str) -> str:
    """Return a comparable registrable-looking host without claiming ownership."""
    candidate = value.strip().lower()
    if "@" in candidate:
        candidate = candidate.rsplit("@", 1)[-1]
    if "://" in candidate:
        candidate = urlparse(candidate).hostname or ""
    return candidate.removeprefix("www.").strip(". ,;)")


def _add_domain_consistency_signals(claims: ClaimExtraction, result: SignalAnalysisResult) -> None:
    """Add reproducible context signals; a mismatch is risk evidence, never proof."""
    email_domains = {_host(email) for email in claims.emails if _host(email)}
    url_domains = {_host(url) for url in claims.urls if _host(url)}
    stated_domains = {_host(domain) for domain in claims.domain_names if _host(domain)}
    company_domains = (url_domains | stated_domains) - email_domains
    existing = {signal.signal_name for signal in result.signals}

    for email in claims.emails:
        email_domain = _host(email)
        mismatch = company_domains and all(
            email_domain != domain and not email_domain.endswith(f".{domain}")
            for domain in company_domains
        )
        if mismatch and "Employer/email domain mismatch" not in existing:
            result.signals.append(ScamSignal(
                category=SignalCategory.EMPLOYER,
                signal_name="Employer/email domain mismatch",
                description=f"The contact domain {email_domain} does not match the posting domain(s): {', '.join(sorted(company_domains))}.",
                severity=SignalSeverity.MEDIUM,
                evidence_quote=email,
                reason="A mismatched contact domain warrants independent verification but does not establish fraud.",
                confidence=0.95,
            ))
            existing.add("Employer/email domain mismatch")
        elif (
            email_domain in FREE_EMAIL_DOMAINS
            and claims.company
            and "Personal email for a named employer" not in existing
        ):
            result.signals.append(ScamSignal(
                category=SignalCategory.PLATFORM,
                signal_name="Personal email for a named employer",
                description=f"The named employer uses a free-provider contact address ({email_domain}).",
                severity=SignalSeverity.LOW,
                evidence_quote=email,
                reason="This can be legitimate, especially for small organizations, but merits verification through an independent channel.",
                confidence=0.9,
            ))
            existing.add("Personal email for a named employer")


def analyze_signals(claims: ClaimExtraction, max_retries: int = 3) -> SignalAnalysisResult:
    """Processes Node 2 claims and returns categorized scam signals with retry logic."""
    if not GEMINI_API_KEY:
        raise RuntimeError("LLM unavailable: configure LLM_API_KEY or GEMINI_API_KEY.")
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
        system_instruction=SIGNAL_ENGINE_PROMPT,
    )

    prompt_content = f"EXTRACTED CLAIMS FROM NODE 2:\n{claims.model_dump_json(indent=2)}"

    result = generate_structured_content(
        model,
        prompt_content,
        SignalAnalysisResult,
        system_prompt=SIGNAL_ENGINE_PROMPT,
        max_attempts=max_retries,
    )
    _add_domain_consistency_signals(claims, result)
    result.total_signals_detected = len(result.signals)
    result.has_critical_signals = any(
        signal.severity == SignalSeverity.CRITICAL for signal in result.signals
    )
    return result


if __name__ == "__main__":
    from extractor import extract_claims

    sample_post = (
        "Remote Data Entry — $1,000 per day with no experience required. "
        "Pay a $75 registration fee today to unlock your position. "
        "Contact us only through Telegram. Respond within 30 minutes to secure your slot."
    )
    
    print("--- Running Node 2: Extractor ---")
    extracted_claims = extract_claims(sample_post)
    
    print("\n--- Running Node 3: Signal Engine ---")
    signal_results = analyze_signals(extracted_claims)
    print(signal_results.model_dump_json(indent=2))