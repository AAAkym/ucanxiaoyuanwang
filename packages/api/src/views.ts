import { currentMonth, media, type Campus, type Catalog, type Medium } from './catalog.js';
import { coverageKey, emptyLedger, equipmentKeys, equipmentLabels, latestLedger, ledgerView, missingBasis, sourceComplete, type State } from './store.js';

export const accounts = [
  { id: 'emp_east', name: '一线网格员 · 张明', role: 'staff', authorizedCampuses: ['east-demo', 'campus-henau-longzihu'] },
  { id: 'emp_beichen', name: '一线网格员 · 李华', role: 'staff', authorizedCampuses: ['beichen-demo', 'xihu-demo', 'campus-huel-zhengdong'] },
  { id: 'admin_zz', name: '郑州联通管理员 · 王主管', role: 'admin', authorizedCampuses: ['*'] },
] as const;

export type Account = typeof accounts[number];
export type Building = Campus['buildings'][number];

export function canAccess(account: Account, campusId: string) {
  const campuses: readonly string[] = account.authorizedCampuses;
  return campuses.includes('*') || campuses.includes(campusId);
}

export function buildingView(
  state: Readonly<State>, campus: Campus, building: Building, month: string, medium: Medium, account?: Account,
) {
  const buildingId = building.building_id;
  const inScope = campus.serviceIds.has(buildingId);
  const authorized = inScope && account !== undefined && canAccess(account, campus.campusId);
  const key = coverageKey(campus.campusId, buildingId, month, medium);
  const acceptance = inScope ? state.formal[key] : undefined;
  const coverage = inScope ? acceptance?.state ?? 'unknown' : 'out_of_scope';
  const suggestions = authorized ? state.suggestions.filter(item => item.campusId === campus.campusId &&
    item.buildingId === buildingId && item.month === month && item.medium === medium) : [];
  const active = suggestions.find(item => item.status !== 'closed' && item.status !== 'verified_by_acceptance');
  const complete = sourceComplete(campus, month, medium);
  const nextAction = coverage !== 'unknown' || !authorized ? null :
    active ? 'follow_acceptance' : complete ? 'check_with_owner' : 'check_source_batch';
  const g07SliceAuthorized = inScope && building.g07_slice_authorized === true;

  return {
    buildingId, name: building.name, category: building.category,
    levels: building.levels ?? null, heightM: building.height_m ?? null, heightSource: building.height_source,
    coverage, sourceComplete: inScope && complete, version: acceptance?.version ?? 0,
    acceptanceId: acceptance?.id ?? null, acceptanceDate: acceptance?.date ?? null,
    acceptanceBasis: acceptance?.basis ?? (coverage === 'unknown' ? missingBasis : null),
    suggestions, hasSuggestion: active !== undefined, claimant: authorized ? state.claims[key]?.claimant ?? null : null,
    nextAction, g07SliceAuthorized,
    g07DisabledReason: g07SliceAuthorized ? null : building.g07_disabled_reason ?? '当前档案无该楼栋的授权分层图纸。',
  };
}

export function summarize(
  state: Readonly<State>, campus: Campus, month: string, medium: Medium, buildingId?: string,
) {
  const totals = { full: 0, partial: 0, uncovered: 0, unknown: 0, total: 0 };
  for (const building of campus.buildings) {
    if (!campus.serviceIds.has(building.building_id) || (buildingId && buildingId !== building.building_id)) continue;
    const coverage = state.formal[coverageKey(campus.campusId, building.building_id, month, medium)]?.state ?? 'unknown';
    totals[coverage]++;
    totals.total++;
  }
  return totals;
}

export function campusSummary(catalog: Catalog, campus: Campus) {
  const colocatedSiblings = [...catalog.campuses.values()].filter(other =>
    other.siteId === campus.siteId && other.schoolId !== campus.schoolId &&
    (campus.colocatedWith === other.campusId || other.colocatedWith === campus.campusId ||
      [...campus.serviceIds].some(id => other.serviceIds.has(id))))
    .map(other => ({
      campusId: other.campusId, campusName: other.campusName, schoolId: other.schoolId, schoolName: other.schoolName,
    }));
  return {
    campusId: campus.campusId, campusName: campus.campusName, schoolId: campus.schoolId, schoolName: campus.schoolName,
    siteId: campus.siteId, modelingStatus: campus.modelingStatus, district: campus.district,
    isIsolatedDemo: campus.isIsolatedDemo, colocatedSiblings, colocatedWith: campus.colocatedWith,
    complianceBanner: campus.isIsolatedDemo ? catalog.demoBanner : null,
  };
}

export function campusDetail(state: Readonly<State>, catalog: Catalog, campus: Campus, month: string, account: Account) {
  const authorized = canAccess(account, campus.campusId);
  const editable = month === currentMonth;
  const historicalCorrection = account.role === 'admin' && month < currentMonth;
  const visibleLedger = authorized || campus.isIsolatedDemo;
  const ledger = ledgerView(visibleLedger ? latestLedger(state, campus.campusId, month) : emptyLedger());
  // Never propagate undated counts into historical months or an edit form.
  const counts = authorized && !campus.isIsolatedDemo && month === currentMonth &&
    !ledger.version ? campus.referenceCounts : undefined;
  const equipmentSample = counts && equipmentKeys.map((key, i) => {
    const planned = counts[i], installed = counts[i + equipmentKeys.length];
    return { key, label: equipmentLabels[key], planned, installed, diff: installed - planned };
  });
  const coverage = Object.fromEntries(media.map(medium => [medium, {
    ...summarize(state, campus, month, medium),
    sourceComplete: sourceComplete(campus, month, medium),
  }])) as Record<Medium, ReturnType<typeof summarize> & { sourceComplete: boolean }>;

  return {
    ...campusSummary(catalog, campus), month, editable, ...ledger, equipmentSample, coverage,
    sceneVersion: campus.sceneVersion,
    canEditFields: authorized && (editable || historicalCorrection),
    canSubmitSuggestion: authorized && editable && campus.serviceIds.size > 0,
    canPublishAcceptance: account.role === 'admin' && (editable || historicalCorrection) && campus.serviceIds.size > 0,
  };
}
