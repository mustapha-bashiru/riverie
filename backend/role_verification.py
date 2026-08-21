"""Bounded verification of publicly accessible employer and recruitment pages."""

import re
from enum import Enum
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from brave_search import ExternalEvidence
from extractor import ClaimExtraction


class RoleStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    EXPIRED = "EXPIRED"
    DEADLINE_PASSED = "DEADLINE_PASSED"
    POSITION_FILLED = "POSITION_FILLED"
    NOT_ACCEPTING = "NOT_ACCEPTING"
    ARCHIVED = "ARCHIVED"
    FOUND_STATUS_UNKNOWN = "FOUND_STATUS_UNKNOWN"
    ROLE_NOT_FOUND = "ROLE_NOT_FOUND"
    UNKNOWN = "UNKNOWN"


class RoleEvidence(BaseModel):
    url: str
    title: str = ""
    source_kind: str = "official"
    quote: str = ""
    linked_from: str | None = None


class RoleVerification(BaseModel):
    domain: str | None = None
    careers_page: str | None = None
    ats_provider: str | None = None
    role_title: str | None = None
    matched_url: str | None = None
    matched_job_id: str | None = None
    status: RoleStatus = RoleStatus.UNKNOWN
    closing_date: str | None = None
    evidence: list[RoleEvidence] = Field(default_factory=list)
    pages_checked: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    confidence: int = Field(0, ge=0, le=100)
    summary: str = "Public role verification was not completed."


ATS_HOSTS = {
    "boards.greenhouse.io": "Greenhouse", "jobs.lever.co": "Lever",
    "myworkdayjobs.com": "Workday", "ashbyhq.com": "Ashby",
    "smartrecruiters.com": "SmartRecruiters", "jobs.jobvite.com": "Jobvite",
}
MAX_PAGES = 6
MAX_BYTES = 1_000_000
TIMEOUT = 8


def _host(url: str | None) -> str | None:
    if not url:
        return None
    host = urlparse(url).hostname
    return host.lower().removeprefix("www.") if host else None


def _same_or_child(host: str | None, domain: str | None) -> bool:
    return bool(host and domain and (host == domain or host.endswith(f".{domain}")))


def _ats_provider(host: str | None) -> str | None:
    if not host:
        return None
    if host == "boards.greenhouse.io" or host.endswith(".greenhouse.io"):
        return "Greenhouse"
    if host == "jobs.lever.co" or host.endswith(".lever.co"):
        return "Lever"
    if host.endswith(".myworkdayjobs.com") or host == "myworkdayjobs.com":
        return "Workday"
    if host == "ashbyhq.com" or host.endswith(".ashbyhq.com"):
        return "Ashby"
    if host == "smartrecruiters.com" or host.endswith(".smartrecruiters.com"):
        return "SmartRecruiters"
    if host == "jobs.jobvite.com" or host.endswith(".jobvite.com"):
        return "Jobvite"
    return None


def _title_tokens(value: str | None) -> set[str]:
    return {x for x in re.findall(r"[a-z0-9]+", (value or "").lower()) if len(x) > 2}


def _title_matches(role: str, text: str) -> bool:
    wanted = _title_tokens(role)
    return bool(wanted) and len(wanted & _title_tokens(text)) / len(wanted) >= .65


def _status(text: str) -> tuple[RoleStatus, str | None]:
    lowered = text.lower()
    date_match = re.search(r"(?:deadline|applications? (?:close|closed)|apply by|closing date)[^\n]{0,50}?\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|[a-z]+ \d{1,2},? \d{4})", lowered)
    closing_date = date_match.group(1) if date_match else None
    if re.search(r"application deadline has passed|deadline passed|applications? closed|no longer accepting|position filled|role has been filled", lowered):
        if "filled" in lowered:
            return RoleStatus.POSITION_FILLED, closing_date
        if "deadline" in lowered or "expired" in lowered:
            return RoleStatus.DEADLINE_PASSED if "deadline" in lowered else RoleStatus.EXPIRED, closing_date
        return RoleStatus.NOT_ACCEPTING if "no longer" in lowered else RoleStatus.CLOSED, closing_date
    if re.search(r"archived|job is no longer available|this requisition is closed", lowered):
        return RoleStatus.ARCHIVED, closing_date
    if re.search(r"apply now|submit application|we are hiring|accepting applications|opening", lowered):
        return RoleStatus.OPEN, closing_date
    return RoleStatus.FOUND_STATUS_UNKNOWN, closing_date


