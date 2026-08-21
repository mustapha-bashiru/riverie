"""FastAPI presentation adapter for the existing JobShield intelligence pipeline."""

from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from evaluation import evaluate_dataset
from pipeline import JobShieldPipelineOutput, run_jobshield_pipeline
from extractor import extract_claims
from normalization import normalize_input
from investigation import (
    InvestigationCase,
    InvestigationStatus,
    SuppliedEvidence,
    assess_completeness,
    repository,
)


class AnalyzeRequest(BaseModel):
    posting_text: str = Field(..., min_length=20, max_length=50_000)


class StartInvestigationRequest(AnalyzeRequest):
    supplied_evidence: SuppliedEvidence = Field(default_factory=SuppliedEvidence)
    continue_with_available_evidence: bool = False


class ContinueInvestigationRequest(BaseModel):
    supplied_evidence: SuppliedEvidence = Field(default_factory=SuppliedEvidence)
    continue_with_available_evidence: bool = False


class EvidenceSource(BaseModel):
    source_url: str | None = None
    title: str
    hostname: str | None = None
    snippet: str
    relevance: str
    published_date: str | None = None
    query: str | None = None
    contradictory: bool = False


class AnalyzeResponse(BaseModel):
    analysis: JobShieldPipelineOutput
    evidence_sources: list[EvidenceSource] = Field(default_factory=list)


class InvestigationResponse(BaseModel):
    investigation: InvestigationCase
    evidence_sources: list[EvidenceSource] = Field(default_factory=list)


app = FastAPI(
    title="JobShield AI API",
    version="1.0.0",
    description="Evidence-first job posting risk analysis. Assessments are not determinations of fraud.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def _normalize_evidence(result: JobShieldPipelineOutput) -> list[EvidenceSource]:
    sources: list[EvidenceSource] = []
    groups = (
        (result.external_evidence.evidence, False),
        (result.external_evidence.contradictory_evidence, True),
    )
    for items, contradictory in groups:
        for item in items:
            hostname = urlparse(item.source).hostname if item.source else None
            sources.append(EvidenceSource(
                source_url=item.source,
                title=item.title or "Investigation result",
                hostname=hostname.removeprefix("www.") if hostname else None,
                snippet=item.summary,
                relevance=item.status,
                published_date=None,
                query=item.query,
                contradictory=contradictory,
            ))
    for item in result.role_verification.evidence:
        hostname = urlparse(item.url).hostname
        sources.append(EvidenceSource(
            source_url=item.url,
            title=item.title or "Official role listing",
            hostname=hostname.removeprefix("www.") if hostname else None,
            snippet=item.quote,
            relevance=f"role {result.role_verification.status.value.lower()}",
            published_date=result.role_verification.closing_date,
            query=None,
        ))
    return sources


def _merge_supplied(current: SuppliedEvidence, update: SuppliedEvidence) -> SuppliedEvidence:
    values = current.model_dump()
    values.update({key: value for key, value in update.model_dump().items() if value})
    return SuppliedEvidence(**values)


def _run_case(case: InvestigationCase) -> InvestigationResponse:
    case.status = InvestigationStatus.INVESTIGATING
    repository.save(case)
    result = run_jobshield_pipeline(
        case.posting_text,
        supplied_evidence=case.supplied_evidence,
        extracted_claims=case.claims,
    )
    case.analysis = result.model_dump(mode="json")
    case.completeness = result.investigation_completeness
    case.status = InvestigationStatus.COMPLETE
    repository.save(case)
    return InvestigationResponse(investigation=case, evidence_sources=_normalize_evidence(result))


def _translate_error(error: Exception) -> HTTPException:
    message = str(error).lower()
    if "rate limit" in message or "rate_limit" in message or "429" in message:
        return HTTPException(status_code=429, detail="The AI provider rate limit has been reached. Wait for the provider window to reset or configure another provider/model.")
    if isinstance(error, RuntimeError):
        return HTTPException(status_code=503, detail=str(error))
    return HTTPException(status_code=500, detail="Analysis could not be completed. Please try again.")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "jobshield-api"}


@app.post("/api/analyze", response_model=AnalyzeResponse)
def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    try:
        result = run_jobshield_pipeline(request.posting_text.strip())
        return AnalyzeResponse(analysis=result, evidence_sources=_normalize_evidence(result))
    except Exception as error:
        raise _translate_error(error) from error


@app.post("/api/investigations", response_model=InvestigationResponse)
def start_investigation(request: StartInvestigationRequest) -> InvestigationResponse:
    """Extract claims first and pause for material evidence unless explicitly told to continue."""
    try:
        posting = request.posting_text.strip()
        normalized = normalize_input(posting)
        claims = extract_claims(normalized.normalized_text)
        claims.emails = list(dict.fromkeys(claims.emails + normalized.emails))
        claims.urls = list(dict.fromkeys(claims.urls + normalized.urls))
        claims.domain_names = list(dict.fromkeys(claims.domain_names + normalized.domain_names))
        completeness = assess_completeness(claims, request.supplied_evidence)
        case = repository.save(InvestigationCase(
            posting_text=posting,
            claims=claims,
            supplied_evidence=request.supplied_evidence,
            completeness=completeness,
            status=InvestigationStatus.NEEDS_EVIDENCE if completeness.material_evidence_missing else InvestigationStatus.INVESTIGATING,
        ))
        if completeness.material_evidence_missing and not request.continue_with_available_evidence:
            return InvestigationResponse(investigation=case)
        return _run_case(case)
    except Exception as error:
        raise _translate_error(error) from error


@app.post("/api/investigations/{investigation_id}/evidence", response_model=InvestigationResponse)
def continue_investigation(investigation_id: str, request: ContinueInvestigationRequest) -> InvestigationResponse:
    try:
        case = repository.get(investigation_id)
        if not case:
            raise HTTPException(status_code=404, detail="Investigation not found or expired.")
        case.supplied_evidence = _merge_supplied(case.supplied_evidence, request.supplied_evidence)
        case.completeness = assess_completeness(case.claims, case.supplied_evidence)
        case.status = InvestigationStatus.NEEDS_EVIDENCE
        repository.save(case)
        if case.completeness.material_evidence_missing and not request.continue_with_available_evidence:
            return InvestigationResponse(investigation=case)
        return _run_case(case)
    except HTTPException:
        raise
    except Exception as error:
        raise _translate_error(error) from error


@app.get("/api/investigations/{investigation_id}", response_model=InvestigationResponse)
def get_investigation(investigation_id: str) -> InvestigationResponse:
    case = repository.get(investigation_id)
    if not case:
        raise HTTPException(status_code=404, detail="Investigation not found or expired.")
    sources = []
    if case.analysis:
        sources = _normalize_evidence(JobShieldPipelineOutput.model_validate(case.analysis))
    return InvestigationResponse(investigation=case, evidence_sources=sources)


@app.get("/api/evaluation")
def evaluation() -> dict:
    """Return cached benchmark results only; this route never consumes model quota."""
    try:
        return evaluate_dataset(run_missing=False)
    except Exception as error:
        raise HTTPException(status_code=500, detail="Evaluation data is unavailable.") from error