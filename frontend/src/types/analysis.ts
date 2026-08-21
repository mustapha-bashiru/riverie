export type EvidenceStatus = 'FOUND' | 'MISSING' | 'NOT_CHECKED'
export type InvestigationStatus = 'NEEDS_EVIDENCE' | 'INVESTIGATING' | 'COMPLETE'

export interface SuppliedEvidence {
  company_website?: string
  recruiter_email?: string
  recruiter_phone?: string
  original_job_url?: string
}

export interface CompletenessItem {
  key: string
  label: string
  status: EvidenceStatus
  importance: 'REQUIRED' | 'HIGH_VALUE' | 'OPTIONAL'
  value?: string
  reason: string
  next_action?: string
}

export interface CompletenessReport {
  score: number
  items: CompletenessItem[]
  missing_fields: string[]
  material_evidence_missing: boolean
  request?: {
    headline: string
    message: string
    requested_fields: string[]
    items: CompletenessItem[]
    can_continue: boolean
    recommendation: string
  }
}

export interface Claims {
  company?: string
  job_title?: string
  location?: string
  compensation?: string
  employment_type?: string
  payment_requests: string[]
  identity_requests: string[]
  contact_channels: string[]
  urgency_claims: string[]
  urls: string[]
  emails: string[]
  domain_names: string[]
  raw_evidence_quotes: string[]
  [key: string]: unknown
}

export interface Signal {
  category: string
  signal_name: string
  description: string
  severity: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
  evidence_quote: string
  reason: string
  confidence?: number
}

export interface EvidenceSource {
  source_url: string | null
  title: string
  hostname: string | null
  snippet: string
  relevance: string
  published_date?: string | null
  query: string | null
  contradictory: boolean
}

export interface ConsistencyDimension {
  key: string
  label: string
  status: string
  confidence: number
  explanation: string
  evidence_urls: string[]
}

export interface RoleVerification {
  domain: string | null
  careers_page: string | null
  ats_provider: string | null
  role_title: string | null
  matched_url: string | null
  matched_job_id: string | null
  status: 'OPEN' | 'CLOSED' | 'EXPIRED' | 'DEADLINE_PASSED' | 'POSITION_FILLED' | 'NOT_ACCEPTING' | 'ARCHIVED' | 'FOUND_STATUS_UNKNOWN' | 'ROLE_NOT_FOUND' | 'UNKNOWN'
  closing_date: string | null
  pages_checked: string[]
  limitations: string[]
  confidence: number
  summary: string
}

export interface Analysis {
  raw_text: string
  baseline: {
    risk_score: number
    verdict: string
    explanation: string
    identified_issues: string[]
  }
  baseline_execution_time_sec: number
  workflow_execution_time_sec: number
  normalized_input: {
    normalized_text: string
    urls: string[]
    emails: string[]
    domain_names: string[]
  }
  claims: Claims
  signals: { signals: Signal[]; total_signals_detected: number }
  external_evidence: {
    entity: string | null
    domain: string | null
    searches_performed: string[]
    available: boolean
    status_message: string
    evidence_confidence: number
  }
  role_verification: RoleVerification
  investigation_completeness: CompletenessReport
  consistency_assessment: {
    outcome: string
    confidence: number
    summary: string
    dimensions: ConsistencyDimension[]
    risk_points: number
  }
  initial_assessment: {
    risk_score: number
    evidence_confidence: number
    risk_level: string
    primary_risk_driver: string
    score_breakdown: { category: string; points: number; maximum: number; explanation: string }[]
    verified_evidence: { quote: string; finding: string; risk_impact: string }[]
    unverified_unknowns: string[]
    recommended_action: string
  }
  adversarial_review: {
    challenge_result: string
    arguments_against: string[]
    arguments_supporting: string[]
    missing_evidence: string[]
    recommended_adjustment: string
    confidence: number
    initial_verdict_challenged: string
    counter_arguments: { point: string; plausible_legitimate_explanation: string; validity_score: number }[]
    verdict_upheld: boolean
    adjusted_risk_score: number | null
    final_synthesis: string
  }
  final_synthesis: {
    verdict: string
    final_risk_score: number
    primary_driver: string
    supporting_signals: string[]
    external_evidence_summary: string
    adversarial_result: string
    recommended_action: string
    human_review_required: boolean
    uncertainties: string[]
  }
  review_decision: {
    final_risk_score: number
    classification: 'LEGIT' | 'AMBIGUOUS' | 'SCAM'
    confidence_score: number
    evidence_sufficiency: string
    human_review_required: boolean
    review_reasons: string[]
    assessment_notice: string
  }
  verdict_change: {
    materially_disagreed: boolean
    score_difference: number
    summary: string
    baseline_concerns: string[]
    workflow_evidence: string[]
    absent_high_risk_signals: string[]
  }
}

export interface AnalysisResult {
  analysis: Analysis
  evidence_sources: EvidenceSource[]
}

export interface InvestigationCase {
  investigation_id: string
  status: InvestigationStatus
  posting_text: string
  claims: Claims
  supplied_evidence: SuppliedEvidence
  completeness: CompletenessReport
  analysis?: Analysis
  created_at: string
  updated_at: string
}

export interface InvestigationResponse {
  investigation: InvestigationCase
  evidence_sources: EvidenceSource[]
}

export interface MetricSet {
  accuracy: number | null
  precision: number | null
  recall: number | null
  f1: number | null
  false_positive_rate: number | null
  false_negative_rate: number | null
  confusion_matrix: number[][]
  labels: string[]
  human_review_rate: number | null
}

export interface EvaluationResult {
  dataset: string
  dataset_size: number
  evaluated_count: number
  pending_count: number
  error_count: number
  models: string[]
  baseline: MetricSet
  jobshield: MetricSet
  latency: { baseline_mean_sec: number | null; jobshield_mean_sec: number | null }
  by_category: Record<string, { baseline: MetricSet; jobshield: MetricSet }>
  by_difficulty: Record<string, { baseline: MetricSet; jobshield: MetricSet }>
}

export interface HistoryItem {
  id: string
  createdAt: string
  result: AnalysisResult
}