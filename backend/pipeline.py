"""
JobShield AI — Pipeline Orchestrator

Chains Node 2 -> Node 3 -> Node 4 -> Node 5 into a single execution pipeline,
and runs the Single-Prompt Baseline in parallel for direct benchmarking.
"""

import time
from typing import Optional
from pydantic import BaseModel, Field

from baseline import analyze_baseline, BaselineAssessment
from extractor import extract_claims, ClaimExtraction
from normalization import normalize_input, NormalizedInput
from brave_search import investigate, ExternalEvidence
from signal_engine import analyze_signals, SignalAnalysisResult
from scorer import calculate_risk, RiskAssessment
from adversarial import run_adversarial_review, AdversarialReview
from synthesis import synthesize, FinalSynthesis
from decision import (
    ReviewDecision,
    VerdictChangeExplanation,
    build_review_decision,
    explain_verdict_change,
)
from consistency import assess_consistency, ConsistencyAssessment
from role_verification import RoleVerification, verify_role
from investigation import (
    assess_completeness,
    merge_evidence,
    CompletenessReport,
    SuppliedEvidence,
)


class JobShieldPipelineOutput(BaseModel):
    raw_text: str = Field(..., description="Original raw job posting text")
    baseline: BaselineAssessment = Field(..., description="Single-prompt baseline assessment")
    baseline_execution_time_sec: float = Field(..., description="Time taken for single prompt run")
    normalized_input: NormalizedInput = Field(..., description="Node 1: normalized input")
    
    # Workflow Stage Outputs
    claims: ClaimExtraction = Field(..., description="Node 2: Structured claim extraction")
    signals: SignalAnalysisResult = Field(..., description="Node 3: Detected scam signals")
    external_evidence: ExternalEvidence = Field(..., description="Node 4: Brave investigation")
    role_verification: RoleVerification = Field(..., description="Bounded official and ATS role verification")
    investigation_completeness: CompletenessReport = Field(..., description="Evidence availability and missing inputs")
    consistency_assessment: ConsistencyAssessment = Field(..., description="Employer, contact, and role relationship matrix")
    initial_assessment: RiskAssessment = Field(..., description="Node 5: Quantified risk score & evidence")
    adversarial_review: AdversarialReview = Field(..., description="Node 6: Stress test")
    final_synthesis: FinalSynthesis = Field(..., description="Node 7: bounded final synthesis")
    review_decision: ReviewDecision = Field(..., description="Transparent human-review gate")
    verdict_change: VerdictChangeExplanation = Field(..., description="Why the two approaches agree or differ")
    
    workflow_execution_time_sec: float = Field(..., description="Total time taken for multi-stage workflow")


def run_jobshield_pipeline(job_posting_text: str, supplied_evidence: SuppliedEvidence | None = None,
                           extracted_claims: ClaimExtraction | None = None) -> JobShieldPipelineOutput:
    """Runs both the single-prompt baseline and the full JobShield multi-stage workflow."""
    
    # 1. Run Single-Prompt Baseline
    t0_base = time.time()
    baseline_result = analyze_baseline(job_posting_text)
    t1_base = time.time()
    baseline_duration = round(t1_base - t0_base, 2)

    # 2. Run JobShield Multi-Stage Workflow
    t0_wf = time.time()
    
    # Node 1: Normalize input; Node 2: extract claims
    normalized = normalize_input(job_posting_text)
    claims = extracted_claims.model_copy(deep=True) if extracted_claims else extract_claims(normalized.normalized_text)
    claims.emails = list(dict.fromkeys(claims.emails + normalized.emails))
    claims.urls = list(dict.fromkeys(claims.urls + normalized.urls))
    claims.domain_names = list(dict.fromkeys(claims.domain_names + normalized.domain_names))
    supplied = supplied_evidence or SuppliedEvidence()
    completeness = assess_completeness(claims, supplied)
    investigation_claims = merge_evidence(claims, supplied)
    
    # Node 3: Identify Scam Signals
    signals = analyze_signals(claims)
    
    # Node 4: External evidence; Node 5: deterministic scoring
    external = investigate(investigation_claims)
    role_verification = verify_role(investigation_claims, external)
    consistency = assess_consistency(investigation_claims, external, supplied, role_verification)
    assessment = calculate_risk(claims, signals, external, consistency, completeness, role_verification)
    
    # Nodes 6-7: adversarial challenge and bounded synthesis
    review = run_adversarial_review(claims, signals, assessment, consistency)
    final = synthesize(assessment, review, external)
    decision = build_review_decision(baseline_result, claims, signals, assessment, review)
    verdict_change = explain_verdict_change(baseline_result, claims, signals, decision)
    
    t1_wf = time.time()
    workflow_duration = round(t1_wf - t0_wf, 2)

    return JobShieldPipelineOutput(
        raw_text=job_posting_text,
        baseline=baseline_result,
        baseline_execution_time_sec=baseline_duration,
        normalized_input=normalized,
        claims=claims,
        signals=signals,
        external_evidence=external,
        role_verification=role_verification,
        investigation_completeness=completeness,
        consistency_assessment=consistency,
        initial_assessment=assessment,
        adversarial_review=review,
        final_synthesis=final,
        review_decision=decision,
        verdict_change=verdict_change,
        workflow_execution_time_sec=workflow_duration,
    )


if __name__ == "__main__":
    sample_post = (
        "Remote Data Entry — $1,000 per day with no experience required. "
        "Pay a $75 registration fee today to unlock your position. "
        "Contact us only through Telegram. Respond within 30 minutes to secure your slot."
    )

    print("--- RUNNING JOBSHIELD PIPELINE ---")
    results = run_jobshield_pipeline(sample_post)
    print(f"Baseline Time: {results.baseline_execution_time_sec}s")
    print(f"Workflow Time: {results.workflow_execution_time_sec}s")
    print(f"Workflow Final Verdict Upheld? {results.adversarial_review.verdict_upheld}")