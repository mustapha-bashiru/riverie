"""Node 4: optional Brave Search investigation. Search output is evidence, never proof."""
import hashlib, json
from pathlib import Path
from urllib.parse import urlparse
import requests
from pydantic import BaseModel, Field
from config import BRAVE_ENDPOINT, BRAVE_SEARCH_API_KEY
from extractor import ClaimExtraction

class SearchEvidence(BaseModel):
    claim: str
    status: str = "unverified"
    source: str | None = None
    title: str | None = None
    summary: str = ""
    query: str | None = None
    evidence_type: str = "employer"

class ExternalEvidence(BaseModel):
    entity: str | None = None
    domain: str | None = None
    searches_performed: list[str] = Field(default_factory=list)
    evidence: list[SearchEvidence] = Field(default_factory=list)
    contradictory_evidence: list[SearchEvidence] = Field(default_factory=list)
    evidence_confidence: float = 0.0
    available: bool = False
    status_message: str = "External verification unavailable"


FREE_EMAIL_DOMAINS = {"gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "aol.com", "proton.me", "protonmail.com"}


def _host(value: str | None) -> str | None:
    if not value:
        return None
    candidate = value.lower().strip()
    if "@" in candidate:
        candidate = candidate.rsplit("@", 1)[-1]
    if "://" in candidate:
        candidate = urlparse(candidate).hostname or ""
    return candidate.removeprefix("www.").strip(". ,;)") or None


def _queries(claims: ClaimExtraction) -> tuple[str | None, str | None, list[str]]:
    entity = claims.company
    email_domains = [_host(email) for email in claims.emails]
    email_domains = [domain for domain in email_domains if domain and domain not in FREE_EMAIL_DOMAINS]
    domains = [_host(value) for value in [*claims.urls, *claims.domain_names]]
    domains = [domain for domain in domains if domain and domain not in FREE_EMAIL_DOMAINS]
    domain = next(iter(dict.fromkeys(domains or email_domains)), None)

    queries: list[str] = []
    if entity:
        queries.extend([f'"{entity}" official website', f'"{entity}" careers', f'"{entity}" scam fraud reviews'])
    if domain:
        queries.extend([f'"{domain}"', f'"{entity}" "{domain}"' if entity else f'"{domain}" company'])
        if claims.job_title:
            queries.extend([
                f'site:{domain} "{claims.job_title}"',
                f'site:{domain} careers "{claims.job_title}"',
            ])
    elif entity and claims.job_title:
        queries.append(f'"{entity}" "{claims.job_title}" jobs')
    return entity, domain, list(dict.fromkeys(queries))

def investigate(claims: ClaimExtraction) -> ExternalEvidence:
    entity, domain, queries = _queries(claims)
    if not queries:
        return ExternalEvidence(status_message="No externally verifiable employer entity detected.")
    if not BRAVE_SEARCH_API_KEY:
        return ExternalEvidence(entity=entity, domain=domain, searches_performed=queries,
                                 status_message="External verification unavailable: BRAVE_SEARCH_API_KEY is not configured.")
    cache_dir = Path(__file__).parent / ".cache"; cache_dir.mkdir(exist_ok=True)
    found: list[SearchEvidence] = []
    contradictions: list[SearchEvidence] = []
    completed_queries = 0
    try:
        for query in queries:
            key = hashlib.sha256(query.encode()).hexdigest()[:20]
            cache = cache_dir / f"brave_{key}.json"
            if cache.exists():
                try:
                    data = json.loads(cache.read_text(encoding="utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("cached Brave response is not an object")
                except (OSError, ValueError, json.JSONDecodeError):
                    # A truncated development cache must not make the whole analysis fail.
                    cache.unlink(missing_ok=True)
                    data = None
            else:
                data = None
            if data is None:
                response = requests.get(BRAVE_ENDPOINT, headers={"X-Subscription-Token": BRAVE_SEARCH_API_KEY, "Accept": "application/json"},
                                        params={"q": query, "count": 5}, timeout=12)
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("Brave response is not an object")
                cache.write_text(json.dumps(data), encoding="utf-8")
            completed_queries += 1
            web = data.get("web") if isinstance(data.get("web"), dict) else {}
            results = web.get("results", []) if isinstance(web.get("results", []), list) else []
            for item in results:
                if not isinstance(item, dict):
                    continue
                url = item.get("url")
                result_host = _host(url)
                text = f"{item.get('title', '')} {item.get('description', '')}".lower()
                relationship_match = bool(domain and result_host and (result_host == domain or result_host.endswith(f".{domain}")))
                role_query = bool(claims.job_title and claims.job_title.lower() in query.lower())
                role_text_match = bool(claims.job_title and claims.job_title.lower() in text)
                status = ("role verified" if relationship_match and role_query and role_text_match else
                          "official" if relationship_match and not role_query else "unverified")
                evidence = SearchEvidence(
                    claim=(f"Search result references the claimed domain {domain}" if relationship_match else f"Search result returned for investigation query"),
                    status=status, source=url, title=item.get("title"),
                    summary=item.get("description", ""), query=query,
                    evidence_type="role" if role_query else "employer",
                )
                # Reports are contradictory evidence candidates, not confirmed findings.
                if any(term in text for term in ("scam", "fraud", "impersonat", "fake job")):
                    evidence.status = "suspicious"
                    contradictions.append(evidence)
                else:
                    found.append(evidence)
        confidence = round(min(0.85, 0.25 + 0.15 * (completed_queries / len(queries)) + 0.15 * bool(found)), 2)
        message = ("External evidence retrieved; result snippets are investigation leads, not proof."
                   if found or contradictions else "Brave Search completed but returned no results; the employer remains unverified.")
        return ExternalEvidence(entity=entity, domain=domain, searches_performed=queries, evidence=found,
                                contradictory_evidence=contradictions, evidence_confidence=confidence,
                                available=True, status_message=message)
    except (requests.RequestException, OSError, ValueError, TypeError) as error:
        return ExternalEvidence(entity=entity, domain=domain, searches_performed=queries,
                                 status_message=f"External verification unavailable: {type(error).__name__}.")