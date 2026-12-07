// TanStack Query hooks and query keys for every endpoint. Pages read data only through these hooks.
import { keepPreviousData, QueryClient, useInfiniteQuery, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { z } from "zod";
import { fetchLabsFile, type LabsFile, type LabsFileName } from "../data/labsSchemas";
import { ApiError, apiRequest } from "./client";
import * as S from "./schemas";
import { deferred } from "../lib/idle";

const MIN = 60_000;

/** Filters accepted by GET /incidents. */
export interface IncidentFilters {
  query?: string;
  year_from?: number;
  year_to?: number;
  risk_domain?: string;
  organization?: string;
  limit?: number;
}

/** Filters accepted by GET /mitigations. */
export interface MitigationFilters {
  risk_domain?: string;
  actor?: string;
  query?: string;
  limit?: number;
}

/** Common analytics filters. */
export interface AnalyticsFilters {
  year_from?: number;
  year_to?: number;
  risk_domain?: string;
  include_predicted?: boolean;
}

/** Filters accepted by GET /disclosures (list values repeat the parameter). */
export interface DisclosureQuery {
  vendor?: string[];
  kind?: string[];
  risk_domain?: string[];
  query?: string;
  limit?: number;
}

/** MIT causal dimensions accepted by GET /analytics/causal. */
export type CausalDimension = "entity" | "intent" | "timing";

/** Query key factory: one place for every cache key (use for invalidation and prefetch). */
export const qk = {
  health: () => ["health"] as const,
  ready: () => ["ready"] as const,
  overview: () => ["stats", "overview"] as const,
  incidentMap: () => ["analytics", "incident-map"] as const,
  incidents: (f: IncidentFilters) => ["incidents", "list", f] as const,
  incident: (id: number) => ["incidents", "detail", id] as const,
  incidentHistory: (id: number) => ["incidents", "history", id] as const,
  incidentRelated: (id: number, limit?: number) => ["incidents", "related", id, limit] as const,
  mitigations: (f: MitigationFilters) => ["mitigations", f] as const,
  organizations: (prefix: string, limit?: number) => ["organizations", "list", prefix, limit] as const,
  organization: (slug: string) => ["organizations", "detail", slug] as const,
  orgTimeline: (slug: string) => ["analytics", "org-timeline", slug] as const,
  trend: (f: AnalyticsFilters & { granularity?: string }) => ["analytics", "trend", f] as const,
  topOrgs: (f: AnalyticsFilters & { role: string; n?: number }) => ["analytics", "top-orgs", f] as const,
  riskDistribution: (f: AnalyticsFilters & { level?: string }) => ["analytics", "risk-distribution", f] as const,
  labelCoverage: () => ["analytics", "label-coverage"] as const,
  model: () => ["models", "active"] as const,
  assessment: (id: string) => ["assessments", id] as const,
  report: (id: string) => ["assessments", id, "report"] as const,
  labsSources: () => ["labs", "sources"] as const,
  labsFile: (name: string, version: string | undefined) => ["labs", name, version] as const,
  disclosures: (q: DisclosureQuery) => ["disclosures", "list", q] as const,
  disclosuresAll: () => ["disclosures", "all"] as const,
  disclosureStats: () => ["disclosures", "stats"] as const,
  orgBenchmarks: (slug: string) => ["organizations", "benchmarks", slug] as const,
  causal: (dimension: CausalDimension, granularity: string) => ["analytics", "causal", dimension, granularity] as const,
  chatMessages: (sessionId: string) => ["chat", sessionId, "messages"] as const,
};

/** Fetchers (also used for prefetch outside React). */
export const fetchers = {
  // High fetch priority and the slow timeout: /health must not fail just because it queued behind heavy requests
  // (browsers allow ~6 connections per origin over HTTP/1.1).
  health: (signal?: AbortSignal) =>
    apiRequest("/health", { schema: S.HealthOutSchema, signal, retries: 0, priority: "high", callClass: "slow" }),
  overview: (signal?: AbortSignal) => apiRequest("/stats/overview", { schema: S.StatsOverviewSchema, signal }),
  assessment: (id: string, signal?: AbortSignal) =>
    apiRequest(`/assessments/${encodeURIComponent(id)}`, { schema: S.AssessmentResultSchema, signal }),
  related: (id: number, limit?: number, signal?: AbortSignal) =>
    apiRequest(`/incidents/${id}/related`, { schema: S.RelatedIncidentsOutSchema, query: { limit }, signal }),
  incidentMap: (signal?: AbortSignal) =>
    apiRequest("/analytics/incident-map", { schema: S.IncidentMapSchema, signal, callClass: "slow", retries: 1 }),
};

/** Shared QueryClient defaults: 5 min stale, no refetch on focus, retries handled by the client. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 5 * MIN, gcTime: 30 * MIN, retry: false, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  });
}

/** GET /health (API version); polled by the health monitor, not by pages. */
export const useHealth = () => useQuery({ queryKey: qk.health(), queryFn: ({ signal }) => fetchers.health(signal), staleTime: 30_000 });

/** GET /ready (dependency checks) for the Status page. */
export const useReady = (opts: { refetchInterval?: number | false } = {}) =>
  useQuery({
    queryKey: qk.ready(),
    queryFn: ({ signal }) => apiRequest("/ready", { schema: S.ReadyOutSchema, signal, retries: 0 }),
    staleTime: 15_000,
    refetchInterval: opts.refetchInterval,
  });

/** Title-case fallback for an entity slug ("openai-users" → "Openai Users") while the real name loads. */
export function slugToName(slug: string): string {
  return slug.split("-").filter(Boolean).map((w) => w[0].toUpperCase() + w.slice(1)).join(" ");
}

/** Batches name lookups made in the same tick into one GET /organizations/names?slug=..; falls back per slug on 404. */
export function createNameBatcher(request: typeof apiRequest = apiRequest) {
  type Waiter = { resolve: (n: string | null) => void; reject: (e: unknown) => void };
  let pending = new Map<string, Waiter[]>();
  let batchSupported = true;
  /** Resolve one slug through GET /organizations/{slug}; null when unknown. */
  const single = async (slug: string): Promise<string | null> => {
    try {
      const r = await request(`/organizations/${encodeURIComponent(slug)}`, { schema: S.OrganizationProfileOutSchema, retries: 0 });
      return r.organization.display_name;
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  };
  /** Send everything queued so far. */
  const flush = async () => {
    const batch = pending;
    pending = new Map();
    const slugs = [...batch.keys()];
    const settle = (slug: string, fn: (w: Waiter) => void) => batch.get(slug)?.forEach(fn);
    if (batchSupported) {
      try {
        const qs = new URLSearchParams(slugs.map((s) => ["slug", s])).toString();
        const r = await request(`/organizations/names?${qs}`, { schema: S.OrganizationNamesSchema, retries: 0 });
        for (const slug of slugs) settle(slug, (w) => w.resolve(r.names[slug] ?? null));
        return;
      } catch (e) {
        if (!(e instanceof ApiError) || (e.status !== 404 && e.status !== 405)) {
          for (const slug of slugs) settle(slug, (w) => w.reject(e));
          return;
        }
        batchSupported = false;
      }
    }
    await Promise.all(
      slugs.map((slug) =>
        single(slug).then(
          (n) => settle(slug, (w) => w.resolve(n)),
          (e) => settle(slug, (w) => w.reject(e)),
        ),
      ),
    );
  };
  return {
    /** Queue a slug; resolves to its display name or null when unknown. */
    load(slug: string): Promise<string | null> {
      const { promise, resolve, reject } = deferred<string | null>();
      if (!pending.size) setTimeout(() => void flush(), 0);
      pending.set(slug, [...(pending.get(slug) ?? []), { resolve, reject }]);
      return promise;
    },
  };
}

const nameBatcher = createNameBatcher();

/**
 * Resolve entity slugs to display names ("xai" → "xAI"). Lookups in the same tick go out as one batch request;
 * each name is cached per slug. Unknown or loading slugs fall back to slugToName.
 */
export function useEntityNames(slugs: readonly string[]): (slug: string) => string {
  const unique = [...new Set(slugs)];
  const results = useQueries({
    queries: unique.map((slug) => ({
      queryKey: ["organizations", "name", slug] as const,
      queryFn: () => nameBatcher.load(slug),
      staleTime: Infinity,
      retry: false,
    })),
  });
  const names = new Map<string, string>();
  results.forEach((r, k) => {
    if (r.data) names.set(unique[k], r.data);
  });
  return (slug: string) => names.get(slug) ?? slugToName(slug);
}

/** GET /stats/overview: headline counts and data snapshot date. */
export const useOverview = () =>
  useQuery({ queryKey: qk.overview(), queryFn: ({ signal }) => fetchers.overview(signal), staleTime: 30 * MIN });

/** GET /analytics/incident-map: star map layout (first build may take ~10 s). */
export const useIncidentMap = () =>
  useQuery({ queryKey: qk.incidentMap(), queryFn: ({ signal }) => fetchers.incidentMap(signal), staleTime: Infinity });

/** GET /incidents (one keyset page per cursor; pass `cursor` for the next page). */
export const useIncidents = (f: IncidentFilters & { cursor?: number }, enabled = true) =>
  useQuery({
    queryKey: qk.incidents(f),
    queryFn: ({ signal }) => apiRequest("/incidents", { schema: S.IncidentPageOutSchema, query: { ...f }, signal }),
    placeholderData: keepPreviousData,
    enabled,
  });

/** GET /incidents/{id}. */
export const useIncident = (id: number) =>
  useQuery({ queryKey: qk.incident(id), queryFn: ({ signal }) => apiRequest(`/incidents/${id}`, { schema: S.IncidentDetailOutSchema, signal }) });

/** GET /incidents/{id}/history. */
export const useIncidentHistory = (id: number) =>
  useQuery({ queryKey: qk.incidentHistory(id), queryFn: ({ signal }) => apiRequest(`/incidents/${id}/history`, { schema: S.AuditHistoryOutSchema, signal }) });

/** GET /incidents/{id}/related. */
export const useRelatedIncidents = (id: number, limit?: number) =>
  useQuery({
    queryKey: qk.incidentRelated(id, limit),
    queryFn: ({ signal }) => fetchers.related(id, limit, signal),
  });

/** GET /incidents/{id}/related for many ids in parallel (each cached under its own key); results in id order. */
export const useRelatedMany = (ids: readonly number[], limit?: number) =>
  useQueries({
    queries: ids.map((id) => ({ queryKey: qk.incidentRelated(id, limit), queryFn: ({ signal }: { signal: AbortSignal }) => fetchers.related(id, limit, signal) })),
  });

/** GET /mitigations (keyset page). */
export const useMitigations = (f: MitigationFilters & { cursor?: number }) =>
  useQuery({
    queryKey: qk.mitigations(f),
    queryFn: ({ signal }) => apiRequest("/mitigations", { schema: S.MitigationPageOutSchema, query: { ...f }, signal }),
    placeholderData: keepPreviousData,
  });

/** GET /organizations?prefix= (empty prefix lists the first organizations). */
export const useOrganizations = (prefix: string, limit?: number, enabled = true) =>
  useQuery({
    queryKey: qk.organizations(prefix, limit),
    queryFn: ({ signal }) => apiRequest("/organizations", { schema: S.OrganizationListOutSchema, query: { prefix, limit }, signal }),
    placeholderData: keepPreviousData,
    enabled,
  });

/** GET /organizations/{slug}. */
export const useOrganization = (slug: string) =>
  useQuery({
    queryKey: qk.organization(slug),
    queryFn: ({ signal }) => apiRequest(`/organizations/${encodeURIComponent(slug)}`, { schema: S.OrganizationProfileOutSchema, signal }),
  });

/** GET /analytics/organizations/{slug}/timeline. */
export const useOrgTimeline = (slug: string) =>
  useQuery({
    queryKey: qk.orgTimeline(slug),
    queryFn: ({ signal }) =>
      apiRequest(`/analytics/organizations/${encodeURIComponent(slug)}/timeline`, { schema: S.AnalyticsOutSchema, signal, callClass: "slow" }),
  });

/** GET /analytics/trend. */
export const useTrend = (f: AnalyticsFilters & { granularity?: "year" | "month" } = {}) =>
  useQuery({
    queryKey: qk.trend(f),
    queryFn: ({ signal }) => apiRequest("/analytics/trend", { schema: S.AnalyticsOutSchema, query: { ...f }, signal, callClass: "slow" }),
    placeholderData: keepPreviousData,
  });

/** GET /analytics/top-organizations. */
export const useTopOrganizations = (f: AnalyticsFilters & { role: "developer" | "deployer"; n?: number }) =>
  useQuery({
    queryKey: qk.topOrgs(f),
    queryFn: ({ signal }) => apiRequest("/analytics/top-organizations", { schema: S.AnalyticsOutSchema, query: { ...f }, signal, callClass: "slow" }),
    placeholderData: keepPreviousData,
  });

/** GET /analytics/risk-distribution. */
export const useRiskDistribution = (f: AnalyticsFilters & { level?: "domain" | "subdomain" } = {}) =>
  useQuery({
    queryKey: qk.riskDistribution(f),
    queryFn: ({ signal }) => apiRequest("/analytics/risk-distribution", { schema: S.AnalyticsOutSchema, query: { ...f }, signal, callClass: "slow" }),
    placeholderData: keepPreviousData,
  });

/** GET /analytics/label-coverage. */
export const useLabelCoverage = () =>
  useQuery({
    queryKey: qk.labelCoverage(),
    queryFn: ({ signal }) => apiRequest("/analytics/label-coverage", { schema: S.AnalyticsOutSchema, signal, callClass: "slow" }),
  });

/** GET /models/active. */
export const useActiveModel = () =>
  useQuery({ queryKey: qk.model(), queryFn: ({ signal }) => apiRequest("/models/active", { schema: S.ModelReportOutSchema, signal }), staleTime: 30 * MIN });

/** GET /assessments/{id}. Assessments never change, so the cache never goes stale. */
export const useAssessment = (id: string) =>
  useQuery({
    queryKey: qk.assessment(id),
    queryFn: ({ signal }) => fetchers.assessment(id, signal),
    staleTime: Infinity,
  });

/** GET /assessments/{id}/report (Markdown text). */
export const useAssessmentReport = (id: string, enabled = true) =>
  useQuery({
    queryKey: qk.report(id),
    queryFn: ({ signal }) => apiRequest<string>(`/assessments/${encodeURIComponent(id)}/report`, { text: true, signal, schema: z.string() }),
    staleTime: Infinity,
    enabled,
  });

/** POST /search/similar. */
export const useSimilarSearch = () =>
  useMutation<S.SimilarSearch, ApiError, S.SimilarSearchRequest>({
    mutationFn: (body) => apiRequest("/search/similar", { method: "POST", body, schema: S.SimilarSearchOutSchema, callClass: "slow" }),
  });

/** Progress phases of an assessment run (time-based estimate; the API answers once at the end). */
export const ASSESS_PHASES = [
  { id: "describe", at: 0 },
  { id: "embed", at: 0.14 },
  { id: "search", at: 0.29 },
  { id: "score", at: 0.56 },
  { id: "explain", at: 0.73 },
] as const;
export type AssessPhase = (typeof ASSESS_PHASES)[number]["id"] | "act";

/** Typical assessment duration used for the progress estimate. */
export const ASSESS_EXPECTED_MS = 9_000;

/**
 * POST /assessments as a mutation with progress: `progress` (0..1, eases toward 0.95 until the answer) and
 * `phase` (rail stage id). On success the result is cached under qk.assessment(id).
 */
export function useCreateAssessment() {
  const qc = useQueryClient();
  const [progress, setProgress] = useState(0);
  const timer = useRef(0);
  const abort = useRef<AbortController | null>(null);
  // Set synchronously so rapid repeat clicks (before isPending re-renders) cannot start extra LLM calls.
  const inFlight = useRef(false);
  const mutation = useMutation<S.AssessmentResult, ApiError, S.AssessmentCreateRequest>({
    mutationFn: (body) => {
      abort.current?.abort();
      const ctrl = new AbortController();
      abort.current = ctrl;
      return apiRequest("/assessments", { method: "POST", body, schema: S.AssessmentResultSchema, callClass: "llm", signal: ctrl.signal });
    },
    onMutate: () => {
      const t0 = performance.now();
      setProgress(0);
      window.clearInterval(timer.current);
      timer.current = window.setInterval(() => {
        const x = (performance.now() - t0) / ASSESS_EXPECTED_MS;
        setProgress(Math.min(0.95, x < 1 ? x * 0.9 : 0.9 + (1 - Math.exp(-(x - 1))) * 0.05));
      }, 120);
    },
    onSuccess: (result) => {
      qc.setQueryData(qk.assessment(result.assessment_id), result);
      setProgress(1);
    },
    onSettled: () => {
      inFlight.current = false;
      window.clearInterval(timer.current);
    },
  });
  useEffect(
    () => () => {
      window.clearInterval(timer.current);
      abort.current?.abort();
    },
    [],
  );
  /** Abort the running assessment request (the mutation then errors with an AbortError; reset() clears it). */
  const cancel = useCallback(() => {
    abort.current?.abort();
    window.clearInterval(timer.current);
    setProgress(0);
  }, []);
  const phase: AssessPhase =
    progress >= 1 ? "act" : [...ASSESS_PHASES].reverse().find((p) => progress >= p.at)?.id ?? "describe";
  /** Start an assessment; ignored while one is already running. */
  const start = mutation.mutate;
  const mutate: typeof start = useCallback(
    (vars, opts) => {
      if (inFlight.current) return;
      inFlight.current = true;
      start(vars, opts);
    },
    [start],
  );
  return { ...mutation, mutate, progress, phase, cancel };
}

/** POST /chat/sessions (optionally tied to an assessment). */
export const useCreateChatSession = () =>
  useMutation<S.ChatSession, ApiError, S.ChatSessionCreate | undefined>({
    mutationFn: (body) => apiRequest("/chat/sessions", { method: "POST", body: body ?? {}, schema: S.ChatSessionOutSchema }),
  });

/** GET /chat/sessions/{id}/messages. */
export const useChatMessages = (sessionId: string | null) =>
  useQuery({
    queryKey: qk.chatMessages(sessionId ?? ""),
    queryFn: ({ signal }) => apiRequest(`/chat/sessions/${encodeURIComponent(sessionId ?? "")}/messages`, { schema: S.ChatMessagesOutSchema, signal }),
    enabled: !!sessionId,
    staleTime: 0,
  });

/** POST /chat/sessions/{id}/messages (LLM answer; long timeout). */
export const useSendChatMessage = (sessionId: string | null) =>
  useMutation<S.ChatTurn, ApiError, S.ChatMessageRequest & { signal?: AbortSignal }>({
    mutationFn: ({ signal, ...body }) =>
      apiRequest(`/chat/sessions/${encodeURIComponent(sessionId ?? "")}/messages`, { method: "POST", body, schema: S.ChatTurnOutSchema, callClass: "llm", signal }),
  });

/** DELETE /chat/sessions/{id}. */
export const useDeleteChatSession = () =>
  useMutation<void, ApiError, string>({
    mutationFn: (id) => apiRequest<void>(`/chat/sessions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  });

/** Static sources.json (registry, its hash versions every other labs file). Never stale within a page load. */
export const useLabsSources = () =>
  useQuery({ queryKey: qk.labsSources(), queryFn: ({ signal }) => fetchLabsFile("sources", { signal }), staleTime: Infinity });

/** One static labs file, fetched with ?v=<registry_sha256> once sources.json is known (served `no-cache`); `enabled: false` skips the file. */
export function useLabsFile<N extends Exclude<LabsFileName, "sources">>(name: N, { enabled = true }: { enabled?: boolean } = {}) {
  const sources = useLabsSources();
  const version = sources.data?.registry_sha256;
  const file = useQuery({
    queryKey: qk.labsFile(name, version),
    queryFn: ({ signal }) => fetchLabsFile(name, { version, signal }) as Promise<LabsFile<N>>,
    enabled: enabled && !!version,
    staleTime: Infinity,
  });
  return {
    data: file.data,
    isPending: sources.isPending || (enabled && !!version && file.isPending),
    isError: sources.isError || file.isError,
    error: sources.error ?? file.error,
    refetch: () => (sources.isError ? sources.refetch() : file.refetch()),
  };
}

/** Load every keyset page (string cursors) up to `maxPages`, concatenating the items in order. */
export async function collectKeyset<T>(
  load: (cursor: string | null) => Promise<{ items: T[]; next_cursor?: string | null }>,
  maxPages: number,
): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | null = null;
  for (let n = 0; n < maxPages; n++) {
    const page = await load(cursor);
    items.push(...page.items);
    cursor = page.next_cursor ?? null;
    if (cursor == null) break;
  }
  return items;
}

/** Attribution lines of every page, first-seen order, duplicates removed. */
export const mergeAttribution = (pages: readonly { attribution: readonly string[] }[]): string[] => [
  ...new Set(pages.flatMap((p) => p.attribution)),
];

/** GET /disclosures as keyset pages (newest first); `fetchNextPage` loads the next cursor. */
export const useDisclosurePages = (q: DisclosureQuery) =>
  useInfiniteQuery({
    queryKey: qk.disclosures(q),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      apiRequest("/disclosures", { schema: S.DisclosurePageOutSchema, query: { ...q, cursor: pageParam }, signal }),
    getNextPageParam: (last) => last.next_cursor ?? null,
    select: (data) => ({ ...data, attribution: mergeAttribution(data.pages) }),
    placeholderData: keepPreviousData,
  });

/** Every disclosure (for the timeline), at most 20 pages of 100, plus the attribution lines. */
export const useAllDisclosures = () =>
  useQuery({
    queryKey: qk.disclosuresAll(),
    queryFn: async ({ signal }) => {
      const pages: { attribution: string[] }[] = [];
      const items = await collectKeyset(async (cursor) => {
        const page = await apiRequest("/disclosures", { schema: S.DisclosurePageOutSchema, query: { limit: 100, cursor }, signal });
        pages.push(page);
        return page;
      }, 20);
      return { items, attribution: mergeAttribution(pages) };
    },
    staleTime: 30 * MIN,
  });

/** GET /disclosures/stats. */
export const useDisclosureStats = () =>
  useQuery({
    queryKey: qk.disclosureStats(),
    queryFn: ({ signal }) => apiRequest("/disclosures/stats", { schema: S.DisclosureStatsOutSchema, signal }),
    staleTime: 30 * MIN,
  });

/** GET /organizations/{slug}/benchmarks (only once the company is known to exist). */
export const useOrgBenchmarks = (slug: string, enabled: boolean) =>
  useQuery({
    queryKey: qk.orgBenchmarks(slug),
    queryFn: ({ signal }) => apiRequest(`/organizations/${encodeURIComponent(slug)}/benchmarks`, { schema: S.OrgBenchmarksOutSchema, signal }),
    enabled,
    staleTime: 30 * MIN,
  });

/** GET /analytics/causal: incidents per period and causal label for one dimension. */
export const useCausalTrend = (dimension: CausalDimension, granularity: "year" | "month" = "year") =>
  useQuery({
    queryKey: qk.causal(dimension, granularity),
    queryFn: ({ signal }) =>
      apiRequest("/analytics/causal", { schema: S.AnalyticsOutSchema, query: { dimension, granularity }, signal, callClass: "slow" }),
    placeholderData: keepPreviousData,
  });
