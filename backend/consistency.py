"""Evidence relationship matrix for employer, contact, role, and posting verification."""

from enum import Enum
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from brave_search import ExternalEvidence
from extractor import ClaimExtraction
from investigation import FREE_EMAIL_DOMAINS, SuppliedEvidence
from role_verification import RoleStatus, RoleVerification


class MatrixStatus(str, Enum):
    VERIFIED = "VERIFIED"
    CONSISTENT = "CONSISTENT"
    UNVERIFIED = "UNVERIFIED"
    NOT_FOUND = "NOT_FOUND"
    INCONSISTENT = "INCONSISTENT"
    CONTRADICTED = "CONTRADICTED"
    HIGH = "HIGH"
    LOW = "LOW"


class ConsistencyOutcome(str, Enum):
    STRONG_CONSISTENCY = "STRONG_CONSISTENCY"
    PLAUSIBLE = "PLAUSIBLE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    EMPLOYER_ROLE_MISMATCH = "EMPLOYER_ROLE_MISMATCH"
    CONTRADICTED = "CONTRADICTED"


class InvestigationDimension(BaseModel):
    key: str
    label: str
    status: MatrixStatus
    confidence: int = Field(..., ge=0, le=100)
    explanation: str
    evidence_urls: list[str] = Field(default_factory=list)


class ConsistencyAssessment(BaseModel):
    outcome: ConsistencyOutcome
    confidence: int = Field(..., ge=0, le=100)
    summary: str
    dimensions: list[InvestigationDimension]
    risk_points: int = Field(0, ge=0, le=20)


def _host(value: str | None) -> str | None:
    if not value:
        return None
    candidate = value.lower().strip()
    if "@" in candidate:
        candidate = candidate.rsplit("@", 1)[-1]
    if "://" in candidate:
        candidate = urlparse(candidate).hostname or ""
    return candidate.removeprefix("www.") or None


def assess_consistency(claims: ClaimExtraction, external: ExternalEvidence,
                       supplied: SuppliedEvidence | None = None,
                       role_verification: RoleVerification | None = None) -> ConsistencyAssessment:
    supplied = supplied or SuppliedEvidence()
    official = [e for e in external.evidence if e.status in {"official", "role verified"}]
    official_urls = [e.source for e in official if e.source]
    domain_verified = any(e.status in {"official", "role verified"} for e in external.evidence)
    role_verified = any(e.status == "role verified" for e in external.evidence)
    role_found = bool(role_verification and role_verification.matched_url)
    role_results = [e for e in external.evidence if e.evidence_type == "role"]
    contradictions = external.contradictory_evidence

    recruiter = supplied.recruiter_email or next(iter(claims.emails), None)
    recruiter_domain = _host(recruiter)
    contact_matches = bool(recruiter_domain and external.domain and recruiter_domain == external.domain)
    contact_free = recruiter_domain in FREE_EMAIL_DOMAINS if recruiter_domain else False

    employer_status = MatrixStatus.VERIFIED if domain_verified and claims.company else MatrixStatus.UNVERIFIED
    domain_status = MatrixStatus.VERIFIED if domain_verified else MatrixStatus.UNVERIFIED
    contact_status = (MatrixStatus.CONSISTENT if contact_matches else
                      MatrixStatus.UNVERIFIED if recruiter else MatrixStatus.NOT_FOUND)
    role_status = (MatrixStatus.VERIFIED if role_found or role_verified else
                   MatrixStatus.NOT_FOUND if role_verification and role_verification.status == RoleStatus.ROLE_NOT_FOUND else
                   MatrixStatus.UNVERIFIED)

    if domain_verified and role_found:
        alignment_status = MatrixStatus.CONSISTENT
        outcome = ConsistencyOutcome.STRONG_CONSISTENCY
        risk_points = 0
        summary = "The employer/domain relationship and advertised role are supported by official-domain evidence."
    elif domain_verified and claims.job_title and (role_results or role_verification):
        alignment_status = MatrixStatus.UNVERIFIED
        outcome = ConsistencyOutcome.PLAUSIBLE
        risk_points = 0
        summary = "The employer appears legitimate, but this specific role was not independently verified on an official source."
    else:
        alignment_status = MatrixStatus.UNVERIFIED
        outcome = ConsistencyOutcome.INSUFFICIENT_EVIDENCE
        risk_points = 0
        summary = "There is not enough supported evidence to determine whether the employer and advertised role align."

    stale_statuses = {RoleStatus.CLOSED, RoleStatus.EXPIRED, RoleStatus.DEADLINE_PASSED,
                      RoleStatus.POSITION_FILLED, RoleStatus.NOT_ACCEPTING, RoleStatus.ARCHIVED}
    if role_verification and role_verification.status in stale_statuses:
        alignment_status = MatrixStatus.CONTRADICTED
        outcome = ConsistencyOutcome.CONTRADICTED
        risk_points = 8
        summary = (f"The employer appears legitimate, but the official role listing is marked "
                   f"{role_verification.status.value}. This suggests a stale or misleading "
                   "advertisement, not necessarily a fraudulent employer.")

    if contradictions:
        summary += " Separate search results contain scam or impersonation language and should be inspected as leads, not treated as proof."

    dimensions = [
        InvestigationDimension(key="employer", label="Employer", status=employer_status,
            confidence=80 if employer_status == MatrixStatus.VERIFIED else 30,
            explanation="Employer identity is linked to official-domain evidence." if employer_status == MatrixStatus.VERIFIED else "Employer identity has not been independently verified.", evidence_urls=official_urls),
        InvestigationDimension(key="domain", label="Domain", status=domain_status,
            confidence=85 if domain_verified else 25,
            explanation="Search evidence was retrieved from the claimed domain." if domain_verified else "No official-domain result established the domain relationship.", evidence_urls=official_urls),
        InvestigationDimension(key="recruiter", label="Recruiter", status=contact_status,
            confidence=75 if contact_matches else 25 if recruiter else 0,
            explanation=("Recruiter email uses the supplied employer domain." if contact_matches else
                         "A free email address does not establish employer affiliation." if contact_free else
                         "Recruiter identity remains unverified."), evidence_urls=[]),
        InvestigationDimension(key="job_posting", label="Job posting", status=role_status,
            confidence=85 if role_found or role_verified else 30 if external.available else 10,
            explanation=(role_verification.summary if role_verification else ("The role was located on the claimed official domain." if role_verified else "The role was not independently located on an official source; this is absence, not proof of fraud.")),
            evidence_urls=([role_verification.matched_url] if role_verification and role_verification.matched_url else [e.source for e in role_results if e.source])),
        InvestigationDimension(key="role_alignment", label="Role alignment", status=alignment_status,
            confidence=80 if role_found or role_verified else 35,
            explanation=summary, evidence_urls=official_urls),
        InvestigationDimension(key="external_evidence", label="External evidence",
            status=MatrixStatus.HIGH if external.evidence_confidence >= .6 else MatrixStatus.LOW,
            confidence=round(external.evidence_confidence * 100), explanation=external.status_message,
            evidence_urls=[e.source for e in external.evidence if e.source]),
    ]
    confidence = round(sum(item.confidence for item in dimensions) / len(dimensions))
    return ConsistencyAssessment(outcome=outcome, confidence=confidence, summary=summary,
                                 dimensions=dimensions, risk_points=risk_points)