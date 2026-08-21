import type { AnalysisResult, HistoryItem } from '../types/analysis'

const KEY = 'jobshield-history'

export function getHistory(): HistoryItem[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) || '[]') as HistoryItem[]
  } catch {
    return []
  }
}

export function addHistory(result: AnalysisResult): HistoryItem[] {
  const next = [
    { id: crypto.randomUUID(), createdAt: new Date().toISOString(), result },
    ...getHistory(),
  ].slice(0, 20)
  localStorage.setItem(KEY, JSON.stringify(next))
  return next
}