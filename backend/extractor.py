"""
JobShield AI — Node 2: Claim Extractor

Converts a raw job posting into the fixed JSON schema defined in
docs/PROMPT_WORKFLOW.md. This node does NOT judge legitimacy — it only
extracts what is literally present in the text. Downstream nodes (signal
analyst, scorer, adversarial reviewer) depend on this being faithful.
"""

import os
from typing import List, Optional
import google.generativeai as genai
from config import LLM_API_KEY, MODEL_NAME

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from utils import generate_structured_content

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

GEMINI_API_KEY = LLM_API_KEY
GEMINI_MODEL = MODEL_NAME

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)


class ClaimExtraction(BaseModel):
    job_title: Optional[str] = Field(None, description="Job title as stated, or null if absent")
    company: Optional[str] = Field(None, description="Company/employer name as stated, or null if absent")
    compensation: Optional[str] = Field(None, description="Pay/compensation exactly as stated, or null")
    location: Optional[str] = Field(None, description="Location or remote status as stated, or null")
    application_channel: Optional[str] = Field(None, description="How to apply, as stated")
    contact_channels: List[str] = Field(default_factory=list, description="Contact methods mentioned, e.g. Telegram, WhatsApp, email")
    emails: List[str] = Field(default_factory=list, description="Email addresses literally present")
    urls: List[str] = Field(default_factory=list, description="Any URLs present in the text")
    payment_requests: List[str] = Field(default_factory=list, description="Any request for the applicant to pay money, fees, or buy equipment")
    identity_requests: List[str] = Field(default_factory=list, description="Any request for ID, bank details, or sensitive personal data")
    urgency_claims: List[str] = Field(default_factory=list, description="Any urgency/pressure language, e.g. 'apply within 30 minutes'")
    employer_claims: List[str] = Field(default_factory=list, description="Claims made about the employer's legitimacy, size, or reputation")
    hiring_process_claims: List[str] = Field(default_factory=list, description="Claims about the hiring process, e.g. 'no interview needed'")
    domain_names: List[str] = Field(default_factory=list, description="Domains literally present in URLs and email addresses")
    raw_evidence_quotes: List[str] = Field(default_factory=list, description="Short exact quotes from the posting that support the fields above")


EXTRACTOR_SYSTEM_PROMPT = """You are the Claim Extractor for JobShield AI, a job-scam risk assessment system.

Your ONLY job is to extract what is literally present in the job posting text below,
into the required JSON schema. You do NOT decide whether the job is legitimate or a scam.

STRICT RULE: Never infer, assume, or add a fact that is not present in the input.
If a field is not mentioned, return null (for single fields) or an empty list
(for list fields). Do not guess a company's legitimacy, do not fill in a plausible
compensation figure, do not invent contact details.

For raw_evidence_quotes, pull short exact substrings from the posting (a few words
to one sentence each) that back up the other fields you extracted — these are used
downstream as evidence citations, so they must be verbatim from the input."""


def extract_claims(job_posting_text: str) -> ClaimExtraction:
    if not GEMINI_API_KEY:
        raise RuntimeError("LLM unavailable: configure LLM_API_KEY or GEMINI_API_KEY.")
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
        system_instruction=EXTRACTOR_SYSTEM_PROMPT,
    )

    return generate_structured_content(
        model,
        f'JOB POSTING:\n"""\n{job_posting_text}\n"""',
        ClaimExtraction,
        system_prompt=EXTRACTOR_SYSTEM_PROMPT,
    )


if __name__ == "__main__":
    sample = (
        "Remote Data Entry — $1,000 per day with no experience. "
        "Pay a $75 registration fee today to unlock your position. "
        "Contact us only through Telegram. Respond within 30 minutes to secure your slot."
    )
    result = extract_claims(sample)
    print(result.model_dump_json(indent=2))