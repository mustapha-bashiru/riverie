import type {
  EvaluationResult,
  InvestigationResponse,
  SuppliedEvidence,
} from '../types/analysis'

type ApiErrorBody = { detail?: string }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new Error('JobShield could not reach the analysis service. Check that the API is running and try again.')
  }

  let body: T | ApiErrorBody
  try {
    body = await response.json() as T | ApiErrorBody
  } catch {
    throw new Error(response.ok ? 'The API returned an unreadable response.' : 'The analysis service returned an error.')
  }

  if (!response.ok) {
    throw new Error((body as ApiErrorBody).detail || `Request failed with status ${response.status}.`)
  }
  return body as T
}

export function startInvestigation(
  postingText: string,
  suppliedEvidence: SuppliedEvidence = {},
  continueWithAvailableEvidence = false,
) {
  return request<InvestigationResponse>('/api/investigations', {
    method: 'POST',
    body: JSON.stringify({
      posting_text: postingText,
      supplied_evidence: suppliedEvidence,
      continue_with_available_evidence: continueWithAvailableEvidence,
    }),
  })
}

export function continueInvestigation(
  investigationId: string,
  suppliedEvidence: SuppliedEvidence,
  continueWithAvailableEvidence = false,
) {
  return request<InvestigationResponse>(`/api/investigations/${investigationId}/evidence`, {
    method: 'POST',
    body: JSON.stringify({
      supplied_evidence: suppliedEvidence,
      continue_with_available_evidence: continueWithAvailableEvidence,
    }),
  })
}

export function getEvaluation() {
  return request<EvaluationResult>('/api/evaluation')
}