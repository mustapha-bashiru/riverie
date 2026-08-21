"""Resumable investigation state and deterministic evidence-completeness policy."""

from datetime import datetime, timezone
from enum import Enum
from threading import RLock
from typing import Optional
from urllib.parse import urlparse
from uuid import uuid4

from pydantic import BaseModel, Field

from extractor import ClaimExtraction


FREE_EMAIL_DOMAINS = {
    "gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com",
    "aol.com", "proton.me", "protonmail.com",
}


class InvestigationStatus(str, Enum):
    NEEDS_EVIDENCE = "NEEDS_EVIDENCE"
    INVESTIGATING = "INVESTIGATING"
    COMPLETE = "COMPLETE"


class EvidenceStatus(str, Enum):
    FOUND = "FOUND"
    MISSING = "MISSING"
    NOT_CHECKED = "NOT_CHECKED"


class EvidenceImportance(str, Enum):
    REQUIRED = "REQUIRED"
    HIGH_VALUE = "HIGH_VALUE"
    OPTIONAL = "OPTIONAL"


class SuppliedEvidence(BaseModel):
    company_website: Optional[str] = None
    recruiter_email: Optional[str] = None
    recruiter_phone: Optional[str] = None
    original_job_url: Optional[str] = None


class CompletenessItem(BaseModel):
    key: str
    label: str
    status: EvidenceStatus
    importance: EvidenceImportance
    value: Optional[str] = None
    reason: str
    next_action: Optional[str] = None


class EvidenceRequest(BaseModel):
    headline: str = "JobShield needs additional information"
    message: str
    requested_fields: list[str] = Field(default_factory=list)
    items: list[CompletenessItem] = Field(default_factory=list)
    can_continue: bool = True
    recommendation: str


class CompletenessReport(BaseModel):
    score: int = Field(..., ge=0, le=100)
    items: list[CompletenessItem]
    missing_fields: list[str]
    material_evidence_missing: bool
    request: Optional[EvidenceRequest] = None


class InvestigationCase(BaseModel):
    investigation_id: str = Field(default_factory=lambda: str(uuid4()))
    status: InvestigationStatus = InvestigationStatus.NEEDS_EVIDENCE
    posting_text: str
    claims: ClaimExtraction
    supplied_evidence: SuppliedEvidence = Field(default_factory=SuppliedEvidence)
    completeness: CompletenessReport
    analysis: Optional[dict] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def _host(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    candidate = value.strip().lower()
    if "@" in candidate:
        candidate = candidate.rsplit("@", 1)[-1]
    if "://" not in candidate and "/" in candidate:
        candidate = f"https://{candidate}"
    if "://" in candidate:
        candidate = urlparse(candidate).hostname or ""
    return candidate.removeprefix("www.").strip(". ,;)") or None


def merge_evidence(claims: ClaimExtraction, supplied: SuppliedEvidence) -> ClaimExtraction:
    """Merge user-provided investigation leads without treating them as posting quotes."""
    merged = claims.model_copy(deep=True)
    if supplied.recruiter_email:
        merged.emails = list(dict.fromkeys([*merged.emails, supplied.recruiter_email.strip()]))
    for url in (supplied.company_website, supplied.original_job_url):
        if url:
            merged.urls = list(dict.fromkeys([*merged.urls, url.strip()]))
    domains = [*merged.domain_names]
    for value in (supplied.company_website, supplied.original_job_url, supplied.recruiter_email):
        host = _host(value)
        if host:
            domains.append(host)
    merged.domain_names = list(dict.fromkeys(domains))
    return merged


def assess_completeness(claims: ClaimExtraction, supplied: SuppliedEvidence) -> CompletenessReport:
    merged = merge_evidence(claims, supplied)
    non_free_domains = [d for d in (_host(x) for x in merged.domain_names) if d and d not in FREE_EMAIL_DOMAINS]
    employer_value = claims.company
    domain_value = _host(supplied.company_website) or next(iter(non_free_domains), None)
    email_value = supplied.recruiter_email or next(iter(merged.emails), None)
    phone_value = supplied.recruiter_phone
    original_url = supplied.original_job_url

    definitions = [
        ("employer_identity", "Employer identity", employer_value, EvidenceImportance.HIGH_VALUE,
         "The employer name anchors company and role searches.", "Provide the employer or company name in the posting."),
        ("company_website", "Company website/domain", domain_value, EvidenceImportance.REQUIRED,
         "An official domain allows employer and careers-page verification.", "Provide the company website or official domain."),
        ("recruiter_email", "Recruiter email", email_value, EvidenceImportance.HIGH_VALUE,
         "A recruiter address can be checked against the employer identity.", "Provide the recruiter's email address."),
        ("recruiter_phone", "Recruiter phone", phone_value, EvidenceImportance.OPTIONAL,
         "A phone number provides another identity cross-check.", "Provide the recruiter's phone number."),
        ("original_job_url", "Original job-posting URL", original_url, EvidenceImportance.HIGH_VALUE,
         "The source URL helps verify where the role was actually published.", "Provide the original listing URL."),
        ("advertised_role", "Advertised role", claims.job_title, EvidenceImportance.REQUIRED,
         "The job title is needed for official role and consistency checks.", "Provide the advertised job title."),
    ]
    items = [CompletenessItem(
        key=key,
        label=label,
        status=EvidenceStatus.FOUND if value else EvidenceStatus.MISSING,
        importance=importance,
        value=value,
        reason=reason,
        next_action=None if value else action,
    ) for key, label, value, importance, reason, action in definitions]
    missing = [item.key for item in items if item.status == EvidenceStatus.MISSING]
    material_missing = not domain_value or not claims.job_title
    weights = {EvidenceImportance.REQUIRED: 25, EvidenceImportance.HIGH_VALUE: 15, EvidenceImportance.OPTIONAL: 5}
    possible = sum(weights[item.importance] for item in items)
    found = sum(weights[item.importance] for item in items if item.status == EvidenceStatus.FOUND)
    score = round(found / possible * 100)
    request = None
    if material_missing:
        requested = [item.key for item in items if item.status == EvidenceStatus.MISSING]
        missing_labels = ", ".join(item.label.lower() for item in items if item.status == EvidenceStatus.MISSING)
        request = EvidenceRequest(
            message=f"I extracted the available claims, but could not establish: {missing_labels}.",
            requested_fields=requested,
            items=items,
            recommendation=(
                "Providing the company website is the strongest next step because it lets JobShield verify "
                "the employer and search official careers sources. You may also continue with the available evidence."
            ),
        )
    return CompletenessReport(score=score, items=items, missing_fields=missing,
                              material_evidence_missing=material_missing, request=request)


class InvestigationRepository:
    """Small in-memory repository; the interface can be replaced by SQLite/Redis later."""

    def __init__(self) -> None:
        self._cases: dict[str, InvestigationCase] = {}
        self._lock = RLock()

    def save(self, case: InvestigationCase) -> InvestigationCase:
        with self._lock:
            case.updated_at = datetime.now(timezone.utc).isoformat()
            self._cases[case.investigation_id] = case
        return case

    def get(self, investigation_id: str) -> Optional[InvestigationCase]:
        with self._lock:
            return self._cases.get(investigation_id)


repository = InvestigationRepository()