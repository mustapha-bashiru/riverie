# JobShield AI

JobShield is an evidence-first AI workflow for assessing the risk of scam job postings. It compares a **single-prompt
baseline** with a structured, multi-stage workflow that extracts claims, checks evidence, scores supported signals,
stress-tests the result, and sends uncertain cases to a human-review gate.

> JobShield provides a risk assessment, not a definitive determination of fraud. A legitimate domain does not
> authenticate a recruiter or a specific posting, and a missing search result does not prove fraud.

## Submission package

The submission rules shown in the attached brief require four files. The repository currently contains the source for
the first and third items; the second must be recorded by you as a video or document, and the brief's fourth item is not
visible in the supplied screenshot and should be confirmed with the track organizer.

1. **ML workflow PNG** — export [`docs/workflow.mmd`](docs/workflow.mmd) to PNG. The diagram identifies human-input
   points, LLM calls and prompts, the configured model, deterministic actions, and each workflow node.
2. **Samples video/document** — use the three built-in samples in [`backend/app.py`](backend/app.py): high-risk scam,
   legitimate posting, and ambiguous red flag. Run the same text through the single-prompt baseline and JobShield
   workflow, then show the outputs, scores, evidence confidence, disagreement explanation, latency, and human-review
   decision for each case. Do not substitute different test cases between the two approaches.
3. **Detailed documentation** — submit [`docs/WORKFLOW.md`](docs/WORKFLOW.md), together with this README if the
   platform accepts multiple documentation files. It explains the reasoning, inputs, outputs, model/action, evidence
   policy, limitations, and review gate for every node.
4. **Confirm the missing requirement** — only three bullet points are visible in the attached image even though it says
   four files are required. Verify the fourth filename/content before uploading; do not invent an artifact based on the
   cropped screenshot.

### Artifact readiness checklist

- [ ] Export `docs/workflow.mmd` to a readable PNG and verify every label is legible.
- [ ] Record the same three sample postings through both baseline and workflow paths.
- [ ] Include screenshots or a table showing outputs and comparison metrics in the samples artifact.
- [ ] Submit `docs/WORKFLOW.md` as the node-by-node rationale document.
- [ ] Confirm and create the fourth artifact requested by the submission portal.

## Run the application

### Streamlit demo

Install the backend dependencies, create `backend/.env` from [`.env.example`](.env.example), and run:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run backend/app.py
```

The dashboard runs the baseline and the multi-stage workflow for the same pasted posting and exposes node-by-node
outputs. It includes the three sample postings used for the comparison artifact.

### React frontend and FastAPI API

The newer frontend is in `frontend/`. Install and build it with:

```powershell
cd frontend
npm install
npm run build
```

Run the API from the backend directory:

```powershell
cd backend
python -m uvicorn api:app --reload --port 8000
```

In a second terminal, run the frontend with `npm run dev`. The API exposes `/api/health`, `/api/analyze`, the resumable
`/api/investigations` evidence flow, and cached `/api/evaluation` results.

## Evidence-first workflow

The baseline sends the raw posting to one prompt. JobShield passes typed outputs between independent stages:

1. **Input / normalization** — deterministic whitespace cleanup and URL, email, and domain discovery.
2. **Claim extraction** — the configured LLM returns only claims literally supported by the posting, including quotes.
   Human input may add an original URL, employer domain, recruiter contact, or other evidence when completeness is low.
3. **Evidence completeness** — deterministic gate identifies missing employer, domain, contact, URL, or role evidence.
4. **Signal detection** — the configured LLM classifies financial, identity, communication, behavioral, compensation,
   urgency, and employer-verification indicators with severity, reason, quote, and confidence.
5. **External investigation** — Brave Search produces evidence candidates and official-role checks. Results are never
   treated as proof; missing keys, no entity, empty results, rate limits, and network failures remain visible.
6. **Transparent scoring** — local weighted category contributions produce a 0–100 risk score. Risk and evidence
   confidence are separate values.
7. **Adversarial review** — a separate configured-LLM prompt attempts to weaken or disprove the assessment.
8. **Final synthesis and human review** — bounded deterministic synthesis uses prior structured outputs only. Ambiguous,
   conflicting, low-evidence, or materially changed results activate human review.

See [`docs/WORKFLOW.md`](docs/WORKFLOW.md) for the full node contract and [`backend/pipeline.py`](backend/pipeline.py)
for orchestration.

## Configuration

```text
LLM_API_KEY=...
MODEL_NAME=gemini-2.5-flash-lite
BRAVE_SEARCH_API_KEY=...
LOW_RISK_MAX=30
HIGH_RISK_MIN=70
MATERIAL_DISAGREEMENT_THRESHOLD=15
```

`LLM_API_KEY` is the provider-neutral key used by the current Gemini adapter. Legacy `GEMINI_API_KEY`, `GEMINI_MODEL`,
and `GROQ_API_KEY` remain supported during migration. The optional Groq fallback uses `GROQ_MODEL` or
`openai/gpt-oss-120b`. Never commit `backend/.env` or API keys.

The scoring maxima in [`backend/scorer.py`](backend/scorer.py) are transparent design parameters, not learned weights.
The default decision bands are 0-30 `LEGIT`, 31-69 `AMBIGUOUS`, and 70-100 `SCAM`.

## Evaluation and comparison evidence

The versioned benchmark is `backend/datasets/jobshield_eval_v1.jsonl`: 30 manually labeled, synthetic-curated examples.
It is for repeatable development evaluation, not real-world validation.

Run uncached cases with:

```powershell
python backend/evaluation.py --run-missing
```

Each attempted case is written immediately to `backend/datasets/jobshield_eval_v1_predictions.jsonl`. Reported metrics
use successful predictions only; API failures and pending records are disclosed and excluded. Accuracy is three-class
accuracy. Precision, recall, F1, false-positive rate, and false-negative rate treat `SCAM` as the positive class.

For the required samples comparison, capture the same input and record: baseline verdict/score, workflow final
verdict/score, evidence confidence, primary driver, adversarial result, human-review status, and execution times.

## Human review policy

Human review is required when:

- The JobShield score is in the configured ambiguity band (31-69 by default).
- Direct evidence is insufficient.
- Baseline and JobShield scores differ by at least the configured material threshold (15 points by default).
- The adversarial reviewer changes the initial score.

By default, scores of 0-30 map to `LEGIT`, 31-69 to `AMBIGUOUS`, and 70-100 to `SCAM`. The UI records reviewer input only in
the current Streamlit session; it does not claim a review occurred until a person supplies a decision.

## Research limitations

- Model outputs are nondeterministic even at low temperature.
- The current dataset is synthetic and small.
- Risk thresholds and review policy are design choices that require calibration on an external labeled corpus.
- Text-only assessment cannot verify employer identity, domain ownership, or facts outside the posting.
- The current Gemini adapter uses the deprecated `google-generativeai` SDK and should migrate to `google-genai` after
  the hackathon-critical workflow is stabilized.
- A stronger follow-up evaluation should use a licensed public dataset with documented provenance and a held-out set.#   r i v e r i e  
 