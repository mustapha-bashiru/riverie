"""Node 5: transparent deterministic risk and evidence scoring."""

from enum import Enum
from typing import List
from pydantic import BaseModel, Field
from extractor import ClaimExtraction
from signal_engine import SignalAnalysisResult
from brave_search import ExternalEvidence
from config import LOW_RISK_MAX, HIGH_RISK_MIN
from consistency import ConsistencyAssessment
from investigation import CompletenessReport
from role_verification import RoleStatus, RoleVerification


class RiskLevel(str, Enum):
    LOW = "LOW RISK"
    MEDIUM = "HUMAN REVIEW / AMBIGUOUS"
    HIGH = "HIGH RISK"


class EvidenceItem(BaseModel):
    quote: str = Field(..., description="Verbatim quote from the job posting")
    finding: str = Field(..., description="Explanation of what this quote proves or indicates")
    risk_impact: str = Field(..., description="Impact on risk level (e.g., 'Increases risk significantly')")

class ScoreContribution(BaseModel):
    category: str
    points: int
    maximum: int
    explanation: str


class RiskAssessment(BaseModel):
    risk_score: int = Field(..., ge=0, le=100, description="Overall numerical risk score between 0 and 100")
    evidence_confidence: int = Field(..., ge=0, le=100, description="Confidence in available evidence, separate from risk")
    risk_level: RiskLevel = Field(..., description="Overall risk classification")
    primary_risk_driver: str = Field(..., description="Single biggest reason for this risk score")
    score_breakdown: List[ScoreContribution] = Field(default_factory=list)
    verified_evidence: List[EvidenceItem] = Field(
        default_factory=list, description="Verified facts present directly in the text"
    )
    unverified_unknowns: List[str] = Field(
        default_factory=list, description="Important missing facts (e.g. unverified company domain, no HR contact)"
    )
    recommended_action: str = Field(..., description="Clear, actionable advice for the job seeker")


SCORER_PROMPT = """You are the Risk Scorer & Evidence Verifier for JobShield AI.

Your role is to quantify the scam risk of a job posting by analyzing:
1. Extracted claims from Node 2
2. Detected scam signals from Node 3

Scoring Rules (defaults; the local policy may be configured through environment variables):
- 0-30: LOW RISK — Typical legitimate post, standard contact, realistic compensation.
- 31-69: HUMAN REVIEW / AMBIGUOUS — Contains unusual aspects, minor red flags, or missing key details.
- 70-100: HIGH RISK — Contains critical red flags (upfront fees, off-platform move like Telegram, extreme urgency, wild pay).

Evidence Separation Rule:
- Under verified_evidence: ONLY include direct verbatim quotes and what they explicitly prove.
- Under unverified_unknowns: List what CANNOT be verified from the text alone (e.g., identity unconfirmed, missing web domain)."""


def calculate_risk(claims: ClaimExtraction, signals: SignalAnalysisResult,
                   external: ExternalEvidence | None = None,
                   consistency: ConsistencyAssessment | None = None,
                   completeness: CompletenessReport | None = None,
                   role_verification: RoleVerification | None = None) -> RiskAssessment:
    """Score only structured signals using documented category weights."""
    # Category maxima intentionally total 100. These are policy weights, not learned values.
    maximums = {"Financial": 25, "Communication": 12, "Compensation": 15,
                "Identity/Security": 18, "Employer Verification": 10,
                "Urgency/Pressure": 8, "Behavioral": 7}
    factors = {"LOW": .2, "MEDIUM": .45, "HIGH": .75, "CRITICAL": 1.0}
    breakdown = []
    for category, maximum in maximums.items():
        items = [s for s in signals.signals if s.category.value == category]
        factor = max((factors[s.severity.value] * s.confidence for s in items), default=0)
        breakdown.append(ScoreContribution(category=category, points=round(maximum * factor), maximum=maximum,
            explanation=", ".join(s.signal_name for s in items) or "No supported signal detected."))
    suspicious_external = len(external.contradictory_evidence) if external else 0
    external_points = min(5, suspicious_external * 2)
    breakdown.append(ScoreContribution(
        category="External Evidence Risk", points=external_points, maximum=5,
        explanation=(f"{suspicious_external} suspicious external result(s) require review; snippets are not proof."
                     if suspicious_external else "No contradictory external evidence candidate was retrieved."),
    ))
    if consistency and consistency.risk_points:
        breakdown.append(ScoreContribution(
            category="Employer-Role Consistency", points=consistency.risk_points, maximum=20,
            explanation=consistency.summary,
        ))
    score = min(100, sum(item.points for item in breakdown))
    external_confidence = round((external.evidence_confidence if external and external.available else 0) * 100)
    confidence = min(100, 20 + len(claims.raw_evidence_quotes) * 7 + len(signals.signals) * 5 + round(external_confidence * .35))
    level = RiskLevel.LOW if score <= LOW_RISK_MAX else RiskLevel.HIGH if score >= HIGH_RISK_MIN else RiskLevel.MEDIUM
    ranked = sorted(breakdown, key=lambda item: item.points, reverse=True)
    driver = ranked[0].category if ranked and ranked[0].points else "No major risk driver identified"
    evidence = [EvidenceItem(quote=s.evidence_quote, finding=s.reason or s.description,
        risk_impact=f"{s.severity.value} {s.category.value} signal") for s in signals.signals]
    unknowns = []
    if not claims.company: unknowns.append("Employer identity was not stated.")
    if not external or not external.available: unknowns.append(external.status_message if external else "External verification unavailable.")
    if completeness:
        unknowns.extend(
            f"{item.label} is missing: {item.reason}"
            for item in completeness.items if item.status.value == "MISSING"
        )
    if consistency and consistency.outcome.value == "EMPLOYER_ROLE_MISMATCH":
        unknowns.append("Employer-role alignment requires human review.")
    if role_verification and role_verification.status == RoleStatus.ROLE_NOT_FOUND:
        unknowns.append("The advertised role was not independently located in the bounded set of public pages checked.")
    if role_verification and role_verification.status == RoleStatus.UNKNOWN:
        unknowns.extend(role_verification.limitations)
    action = ("Do not pay or send sensitive information; verify through independently confirmed employer channels." if score >= HIGH_RISK_MIN
              else "Proceed only after independent employer verification and human review." if score > LOW_RISK_MAX
              else "Few suspicious indicators were detected; continue normal independent verification.")
    return RiskAssessment(risk_score=score, evidence_confidence=confidence, risk_level=level,
        primary_risk_driver=driver, score_breakdown=breakdown, verified_evidence=evidence,
        unverified_unknowns=unknowns, recommended_action=action)


if __name__ == "__main__":
    from extractor import extract_claims
    from signal_engine import analyze_signals

    sample_post = (
        "Remote Data Entry — $1,000 per day with no experience required. "
        "Pay a $75 registration fee today to unlock your position. "
        "Contact us only through Telegram. Respond within 30 minutes to secure your slot."
    )

    claims = extract_claims(sample_post)
    signals = analyze_signals(claims)
    assessment = calculate_risk(claims, signals)

    print("--- NODE 4: RISK ASSESSMENT OUTPUT ---")
    print(assessment.model_dump_json(indent=2))