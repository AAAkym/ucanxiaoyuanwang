import { registerAssistant } from './assistant.js';
import { randomUUID } from 'node:crypto';
import type { FastifyInstance, FastifyReply, FastifyRequest } from 'fastify';
import {
  currentMonth, demoTotalsCampuses, media, months, states, type Campus, type Catalog, type Medium,
} from './catalog.js';
import {
  coverageKey, equipmentKeys, fieldKeys, latestLedger, ledgerKey, ledgerView, simulatedBasis, sourceComplete,
  type FieldKey, type State, type Store, type SuggestionStatus,
} from './store.js';
import { accounts, buildingView, canAccess, campusDetail, campusSummary, summarize, type Account } from './views.js';

export class ApiError extends Error {
  constructor(readonly statusCode: number, message: string, readonly details: Record<string, unknown> = {}) {
    super(message);
  }
}

type Input = Record<string, unknown>;
type Query = { Querystring: Input };
type CampusRoute = Query & { Params: { campusId: string } };
type BuildingRoute = Query & { Params: { campusId: string; buildingId: string } };

function object(value: unknown): Input {
  if (value === undefined) return {};
  if (value === null || typeof value !== 'object' || Array.isArray(value)) throw new ApiError(422, '需要 JSON 对象。');
  return value as Input;
}

function string(value: unknown, name: string, required = false, max = 2048): string | undefined {
  if (value === undefined && !required) return undefined;
  if (typeof value !== 'string' || !value.trim() || value.length > max) {
    throw new ApiError(422, `${name} 格式无效。`);
  }
  return value.trim();
}

function requiredString(value: unknown, name: string, max?: number): string {
  return string(value, name, true, max)!;
}

function monthOf(value: unknown): string {
  const month = value ?? currentMonth;
  if (typeof month !== 'string' || !/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) {
    throw new ApiError(422, 'month 应为 YYYY-MM。');
  }
  return month;
}

function oneOf<T extends string>(values: readonly T[], value: unknown, name: string): T {
  if (typeof value !== 'string' || !values.includes(value as T)) throw new ApiError(422, `${name} 无效。`);
  return value as T;
}

function mediumOf(value: unknown): Medium {
  return oneOf(media, value ?? 'wifi', 'medium');
}

function version(value: unknown): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0) {
    throw new ApiError(422, '需要非负整数 expectedVersion。');
  }
  return value;
}

function dateOf(value: unknown): string {
  const date = requiredString(value, 'acceptanceDate', 10);
  const parsed = new Date(date + 'T00:00:00.000Z');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(parsed.valueOf()) ||
      parsed.toISOString().slice(0, 10) !== date) {
    throw new ApiError(422, 'acceptanceDate 应为有效的 YYYY-MM-DD 日期。');
  }
  return date;
}

function authorize(account: Account, campus: Campus) {
  if (!canAccess(account, campus.campusId)) throw new ApiError(403, '当前账号无该校区责任权限。');
}

function requireAdmin(account: Account) {
  if (account.role !== 'admin') throw new ApiError(403, '该操作仅限管理员。');
}

function allowMonth(month: string, account: Account, reason?: string) {
  if (month === currentMonth || (month < currentMonth && account.role === 'admin' && reason)) return;
  throw new ApiError(403, month > currentMonth ? '未来业务月暂不可编辑。' : '历史月只读。管理员更正须提交理由。');
}

function audit(
  state: State, actor: Account, action: string, target: string,
  before: unknown, after: unknown, body: Input, reason?: string,
) {
  const id = `AUD-${state.revision + 1}`;
  state.audit.push({
    id, actor: actor.id, action, target, before: structuredClone(before), after: structuredClone(after),
    at: new Date().toISOString(), reason: reason ?? null, requestId: body.requestId as string | undefined,
  });
  return id;
}

// Canonicalize JSON object property order so equivalent retries share a request id.
function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).sort(([a], [b]) => a.localeCompare(b))
      .map(([key, item]) => [key, canonical(item)]));
  }
  return value;
}

