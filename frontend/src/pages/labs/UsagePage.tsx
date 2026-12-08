// AI labs: how people use the vendors' AI (/labs/usage). A dot-matrix world map stage and a section rail, then six
// sections from the static usage files: intro, activities, automation, work share, countries (table + top 20) and
// occupations. Every chart has a caveat and its sources underneath.
import { Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useLabsFile, useLabsSources } from "../../api/queries";
import { reduced } from "../../fx";
import { DataTable, EmptyState, Page, Segmented, Skeleton, type Column } from "../../components";
import { InlineError } from "../../features/explore/Bits";
import { useErrorToast } from "../../features/explore/hooks";
import { LabsTabs } from "../../features/labs/LabsTabs";
import { SectionRail } from "../../features/labs/SectionRail";
import { SourceNote } from "../../features/labs/SourceNote";
import { isNarrow, pct1 } from "../../features/labs/chart";
import { vendorName, vendorVar, type Vendor } from "../../features/labs/vendors";
import { ChartCard } from "../../features/trends/ChartCard";
import {
  activityView,
  anthropicAutomation,
  broadRows,
  countryRows,
  googleAutomation,
  occupationRows,
  openaiDoing,
  searchCountries,
  shade,
  topCountries,
  vendorCoverage,
  workShareSeries,
  type ActivityRow,
  type CountryMetric,
  type CountryRow,
} from "../../features/usage/data";
import {
  activityOption,
  activityVendorLabel,
  anthropicAutomationOption,
  countriesOption,
  countryValue,
  googleAutomationOption,
  openaiDoingOption,
  workShareOption,
} from "../../features/usage/options";
import { RankRows } from "../../lib/viz/Rank";
import { t } from "../../i18n";
import { date, num } from "../../lib/risk";
import "../../features/labs/labs.css";
import { UsageStage } from "../../features/usage/UsageStage";
import "../../features/usage/usage.css";

const TOP_ACTIVITIES = 12;
const SECTIONS = ["intro", "activities", "automation", "work", "countries", "occupations"] as const;
const SECTION_TITLE: Record<(typeof SECTIONS)[number], string> = {
  intro: "usage.intro.title",
  activities: "usage.activities.title",
  automation: "usage.automation.title",
  work: "usage.workShare.title",
  countries: "usage.countries.title",
  occupations: "usage.occupations.title",
};

/** Vendor name with its fixed color dot. */
function VendorTag({ v }: { v: Vendor }) {
  return (
    <span className="labs-vendor">
      <span className="labs-dot" style={{ ["--dot" as string]: vendorVar(v) }} aria-hidden="true" />
      {vendorName(v)}
    </span>
  );
}

/** Section wrapper with heading and one-line explanation. */
function Section({ id, body, children }: { id: (typeof SECTIONS)[number]; body?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="labs-section" aria-labelledby={`${id}-h`}>
      <header>
        <h2 id={`${id}-h`} className="ts-heading">{t(SECTION_TITLE[id])}</h2>
        {body && <p className="ts-body-sm ts-muted">{body}</p>}
      </header>
      {children}
    </section>
  );
}

