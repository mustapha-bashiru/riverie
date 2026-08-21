"""Evidence-calibrated decision and human-review policy for JobShield."""

from enum import Enum
from typing import List

from pydantic import BaseModel, Field

from baseline import BaselineAssessment
from extractor import ClaimExtraction
from signal_engine import SignalAnalysisResult
from scorer import RiskAssessment
from adversarial import AdversarialReview
from config import HIGH_RISK_MIN, LOW_RISK_MAX, MATERIAL_DISAGREEMENT_THRESHOLD


MAX_ADVERSARIAL_ADJUSTMENT = 12


class JobLabel(str, Enum):
    LEGIT = "LEGIT"
    AMBIGUOUS = "AMBIGUOUS"
    SCAM = "SCAM"


class EvidenceSufficiency(str, Enum):
    SUFFICIENT = "SUFFICIENT"
    LIMITED = "LIMITED"
    INSUFFICIENT = "INSUFFICIENT"


class ReviewDecision(BaseModel):
    final_risk_score: int = Field(..., ge=0, le=100)
    classification: JobLabel
    confidence_score: int = Field(..., ge=0, le=100)
    evidence_sufficiency: EvidenceSufficiency
    human_review_required: bool
    review_reasons: List[str] = Field(default_factory=list)
    assessment_notice: str = (
        "JobShield provides a risk assessment, not a definitive determination of fraud."
    )


class VerdictChangeExplanation(BaseModel):
    materially_disagreed: bool
    score_difference: int
    summary: str
    baseline_concerns: List[str] = Field(default_factory=list)
    workflow_evidence: List[str] = Field(default_factory=list)
    absent_high_risk_signals: List[str] = Field(default_factory=list)


def label_for_score(score: int) -> JobLabel:
    if score <= LOW_RISK_MAX:
        return JobLabel.LEGIT
    if score >= HIGH_RISK_MIN:
        return JobLabel.SCAM
    return JobLabel.AMBIGUOUS


def final_workflow_score(assessment: RiskAssessment, review: AdversarialReview) -> int:
    """Apply an adversarial recommendation without allowing it to erase direct evidence.

    The reviewer is intentionally an LLM, while the initial score is produced from
    transparent, deterministic category weights. Its adjustment is therefore bounded.
    Strong financial evidence also establishes a minimum review-band score.
    """
    if review.adjusted_risk_score is None or review.verdict_upheld:
        return assessment.risk_score

    lower_bound = max(0, assessment.risk_score - MAX_ADVERSARIAL_ADJUSTMENT)
    upper_bound = min(100, assessment.risk_score + MAX_ADVERSARIAL_ADJUSTMENT)
    proposed = max(lower_bound, min(upper_bound, review.adjusted_risk_score))

    financial_points = next(
        (item.points for item in assessment.score_breakdown if item.category == "Financial"),
        0,
    )
    # Direct high-severity financial requests must remain visible as material risk.
    if financial_points >= 20:
        proposed = max(proposed, 60)
    elif financial_points >= 15:
        proposed = max(proposed, 45)
    return proposed


def build_review_decision(
    baseline: BaselineAssessment,
    claims: ClaimExtraction,
    signals: SignalAnalysisResult,
    assessment: RiskAssessment,
    review: AdversarialReview,
) -> ReviewDecision:
    """Apply a transparent local policy; this does not claim human approval."""
    score = final_workflow_score(assessment, review)
    evidence_count = len(assessment.verified_evidence) + len(claims.raw_evidence_quotes)
    has_identifying_detail = bool(claims.company or claims.urls or claims.job_title)

    if evidence_count >= 3 or (evidence_count >= 2 and has_identifying_detail):
        sufficiency = EvidenceSufficiency.SUFFICIENT
    elif evidence_count >= 1 or has_identifying_detail:
        sufficiency = EvidenceSufficiency.LIMITED
    else:
        sufficiency = EvidenceSufficiency.INSUFFICIENT

    reasons: List[str] = []
    if LOW_RISK_MAX < score < HIGH_RISK_MIN:
        reasons.append(f"Risk score falls in the {LOW_RISK_MAX + 1}-{HIGH_RISK_MIN - 1} ambiguity band.")
    if sufficiency == EvidenceSufficiency.INSUFFICIENT:
        reasons.append("The posting contains insufficient direct evidence for an automated decision.")
    if abs(baseline.risk_score - score) >= MATERIAL_DISAGREEMENT_THRESHOLD:
        reasons.append("The baseline and evidence-first workflow materially disagree.")
    if review.adjusted_risk_score is not None and not review.verdict_upheld:
        reasons.append("Adversarial review recommended changing the initial workflow score.")
    if assessment.evidence_confidence < 50:
        reasons.append("Evidence confidence is below the 50% review threshold.")
    if review.challenge_result in {"WEAKENED", "REJECTED", "HUMAN REVIEW"}:
        reasons.append(f"Adversarial review result is {review.challenge_result}.")

    confidence = assessment.evidence_confidence
    if sufficiency == EvidenceSufficiency.LIMITED:
        confidence -= 12
    elif sufficiency == EvidenceSufficiency.INSUFFICIENT:
        confidence -= 28
    if LOW_RISK_MAX < score < HIGH_RISK_MIN:
        confidence -= 10
    if abs(baseline.risk_score - score) >= MATERIAL_DISAGREEMENT_THRESHOLD:
        confidence -= 8

    return ReviewDecision(
        final_risk_score=score,
        classification=label_for_score(score),
        confidence_score=max(0, min(100, confidence)),
        evidence_sufficiency=sufficiency,
        human_review_required=bool(reasons),
        review_reasons=reasons,
    )


def explain_verdict_change(
    baseline: BaselineAssessment,
    claims: ClaimExtraction,
    signals: SignalAnalysisResult,
    decision: ReviewDecision,
) -> VerdictChangeExplanation:
    difference = decision.final_risk_score - baseline.risk_score
    material = abs(difference) >= MATERIAL_DISAGREEMENT_THRESHOLD or label_for_score(baseline.risk_score) != decision.classification
    workflow_evidence = [signal.evidence_quote for signal in signals.signals[:4]]
    absent = []
    if not claims.payment_requests:
        absent.append("No applicant payment request was extracted.")
    if not claims.identity_requests:
        absent.append("No premature identity or banking-data request was extracted.")
    if not claims.urgency_claims:
        absent.append("No urgency or pressure language was extracted.")
    if not any(channel.lower() in {"telegram", "whatsapp"} for channel in claims.contact_channels):
        absent.append("No Telegram or WhatsApp communication redirect was extracted.")

    if not material:
        summary = "Both approaches reached a broadly similar risk assessment based on the available evidence."
    elif difference < 0:
        summary = (
            "JobShield reduced the risk score because the structured review found fewer direct high-risk "
            "signals than the baseline inference suggested."
        )
    else:
        summary = (
            "JobShield increased the risk score because the structured review identified direct evidence "
            "that materially raises concern."
        )

    return VerdictChangeExplanation(
        materially_disagreed=material,
        score_difference=difference,
        summary=summary,
        baseline_concerns=baseline.identified_issues,
        workflow_evidence=workflow_evidence,
        absent_high_risk_signals=absent,
    )