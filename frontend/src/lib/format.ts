import type { Analysis } from '../types/analysis'

export type RiskTone = 'low' | 'moderate' | 'high' | 'critical' | 'ambiguous'

export function riskLabel(analysis: Analysis): { label: string; tone: RiskTone } {
  const score = analysis.review_decision.final_risk_score
  if (analysis.review_decision.classification === 'AMBIGUOUS') return { label: 'AMBIGUOUS', tone: 'ambiguous' }
  if (score >= 85) return { label: 'CRITICAL', tone: 'critical' }
  if (score >= 70) return { label: 'HIGH', tone: 'high' }
  if (score > 30) return { label: 'MODERATE', tone: 'moderate' }
  return { label: 'LOW', tone: 'low' }
}

export const toneClasses: Record<RiskTone, string> = {
  low: 'text-mint border-mint/30 bg-mint/8',
  moderate: 'text-warning border-warning/30 bg-warning/8',
  ambiguous: 'text-warning border-warning/30 bg-warning/8',
  high: 'text-danger border-danger/30 bg-danger/8',
  critical: 'text-rose-300 border-rose-500/40 bg-rose-500/10',
}

export function percent(value: number | null | undefined): string {
  return value == null ? '—' : `${Math.round(value * 100)}%`
}

export function humanize(value: string): string {
  return value.replaceAll('_', ' ').toLowerCase().replace(/^./, char => char.toUpperCase())
}