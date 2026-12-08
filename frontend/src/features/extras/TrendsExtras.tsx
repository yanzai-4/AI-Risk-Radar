// Trends page cards: MIT causal labels over time, and court AI-hallucination decisions vs. AIID misinformation.
import { useCallback, useMemo, useState } from "react";
import { useCausalTrend, useLabsFile, useTrend, type CausalDimension } from "../../api/queries";
import { Segmented } from "../../components";
import { t } from "../../i18n";
import { date, num } from "../../lib/risk";
import { useErrorToast } from "../explore/hooks";
import { SourceNote } from "../labs/SourceNote";
import { ChartCard } from "../trends/ChartCard";
import { partialYear, trendRows } from "../trends/data";
import { causalLabel } from "./incident";
import { causalMatrix, causalOption, leadingLabel, legalOption, legalVsAiid } from "./trends";
import "../labs/labs.css";

/** Causal labels per year with a dimension switch. */
export function CausalTrendCard({ from, to }: { from: number; to: number }) {
  const [dim, setDim] = useState<CausalDimension>("entity");
  const q = useCausalTrend(dim, "year");
  const partial = partialYear(q.data?.partial_period_end);
  const m = useMemo(() => causalMatrix(q.data?.rows, dim, { from, to }), [q.data, dim, from, to]);
  const lead = useMemo(() => leadingLabel(m, partial), [m, partial]);
  return (
    <ChartCard
      wide
      title={t("extras.trends.causal")}
      actions={
        <Segmented<CausalDimension>
          label={t("extras.trends.causal.dimension")}
          value={dim}
          onChange={setDim}
          options={[
            { value: "entity", label: t("extras.causal.entity") },
            { value: "intent", label: t("extras.causal.intent") },
            { value: "timing", label: t("extras.causal.timing") },
          ]}
        />
      }
      option={m.periods.length ? causalOption(m, partial) : null}
      label={t("extras.trends.causal")}
      summary={m.periods.length ? `${t("extras.trends.causal.total", { n: num(m.total) })}${lead ? ` ${t("extras.trends.causal.lead", { year: lead.year, top: causalLabel(lead.value) })}` : ""}` : undefined}
      height={300}
      loading={q.isPending}
      error={q.isError && !q.data}
      onRetry={() => void q.refetch()}
      empty={!q.isPending && !m.periods.length}
      columns={[
        { id: "p", header: t("extras.col.period"), cell: (r) => r.period },
        { id: "v", header: t("extras.col.value"), cell: (r) => causalLabel(r.value) },
        { id: "n", header: t("extras.col.count"), numeric: true, cell: (r) => num(r.n) },
      ]}
      rows={m.values.flatMap((v, i) => m.periods.map((p, j) => ({ key: `${p}-${v}`, period: p, value: v, n: m.counts[i][j] })))}
      rowKey={(r) => r.key}
      footer={<SourceNote ids={q.data?.source_ids ?? []} caveat={t("extras.trends.causal.caveat")} />}
    />
  );
}

/** Court decisions per month next to AIID misinformation incidents per month. */
export function LegalTrendCard() {
  const legal = useLabsFile("legal-ai-cases");
  const aiid = useTrend({ granularity: "month", risk_domain: "3. Misinformation" });
  const refetchAiid = aiid.refetch;
  const retryAiid = useCallback(() => void refetchAiid(), [refetchAiid]);
  useErrorToast(aiid.isError ? aiid.error : null, retryAiid);
  const s = useMemo(
    () => legalVsAiid(legal.data?.data.months ?? [], trendRows(aiid.data?.rows), legal.data?.data.last_decision_date, aiid.data?.partial_period_end),
    [legal.data, aiid.data],
  );
  const total = s.court.reduce((a, b) => a + b, 0);
  return (
    <ChartCard
      wide
      title={t("extras.trends.legal")}
      option={s.months.length ? legalOption(s) : null}
      label={t("extras.trends.legal")}
      summary={legal.data ? t("extras.trends.legal.summary", { n: num(total), date: date(legal.data.data.last_decision_date) }) : undefined}
      height={300}
      loading={legal.isPending || aiid.isPending}
      error={(legal.isError && !legal.data) || (aiid.isError && !aiid.data)}
      onRetry={() => {
        if (legal.isError) void legal.refetch();
        if (aiid.isError) void aiid.refetch();
      }}
      empty={!legal.isPending && !s.months.length}
      columns={[
        { id: "m", header: t("extras.col.month"), cell: (r) => r.m },
        { id: "c", header: t("extras.trends.legal.court"), numeric: true, cell: (r) => num(r.c) },
        { id: "a", header: t("extras.trends.legal.aiid"), numeric: true, cell: (r) => (r.a == null ? "—" : num(r.a)) },
      ]}
      rows={s.months.map((m, i) => ({ m, c: s.court[i], a: s.aiid[i] }))}
      rowKey={(r) => r.m}
      footer={<SourceNote ids={[...(legal.data?.source_ids ?? []), "aiid", "mit_risk_repository"]} caveat={t("extras.trends.legal.caveat")} />}
    />
  );
}