def _fetch(url: str) -> tuple[str, str, list[str]] | None:
    try:
        response = requests.get(url, headers={"User-Agent": "JobShield public verification/1.0"}, timeout=TIMEOUT, allow_redirects=True, stream=True)
        response.raise_for_status()
        content = response.raw.read(MAX_BYTES + 1, decode_content=True)
        if len(content) > MAX_BYTES:
            return None
        soup = BeautifulSoup(content, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        links = [urljoin(response.url, tag["href"]) for tag in soup.find_all("a", href=True)]
        return soup.get_text(" ", strip=True), response.url, links
    except (requests.RequestException, OSError, UnicodeError):
        return None


def verify_role(claims: ClaimExtraction, external: ExternalEvidence) -> RoleVerification:
    domain = external.domain
    role = claims.job_title
    result = RoleVerification(domain=domain, role_title=role)
    if not domain or not role:
        result.limitations.append("Employer domain or advertised role is missing.")
        result.summary = "Role verification needs an employer domain and advertised role."
        return result

    discovery = []
    for item in external.evidence:
        if item.source and _same_or_child(_host(item.source), domain):
            discovery.append((item.source, None))
    for url in claims.urls:
        if _same_or_child(_host(url), domain):
            discovery.append((url, None))
    discovery = list(dict.fromkeys(discovery))[:MAX_PAGES]
    checked: set[str] = set()
    queue = discovery[:]
    while queue and len(checked) < MAX_PAGES:
        url, linked_from = queue.pop(0)
        if url in checked or urlparse(url).scheme != "https":
            continue
        checked.add(url)
        fetched = _fetch(url)
        if not fetched:
            continue
        text, final_url, links = fetched
        host = _host(final_url)
        if not (_same_or_child(host, domain) or _ats_provider(host)):
            continue
        result.pages_checked.append(final_url)
        page_title = final_url
        has_careers = bool(re.search(r"careers?|jobs?|open positions|join our team", text, re.I))
        if _same_or_child(host, domain) and has_careers and not result.careers_page:
            result.careers_page = final_url
        ats = _ats_provider(host)
        if ats and linked_from and _same_or_child(_host(linked_from), domain):
            result.ats_provider = ats
        if _title_matches(role, text):
            status, closing_date = _status(text)
            result.status = status
            result.matched_url = final_url
            result.closing_date = closing_date
            result.matched_job_id = (re.search(r"(?:job|requisition|req)[-_/ ]?([a-z0-9-]+)", final_url, re.I) or [None, None])[1]
            result.evidence.append(RoleEvidence(url=final_url, title=page_title, source_kind="ats" if ats else "official", quote=text[:500], linked_from=linked_from))
            result.confidence = 90 if _same_or_child(host, domain) else 82
            break
        if _same_or_child(host, domain) and (result.careers_page == final_url or has_careers):
            for child in links:
                child_host = _host(child)
                if child.startswith("https://") and (_same_or_child(child_host, domain) or _ats_provider(child_host)):
                    queue.append((child, final_url))

    if result.matched_url:
        result.summary = f"The advertised role was found on a publicly accessible {'linked ATS' if result.ats_provider else 'official employer'} page; status is {result.status.value}."
    elif result.pages_checked:
        result.status = RoleStatus.ROLE_NOT_FOUND
        result.confidence = 45
        result.limitations.append("Only a bounded set of discovered public pages was checked; this is not a complete domain crawl.")
        result.summary = "The employer pages checked did not independently verify the advertised role. This absence is not proof of fraud."
    else:
        result.status = RoleStatus.UNKNOWN
        result.limitations.append("Pages were unavailable, blocked, or not discovered by search.")
        result.summary = "Role status is unknown because no accessible public recruitment page could be checked."
    return result