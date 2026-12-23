import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

export const months = ['2026-10', '2026-11', '2026-12'] as const;
export const currentMonth = months[2];
export const media = ['wifi', 'wired', 'cellular_5g'] as const;
export const states = ['full', 'partial', 'uncovered', 'unknown'] as const;
export type Medium = typeof media[number];
export type FormalState = typeof states[number];

export const demoTotalsCampuses = ['east-demo', 'beichen-demo', 'xihu-demo'];
const aliases: Record<string, string[]> = {
  'school-henau': ['农大', '河农', '河南农大', 'HENAU'],
  'school-huel': ['财大', '河财', '河南财大', 'HUEL'],
  'school-henu': ['河大', 'HENU'],
};

interface BuildingSource {
  building_id: string;
  name: string;
  category: string;
  levels: number | null;
  height_m: number | null;
  height_source: string;
  g07_slice_authorized?: boolean;
  g07_disabled_reason?: string;
  demo_seed_2026_11?: Partial<Record<Medium, FormalState | 'available'>>;
  demo_seed_2026_12?: Partial<Record<Medium, FormalState | 'available'>> & {
    suggestion_id: string | null;
  };
}

interface Zone {
  campus_id: string;
  school_id: string;
  service_buildings: string[];
  equipment_note?: { ap_planned: number; ap_installed: number; change_reason: string | null };
}

interface Blueprint {
  generated_at: string;
  schema_version: string;
  candidate_ledger_summary: {
    ordinary_university_candidates: number;
    adult_university_candidates: number;
    verified_3d_sites_stage0_calibrated: number;
  };
  schools: { school_id: string; name: string }[];
  campuses: {
    campus_id: string; school_id: string; site_id: string; name: string;
    district: string; modeling_status: string; is_isolated_demo: boolean;
    colocated_with?: string;
  }[];
  sites: Record<string, { dataset_path: string; buildings: BuildingSource[] }>;
}

function readJson<T>(file: string): T {
  return JSON.parse(readFileSync(file, 'utf8')) as T;
}

// No supported reporting month in this workbook. Read once at startup and
// keep the reference batch separate from both monthly ledgers and acceptance.
function equipmentSamples(root: string) {
  const path = join(root, 'private/ledger-imports/脱敏数据-校园台账12.23.xlsx');
  if (!existsSync(path)) return [];
  const venv = join(root, 'tools/blender-pipeline/.venv/bin/python');
  const json = execFileSync(existsSync(venv) ? venv : 'python3',
    ['-I', join(root, 'tools/ledger/read_equipment.py'), path], { encoding: 'utf8', timeout: 5000 });
  return JSON.parse(json) as { school: string; campus: string; counts: number[] }[];
}

export function loadCatalog(repoRoot: string) {
  const samples = equipmentSamples(repoRoot);
  const spatialRoot = join(repoRoot, 'data/spatial');
  const blueprint = readJson<Blueprint>(join(spatialRoot, 'spatial_blueprint.json'));
  const demo = readJson<{ site_id: string; buildings: BuildingSource[]; zones: Zone[]; compliance_banner: string }>(
    join(spatialRoot, 'campuses/demo-isolated.json'),
  );
  const grounds = new Map<string, BuildingSource[]>();
  for (const [siteId, site] of Object.entries(blueprint.sites)) {
    let buildings = site.buildings;
    if (siteId === demo.site_id) {
      buildings = demo.buildings;
    } else if (siteId === 'site-henau-longzihu' || siteId === 'site-huel-zhengdong') {
      const layout = readJson<{ buildings: BuildingSource[] }>(join(repoRoot, site.dataset_path));
      buildings = layout.buildings;
    }
    const ids = new Set(buildings.map(building => building.building_id));
    if (ids.size !== buildings.length || site.buildings.length !== buildings.length ||
        site.buildings.some(building => !ids.has(building.building_id))) {
      throw new Error(`Stage 0 building IDs disagree for ${siteId}`);
    }
    grounds.set(siteId, buildings);
  }

  const campuses = new Map(blueprint.campuses.map(record => {
    const school = blueprint.schools.find(item => item.school_id === record.school_id);
    if (!school) throw new Error(`Unknown Stage 0 school: ${record.school_id}`);
    const buildings = grounds.get(record.site_id) ?? [];
    const zone = demo.zones.find(item => item.campus_id === record.campus_id);
    if (record.is_isolated_demo && (!zone || zone.school_id !== school.school_id ||
        record.site_id !== demo.site_id ||
        zone.service_buildings.some(id => !buildings.some(building => building.building_id === id)))) {
      throw new Error(`Stage 0 demo service scope disagrees for ${record.campus_id}`);
    }
    const serviceIds = new Set(zone?.service_buildings ?? buildings.map(building => building.building_id));
    return [record.campus_id, {
      campusId: record.campus_id,
      campusName: record.name,
      schoolId: school.school_id,
      schoolName: school.name,
      siteId: record.site_id,
      district: record.district,
      modelingStatus: record.modeling_status,
      isIsolatedDemo: record.is_isolated_demo,
      colocatedWith: record.colocated_with ?? null,
      aliases: aliases[school.school_id] ?? [],
      buildings: [...buildings].sort((a, b) => a.building_id.localeCompare(b.building_id)),
      serviceIds,
      demoEquipment: zone?.equipment_note,
      referenceCounts: record.is_isolated_demo ? undefined : samples.find(row =>
        row.school === school.name && row.campus === school.name + record.name)?.counts,
      sceneVersion: grounds.has(record.site_id) ? blueprint.schema_version : null,
    }] as const;
  }));

  return {
    campuses,
    sampleCount: samples.length,
    candidateSummary: blueprint.candidate_ledger_summary,
    demoBanner: demo.compliance_banner,
    generatedAt: blueprint.generated_at,
  };
}

export type Catalog = ReturnType<typeof loadCatalog>;
export type Campus = NonNullable<ReturnType<Catalog['campuses']['get']>>;
