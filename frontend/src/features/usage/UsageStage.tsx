// The /labs/usage stage: dot-matrix world map (effect "worlddots") colored by one vendor's country measure, with
// measure chips, Microsoft period picker + play, top-10 side panel, stat strip and a table form of the map data.
import { Pause, Play } from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type JSX,
} from "react";
import { DataTable, EmptyState, type Column } from "../../components";
import type { UsageGeographyFile, WorldDotsFile } from "../../data/labsSchemas";
import { reduced, useEffectFx } from "../../fx";
import { t } from "../../i18n";
import {
  LabsStage,
  StageChip,
  StagePanel,
  StageStats,
} from "../labs/LabsStage";
import { SourceNote } from "../labs/SourceNote";
import { pct1 } from "../labs/chart";
import { VENDOR_SERIES, type Vendor } from "../labs/vendors";
import type { CountryRow } from "./data";
import { countryValue } from "./options";
import {
  WORLD_MEASURES,
  measureValues,
  quantileBins,
  topCountries,
  type WorldMeasure,
} from "./worldmap";

const BINS = 6;
const PLAY_MS = 900;
const MEASURE_VENDOR: Record<WorldMeasure, Vendor> = {
  ms: "microsoft",
  anthropic: "anthropic",
  google: "google",
  openai: "openai",
};

/** Stage series color variable of the vendor behind a measure. */
const stageVar = (m: WorldMeasure) =>
  `--c-stage-series-${VENDOR_SERIES[MEASURE_VENDOR[m]]}`;

