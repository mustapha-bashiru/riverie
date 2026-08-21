# JobShield AI Investigation Workflow

JobShield is a resumable investigation, not a one-shot classifier. A posting is first understood and checked for evidence completeness. When material evidence is missing, the API returns `NEEDS_EVIDENCE` with explicit fields and the user may either add leads or deliberately continue with the available evidence.

## Investigation lifecycle

1. **Input normalization** — preserve the posting and discover literal URLs, emails, and domains.
2. **Claim extraction** — extract employer, role, contact, compensation, and recruitment-process claims.
3. **Evidence completeness** — mark employer identity, company domain, recruiter email/phone, original URL, and role as `FOUND` or `MISSING`.
4. **Evidence request** — pause before expensive investigation when the company domain or advertised role is missing.
5. **Employer/domain verification** — search for official-domain evidence without treating snippets as proof.
6. **Official role verification** — discover official careers pages through Brave's domain-restricted evidence, fetch a bounded set of public employer pages, follow official links to supported ATS providers, and classify the matching listing as `OPEN`, a closed/stale state, `FOUND_STATUS_UNKNOWN`, `ROLE_NOT_FOUND`, or `UNKNOWN`.
7. **Employer-role consistency** — produce separate statuses for employer, domain, recruiter, job posting, role alignment, and external evidence.
8. **Scam signal analysis** — score only supported behavioral and textual risk signals.
9. **Evidence synthesis and adversarial review** — challenge the evidence relationships and risk interpretation.
10. **Final risk assessment** — report risk and evidence confidence separately.

`ROLE_NOT_FOUND` means the role was not independently located in the bounded set of publicly accessible discovered pages. It does **not** mean the role or company is fake. Likewise, a legitimate domain does not authenticate a recruiter or a specific posting. A found listing marked closed, expired, filled, archived, or no longer accepting applications is a concrete stale-listing concern; it does not by itself establish employer fraud.

## API lifecycle

- `POST /api/investigations` starts claim extraction and may return `NEEDS_EVIDENCE`.
- `POST /api/investigations/{id}/evidence` merges user-supplied leads and resumes the same case.
- `GET /api/investigations/{id}` returns the current case.
- `POST /api/analyze` remains available as a backward-compatible one-shot route.

JobShield compares two genuinely different systems. The baseline sends the raw posting to one prompt. JobShield
passes typed output between independent stages and never lets a search result become a fraud determination.

| Node | Responsibility | Input → output | Model/action |
|---|---|---|---|
| 1 | Normalize input and discover entities | human text → normalized text, URLs, emails, domains | deterministic Python |
| 2 | Extract literal claims and quotes | normalized text → `ClaimExtraction` | configured LLM, extraction prompt |
| 3 | Detect and classify scam signals | claims → signals with severity, reason, quote, confidence | configured LLM, signal prompt |
| 4 | Investigate employer/domain evidence | claims → queries, Brave URLs/titles/summaries/status, suspicious candidates | Brave Search API, cached requests |
| 4b | Verify public role status | search leads + official pages → bounded employer/ATS role evidence and status | HTTP fetch + HTML extraction |
| 5 | Calculate transparent risk | signals + external evidence + verified stale-listing contradictions → weighted score and evidence confidence | deterministic Python scoring policy |
| 6 | Challenge the assessment | all prior structured results → arguments against/supporting, missing evidence, result | separate adversarial LLM prompt |
| 7 | Synthesize without new evidence | score + evidence + challenge → final output | bounded deterministic synthesis |
| Gate | Protect against overclaiming | ambiguity/conflict/low evidence → human review | local configurable policy |

Risk is not evidence confidence. A high score can coexist with incomplete verification, and a low score does not
prove employer legitimacy.

## Evidence statuses

Search output is always treated as an evidence candidate. `partially supported` means a result's host is related to
the extracted domain; `suspicious` means the snippet contains reporting language such as scam, fraud, impersonation,
or fake job; and `unverified` means the result was returned for investigation but did not establish a relationship.
None of these statuses is an autonomous fraud finding. Network failures, missing API keys, and empty results remain
visible as `External verification unavailable` or an explicit no-results message.

## Policy configuration

`LOW_RISK_MAX`, `HIGH_RISK_MIN`, and `MATERIAL_DISAGREEMENT_THRESHOLD` are optional environment variables. They
control classification and the human-review/disagreement gate without changing the scoring implementation. Category
maxima in `backend/scorer.py` are transparent policy weights: posting-signal categories total 95 points and the
external-evidence risk category contributes up to 5 additional points.