/** Usage page. */
export default function UsagePage() {
  const narrow = useMemo(() => isNarrow(), []);
  const act = useLabsFile("usage-activities");
  const auto = useLabsFile("usage-automation");
  const work = useLabsFile("usage-work-share");
  const geo = useLabsFile("usage-geography");
  const occ = useLabsFile("usage-occupations");
  // The registry error is shared by every file query: toast it once, then only each file's own error.
  const sources = useLabsSources();
  useErrorToast(sources.error, sources.refetch);
  useErrorToast(act.error === sources.error ? null : act.error, act.refetch);
  useErrorToast(auto.error === sources.error ? null : auto.error, auto.refetch);
  useErrorToast(work.error === sources.error ? null : work.error, work.refetch);
  useErrorToast(geo.error === sources.error ? null : geo.error, geo.refetch);
  useErrorToast(occ.error === sources.error ? null : occ.error, occ.refetch);

  // 1. Intro
  const coverage = useMemo(
    () =>
      vendorCoverage(
        act.data?.data,
        work.data?.data,
        auto.data?.data,
        geo.data?.data,
        occ.data?.data,
        Object.fromEntries((sources.data?.data.sources ?? []).map((s) => [s.id, s.version])),
      ),
    [act.data, work.data, auto.data, geo.data, occ.data, sources.data],
  );
  const withData = coverage.filter((c) => c.hasData);

  // 2. Activities
  const [mode, setMode] = useState<"share" | "rank">("share");
  const view = useMemo(() => (act.data ? activityView(act.data.data, TOP_ACTIVITIES) : null), [act.data]);
  const actOpt = useMemo(() => (view?.rows.length ? activityOption(view, mode, narrow) : null), [view, mode, narrow]);
  const actCols: Column<ActivityRow>[] = [
    { id: "title", header: t("usage.col.activity"), cell: (r) => r.title, sortValue: (r) => r.title },
    ...(view?.vendors ?? []).map((v) => ({
      id: v,
      header: activityVendorLabel(v, view?.periods[v]?.dataset),
      numeric: true,
      cell: (r: ActivityRow) => (r.byVendor[v] ? `${pct1(r.byVendor[v].share * 100)} · #${r.byVendor[v].rank}` : "—"),
      sortValue: (r: ActivityRow) => r.byVendor[v]?.share ?? -1,
    })),
  ];

  // 3. Automation
  const anth = useMemo(() => anthropicAutomation(auto.data?.data.anthropic ?? []), [auto.data]);
  const doing = useMemo(() => openaiDoing(auto.data?.data.openai_ask_do_express ?? []), [auto.data]);
  const goo = useMemo(() => googleAutomation(auto.data?.data.google_full_automation ?? [], 12), [auto.data]);

  // 4. Work share
  const ws = useMemo(() => (work.data ? workShareSeries(work.data.data) : { openai: [], anthropic: [] }), [work.data]);
  const gw = work.data?.data.google;
  const lastOpenai = ws.openai.at(-1);

  // 5. Countries
  const [query, setQuery] = useState("");
  const [metric, setMetric] = useState<CountryMetric>("ms");
  const countries = useMemo(() => (geo.data ? countryRows(geo.data.data) : { rows: [], msPeriod: null }), [geo.data]);
  const found = useMemo(() => searchCountries(countries.rows, query), [countries.rows, query]);
  const dots = useLabsFile("world-dots");
  useErrorToast(dots.error === sources.error ? null : dots.error, dots.refetch);
  // Map click: show the country's table row (clearing a search that hides it), scroll to it and flash it for 2 s.
  const [flash, setFlash] = useState<string | null>(null);
  /** Map pick: clear a search that hides the country, then flash its row. */
  const pickCountry = (iso: string) => {
    if (!countries.rows.some((r) => r.iso2 === iso)) return;
    if (!found.some((r) => r.iso2 === iso)) setQuery("");
    setFlash(iso);
  };
  useEffect(() => {
    const name = flash ? countries.rows.find((r) => r.iso2 === flash)?.name : undefined;
    if (!name) return;
    const row = [...document.querySelectorAll<HTMLTableRowElement>("#countries .usage-countries tbody tr")].find((tr) => tr.cells[0]?.textContent === name);
    if (!row) return;
    row.scrollIntoView({ block: "center", behavior: reduced(row) ? "auto" : "smooth" });
    row.classList.add("is-flash");
    row.tabIndex = -1;
    row.focus({ preventScroll: true });
    const id = window.setTimeout(() => {
      row.classList.remove("is-flash");
      setFlash(null);
    }, 2000);
    return () => {
      window.clearTimeout(id);
      row.classList.remove("is-flash");
    };
  }, [flash, countries.rows]);
  const railSections = useMemo(() => SECTIONS.map((s) => ({ id: s, label: t(SECTION_TITLE[s]) })), []);
  const top20 = useMemo(() => topCountries(countries.rows, metric, 20), [countries.rows, metric]);
  const countryCols: Column<CountryRow>[] = [
    { id: "name", header: t("usage.col.country"), cell: (r) => r.name, sortValue: (r) => r.name },
    { id: "ms", header: t("usage.col.ms"), numeric: true, cell: (r) => (r.ms == null ? "—" : pct1(r.ms)), sortValue: (r) => r.ms ?? -1 },
    { id: "anthropic", header: t("usage.col.anthropic"), numeric: true, cell: (r) => (r.anthropic == null ? "—" : countryValue("anthropic", r.anthropic)), sortValue: (r) => r.anthropic ?? -1 },
    { id: "google", header: t("usage.col.google"), numeric: true, cell: (r) => (r.google == null ? "—" : pct1(r.google)), sortValue: (r) => r.google ?? -1 },
    { id: "openai", header: t("usage.col.openai"), numeric: true, cell: (r) => (r.openai == null ? "—" : `#${r.openai} (${r.openaiQuarter})`), sortValue: (r) => r.openaiSort },
    { id: "languages", header: t("usage.col.languages"), cell: (r) => r.languages || "—" },
  ];

  // 6. Occupations
  const occRows = useMemo(() => (occ.data ? occupationRows(occ.data.data) : null), [occ.data]);
  const broad = useMemo(() => (occ.data ? broadRows(occ.data.data) : []), [occ.data]);
  const heat = (v: number | null, max: number, vendor: Vendor) => ({ ["--heat" as string]: `${Math.round(shade(v, max) * 60)}%`, ["--dot" as string]: vendorVar(vendor) });

  const ids = (f: { source_ids: string[] } | undefined) => f?.source_ids ?? [];

  return (
    <Page title={t("labs.title")} lead={t("usage.lead")}>
      <LabsTabs />
      <UsageStage
        geo={geo.data}
        dots={dots.data}
        rows={countries.rows}
        loading={geo.isPending || dots.isPending}
        error={geo.isError || dots.isError}
        onRetry={() => {
          void geo.refetch();
          void dots.refetch();
        }}
        stats={[
          { label: t("usage.intro.vendors"), value: act.isPending || work.isPending || auto.isPending || geo.isPending || occ.isPending ? undefined : withData.length },
          { label: t("usage.intro.countries"), value: geo.isPending ? undefined : countries.rows.length },
          { label: t("usage.intro.months"), value: work.isPending ? undefined : ws.openai.length },
        ]}
        onPick={pickCountry}
      />
      <SectionRail sections={railSections} label={t("usage.rail")} />
      <div className="labs-stack">
        <Section id="intro" body={t("usage.intro.body")}>
          <ul className="usage-vendors">
            {coverage.map((c) => (
              <li key={c.vendor} className="panel panel-pad">
                <VendorTag v={c.vendor} />
                <p className="ts-caption tabular">
                  {c.start && c.end
                    ? t(c.vendor === "microsoft" ? "usage.intro.msRange" : "usage.intro.range", { from: date(c.start), to: date(c.end) })
                    : c.extra ?? (c.hasData ? t("usage.intro.undated") : t("usage.intro.none"))}
                </p>
                {c.start && c.extra && <p className="ts-caption tabular">{c.vendor === "microsoft" ? t("usage.intro.msCountries", { range: c.extra }) : c.extra}</p>}
                {c.vendor !== "meta" && <p className="ts-caption ts-muted">{t(`usage.sample.${c.vendor}`)}</p>}
              </li>
            ))}
          </ul>
        </Section>

        <Section id="activities" body={t("usage.activities.body")}>
          <ChartCard
            wide
            title={t("usage.activities.title")}
            actions={
              <Segmented<"share" | "rank">
                label={t("usage.activities.mode")}
                value={mode}
                onChange={setMode}
                options={[{ value: "share", label: t("usage.activities.share") }, { value: "rank", label: t("usage.activities.rank") }]}
              />
            }
            option={actOpt}
            label={t("usage.activities.title")}
            summary={view?.rows[0] ? t("usage.activities.summary", { name: view.rows[0].title }) : undefined}
            height={narrow ? 560 : 460}
            loading={act.isPending}
            error={act.isError}
            onRetry={() => void act.refetch()}
            empty={!act.isPending && !actOpt}
            columns={actCols}
            rows={view?.all ?? []}
            rowKey={(r) => r.code}
            footer={<SourceNote ids={ids(act.data)} caveat={t("usage.activities.caveat", { n: TOP_ACTIVITIES })} />}
          />
        </Section>

        <Section id="automation" body={t("usage.automation.body")}>
          <div className="labs-grid">
            <ChartCard
              title={t("usage.automation.anthropic")}
              option={anth.length ? anthropicAutomationOption(anth, narrow) : null}
              label={t("usage.automation.anthropic")}
              height={300}
              loading={auto.isPending}
              error={auto.isError}
              onRetry={() => void auto.refetch()}
              empty={!auto.isPending && !anth.length}
              columns={[
                { id: "key", header: t("usage.col.period"), cell: (r) => `${r.month} · ${t(`usage.automation.source.${r.source}`)}` },
                { id: "auto", header: t("usage.automation.automation"), numeric: true, cell: (r) => pct1(r.automation) },
                { id: "aug", header: t("usage.automation.augmentation"), numeric: true, cell: (r) => pct1(r.augmentation) },
              ]}
              rows={anth}
              rowKey={(r) => r.key}
              footer={<SourceNote ids={["anthropic_aei"]} caveat={t("usage.automation.anthropicCaveat")} />}
            />
            <ChartCard
              title={t("usage.automation.openai")}
              option={doing.months.length ? openaiDoingOption(doing) : null}
              label={t("usage.automation.openai")}
              height={300}
              loading={auto.isPending}
              error={auto.isError}
              onRetry={() => void auto.refetch()}
              empty={!auto.isPending && !doing.months.length}
              columns={[
                { id: "m", header: t("usage.col.period"), cell: (r) => r.m },
                { id: "w", header: t("usage.automation.work"), numeric: true, cell: (r) => (r.w == null ? "—" : pct1(r.w)) },
                { id: "n", header: t("usage.automation.nonWork"), numeric: true, cell: (r) => (r.n == null ? "—" : pct1(r.n)) },
              ]}
              rows={doing.months.map((m, i) => ({ m, w: doing.work[i], n: doing.nonWork[i] }))}
              rowKey={(r) => r.m}
              footer={<SourceNote ids={["openai_signals"]} caveat={t("usage.automation.openaiCaveat")} />}
            />
            <ChartCard
              wide
              title={t("usage.automation.google")}
              option={goo.length ? googleAutomationOption(goo, narrow) : null}
              label={t("usage.automation.google")}
              height={narrow ? 420 : 360}
              loading={auto.isPending}
              error={auto.isError}
              onRetry={() => void auto.refetch()}
              empty={!auto.isPending && !goo.length}
              columns={[
                { id: "title", header: t("usage.col.group"), cell: (r) => r.title },
                { id: "pct", header: t("usage.col.share"), numeric: true, cell: (r) => pct1(r.pct) },
              ]}
              rows={goo}
              rowKey={(r) => r.title}
              footer={<SourceNote ids={["google_atlas"]} caveat={t("usage.automation.googleCaveat")} />}
            />
          </div>
        </Section>

        <Section id="work" body={t("usage.workShare.body")}>
          <ChartCard
            wide
            title={t("usage.workShare.chart")}
            option={ws.openai.length || ws.anthropic.length ? workShareOption(ws) : null}
            label={t("usage.workShare.chart")}
            summary={lastOpenai ? t("usage.workShare.summary", { pct: pct1(lastOpenai[1]) }) : undefined}
            height={300}
            loading={work.isPending}
            error={work.isError}
            onRetry={() => void work.refetch()}
            empty={!work.isPending && !ws.openai.length && !ws.anthropic.length}
            columns={[
              { id: "who", header: t("usage.col.period"), cell: (r) => r.label },
              { id: "v", header: t("usage.col.workShare"), numeric: true, cell: (r) => pct1(r.value) },
            ]}
            rows={[
              ...ws.openai.map(([d, v]) => ({ key: `o${d}`, label: `${vendorName("openai")} · ${d.slice(0, 7)}`, value: v })),
              ...ws.anthropic.map(([d, v, month]) => ({ key: `a${d}`, label: `${vendorName("anthropic")} · ${month}`, value: v })),
            ]}
            rowKey={(r) => r.key}
            footer={
              <>
                <p className="ts-body-sm">
                  {gw?.median_work_share_pct != null
                    ? t("usage.workShare.google", { n: num(gw.countries_reporting), pct: pct1(gw.median_work_share_pct) })
                    : t("usage.workShare.googleNone")}
                </p>
                <SourceNote ids={ids(work.data)} caveat={t("usage.workShare.caveat")} />
              </>
            }
          />
        </Section>

        <Section id="countries" body={t("usage.countries.body")}>
          {geo.isError ? (
            <InlineError onRetry={() => void geo.refetch()} />
          ) : (
            <div className="labs-grid">
              <div className="panel panel-pad usage-countries">
                <label className="usage-search">
                  <span className="ts-label">{t("usage.countries.search")}</span>
                  <span className="search">
                    <Search className="ic" aria-hidden="true" />
                    <input className="input" type="search" value={query} maxLength={60} placeholder={t("usage.countries.searchPh")} onChange={(e) => setQuery(e.target.value)} />
                  </span>
                </label>
                <p className="ts-caption ts-muted" aria-live="polite">{t("usage.countries.shown", { n: num(found.length), total: num(countries.rows.length) })}</p>
                <div className="labs-scroll">
                  <DataTable
                    columns={countryCols}
                    rows={geo.isPending ? undefined : found}
                    loading={geo.isPending}
                    rowKey={(r) => r.iso2}
                    caption={t("usage.countries.title")}
                    maxHeight="480px"
                    empty={<EmptyState icon={Search} title={t("usage.countries.empty")} />}
                  />
                </div>
              </div>
              <ChartCard
                wide
                title={t("usage.countries.top")}
                actions={
                  <Segmented<CountryMetric>
                    label={t("usage.countries.metric")}
                    value={metric}
                    onChange={setMetric}
                    options={[
                      { value: "ms", label: vendorName("microsoft") },
                      { value: "anthropic", label: vendorName("anthropic") },
                      { value: "google", label: vendorName("google") },
                    ]}
                  />
                }
                option={top20.length ? countriesOption(top20, metric, narrow) : null}
                label={`${t("usage.countries.top")}: ${t(`usage.countries.metric.${metric}`)}`}
                summary={t(`usage.countries.metric.${metric}`)}
                height={520}
                loading={geo.isPending}
                empty={!geo.isPending && !top20.length}
                columns={[
                  { id: "name", header: t("usage.col.country"), cell: (r) => r.name },
                  { id: "v", header: t(`usage.countries.col.${metric}`), numeric: true, cell: (r) => countryValue(metric, r[metric] ?? 0) },
                ]}
                rows={top20}
                rowKey={(r) => r.iso2}
                footer={<SourceNote ids={ids(geo.data)} caveat={t("usage.countries.caveat", { period: countries.msPeriod ?? "—" })} />}
              />
            </div>
          )}
        </Section>

        <Section id="occupations" body={t("usage.occupations.body")}>
          {occ.isError ? (
            <InlineError onRetry={() => void occ.refetch()} />
          ) : !occRows ? (
            <Skeleton height="20rem" />
          ) : (
            <>
              <section className="panel panel-pad" aria-labelledby="occ-matrix-h">
                <h3 id="occ-matrix-h" className="ts-subheading">{t("usage.occupations.matrix")}</h3>
                <div className="labs-scroll">
                  <table className="usage-heat">
                    <caption className="sr-only">{t("usage.occupations.matrix")}</caption>
                    <thead>
                      <tr>
                        <th scope="col">{t("usage.col.group")}</th>
                        <th scope="col"><VendorTag v="google" /><span className="ts-caption">{t("usage.occupations.google")}</span></th>
                        <th scope="col"><VendorTag v="anthropic" /><span className="ts-caption">{t("usage.occupations.anthropic")}</span></th>
                        <th scope="col"><VendorTag v="microsoft" /><span className="ts-caption">{t("usage.occupations.microsoft")}</span></th>
                        <th scope="col"><VendorTag v="openai" /><span className="ts-caption">{t("usage.occupations.openai")}</span></th>
                      </tr>
                    </thead>
                    <tbody>
                      {occRows.rows.map((r) => (
                        <tr key={r.code}>
                          <th scope="row">{r.title}</th>
                          <td className="tabular" style={heat(r.google, occRows.max.google, "google")}>{r.google == null ? "—" : pct1(r.google)}</td>
                          <td className="tabular" style={heat(r.anthropic, occRows.max.anthropic, "anthropic")}>{r.anthropic == null ? "—" : pct1(r.anthropic)}</td>
                          <td className="tabular" style={heat(r.microsoft, occRows.max.microsoft, "microsoft")}>{r.microsoft == null ? "—" : r.microsoft.toFixed(2)}</td>
                          <td>{r.openai ? `${r.openai.archetype} (${pct1(r.openai.share * 100)})` : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <SourceNote ids={ids(occ.data)} caveat={t("usage.occupations.caveat")} />
              </section>
              <div className="labs-grid">
                <ChartCard
                  title={t("usage.occupations.broad")}
                  option={null}
                  body={<RankRows label={t("usage.occupations.broad")} items={broad.map((r) => ({ key: r.code, label: r.label, value: r.share, display: pct1(r.share), color: vendorVar("google") }))} />}
                  label={t("usage.occupations.broad")}
                  empty={!broad.length}
                  columns={[
                    { id: "c", header: t("usage.col.occupation"), cell: (r) => r.label },
                    { id: "s", header: t("usage.col.share"), numeric: true, cell: (r) => pct1(r.share) },
                  ]}
                  rows={broad}
                  rowKey={(r) => r.code}
                  footer={<SourceNote ids={["google_atlas"]} caveat={t("usage.occupations.broadCaveat")} />}
                />
                <ChartCard
                  title={t("usage.occupations.archetypes")}
                  option={null}
                  body={<RankRows label={t("usage.occupations.archetypes")} items={(occ.data?.data.openai_archetypes ?? []).map((r) => ({ key: r.archetype, label: r.archetype, value: r.employment, display: t("usage.occupations.millions", { n: (r.employment / 1e6).toFixed(1) }), aside: pct1(r.share * 100), color: vendorVar("openai") }))} />}
                  label={t("usage.occupations.archetypes")}
                  empty={!occ.data?.data.openai_archetypes.length}
                  columns={[
                    { id: "a", header: t("usage.occupations.openai"), cell: (r) => r.archetype },
                    { id: "e", header: t("usage.col.jobs"), numeric: true, cell: (r) => num(r.employment) },
                  ]}
                  rows={occ.data?.data.openai_archetypes ?? []}
                  rowKey={(r) => r.archetype}
                  footer={<SourceNote ids={["openai_jobs"]} caveat={t("usage.occupations.archetypesCaveat")} />}
                />
                <ChartCard
                  wide
                  title={t("usage.occupations.msTop")}
                  option={null}
                  body={<RankRows ranked label={t("usage.occupations.msTop")} items={(occ.data?.data.ms_top ?? []).map((r) => ({ key: r.soc_code, label: r.title, value: r.score, display: r.score.toFixed(2), color: vendorVar("microsoft") }))} />}
                  label={t("usage.occupations.msTop")}
                  empty={!occ.data?.data.ms_top.length}
                  columns={[
                    { id: "t", header: t("usage.col.occupation"), cell: (r) => r.title },
                    { id: "s", header: t("usage.col.score"), numeric: true, cell: (r) => r.score.toFixed(2) },
                  ]}
                  rows={occ.data?.data.ms_top ?? []}
                  rowKey={(r) => r.soc_code}
                  footer={<SourceNote ids={["ms_working_with_ai"]} caveat={t("usage.occupations.msTopCaveat")} />}
                />
              </div>
            </>
          )}
        </Section>
      </div>
    </Page>
  );
}
