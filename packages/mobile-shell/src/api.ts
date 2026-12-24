import type { HuelBuilding } from '../../huel'
import type { CoverageState, SemanticLayerMode } from '@ucan/engine'

export type Medium = Exclude<SemanticLayerMode, 'original'>
export type SuggestedState = 'full' | 'partial' | 'uncovered'

export interface CampusRef {
  campusId: string
  campusName: string
  schoolName: string
}

export interface CampusSummary extends CampusRef {
  siteId: string
  district: string
  isIsolatedDemo: boolean
  colocatedSiblings: CampusRef[]
  colocatedWith: string | null
  complianceBanner: string | null
}

export interface CoverageSummary {
  total: number
  full: number
  partial: number
  uncovered: number
  unknown: number
  sourceComplete: boolean
}

export interface Campus extends CampusSummary {
  month: string
  canSubmitSuggestion: boolean
  coverage: Record<Medium, CoverageSummary>
  simulatedLedger?: boolean
  simulatedView?: boolean
  equipment: { key: string; label: string; planned: number | null; installed: number | null; diff: number | null }[]
  landline_count: number | null
  wired_count: number | null
  broadband_accounts: number | null
}

export interface Suggestion {
  id: string
  status: 'submitted' | 'in_review' | 'needs_evidence' | 'closed' | 'verified_by_acceptance'
  suggestedState: SuggestedState
  evidenceNote: string
}

export interface Building extends HuelBuilding {
  buildingId: string
  name: string
  category: string
  levels: number | null
  heightM: number | null
  heightSource: string
  coverage: CoverageState
  acceptanceDate: string | null
  acceptanceBasis: string | null
  sourceComplete: boolean
  claimant: string | null
  suggestions: Suggestion[]
  hasSuggestion: boolean
  g07SliceAuthorized: boolean
  g07DisabledReason: string | null
}

export type Review = Building & CampusRef & { siteId: string }
export interface Reviews {
  items: Review[]
  missingSources: { campusId: string; campusName: string; reason: string }[]
}
export interface Items<T> { items: T[] }
export const accounts = { emp_east: '张明', emp_beichen: '李华', admin_zz: '王主管' }
export type Account = keyof typeof accounts
export const campusPath = (id: string) => '/campuses/' + encodeURIComponent(id)

export async function request<T>(account: Account, path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const headers = new Headers({ 'X-Demo-User': account })
  if (body) headers.set('Content-Type', 'application/json')
  const response = await fetch('/api/v1' + path, {
    method: body ? 'POST' : 'GET', headers, signal, body: body ? JSON.stringify(body) : undefined,
  })
  if (!response.ok) {
    const detail = await response.json().catch(() => null)
    throw new Error(detail?.error ?? `本地服务返回 ${response.status}`)
  }
  return response.json() as Promise<T>
}
