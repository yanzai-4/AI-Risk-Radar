// Zod schemas, types and a loader for the static labs files in public/data/labs (built by tools/build_vendor_static.py).
import { z } from "zod";
import { ApiError } from "../api/client";

/** Envelope shared by every labs file around its `data`. */
function labsFile<T extends z.ZodType>(data: T) {
  return z.object({
    schema_version: z.literal(1),
    registry_sha256: z.string().regex(/^[0-9a-f]{64}$/),
    source_ids: z.array(z.string()),
    inputs: z.record(z.string(), z.string()),
    data,
  });
}

const isoDate = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);
const month = z.string().regex(/^\d{4}-\d{2}$/);
const pct = z.number().min(0).max(100);
const share = z.number().min(0).max(1);
const vendor = z.enum(["openai", "anthropic", "google", "microsoft", "meta"]);

/** One registry entry (knowledge/sources.yaml). */
export const SourceEntrySchema = z.object({
  id: z.string(),
  category: z.string(),
  name: z.string(),
  provider: z.string(),
  version: z.string(),
  retrieved: isoDate,
  license: z.string(),
  license_url: z.string().nullable(),
  url: z.string(),
  citation: z.string(),
  bibtex: z.string().nullable(),
  attribution: z.string(),
  used_for: z.array(z.string()),
});
export type SourceEntry = z.infer<typeof SourceEntrySchema>;

export const SourcesFileSchema = labsFile(z.object({ sources: z.array(SourceEntrySchema) }));
export type SourcesFile = z.infer<typeof SourcesFileSchema>;

export const UsageActivitiesFileSchema = labsFile(
  z.object({
    gwa: z.array(z.object({ code: z.string(), title: z.string() })),
    series: z.array(
      z.object({
        vendor,
        dataset: z.string(),
        release: z.string(),
        period_start: isoDate,
        period_end: isoDate,
        values: z.record(z.string(), share),
      }),
    ),
  }),
);
export type UsageActivitiesFile = z.infer<typeof UsageActivitiesFileSchema>;

export const UsageAutomationFileSchema = labsFile(
  z.object({
    anthropic: z.array(
      z.object({
        release: z.string(),
        source: z.enum(["claude_ai", "1p_api"]),
        period_start: isoDate,
        period_end: isoDate,
        automation_pct: pct,
        augmentation_pct: pct,
      }),
    ),
    openai_ask_do_express: z.array(
      z.object({ month, work_related: z.boolean(), asking: share, doing: share, expressing: share }),
    ),
    google_full_automation: z.array(
      z.object({ soc_major: z.string(), title: z.string(), full_automation_pct: pct, non_routine_cognitive_pct: pct.nullable() }),
    ),
  }),
);
export type UsageAutomationFile = z.infer<typeof UsageAutomationFileSchema>;

export const UsageWorkShareFileSchema = labsFile(
  z.object({
    openai: z.array(z.object({ month, work_share: share })),
    anthropic: z.array(
      z.object({
        release: z.string(),
        period_start: isoDate,
        period_end: isoDate,
        work_pct: pct,
        personal_pct: pct.nullable(),
        coursework_pct: pct.nullable(),
      }),
    ),
    google: z.object({ countries_reporting: z.number().int().min(0), median_work_share_pct: pct.nullable() }),
  }),
);
export type UsageWorkShareFile = z.infer<typeof UsageWorkShareFileSchema>;

const namePct = z.tuple([z.string(), pct]);

export const UsageGeographyFileSchema = labsFile(
  z.object({
    countries: z.array(
      z.object({
        iso2: z.string().regex(/^[A-Z]{2}$/),
        name: z.string(),
        ms_diffusion: z.record(z.string(), pct).nullable(),
        google: z
          .object({
            work_share_pct: pct.nullable(),
            top_languages: z.array(namePct),
          })
          .nullable(),
        anthropic_usage_index: z.number().min(0).nullable(),
        openai_rank: z.object({ quarter: isoDate, rank: z.number().int().min(1) }).nullable(),
      }),
    ),
    ms_periods: z.array(z.string()),
  }),
);
export type UsageGeographyFile = z.infer<typeof UsageGeographyFileSchema>;

export const UsageOccupationsFileSchema = labsFile(
  z.object({
    soc_major: z.array(
      z.object({
        code: z.string().regex(/^\d{2}-0000$/),
        title: z.string(),
        google_non_negligible_pct: pct.nullable(),
        anthropic_pct: pct.nullable(),
        ms_applicability: share.nullable(),
        openai_archetype_employment: z.record(z.string(), z.number().int().min(0)),
      }),
    ),
    google_broad_top: z.array(z.object({ soc_code: z.string(), soc_major: z.string(), share_pct: pct })),
    ms_top: z.array(z.object({ soc_code: z.string(), title: z.string(), score: share })),
    openai_archetypes: z.array(z.object({ archetype: z.string(), employment: z.number().int().min(0), share })),
  }),
);
export type UsageOccupationsFile = z.infer<typeof UsageOccupationsFileSchema>;