export async function registerApi(app: FastifyInstance, catalog: Catalog, store: Store, repoRoot:string) {
  const sessions = new Map<string, Account>();
  const cookieName = 'ucan_demo_session';
  const sessionCookie = (request: FastifyRequest) => request.headers.cookie?.split(';')
    .map(cookie => cookie.trim()).find(cookie => cookie.startsWith(cookieName + '='))?.slice(cookieName.length + 1);
  const setCookie = (reply: FastifyReply, value: string) =>
    reply.header('Set-Cookie', `${cookieName}=${value}; Path=/; HttpOnly; SameSite=Strict`);
  const findAccount = (id: unknown) => accounts.find(account => account.id === id);
  const publicAccount = (account: Account) => ({ ...account, userId: account.id, displayName: account.name, currentMonth });

  function currentAccount(request: FastifyRequest): Account {
    const header = request.headers['x-demo-user'];
    const cookie = sessionCookie(request);
    const account = header !== undefined ? findAccount(header) : cookie ? sessions.get(cookie) : accounts[0];
    if (!account) throw new ApiError(401, '请选择演示账号。');
    return account;
  }

  registerAssistant(app,repoRoot,currentAccount)

  function getCampus(campusId: string): Campus {
    const campus = catalog.campuses.get(campusId);
    if (!campus) throw new ApiError(404, '校区不存在。');
    return campus;
  }

  function getBuilding(campus: Campus, buildingId: string, inScope = false) {
    const building = campus.buildings.find(item => item.building_id === buildingId);
    if (!building) throw new ApiError(404, '楼栋不存在。');
    if (inScope && !campus.serviceIds.has(buildingId)) throw new ApiError(403, '楼栋不在该校区服务范围内。');
    return building;
  }

  function commit(
    reply: FastifyReply, account: Account, body: Input, operation: string, target: string, status: number,
    update: (draft: State) => unknown,
  ) {
    const requestId = string(body.requestId, 'requestId', false, 128);
    const key = requestId ? [account.id, requestId].join('/') : undefined;
    const fingerprint = key ? JSON.stringify(canonical([operation, target, body])) : '';
    const prior = key ? store.state.requests[key] : undefined;
    if (prior) {
      if (prior.fingerprint !== fingerprint) throw new ApiError(409, 'requestId 已被不同请求使用。');
      return reply.code(prior.status).send(prior.result);
    }
    const result = store.update(draft => {
      const result = update(draft);
      if (key) draft.requests[key] = { fingerprint, status, result };
      return result;
    });
    return reply.code(status).send(result);
  }

  app.addHook('onRequest', async (_request, reply) => {
    reply.header('Cache-Control', 'no-store');
  });

  app.post('/sessions', (request, reply) => {
    const body = object(request.body);
    const account = findAccount(body.userId ?? body.accountId ?? body.username ?? body.id ?? request.headers['x-demo-user']);
    if (!account) throw new ApiError(401, '演示账号无效。');
    const previous = sessionCookie(request);
    if (previous) sessions.delete(previous);
    const session = randomUUID();
    sessions.set(session, account);
    setCookie(reply, session);
    return publicAccount(account);
  });

  app.delete('/sessions/current', (request, reply) => {
    const previous = sessionCookie(request);
    if (previous) sessions.delete(previous);
    setCookie(reply, 'signed-out');
    return reply.code(204).send();
  });

  app.get('/me', request => publicAccount(currentAccount(request)));

  app.get<Query>('/overview', request => {
    const account = currentAccount(request);
    const month = monthOf(request.query.month);
    const scope = oneOf(['demo', 'real'], request.query.scope ?? 'real', 'scope');
    const medium = mediumOf(request.query.medium);
    const snapshotId = `demo-${store.state.revision}`;
    if (scope === 'real') {
      const summary = catalog.candidateSummary;
      return {
        month, scope, snapshotId, medium, verifiedSites: summary.verified_3d_sites_stage0_calibrated,
        ordinaryCandidates: summary.ordinary_university_candidates, adultCandidates: summary.adult_university_candidates,
      };
    }

    const totals = { full: 0, partial: 0, uncovered: 0, unknown: 0, total: 0 };
    const pending = { pendingNoSuggestion: 0, pendingWithSuggestion: 0 };
    const campuses = demoTotalsCampuses.map(campusId => {
      const campus = getCampus(campusId);
      const summary = summarize(store.state, campus, month, medium);
      for (const key of Object.keys(totals) as (keyof typeof totals)[]) totals[key] += summary[key];
      if (sourceComplete(campus, month, medium)) {
        // The isolated dashboard exposes aggregate fixture counts. Operational detail remains scoped.
        for (const buildingId of campus.serviceIds) {
          const acceptance = store.state.formal[coverageKey(campusId, buildingId, month, medium)];
          if (acceptance && acceptance.state !== 'unknown') continue;
          const hasSuggestion = store.state.suggestions.some(item => item.campusId === campusId &&
            item.buildingId === buildingId && item.month === month && item.medium === medium &&
            item.status !== 'closed' && item.status !== 'verified_by_acceptance');
          pending[hasSuggestion ? 'pendingWithSuggestion' : 'pendingNoSuggestion']++;
        }
      }
      return { ...campusSummary(catalog, campus), ...summary, authorized: canAccess(account, campusId) };
    });
    const complete = demoTotalsCampuses.every(id => sourceComplete(getCampus(id), month, medium));
    const apDiff = ledgerView(latestLedger(store.state, 'beichen-demo', month)).equipment.find(item => item.key === 'ap')!.diff;
    return {
      month, scope, medium, snapshotId, sourceComplete: complete, complianceBanner: catalog.demoBanner,
      ...totals,
      pendingNoSuggestion: complete ? pending.pendingNoSuggestion : null,
      pendingWithSuggestion: complete ? pending.pendingWithSuggestion : null,
      apDiff, campuses,
    };
  });

  app.get<Query>('/campuses', request => {
    const account = currentAccount(request);
    const month = monthOf(request.query.month);
    const keyword = typeof request.query.q === 'string' ? request.query.q.normalize('NFKC').trim().toLowerCase() : '';
    const scope = request.query.scope === undefined ? null : oneOf(['demo', 'real'], request.query.scope, 'scope');
    const items = [...catalog.campuses.values()].filter(campus => {
      if (scope && campus.isIsolatedDemo !== (scope === 'demo')) return false;
      const terms = [campus.campusId, campus.campusName, campus.schoolName, campus.siteId, campus.district, ...campus.aliases];
      return terms.join(' ').normalize('NFKC').toLowerCase().includes(keyword);
    }).map(campus => ({ ...campusSummary(catalog, campus), authorized: canAccess(account, campus.campusId) }));
    const extra = keyword && scope !== 'demo' ? catalog.directory.filter(s =>
      [s.name,s.code,s.base,...s.places.flatMap(p => [p.name,p.address,s.name+p.name])]
        .some(v=>v.normalize('NFKC').replace(/\s/g,'').toLowerCase().includes(keyword.replace(/\s/g,''))))
      .map(s=>({campusId:'archive-'+s.code, schoolId:s.code, schoolName:s.name, campusName:'高校档案',
        siteId:'archive',district:s.places.slice(0,2).map(p=>p.name+' '+p.address).join(' · ') || '地址待核',
        modelingStatus:'查看资料',isIsolatedDemo:false,authorized:false,colocatedSiblings:[],colocatedWith:null})) : [];
    return { month, total: items.length + extra.length, items: [...items,...extra] };
  });

  app.get<CampusRoute>('/campuses/:campusId', request => campusDetail(
    store.state, catalog, getCampus(request.params.campusId), monthOf(request.query.month), currentAccount(request),
  ));

  app.patch<CampusRoute>('/campuses/:campusId/fields', (request, reply) => {
    const account = currentAccount(request);
    const campus = getCampus(request.params.campusId);
    authorize(account, campus);
    if (!campus.isIsolatedDemo) throw new ApiError(403, '真实资料须在高校档案中单独登录后处理。');
    const body = object(request.body);
    const month = monthOf(body.month ?? request.query.month);
    const reason = string(body.reason, 'reason');
    allowMonth(month, account, reason);
    const target = ledgerKey(campus.campusId, month);
    // Accept the field-change array from docs/05 and a keyed object for simple forms.
    const entries = Array.isArray(body.changes) ? body.changes.map(object) :
      Object.entries(object(body.changes ?? body.fields)).map(([key, value]): Input => ({ key, value }));
    if (!entries.length) throw new ApiError(422, '至少需要一个台账字段。');
    const expectedVersion = version(body.expectedVersion ?? entries[0].expectedVersion);
    const keys = new Set<string>();
    const changes = entries.map(change => {
      const key = requiredString(change.key, 'key', 64);
      if (!fieldKeys.has(key) || keys.has(key)) throw new ApiError(422, '台账字段无效或重复。');
      if (change.expectedVersion !== undefined && version(change.expectedVersion) !== expectedVersion) {
        throw new ApiError(422, '同批台账修改须使用同一版本。');
      }
      if (typeof change.value !== 'number' || !Number.isSafeInteger(change.value) || change.value < 0) {
        throw new ApiError(422, '设备与户数必须是非负整数。');
      }
      keys.add(key);
      return { key: key as FieldKey, value: change.value };
    });
    return commit(reply, account, body, 'fields', target, 200, draft => {
      const before = latestLedger(draft, campus.campusId, month);
      if (expectedVersion !== before.version) {
        throw new ApiError(409, '台账已有更新。', { current: ledgerView(before), version: before.version });
      }
      const after = structuredClone(before);
      after.version++;
      after.sourceState = 'simulated';
      for (const { key, value } of changes) after.values[key] = value;
      for (const key of equipmentKeys) {
        if (keys.has(`plan_${key}`)) after.planVersions[key] = `DEMO-${campus.campusId}-${month}-P${after.version}`;
        if (reason && (keys.has(`installed_${key}`) || keys.has(`plan_${key}`))) after.changeReasons[key] = reason;
      }
      draft.ledgers[target] = after;
      const auditId = audit(draft, account, 'fields', target, before, after, body, reason);
      return { ...campusDetail(draft, catalog, campus, month, account), auditId };
    });
  });

  app.get<CampusRoute>('/campuses/:campusId/buildings', request => {
    const account = currentAccount(request);
    const campus = getCampus(request.params.campusId);
    const month = monthOf(request.query.month);
    const medium = mediumOf(request.query.medium);
    const items = campus.buildings.map(building => buildingView(store.state, campus, building, month, medium, account))
      .filter(item => (!request.query.category || item.category === request.query.category) &&
        (!request.query.state || item.coverage === request.query.state));
    return {
      campusId: campus.campusId, month, medium, total: items.length, items,
      summary: summarize(store.state, campus, month, medium), sourceComplete: sourceComplete(campus, month, medium),
    };
  });

  app.post<BuildingRoute>('/campuses/:campusId/buildings/:buildingId/claim', (request, reply) => {
    const account = currentAccount(request);
    const campus = getCampus(request.params.campusId);
    authorize(account, campus);
    if (!campus.isIsolatedDemo) throw new ApiError(403, '真实资料须在高校档案中单独登录后处理。');
    const building = getBuilding(campus, request.params.buildingId, true);
    const body = object(request.body);
    const month = monthOf(body.month ?? request.query.month);
    const medium = mediumOf(body.medium ?? request.query.medium);
    allowMonth(month, account);
    const target = coverageKey(campus.campusId, building.building_id, month, medium);

    return commit(reply, account, body, 'claim', target, 200, draft => {
      const view = buildingView(draft, campus, building, month, medium, account);
      if (view.coverage !== 'unknown' || !view.sourceComplete) throw new ApiError(409, '楼栋没有可认领的当期待核事项。');
      const prior = draft.claims[target];
      if (prior && prior.claimant !== account.id) throw new ApiError(409, '该事项已被认领。', { claimant: prior.claimant });
      if (prior) return { ...view, claimedAt: prior.at };
      const claim = { claimant: account.id, at: new Date().toISOString() };
      draft.claims[target] = claim;
      const auditId = audit(draft, account, 'claim', target, null, claim, body);
      return { ...view, claimant: claim.claimant, claimedAt: claim.at, auditId };
    });
  });

  app.post<BuildingRoute>('/campuses/:campusId/buildings/:buildingId/suggestions', (request, reply) => {
    const account = currentAccount(request);
    const campus = getCampus(request.params.campusId);
    authorize(account, campus);
    if (!campus.isIsolatedDemo) throw new ApiError(403, '真实资料须在高校档案中单独登录后处理。');
    const building = getBuilding(campus, request.params.buildingId, true);
    const body = object(request.body);
    const month = monthOf(body.month ?? request.query.month);
    const medium = mediumOf(body.medium ?? request.query.medium);
    allowMonth(month, account);
    const suggestedState = oneOf(states, body.suggestedState, 'suggestedState');
    const evidenceNote = requiredString(body.evidenceNote, 'evidenceNote');
    const target = coverageKey(campus.campusId, building.building_id, month, medium);

    return commit(reply, account, body, 'suggestion', target, 201, draft => {
      const claim = draft.claims[target];
      if (claim && claim.claimant !== account.id && account.role !== 'admin') {
        throw new ApiError(409, '该事项正由其他责任人办理。');
      }
      const suggestion = {
        id: `JY-${String(draft.nextSuggestion++).padStart(2, '0')}`, campusId: campus.campusId,
        buildingId: building.building_id, month, medium, suggestedState, evidenceNote, submitter: account.id,
        createdAt: new Date().toISOString(), status: 'submitted' as const, version: 1, events: [],
      };
      draft.suggestions.push(suggestion);
      const auditId = audit(draft, account, 'suggestion', target, null, suggestion, body);
      const view = buildingView(draft, campus, building, month, medium, account);
      return { ...suggestion, ...view, suggestion, auditId };
    });
  });

  app.get<Query>('/suggestions', request => {
    const account = currentAccount(request);
    const campusId = request.query.campusId === undefined ? undefined : requiredString(request.query.campusId, 'campusId');
    if (campusId) authorize(account, getCampus(campusId));
    const month = request.query.month === undefined ? undefined : monthOf(request.query.month);
    const medium = request.query.medium === undefined ? undefined : mediumOf(request.query.medium);
    const items = store.state.suggestions.filter(item => canAccess(account, item.campusId) &&
      (account.role === 'admin' || item.submitter === account.id) &&
      (!campusId || campusId === item.campusId) && (!month || month === item.month) && (!medium || medium === item.medium));
    return { total: items.length, items };
  });

  app.post<{ Params: { id: string } }>('/suggestions/:id/review', (request, reply) => {
    const account = currentAccount(request);
    const prior = store.state.suggestions.find(item => item.id === request.params.id);
    if (!prior) throw new ApiError(404, '建议不存在。');
    authorize(account, getCampus(prior.campusId));
    if (!getCampus(prior.campusId).isIsolatedDemo) throw new ApiError(403, '请使用核查中心。');
    const body = object(request.body);
    const action = oneOf(['review', 'comment', 'close', 'return'], body.action ?? 'review', 'action');
    if (action !== 'comment' || prior.submitter !== account.id) requireAdmin(account);
    const note = string(body.comment ?? body.note ?? body.reason, 'comment', action !== 'review');
    allowMonth(prior.month, account, string(body.reason, 'reason'));
    const expectedVersion = body.expectedVersion === undefined ? undefined : version(body.expectedVersion);

    return commit(reply, account, body, 'suggestion-review', prior.id, 200, draft => {
      const index = draft.suggestions.findIndex(item => item.id === prior.id);
      const item = draft.suggestions[index];
      if (expectedVersion !== undefined && expectedVersion !== item.version) {
        throw new ApiError(409, '建议已有更新。', { current: item });
      }
      if (action !== 'comment' && (item.status === 'closed' || item.status === 'verified_by_acceptance')) {
        throw new ApiError(409, '建议已结案。');
      }
      const transitions: Record<typeof action, SuggestionStatus> = {
        comment: item.status, review: 'in_review', close: 'closed', return: 'needs_evidence',
      };
      const status = transitions[action];
      const event = { actor: account.id, at: new Date().toISOString(), status, note: note ?? null };
      const suggestion = { ...item, status, version: item.version + 1, events: [...item.events, event] };
      draft.suggestions[index] = suggestion;
      const auditId = audit(draft, account, 'suggestion-review', item.id, item, suggestion, body, note);
      return { ...suggestion, auditId };
    });
  });

  app.post('/acceptance/publish', (request, reply) => {
    const account = currentAccount(request);
    requireAdmin(account);
    const body = object(request.body);
    const campus = getCampus(requiredString(body.campusId, 'campusId'));
    if (!campus.isIsolatedDemo) throw new ApiError(403, '真实验收须由资料管理员发布。');
    const building = getBuilding(campus, requiredString(body.buildingId, 'buildingId'), true);
    const month = monthOf(body.month);
    const medium = mediumOf(body.medium);
    const reason = string(body.reason, 'reason');
    allowMonth(month, account, reason);
    const coverage = oneOf(states, body.state, 'state');
    const id = requiredString(body.acceptanceNo, 'acceptanceNo', 128);
    const date = dateOf(body.acceptanceDate);
    const source = requiredString(body.basis, 'basis');
    const basis = source.startsWith(simulatedBasis) ? source : `${simulatedBasis} · ${source}`;
    const target = coverageKey(campus.campusId, building.building_id, month, medium);
    const expectedVersion = body.expectedVersion === undefined ? undefined : version(body.expectedVersion);

    return commit(reply, account, body, 'acceptance', target, 201, draft => {
      const before = draft.formal[target];
      if (expectedVersion !== undefined && expectedVersion !== (before?.version ?? 0)) {
        throw new ApiError(409, '正式验收已有更新。', { current: before ?? null });
      }
      if (before?.id === id) {
        if (before.state !== coverage || before.date !== date || before.basis !== basis) {
          throw new ApiError(409, '相同验收编号已有不同内容。');
        }
        return buildingView(draft, campus, building, month, medium, account);
      }
      const record = { id, state: coverage, date, basis, version: (before?.version ?? 0) + 1 };
      draft.formal[target] = record;
      const verifiedSuggestions: string[] = [];
      if (coverage !== 'unknown') {
        for (const suggestion of draft.suggestions) {
          if (coverageKey(suggestion.campusId, suggestion.buildingId, suggestion.month, suggestion.medium) !== target ||
              suggestion.status === 'closed' || suggestion.status === 'verified_by_acceptance') continue;
          suggestion.status = 'verified_by_acceptance';
          suggestion.version++;
          suggestion.acceptanceId = id;
          suggestion.events.push({ actor: account.id, at: new Date().toISOString(), status: suggestion.status, note: basis });
          verifiedSuggestions.push(suggestion.id);
        }
        delete draft.claims[target];
      }
      const auditId = audit(draft, account, 'acceptance', target, before ?? null, { ...record, verifiedSuggestions }, body, reason);
      return {
        ...buildingView(draft, campus, building, month, medium, account),
        summary: summarize(draft, campus, month, medium), auditId,
      };
    });
  });

  app.get<CampusRoute>('/campuses/:campusId/timeline', request => {
    const account = currentAccount(request);
    const campus = getCampus(request.params.campusId);
    const medium = mediumOf(request.query.medium);
    const buildingId = string(request.query.buildingId, 'buildingId');
    const building = buildingId ? getBuilding(campus, buildingId) : undefined;
    const startMonth = request.query.startMonth === undefined ? months[0] : monthOf(request.query.startMonth);
    const endMonth = request.query.endMonth === undefined ? currentMonth : monthOf(request.query.endMonth);
    if (startMonth > endMonth) throw new ApiError(422, '时间轴起始月不能晚于结束月。');
    const items = months.filter(month => month >= startMonth && month <= endMonth).map(month => {
      const view = building && buildingView(store.state, campus, building, month, medium, account);
      const totals = summarize(store.state, campus, month, medium, buildingId);
      return {
        month, ...totals, totals, sourceComplete: sourceComplete(campus, month, medium),
        sceneVersion: campus.sceneVersion, editable: campus.isIsolatedDemo && month === currentMonth,
        ...(view && { coverage: view.coverage, acceptanceId: view.acceptanceId,
          acceptanceDate: view.acceptanceDate, acceptanceBasis: view.acceptanceBasis }),
      };
    });
    return { campusId: campus.campusId, medium, buildingId: buildingId ?? null, items };
  });

  app.get<Query>('/reviews', request => {
    const account = currentAccount(request);
    const month = monthOf(request.query.month);
    const medium = mediumOf(request.query.medium);
    const campusId = string(request.query.campusId, 'campusId');
    if (campusId) authorize(account, getCampus(campusId));
    const campuses = [...catalog.campuses.values()].filter(campus => canAccess(account, campus.campusId) &&
      (!campusId || campus.campusId === campusId));
    const missingSources = campuses.filter(campus => !sourceComplete(campus, month, medium))
      .map(campus => ({ campusId: campus.campusId, campusName: campus.campusName, reason: '当期来源批次待核' }));
    const items = campuses.flatMap(campus => {
      if (!sourceComplete(campus, month, medium)) return [];
      return campus.buildings.map(building => buildingView(store.state, campus, building, month, medium, account))
        .filter(view => view.nextAction !== null)
        .map(view => ({
          ...view, campusId: campus.campusId, campusName: campus.campusName, siteId: campus.siteId,
          month, medium, suggestion: view.suggestions.find(item => item.status !== 'closed' &&
            item.status !== 'verified_by_acceptance')?.id ?? null,
        }));
    }).sort((a, b) => Number(a.hasSuggestion) - Number(b.hasSuggestion) || a.buildingId.localeCompare(b.buildingId));
    return {
      snapshotId: `demo-${store.state.revision}`, month, medium, campusId: campusId ?? null,
      sourceComplete: missingSources.length === 0, missingSources, total: items.length, items,
    };
  });

  app.post('/demo/reset', (request) => {
    requireAdmin(currentAccount(request));
    store.reset();
    return { reset: true, month: currentMonth, snapshotId: `demo-${store.state.revision}` };
  });
}
