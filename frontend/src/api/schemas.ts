// API response schemas: generated OpenAPI v0.1.9 schemas plus the backend v0.2.0 contract additions.
// New fields are optional so the app works against both API versions; unknown keys always pass through.
import { z } from "zod";
import * as G from "./schemas.generated";

export * from "./schemas.generated";

/** Risk level of a ranked risk (API v0.2.0; computed client-side from the score when absent). */
export const RiskLevelSchema = z.enum(["high", "elevated", "low"]);
export type RiskLevel = z.infer<typeof RiskLevelSchema>;

/** Ranked risk with the optional v0.2.0 `level`. */
export const RankedRiskSchema = G.RankedRiskSchema.extend({ level: RiskLevelSchema.optional() });

/** Why AI was skipped for this response (`ai_limit`: usage limit reached); absent on stored results. */
export const NoticeSchema = z.string().nullable().optional();

/** Similar incident with the optional v0.3.0 MIT Tracker `severity` (1-5). */
export const SimilarIncidentSchema = G.SimilarIncidentSchema.extend({ severity: z.number().int().nullable().optional() });

/** Assessment result using the extended ranked risk, the optional `notice` and the optional v0.3.0 external context. */
export const AssessmentResultSchema = G.AssessmentResultSchema.extend({
  ranked_risks: z.array(RankedRiskSchema),
  notice: NoticeSchema,
  similar_incidents: z.array(SimilarIncidentSchema),
  causal_mix: G.CausalMixSchema.nullable().optional(),
  usage_context: G.UsageContextSchema.nullable().optional(),
  atlas_techniques: z.array(G.AtlasTechniqueRefSchema).optional(),
  vendor_disclosures: z.array(G.DisclosureHitSchema).optional(),
  external_attribution: z.array(z.string()).optional(),
});
export type AssessmentResult = z.infer<typeof AssessmentResultSchema>;

/** Incident list page with the optional v0.2.0 `total`. */
export const IncidentPageOutSchema = G.IncidentPageOutSchema.extend({ total: z.number().int().optional() });
export type IncidentPage = z.infer<typeof IncidentPageOutSchema>;

/** Chat turn with the optional `notice` (`ai_limit` when AI was skipped). */
export const ChatTurnOutSchema = G.ChatTurnOutSchema.extend({ notice: NoticeSchema });

/** Chat session create body with the optional v0.2.0 `assessment_id`. */
export const ChatSessionCreateSchema = G.ChatSessionCreateSchema.extend({ assessment_id: z.string().optional() });
export type ChatSessionCreate = z.infer<typeof ChatSessionCreateSchema>;

/** GET /stats/overview (v0.2.0): headline counts and snapshot metadata. */
export const StatsOverviewSchema = z.looseObject({
  incidents: z.number().int(),
  reports: z.number().int(),
  labeled_incidents: z.number().int(),
  mitigations: z.number().int(),
  snapshot_id: z.string().nullable().optional(),
  snapshot_date: z.string().nullable().optional(),
  model_version: z.string().nullable().optional(),
  data_version: z.string().nullable().optional(),
});
export type StatsOverview = z.infer<typeof StatsOverviewSchema>;

/** One incident-map row: [id, x, y, domain 0..7, year|null, title]. */
export const IncidentMapRowSchema = z.tuple([
  z.number().int(),
  z.number(),
  z.number(),
  z.number().int().min(0).max(7),
  z.number().int().nullable(),
  z.string(),
]);
export type IncidentMapRow = z.infer<typeof IncidentMapRowSchema>;

/** GET /analytics/incident-map (v0.2.0): t-SNE layout of the incident embeddings. */
export const IncidentMapSchema = z.looseObject({
  method: z.string(),
  columns: z.array(z.string()),
  rows: z.array(IncidentMapRowSchema),
  data_version: z.string().nullable().optional(),
});
/** Incident map plus optional checks placed on it (filled client-side for the galaxy effect). */
export type IncidentMap = z.infer<typeof IncidentMapSchema> & { checks?: GalaxyCheck[] };

/** A check placed on the star map: position, nearest incident ids and its assessment. */
export interface GalaxyCheck {
  id: string;
  x: number;
  y: number;
  neighbours: number[];
  assessment: AssessmentResult;
}

/** GET /organizations/names (v0.2.x): slug → display name. */
export const OrganizationNamesSchema = z.looseObject({ names: z.record(z.string(), z.string()) });

/** Error envelope `{error: {code, message, details, request_id}}` returned by the API. */
export const ErrorEnvelopeSchema = z.looseObject({
  error: z.looseObject({
    code: z.string(),
    message: z.string(),
    details: z.unknown().optional(),
    request_id: z.string().nullable().optional(),
  }),
});

export type Health = z.infer<typeof G.HealthOutSchema>;
export type IncidentSummary = z.infer<typeof G.IncidentSummaryOutSchema>;
export type IncidentDetail = z.infer<typeof G.IncidentDetailOutSchema>;
export type RelatedIncidents = z.infer<typeof G.RelatedIncidentsOutSchema>;
export type AuditHistory = z.infer<typeof G.AuditHistoryOutSchema>;
export type MitigationPage = z.infer<typeof G.MitigationPageOutSchema>;
export type OrganizationList = z.infer<typeof G.OrganizationListOutSchema>;
export type OrganizationProfile = z.infer<typeof G.OrganizationProfileOutSchema>;
export type Analytics = z.infer<typeof G.AnalyticsOutSchema>;
export type ModelReport = z.infer<typeof G.ModelReportOutSchema>;
export type SimilarSearch = z.infer<typeof G.SimilarSearchOutSchema>;
export type SimilarSearchRequest = z.infer<typeof G.SimilarSearchRequestSchema>;
export type AssessmentCreateRequest = z.infer<typeof G.AssessmentCreateRequestSchema>;
export type ChatSession = z.infer<typeof G.ChatSessionOutSchema>;
export type ChatMessages = z.infer<typeof G.ChatMessagesOutSchema>;
export type ChatTurn = z.infer<typeof ChatTurnOutSchema>;
export type ChatMessageRequest = z.infer<typeof G.ChatMessageRequestSchema>;
export type DisclosureRef = z.infer<typeof G.DisclosureRefSchema>;
export type DisclosureHit = z.infer<typeof G.DisclosureHitSchema>;
export type DisclosurePage = z.infer<typeof G.DisclosurePageOutSchema>;
export type DisclosureStats = z.infer<typeof G.DisclosureStatsOutSchema>;
export type OrgBenchmarks = z.infer<typeof G.OrgBenchmarksOutSchema>;
export type OrgRating = z.infer<typeof G.OrgRatingSchema>;
export type CausalMix = z.infer<typeof G.CausalMixSchema>;
export type UsageContext = z.infer<typeof G.UsageContextSchema>;
export type VendorMetric = z.infer<typeof G.VendorMetricSchema>;
export type AtlasTechniqueRef = z.infer<typeof G.AtlasTechniqueRefSchema>;
