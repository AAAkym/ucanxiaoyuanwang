import type { HuelBuilding } from '../../huel'
import type { CoverageState, SemanticLayerMode } from '@ucan/engine'

export const months = ['2026-10', '2026-11', '2026-12']
export const current = months[2]
export const accounts: Record<string, string> = { emp_east: '张明', emp_beichen: '李华', admin_zz: '王主管' }
export type Medium = Exclude<SemanticLayerMode, 'original'>
export interface Campus {
  campusId: string
  campusName: string
  schoolName: string
  siteId: string
  district: string
  modelingStatus: string
  isIsolatedDemo: boolean
  colocatedWith: string | null
  colocatedSiblings: Pick<Campus, 'campusId' | 'campusName' | 'schoolName'>[]
}
interface Summary {
  full: number
  total: number
  unknown: number
}
export interface Overview extends Summary {
  scope: 'real' | 'demo'
  verifiedSites: number
  ordinaryCandidates: number
  adultCandidates: number
  campuses: (Campus & Summary)[]
  sourceComplete: boolean
  apDiff: number | null
}
export const counts = { landline_count: '固话', wired_count: '有线宽带', broadband_accounts: '宽带用户数' }
export interface Ledger extends Campus, Record<keyof typeof counts, number | null> {
  simulatedView?: boolean
  simulatedLedger?: boolean
  equipment: {
    key: string
    label: string
    planned: number | null
    installed: number | null
    diff: number | null
    changeReason: string | null
  }[]
  equipmentSample?: Omit<Ledger['equipment'][number], 'changeReason'>[]
  canEditFields: boolean
  canSubmitSuggestion: boolean
  canPublishAcceptance: boolean
  version: number
}
export interface Building extends HuelBuilding {
  buildingId: string
  name: string
  category: string
  levels: number | null
  heightM: number | null
  heightSource: string
  coverage: CoverageState
  acceptanceId: string | null
  acceptanceDate: string | null
  acceptanceBasis: string | null
  version: number
  hasSuggestion: boolean
  claimant: string | null
  sourceComplete: boolean
  g07SliceAuthorized: boolean
  g07DisabledReason: string | null
  suggestions: { id: string; version: number; evidenceNote: string; status: string; suggestedState: CoverageState }[]
}
export interface Review extends Building {
  suggestion: string | null
  siteId: string
  campusId: string
  campusName: string
}
export interface Snapshot {
  overview: Overview
  previous?: Overview
  ledger?: Ledger
  rows: Building[]
  reviews: Review[]
  missing: boolean
}
export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message) }
}

export async function request<T>(user: string, path: string, body?: object, method = body ? 'POST' : 'GET'): Promise<T> {
  const res = await fetch('/api/v1' + path, {
    method, headers: { 'X-Demo-User': user, ...(body && { 'Content-Type': 'application/json' }) },
    body: JSON.stringify(body),
  })
  const data = await res.json()
  if (!res.ok) throw new ApiError(data.error || '请求失败', res.status)
  return data
}

export function campusPath(id: string) {
  return '/campuses/' + encodeURIComponent(id)
}

export async function load(user: string, month: string, medium: Medium, demo: boolean, campusId: string): Promise<Snapshot> {
  const query = '?month=' + month + '&medium=' + medium
  const path = campusPath(campusId)
  const overviewAt = (m: string) => request<Overview>(user,
    '/overview?scope=' + (demo ? 'demo' : 'real') + '&month=' + m + '&medium=' + medium)
  const prev = months[months.indexOf(month) - 1]
  const [overview, previous, ledger, buildings, reviews] = await Promise.all([
    overviewAt(month), demo && prev ? overviewAt(prev) : undefined,
    campusId ? request<Ledger>(user, path + query) : undefined,
    campusId ? request<{items: Building[]}>(user, path + '/buildings' + query) : undefined,
    request<{items: Review[]; missingSources: {campusId:string}[]}>(user, '/reviews' + query),
  ])
  return {
    overview, previous, ledger, rows: buildings?.items ?? [],
    reviews: reviews.items.filter(r => (r.siteId === 'site-demo-isolated') === demo),
    missing: (!demo && !!ledger && !!buildings?.items.some(b=>!b.sourceComplete))
      || reviews.missingSources.some(item => (!demo && !campusId && item.campusId.startsWith("campus-")) || item.campusId === campusId),
  }
}