export const LegalAiCasesFileSchema = labsFile(
  z.object({
    months: z.array(z.object({ month, total: z.number().int().min(0) })),
    last_decision_date: isoDate,
  }),
);
export type LegalAiCasesFile = z.infer<typeof LegalAiCasesFileSchema>;

/** One model safety document (knowledge/safety_cards.yaml). */
export const SafetyCardEntrySchema = z.object({
  vendor,
  model: z.string(),
  card_type: z.enum(["system_card", "model_card", "framework_report", "addendum"]),
  published_date: isoDate,
  url: z.string(),
  framework: z.string().nullable(),
  levels: z.array(z.string()),
  notes: z.string().nullable(),
});
export type SafetyCardEntry = z.infer<typeof SafetyCardEntrySchema>;

export const SafetyCardsFileSchema = labsFile(z.object({ cards: z.array(SafetyCardEntrySchema) }));
export type SafetyCardsFile = z.infer<typeof SafetyCardsFileSchema>;

/** Dot-grid world map (Natural Earth): land cells per ISO alpha-2 code plus label points for tiny units. */
export const WorldDotsFileSchema = labsFile(
  z.object({
    grid: z.object({
      step: z.number().positive(),
      lon0: z.number(),
      lat0: z.number(),
      cols: z.number().int().positive(),
      rows: z.number().int().positive(),
    }),
    countries: z.record(z.string().regex(/^[A-Z]{2}$/), z.array(z.number().int().nonnegative())),
    unassigned: z.array(z.number().int().nonnegative()),
    points: z.record(z.string().regex(/^[A-Z]{2}$/), z.tuple([z.number(), z.number()])),
  }),
);
export type WorldDotsFile = z.infer<typeof WorldDotsFileSchema>;

/** The 16 MITRE ATLAS tactics in matrix order. */
export const AtlasTacticsFileSchema = labsFile(
  z.object({
    release: z.string(),
    tactics: z.array(z.object({ id: z.string().regex(/^AML\.TA\d{4}$/), name: z.string() })).length(16),
  }),
);
export type AtlasTacticsFile = z.infer<typeof AtlasTacticsFileSchema>;

/** Every labs file by name (file name without `.json`). */
export const LABS_FILES = {
  sources: SourcesFileSchema,
  "usage-activities": UsageActivitiesFileSchema,
  "usage-automation": UsageAutomationFileSchema,
  "usage-work-share": UsageWorkShareFileSchema,
  "usage-geography": UsageGeographyFileSchema,
  "usage-occupations": UsageOccupationsFileSchema,
  "legal-ai-cases": LegalAiCasesFileSchema,
  "safety-cards": SafetyCardsFileSchema,
  "world-dots": WorldDotsFileSchema,
  "atlas-tactics": AtlasTacticsFileSchema,
} as const;

export type LabsFileName = keyof typeof LABS_FILES;
export type LabsFile<N extends LabsFileName> = z.infer<(typeof LABS_FILES)[N]>;

/** URL of a labs file; `version` (registry_sha256) keys it to the registry, freshness comes from `no-cache`. */
export function labsFileUrl(name: LabsFileName, version?: string): string {
  const base = `${import.meta.env.BASE_URL}data/labs/${name}.json`;
  return version ? `${base}?v=${encodeURIComponent(version)}` : base;
}

/** Fetch and validate one labs file; failures become ApiError (status 0 = unreachable). */
export async function fetchLabsFile<N extends LabsFileName>(
  name: N,
  options: { version?: string; signal?: AbortSignal } = {},
): Promise<LabsFile<N>> {
  let res: Response;
  try {
    res = await fetch(labsFileUrl(name, options.version), { signal: options.signal, credentials: "omit" });
  } catch (exc) {
    if (options.signal?.aborted) throw exc;
    throw new ApiError({ code: "network", message: "Can't load the data file.", status: 0 });
  }
  if (!res.ok) {
    throw new ApiError({ code: "static_file_missing", message: "The data file is missing.", status: res.status });
  }
  const json: unknown = await res.json().catch(() => null);
  const parsed = LABS_FILES[name].safeParse(json);
  if (!parsed.success) {
    throw new ApiError({
      code: "invalid_response",
      message: "The data file has an unexpected shape.",
      status: res.status,
      details: parsed.error.issues,
    });
  }
  return parsed.data as LabsFile<N>;
}
