// Company page blocks: "Ratings" (FMTI, FLI AI Safety Index, Epoch AI model stats; shown only with data) and
// "Vendor disclosures" for the five AI vendors (usage numbers, disclosed cases, case timeline, latest safety document).
import NumberFlow from "@number-flow/react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { useDisclosurePages, useDisclosureStats, useLabsFile, useOrgBenchmarks } from "../../api/queries";
import { ExternalLink, Skeleton } from "../../components";
import { t } from "../../i18n";
import { date, num } from "../../lib/risk";
import { InlineError } from "../explore/Bits";
import { pct1 } from "../labs/chart";
import { HalfGauge, Ring } from "../labs/Gauges";
import { glyphPath } from "../labs/glyphs";
import { AttributionNote, SourceNote } from "../labs/SourceNote";
import { vendorName, vendorVar, type Vendor } from "../labs/vendors";
import {
  COMPUTE_EXP,
  computeScale,
  fmtiEntities,
  fmtiReportLinks,
  formatFlop,
  gradePosition,
  shapeBenchmarks,
  usageHighlights,
  vendorSourceIds,
  vendorTimeline,
  type BenchmarkView,
  type FmtiEntity,
} from "./benchmarks";
import { latestCards } from "./data";
import "../labs/labs.css";
import "./company.css";

const ACCENT = "var(--c-accent)";

/** External ratings of a company; renders nothing when no source rates it, an inline error with retry on failure. */
export function RatingsBlock({ slug, enabled }: { slug: string; enabled: boolean }) {
  const q = useOrgBenchmarks(slug, enabled);
  if (!enabled) return null;
  if (q.isError) {
    return (
      <section className="companies-section" aria-labelledby="companies-ratings-h">
        <h2 id="companies-ratings-h" className="ts-heading">{t("company.ratings.title")}</h2>
        <InlineError onRetry={() => void q.refetch()} />
      </section>
    );
  }
  if (q.isPending) return <Skeleton height="8rem" />;
  const v = shapeBenchmarks(q.data);
  if (!v.hasAny) return null;
  const m = q.data.models;
  return (
    <section className="companies-section" aria-labelledby="companies-ratings-h">
      <h2 id="companies-ratings-h" className="ts-heading">{t("company.ratings.title")}</h2>
      <p className="ts-body-sm ts-muted">{t("company.ratings.caption")}</p>
      <div className="companies-ratings">
        {v.fmti.length > 0 && <FmtiCard v={v} groups={fmtiEntities(v, q.data)} />}
        {v.fli && <FliCard fli={v.fli} />}
        {m && (
          <div className="panel panel-pad explore-stack-sm company-card">
            <h3 className="ts-subheading">{t("company.epoch.title")}</h3>
            <dl className="company-stats">
              <div><dt className="ts-caption ts-muted">{t("company.epoch.notable")}</dt><dd><NumberFlow value={m.notable_models} locales="en-US" respectMotionPreference /></dd></div>
              <div><dt className="ts-caption ts-muted">{t("company.epoch.frontier")}</dt><dd><NumberFlow value={m.frontier_models} locales="en-US" respectMotionPreference /></dd></div>
            </dl>
            {m.latest_model && <p className="ts-caption">{t("company.epoch.latest", { name: m.latest_model, date: date(m.latest_model_date) })}</p>}
            {m.max_training_compute_flop != null && <ComputeScale flop={m.max_training_compute_flop} />}
          </div>
        )}
      </div>
      <AttributionNote lines={q.data.attribution} />
    </section>
  );
}

