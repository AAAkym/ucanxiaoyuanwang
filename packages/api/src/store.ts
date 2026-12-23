import { randomUUID } from 'node:crypto';
import { closeSync, existsSync, fsyncSync, mkdirSync, openSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { currentMonth, media, months, states, type Catalog, type Campus, type FormalState, type Medium } from './catalog.js';

export const equipmentLabels = {
  ap: 'AP', onu: 'ONU', switch: '交换机', ac: 'AC', gateway: '出口网关',
  bras: 'BRAS', firewall: '防火墙', server: '服务器',
};
export type EquipmentKey = keyof typeof equipmentLabels;
export const equipmentKeys = Object.keys(equipmentLabels) as EquipmentKey[];
export const countKeys = ['landline_count', 'wired_count', 'broadband_accounts'] as const;
type CountKey = typeof countKeys[number];
export type FieldKey = CountKey | `plan_${EquipmentKey}` | `installed_${EquipmentKey}`;
export const fieldKeys = new Set<string>([
  ...countKeys, ...equipmentKeys.flatMap(key => [`plan_${key}`, `installed_${key}`]),
]);

export interface Ledger {
  version: number;
  values: Partial<Record<FieldKey, number>>;
  planVersions: Partial<Record<EquipmentKey, string>>;
  changeReasons: Partial<Record<EquipmentKey, string>>;
  sourceState: 'simulated' | 'missing';
  planId: string | null;
}

export interface Acceptance {
  id: string;
  state: FormalState;
  date: string;
  basis: string;
  version: number;
}

export type SuggestionStatus = 'submitted' | 'in_review' | 'needs_evidence' | 'closed' | 'verified_by_acceptance';
export interface Suggestion {
  id: string;
  campusId: string;
  buildingId: string;
  month: string;
  medium: Medium;
  suggestedState: FormalState;
  evidenceNote: string;
  submitter: string;
  createdAt: string;
  status: SuggestionStatus;
  version: number;
  events: { actor: string; at: string; status: SuggestionStatus; note: string | null }[];
  acceptanceId?: string;
}

interface Audit {
  id: string;
  actor: string;
  at: string;
  action: string;
  target: string;
  reason: string | null;
  before: unknown;
  after: unknown;
  requestId?: string;
}

interface Operation {
  fingerprint: string;
  status: number;
  result: unknown;
}

export interface State {
  schemaVersion: 1;
  revision: number;
  nextSuggestion: number;
  ledgers: Record<string, Ledger>;
  formal: Record<string, Acceptance>;
  suggestions: Suggestion[];
  claims: Record<string, { claimant: string; at: string }>;
  audit: Audit[];
  requests: Record<string, Operation>;
}

export const ledgerKey = (campusId: string, month: string) => [campusId, month].join('/');
export const coverageKey = (campusId: string, buildingId: string, month: string, medium: Medium) =>
  [campusId, buildingId, month, medium].join('/');

export const simulatedBasis = '模拟演练验收批次（仅用于演示）';
export const missingBasis = '待核，缺正式逐栋验收表';

export function sourceComplete(campus: Campus, month: string, medium: Medium) {
  return campus.isIsolatedDemo && (month === months[1] || month === currentMonth) && medium !== 'cellular_5g' &&
    (!campus.colocatedWith || medium === 'wifi');
}

export function emptyLedger(): Ledger {
  return { version: 0, values: {}, planVersions: {}, changeReasons: {}, sourceState: 'missing', planId: null };
}

export function latestLedger(state: State, campusId: string, month: string): Ledger {
  return state.ledgers[ledgerKey(campusId, month)] ?? emptyLedger();
}

export function ledgerView(ledger: Ledger) {
  const equipment = equipmentKeys.map(key => {
    const planned = ledger.values[`plan_${key}`] ?? null;
    const installed = ledger.values[`installed_${key}`] ?? null;
    return {
      key, label: equipmentLabels[key], planned, installed,
      diff: planned === null || installed === null ? null : installed - planned,
      unit: '个',
      planVersion: ledger.planVersions[key] ?? (planned === null ? null : ledger.planId),
      changeReason: ledger.changeReasons[key] ?? null,
      sourceState: planned === null || installed === null ? 'missing' : ledger.sourceState,
    };
  });
  return {
    version: ledger.version, sourceState: ledger.sourceState, equipment,
    landline_count: ledger.values.landline_count ?? null,
    wired_count: ledger.values.wired_count ?? null,
    broadband_accounts: ledger.values.broadband_accounts ?? null,
  };
}

const demoLedger: Record<string, { ap: number; counts: number[]; standalone: number[] }> = {
  'east-demo': { ap: 126, counts: [22, 26, 2, 2, 1, 2, 3], standalone: [38, 586, 4100] },
  'beichen-demo': { ap: 100, counts: [18, 21, 2, 2, 1, 2, 2], standalone: [26, 418, 3260] },
  'xihu-demo': { ap: 78, counts: [14, 16, 1, 1, 1, 1, 2], standalone: [16, 290, 2100] },
  'east-demo-colocated-b': { ap: 64, counts: [12, 14, 1, 1, 1, 1, 1], standalone: [11, 228, 1320] },
};

function seed(catalog: Catalog): State {
  const state: State = {
    schemaVersion: 1, revision: 0, nextSuggestion: 1, ledgers: {}, formal: {},
    suggestions: [], claims: {}, audit: [], requests: {},
  };
  for (const campus of catalog.campuses.values()) {
    for (const month of months) {
      const demo = demoLedger[campus.campusId];
      if (!demo || month === months[0]) continue;

      const ledger = emptyLedger();
      ledger.version = 1;
      ledger.sourceState = 'simulated';
      ledger.planId = `DEMO-${campus.campusId}-P1`;
      const plan = [campus.demoEquipment?.ap_planned ?? demo.ap, ...demo.counts];
      equipmentKeys.forEach((key, index) => {
        ledger.values[`plan_${key}`] = plan[index];
        ledger.values[`installed_${key}`] = key === 'ap' && campus.demoEquipment
          ? campus.demoEquipment.ap_installed - (month === currentMonth ? 0 : 4)
          : plan[index] - (key === 'ap' && month !== currentMonth ? 4 : 0);
      });
      countKeys.forEach((key, index) => { ledger.values[key] = demo.standalone[index]; });
      state.ledgers[ledgerKey(campus.campusId, month)] = ledger;

      const inScope = campus.buildings.filter(building => campus.serviceIds.has(building.building_id));
      inScope.forEach((building, index) => {
        const buildingId = building.building_id;
        const source = month === currentMonth ? building.demo_seed_2026_12 : building.demo_seed_2026_11;
        for (const medium of media) {
          const coverage = campus.colocatedWith
            ? (medium === 'wifi' ? (['full', 'full', 'full', 'full', 'partial', 'unknown'] as const)[index] : undefined)
            : source?.[medium];
          if (!coverage || coverage === 'available' || !states.includes(coverage) || coverage === 'unknown') continue;
          state.formal[coverageKey(campus.campusId, buildingId, month, medium)] = {
            id: `DEMO-${campus.campusId}-${buildingId}-${month}-${medium}`,
            state: coverage, date: `${month}-15`, basis: simulatedBasis, version: 1,
          };
        }
        const suggestionId = building.demo_seed_2026_12?.suggestion_id;
        if (suggestionId && month === currentMonth && !campus.colocatedWith) {
          state.suggestions.push({
            id: suggestionId, campusId: campus.campusId, buildingId, month, medium: 'wifi',
            suggestedState: 'partial', evidenceNote: '隔离演示现场记录，需复核无线覆盖后提交验收。',
            submitter: 'emp_east', createdAt: '2026-12-16T02:00:00.000Z', status: 'submitted',
            version: 1, events: [],
          });
          state.nextSuggestion = Math.max(state.nextSuggestion, Number(suggestionId.slice(3)) + 1);
        }
      });
    }
  }
  return state;
}

export function openStore(file: string, catalog: Catalog) {
  function persist(next: State) {
    mkdirSync(dirname(file), { recursive: true, mode: 0o700 });
    const temporary = `${file}.${randomUUID()}.tmp`;
    try {
      const descriptor = openSync(temporary, 'wx', 0o600);
      try {
        writeFileSync(descriptor, JSON.stringify(next, null, 2) + '\n');
        fsyncSync(descriptor);
      } finally {
        closeSync(descriptor);
      }
      renameSync(temporary, file);
    } finally {
      rmSync(temporary, { force: true });
    }
  }

  let state: State;
  if (existsSync(file)) {
    state = JSON.parse(readFileSync(file, 'utf8')) as State;
    if (state.schemaVersion !== 1 || !Number.isSafeInteger(state.revision) ||
        !Number.isSafeInteger(state.nextSuggestion) || !state.ledgers || !state.formal ||
        !state.claims || !state.requests || !Array.isArray(state.suggestions) || !Array.isArray(state.audit)) {
      throw new Error('Unsupported demo state format');
    }
  } else {
    state = seed(catalog);
    persist(state);
  }

  return {
    get state(): Readonly<State> { return state; },
    // A single server process serializes these synchronous check-and-commit operations.
    update<T>(operation: (draft: State) => T): T {
      const draft = structuredClone(state);
      const result = operation(draft);
      draft.revision++;
      persist(draft);
      state = draft;
      return result;
    },
    reset() {
      const baseline = seed(catalog);
      baseline.revision = state.revision + 1;
      persist(baseline);
      state = baseline;
    },
  };
}

export type Store = ReturnType<typeof openStore>;
