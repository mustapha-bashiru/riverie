"""Node 7: bounded final synthesis from prior structured outputs only."""
from pydantic import BaseModel, Field
from scorer import RiskAssessment
from adversarial import AdversarialReview
from brave_search import ExternalEvidence
from config import HIGH_RISK_MIN, LOW_RISK_MAX
from decision import final_workflow_score

class FinalSynthesis(BaseModel):
    final_risk_score: int = Field(..., ge=0, le=100)
    verdict: str
    primary_driver: str
    supporting_signals: list[str] = Field(default_factory=list)
    external_evidence_summary: str
    adversarial_result: str
    uncertainties: list[str] = Field(default_factory=list)
    recommended_action: str
    human_review_required: bool

def synthesize(assessment: RiskAssessment, review: AdversarialReview,
               external: ExternalEvidence) -> FinalSynthesis:
    score = final_workflow_score(assessment, review)
    verdict = "LOW RISK" if score <= LOW_RISK_MAX else "HIGH RISK" if score >= HIGH_RISK_MIN else "HUMAN REVIEW / AMBIGUOUS"
    review_required = LOW_RISK_MAX < score < HIGH_RISK_MIN or assessment.evidence_confidence < 50 or review.challenge_result in {"WEAKENED", "REJECTED", "HUMAN REVIEW"}
    action = (
        "Do not send money or sensitive information until the employer and payment process have been independently verified."
        if score >= HIGH_RISK_MIN
        else "Proceed only after independent employer verification and human review."
        if score > LOW_RISK_MAX
        else "Few suspicious indicators were detected; continue normal independent verification."
    )
    return FinalSynthesis(final_risk_score=score, verdict=verdict,
        primary_driver=assessment.primary_risk_driver,
        supporting_signals=[x.explanation for x in assessment.score_breakdown if x.points > 0],
        external_evidence_summary=(
            f"{external.status_message} Evidence candidates: {len(external.evidence)}; "
            f"suspicious/contradictory candidates: {len(external.contradictory_evidence)}."
        ),
        adversarial_result=review.challenge_result,
        uncertainties=assessment.unverified_unknowns + review.missing_evidence,
        recommended_action=action,
        human_review_required=review_required)