/** Usage world-map stage; `onPick` scrolls to the country's row in the page's country table. */
export function UsageStage(props: {
  geo: UsageGeographyFile | undefined;
  dots: WorldDotsFile | undefined;
  rows: CountryRow[];
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  stats: { label: string; value: number | undefined }[];
  onPick: (iso2: string) => void;
}): JSX.Element {
  const { geo, dots, rows, loading, error, onRetry, stats, onPick } = props;
  const host = useRef<HTMLDivElement | null>(null);
  const [measure, setMeasure] = useState<WorldMeasure>("ms");
  const periods = useMemo(() => geo?.data.ms_periods ?? [], [geo]);
  const [period, setPeriod] = useState<string | null>(null);
  const msPeriod = period ?? periods.at(-1) ?? undefined;
  const [playing, setPlaying] = useState(false);
  const [hot, setHot] = useState<string | null>(null);

  const countries = useMemo(() => geo?.data.countries ?? [], [geo]);
  const values = useMemo(
    () => measureValues(countries, measure, msPeriod),
    [countries, measure, msPeriod],
  );
  const bins = useMemo(() => quantileBins(values, BINS), [values]);
  const top = useMemo(() => topCountries(values, 10), [values]);
  const order = useMemo(
    () => topCountries(values, values.size).map(([iso]) => iso),
    [values],
  );
  const byIso = useMemo(() => new Map(rows.map((r) => [r.iso2, r])), [rows]);
  const latestQuarter = useMemo(
    () => rows.find((r) => r.openaiSort < 1e6)?.openaiQuarter ?? null,
    [rows],
  );

  /** Display text of one country's value under the current measure (null = none). */
  const text = useCallback(
    (iso: string): string | null => {
      const v = values.get(iso);
      if (v == null) return null;
      if (measure === "ms")
        return t("usage.stage.msValue", {
          pct: pct1(v),
          period: msPeriod ?? "",
        });
      if (measure === "openai") {
        const r = byIso.get(iso);
        return r?.openai != null
          ? t("usage.stage.openaiValue", {
              rank: r.openai,
              quarter: r.openaiQuarter ?? "",
            })
          : null;
      }
      return countryValue(measure, v);
    },
    [values, measure, msPeriod, byIso],
  );

  // Latest callbacks for the effect without remounting it.
  const pick = useRef(onPick);
  useEffect(() => {
    pick.current = onPick;
  });
  const names = useMemo(
    () => Object.fromEntries(countries.map((c) => [c.iso2, c.name])),
    [countries],
  );
  const opts = useMemo(() => {
    if (!dots) return null;
    const vals: Record<string, { bin: number | null; top: boolean }> = {};
    const format: Record<string, string> = {};
    for (const [iso, b] of bins) {
      vals[iso] = b;
      const s = text(iso);
      if (s) format[iso] = s;
    }
    return {
      dots: dots.data,
      values: vals,
      color: stageVar(measure),
      names,
      format,
      order,
      onPick: (iso: string) => pick.current(iso),
      onHover: (iso: string | null) => setHot(iso),
    };
  }, [dots, bins, text, measure, names, order]);
  const fx = useEffectFx("worlddots", host, opts, [dots]);

  /** Light one country on the map from the panel (null clears). */
  const light = (iso: string | null) => {
    setHot(iso);
    (fx.current?.highlight as ((iso: string | null) => void) | undefined)?.(
      iso,
    );
  };

  // Play: one Microsoft period every 900 ms, stopping at the last one.
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      setPeriod((p) => {
        const i = periods.indexOf(p ?? periods.at(-1) ?? "");
        if (i >= periods.length - 1) {
          setPlaying(false);
          return p;
        }
        return periods[i + 1];
      });
    }, PLAY_MS);
    return () => window.clearInterval(id);
  }, [playing, periods]);

  /** Start or pause playback (restarting from the first period; reduced motion jumps to the last). */
  const togglePlay = () => {
    if (playing) return setPlaying(false);
    if (reduced(host.current) || periods.length < 2)
      return setPeriod(periods.at(-1) ?? null);
    setPeriod(periods[0]);
    setPlaying(true);
  };

  const max = top[0]?.[1] ?? 0;
  const withData = [...values.values()].filter((v) => v != null).length;
  const measureName = t(`usage.stage.measure.${measure}`);
  const tableRows = useMemo(
    () =>
      order.map((iso) => ({
        iso,
        name: names[iso] ?? iso,
        text: text(iso) ?? "—",
        rank: order.indexOf(iso) + 1,
      })),
    [order, names, text],
  );
  const tableCols: Column<(typeof tableRows)[number]>[] = [
    {
      id: "rank",
      header: "#",
      numeric: true,
      cell: (r) => r.rank,
      sortValue: (r) => r.rank,
    },
    {
      id: "name",
      header: t("usage.col.country"),
      cell: (r) => r.name,
      sortValue: (r) => r.name,
    },
    {
      id: "v",
      header: measureName,
      numeric: true,
      cell: (r) => r.text,
      sortValue: (r) => -r.rank,
    },
  ];

  const tint = { ["--usage-c" as string]: `var(${stageVar(measure)})` };
  const panel = (
    <StagePanel title={t("usage.stage.top")}>
      {top.length ? (
        <ol
          className="usage-top"
          style={tint}
          onPointerLeave={() => light(null)}
        >
          {top.map(([iso, v], i) => (
            <li key={iso} className={hot === iso ? "is-hot" : undefined}>
              <button
                type="button"
                onPointerEnter={() => light(iso)}
                onFocus={() => light(iso)}
                onBlur={() => light(null)}
                onClick={() => onPick(iso)}
              >
                <span className="usage-top-n tabular">{i + 1}</span>
                <span className="usage-top-name">{names[iso] ?? iso}</span>
                <span className="usage-top-v tabular">
                  {measure === "openai"
                    ? `#${byIso.get(iso)?.openai ?? "—"}`
                    : measure === "ms"
                      ? pct1(v)
                      : countryValue(measure, v)}
                </span>
                <span className="usage-top-bar" aria-hidden="true">
                  <span
                    style={{
                      width: `${max > 0 ? Math.max(4, (v / max) * 100) : 0}%`,
                    }}
                  />
                </span>
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="ts-caption usage-top-empty">
          {t("usage.stage.topEmpty")}
        </p>
      )}
      <div className="usage-scale" style={tint} aria-hidden="true">
        <span className="ts-caption">{t("usage.stage.low")}</span>
        {Array.from({ length: BINS }, (_, b) => (
          <i
            key={b}
            style={{
              ["--mix" as string]: `${Math.round(28 + (72 * b) / (BINS - 1))}%`,
            }}
          />
        ))}
        <span className="ts-caption">{t("usage.stage.high")}</span>
        <i className="is-none" />
        <span className="ts-caption">{t("usage.stage.none")}</span>
      </div>
      {measure === "openai" && latestQuarter && (
        <p className="ts-caption usage-top-empty">
          {t("usage.stage.openaiOnly", { quarter: latestQuarter })}
        </p>
      )}
    </StagePanel>
  );

  return (
    <>
      <LabsStage
        title={t("usage.stage.title")}
        lead={t("usage.stage.lead")}
        label={t("usage.stage.label", { measure: measureName, n: withData })}
        host={host}
        height={{ desktop: 620, phone: 420 }}
        chips={
          <>
            {WORLD_MEASURES.map((m) => (
              <StageChip
                key={m}
                label={t(`usage.stage.measure.${m}`)}
                dot={`var(${stageVar(m)})`}
                pressed={measure === m}
                onClick={() => {
                  setPlaying(false);
                  setMeasure(m);
                }}
              />
            ))}
            {measure === "ms" && periods.length > 1 && (
              <span
                className="usage-periods"
                role="group"
                aria-label={t("usage.stage.period")}
              >
                <button
                  type="button"
                  className="at-lchip mo-press labs-stage-chip"
                  onClick={togglePlay}
                  aria-pressed={playing}
                >
                  {playing ? (
                    <Pause className="ic" aria-hidden="true" />
                  ) : (
                    <Play className="ic" aria-hidden="true" />
                  )}
                  {t(playing ? "usage.stage.pause" : "usage.stage.play")}
                </button>
                {periods.map((p) => (
                  <button
                    key={p}
                    type="button"
                    className="usage-period tabular"
                    aria-pressed={msPeriod === p}
                    onClick={() => {
                      setPlaying(false);
                      setPeriod(p);
                    }}
                  >
                    {p}
                  </button>
                ))}
              </span>
            )}
          </>
        }
        panel={panel}
        stats={<StageStats items={stats} />}
        footnote={t("usage.stage.footnote")}
        overlay={
          error ? (
            <EmptyState
              title={t("usage.stage.error")}
              action={
                <button type="button" className="at-lchip" onClick={onRetry}>
                  {t("usage.stage.retry")}
                </button>
              }
            />
          ) : loading || !dots ? (
            <span className="ts-caption">{t("usage.stage.loading")}</span>
          ) : undefined
        }
      />
      <details className="usage-map-table">
        <summary className="ts-body-sm">{t("usage.stage.table")}</summary>
        <div className="labs-scroll">
          <DataTable
            columns={tableCols}
            rows={tableRows}
            rowKey={(r) => r.iso}
            caption={`${t("usage.stage.table")}: ${measureName}`}
            maxHeight="360px"
            empty={<EmptyState title={t("usage.stage.topEmpty")} />}
          />
        </div>
      </details>
      <SourceNote
        ids={[...(geo?.source_ids ?? []), ...(dots?.source_ids ?? [])]}
        caveat={t("usage.countries.caveat", { period: msPeriod ?? "—" })}
      />
    </>
  );
}