/** FMTI card: per rated entity a 0–100 half gauge of the latest total, an edition sparkline and area bars. */
function FmtiCard({ v, groups }: { v: BenchmarkView; groups: FmtiEntity[] }) {
  const links = fmtiReportLinks(v.fmti, v.fmtiRated !== null);
  const one = groups.length === 1;
  return (
    <div className="panel panel-pad explore-stack-sm company-card">
      <h3 className="ts-subheading">{t("company.fmti.title")}</h3>
      <p className="ts-caption ts-muted">{v.fmtiRated ? `${t("company.ratings.ratedAs", { name: v.fmtiRated })} · ${t("company.fmti.scale")}` : t("company.fmti.scale")}</p>
      {groups.map((g) => {
        const last = g.rows.at(-1);
        if (!last) return null;
        const max = Math.max(...g.domains.map((d) => d.value), 1);
        return (
          <div key={g.rated ?? ""} className="company-fmti">
            {!one && g.rated && <p className="ts-label">{g.rated}</p>}
            <div className="company-fmti-top">
              <HalfGauge value={last.total} max={100} color={ACCENT} size={120} label={t("company.fmti.gaugeLabel", { score: num(last.total), edition: last.edition })} format={(x) => num(x)} />
              <Sparkline rows={g.rows} />
            </div>
            {g.domains.length > 0 && (
              <>
                <p className="ts-caption ts-muted">{t("company.fmti.domains")}</p>
                <ul className="company-bars" aria-label={t("company.fmti.domains")}>
                  {g.domains.map((d) => (
                    <li key={d.name}>
                      <span className="ts-caption company-bars-name">{d.name}</span>
                      <span className="company-bar" aria-hidden="true"><span style={{ width: `${(d.value / max) * 100}%` }} /></span>
                      <span className="ts-caption tabular">{num(d.value)}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        );
      })}
      {links.length > 0 && (
        <p className="ts-caption">
          {t(links.length === 1 ? "company.ratings.report" : "company.ratings.reports")}{" "}
          {links.map((l, i) => (
            <span key={l.key}>
              {i > 0 && " · "}
              <ExternalLink href={l.url}>{l.label ?? t("company.fmti.report")}</ExternalLink>
            </span>
          ))}
        </p>
      )}
    </div>
  );
}

/** Edition sparkline of FMTI totals (0–100), the latest point glowing; a single edition shows only its name. */
function Sparkline({ rows }: { rows: FmtiEntity["rows"] }) {
  const W = 140;
  const H = 56;
  const pad = 6;
  const x = (i: number) => pad + (i * (W - 2 * pad)) / (rows.length - 1);
  const y = (v: number) => H - pad - (Math.min(100, Math.max(0, v)) / 100) * (H - 2 * pad);
  const pts = rows.map((r, i) => `${x(i)},${y(r.total)}`).join(" ");
  const last = rows.at(-1)!;
  if (rows.length === 1) return <p className="ts-caption ts-muted tabular">{last.edition}</p>;
  return (
    <figure className="company-spark">
      <svg role="img" aria-label={t("company.fmti.sparkLabel", { list: rows.map((r) => `${r.edition}: ${num(r.total)}`).join(", ") })} viewBox={`0 0 ${W} ${H}`} width={W} height={H}>
        <line x1={pad} x2={W - pad} y1={y(50)} y2={y(50)} className="company-spark-mid" />
        <polyline points={pts} className="company-spark-line" />
        {rows.slice(0, -1).map((r, i) => <circle key={r.edition} cx={x(i)} cy={y(r.total)} r={2.5} className="company-spark-dot" />)}
        <circle cx={x(rows.length - 1)} cy={y(last.total)} r={4} className="company-spark-end" />
      </svg>
      <figcaption className="ts-caption ts-muted tabular">
        {`${rows[0].edition} – ${last.edition}`}
      </figcaption>
    </figure>
  );
}

/** FLI card: latest overall grade in a ring (fill = place between F and A+), area grades as tinted chips. */
function FliCard({ fli }: { fli: NonNullable<BenchmarkView["fli"]> }) {
  const pos = gradePosition(fli.grade);
  return (
    <div className="panel panel-pad explore-stack-sm company-card">
      <h3 className="ts-subheading">{t("company.fli.title")}</h3>
      <div className="company-fli-top">
        <Ring value={pos ?? 0} color={ACCENT} size={104} stroke={8} label={t("company.fli.grade", { grade: fli.grade })}>
          <span className="company-grade">{fli.grade}</span>
        </Ring>
        <div className="explore-stack-sm">
          <p className="ts-caption ts-muted">
            {fli.url ? <ExternalLink href={fli.url}>{fli.edition}</ExternalLink> : fli.edition}
            {fli.score != null ? ` · ${t("company.fli.score", { score: fli.score })}` : ""}
          </p>
          {fli.rated && <p className="ts-caption ts-muted">{t("company.ratings.ratedAs", { name: fli.rated })}</p>}
        </div>
      </div>
      {fli.domains.length > 0 && (
        <ul className="company-grades" aria-label={t("company.fli.domains")}>
          {fli.domains.map(([name, grade]) => (
            <li key={name} style={{ ["--g" as string]: `${Math.round(4 + (gradePosition(grade) ?? 0) * 22)}%` }}>
              <span className="ts-caption">{name}</span>
              <b className="tabular">{grade}</b>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Log scale from 1e20 to 1e27 FLOP (one tick per power of ten) marking the company's largest training run. */
function ComputeScale({ flop }: { flop: number }) {
  const p = computeScale(flop);
  const [lo, hi] = COMPUTE_EXP;
  const W = 280;
  const pad = 12;
  const X = (u: number) => pad + u * (W - 2 * pad);
  const exps = Array.from({ length: hi - lo + 1 }, (_, i) => lo + i);
  const text = formatFlop(flop);
  return (
    <div className="explore-stack-sm">
      <p className="ts-caption">{t("company.epoch.compute", { flop: text })}</p>
      {p != null && (
        <svg className="company-scale" role="img" aria-label={t("company.epoch.computeScale", { flop: text })} viewBox={`0 0 ${W} 44`} width="100%">
          <line x1={X(0)} x2={X(1)} y1={18} y2={18} className="company-scale-axis" />
          <line x1={X(0)} x2={X(p)} y1={18} y2={18} className="company-scale-fill" />
          {exps.map((e) => {
            const u = (e - lo) / (hi - lo);
            return (
              <g key={e}>
                <line x1={X(u)} x2={X(u)} y1={14} y2={22} className="company-scale-tick" />
                <text x={X(u)} y={38} textAnchor="middle" className="company-scale-label">
                  10<tspan dy={-4} fontSize="7">{e}</tspan>
                </text>
              </g>
            );
          })}
          <circle cx={X(p)} cy={18} r={5} className="company-scale-mark" />
        </svg>
      )}
    </div>
  );
}

/** Vendor block for the five AI vendors: usage numbers, disclosed case count and timeline, latest safety document. */
export function VendorBlock({ vendor }: { vendor: Vendor }) {
  const work = useLabsFile("usage-work-share");
  const auto = useLabsFile("usage-automation");
  const geo = useLabsFile("usage-geography", { enabled: vendor === "microsoft" });
  const cards = useLabsFile("safety-cards");
  const stats = useDisclosureStats();
  const highlights = usageHighlights(vendor, work.data?.data, auto.data?.data, geo.data?.data);
  const card = latestCards(cards.data?.data.cards ?? []).find((c) => c.vendor === vendor);
  const cases = stats.data ? (stats.data.totals[vendor] ?? 0) : null;
  return (
    <section className="companies-section" aria-labelledby="companies-vendor-h">
      <h2 id="companies-vendor-h" className="ts-heading explore-row">
        <span className="labs-dot" style={{ ["--dot" as string]: vendorVar(vendor) }} aria-hidden="true" />
        {t("company.vendor.title")}
      </h2>
      <div className="companies-ratings">
        <div className="panel panel-pad explore-stack-sm company-card">
          <h3 className="ts-subheading">{t("company.vendor.usage")}</h3>
          {work.isPending || auto.isPending || (vendor === "microsoft" && geo.isPending) ? (
            <Skeleton height="3rem" />
          ) : highlights.length ? (
            <ul className="companies-list">
              {highlights.map((h) => (
                <li key={h.key} className="ts-body-sm">
                  {h.key === "medianWork" ? t("company.vendor.medianWork", { pct: pct1(h.pct) }) : t(`company.vendor.${h.key}`, { pct: pct1(h.pct), period: h.period })}
                </li>
              ))}
            </ul>
          ) : (
            <p className="ts-body-sm ts-muted">{t("company.vendor.noUsage")}</p>
          )}
          {highlights.length > 0 && <Link className="ts-body-sm" to="/labs/usage">{t("company.vendor.usageLink")}</Link>}
        </div>
        <div className="panel panel-pad explore-stack-sm company-card">
          {stats.isError ? (
            <InlineError onRetry={() => void stats.refetch()} />
          ) : cases == null ? (
            <Skeleton height="1.5rem" />
          ) : (
            <h3 className="ts-subheading">{t("company.vendor.cases", { n: num(cases) })}</h3>
          )}
          <p className="ts-caption"><span className="labs-self">{t("labs.selfReported")}</span></p>
          <Link className="ts-body-sm" to={`/labs/disclosures?vendor=${vendor}#cases`}>{t("company.vendor.casesLink")}</Link>
        </div>
        <div className="panel panel-pad explore-stack-sm company-card">
          <h3 className="ts-subheading">{t("company.vendor.latestCard")}</h3>
          {card ? (
            <>
              <ExternalLink href={card.url}>{card.model}</ExternalLink>
              <p className="ts-caption ts-muted">{t(`disc.cardType.${card.card_type}`)} · {date(card.published_date)}</p>
              {card.levels.length > 0 && <p className="ts-caption">{t("disc.cards.levels")}: {card.levels.join(", ")}</p>}
            </>
          ) : (
            <p className="ts-body-sm ts-muted">{cards.isPending ? "" : t("company.vendor.noCard")}</p>
          )}
        </div>
      </div>
      {(cases ?? 0) > 0 && <CaseTimeline vendor={vendor} />}
      <SourceNote ids={vendorSourceIds(vendor, highlights.length > 0, !!card, (cases ?? 0) > 0)} />
      <p className="ts-caption labs-note">{vendorName(vendor)} · {t("disc.caveat")}</p>
    </section>
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Monthly glyph timeline of the vendor's disclosed cases (one request of up to 100); hover or focus names a case. */
function CaseTimeline({ vendor }: { vendor: Vendor }) {
  const q = useDisclosurePages({ vendor: [vendor], limit: 100 });
  const [hover, setHover] = useState<{ title: string; month: string } | null>(null);
  const box = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(0);
  const [now] = useState(() => new Date());
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, [q.isPending]);
  if (q.isError) return <InlineError onRetry={() => void q.refetch()} />;
  if (q.isPending) return <Skeleton height="5rem" />;
  const months = vendorTimeline(q.data.pages.flatMap((p) => p.items), now);
  if (!months.length) return null;
  const col = Math.max(10, Math.min(48, width / Math.max(1, months.length)));
  const r = 3.6;
  const step = 9;
  const tall = Math.max(...months.map((m) => m.items.length), 1);
  const base = 12 + tall * step;
  const W = months.length * col;
  const H = base + 20;
  const label = (ym: string) => `${MONTHS[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;
  return (
    <div className="panel panel-pad explore-stack-sm company-timeline" style={{ ["--dot" as string]: vendorVar(vendor) }}>
      <div className="companies-sechead">
        <h3 className="ts-subheading">{t("company.vendor.timeline")}</h3>
        <span className="ts-caption ts-muted company-legend">
          {(["threat_case", "self_incident", "notice"] as const).map((k, i) => (
            <span key={k}>
              <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d={glyphPath((["circle", "diamond", "triangle"] as const)[i], 5, 5, 4)} /></svg>
              {t(`disc.kind.${k}`)}
            </span>
          ))}
        </span>
      </div>
      <div ref={box} className="company-timeline-scroll">
        <svg role="img" aria-label={t("company.vendor.timelineLabel", { n: num(months.reduce((a, m) => a + m.items.length, 0)), from: label(months[0].month), to: label(months.at(-1)!.month) })} viewBox={`0 0 ${W} ${H}`} width={W} height={H} onMouseLeave={() => setHover(null)}>
          <line x1={0} x2={W} y1={base} y2={base} className="company-scale-axis" />
          {months.map((m, i) => (
            <g key={m.month}>
              {(m.month.endsWith("-01") || i === 0) && (
                <>
                  <line x1={i * col} x2={i * col} y1={base} y2={base + 5} className="company-scale-tick" />
                  <text x={i * col} y={base + 16} className="company-scale-label">{m.month.slice(0, 4)}</text>
                </>
              )}
              {m.items.map((it, j) => (
                <path
                  key={j}
                  d={glyphPath(it.shape, i * col + col / 2, base - 6 - j * step, r)}
                  className={hover?.title === it.title && hover.month === m.month ? "company-glyph is-on" : "company-glyph"}
                  tabIndex={0}
                  onMouseEnter={() => setHover({ title: it.title, month: m.month })}
                  onFocus={() => setHover({ title: it.title, month: m.month })}
                  onBlur={() => setHover(null)}
                >
                  <title>{`${it.title} (${label(m.month)})`}</title>
                </path>
              ))}
            </g>
          ))}
        </svg>
      </div>
      <p className="ts-caption company-timeline-tip" aria-live="polite">
        {hover ? <><span className="ts-muted tabular">{label(hover.month)}</span> · {hover.title}</> : <span className="ts-muted">{t("company.vendor.timelineHint")}</span>}
      </p>
    </div>
  );
}
