// Results page extras: causes of similar incidents, AI usage for this kind of work, MITRE ATLAS attack chain and
// vendor-disclosed similar cases. All are context only: none of them feeds the risk score or the AI summary.
import { useMemo, useState, type CSSProperties } from "react";
import { Link } from "react-router";
import { useLabsFile } from "../../api/queries";
import type { AssessmentResult, AtlasTechniqueRef, VendorMetric } from "../../api/schemas";
import { ExternalLink } from "../../components";
import { t } from "../../i18n";
import { date, pct } from "../../lib/risk";
import { DotScale, Ring, SplitBar, useSeen } from "../labs/Gauges";
import { KindGlyph } from "../labs/KindGlyph";
import { KIND_GLYPH } from "../labs/glyphs";
import { isVendor, vendorName, vendorVar } from "../labs/vendors";
import { atlasChain, type ChainStep } from "./atlasChain";
import { causalLabel } from "./incident";
import { causalBars, causalColor, causalVerdict, formatMetric, metricsByVendor, ringArcs, vendorVisuals, type VendorMetricGroup } from "./results";
import "../labs/labs.css";
import "./extras.css";

/** Color of a vendor (its series color; muted for unknown vendors). */
const vendorColor = (v: string): string => (isVendor(v) ? vendorVar(v) : "var(--c-text-muted)");

/** Percent with at most one decimal (two below 1%, so tiny shares do not read as 0). */
const pctText = (x: number): string => `${x < 1 ? Math.round(x * 100) / 100 : Math.round(x * 10) / 10}%`;

/** Vendor name (with color dot when it is one of the five vendors). */
function Vendor({ v }: { v: string }) {
  if (!isVendor(v)) return <span>{v}</span>;
  return (
    <span className="labs-vendor">
      <span className="labs-dot" style={{ ["--dot" as string]: vendorVar(v) }} aria-hidden="true" />
      {vendorName(v)}
    </span>
  );
}

/** "Causes of similar incidents": one card per dimension (who, on purpose, when) with a segmented ring, weighted by similarity. */
export function CausesSection({ a }: { a: AssessmentResult }) {
  const mix = a.causal_mix;
  const [ref, seen] = useSeen<HTMLDivElement>();
  if (!mix || !mix.labelled) return null;
  return (
    <section className="at-wrap at-sec" aria-labelledby="extras-causes-h">
      <h2 id="extras-causes-h" className="ts-heading">{t("extras.results.causes")}</h2>
      <p className="ts-body-sm at-muted">{t("extras.results.causesBody", { n: mix.labelled })}</p>
      <div ref={ref} className="extras-causes" data-seen={seen || undefined}>
        {causalBars(mix).map((bar) => (
          <CauseCard key={bar.dim} dim={bar.dim} parts={bar.parts} />
        ))}
      </div>
    </section>
  );
}

const CAUSE_RING = 88;
const CAUSE_STROKE = 9;

/** One causal dimension: segmented ring with the top share, a part list with proportion bars, and a verdict line. */
function CauseCard({ dim, parts }: { dim: "entity" | "intent" | "timing"; parts: { value: string; share: number }[] }) {
  const title = t(`extras.causal.${dim}`);
  const verdict = causalVerdict(dim, parts);
  const c = CAUSE_RING / 2;
  const r = c - CAUSE_STROKE / 2;
  const circ = 2 * Math.PI * r;
  const top = parts[0];
  return (
    <div className="extras-cause">
      <span className="ts-label">{title}</span>
      <div className="extras-cause-body">
        <span className="extras-cause-ring">
          <svg role="img" aria-label={`${title}: ${parts.map((p) => `${causalLabel(p.value)} ${pct(p.share)}%`).join(", ")}`} width={CAUSE_RING} height={CAUSE_RING} viewBox={`0 0 ${CAUSE_RING} ${CAUSE_RING}`}>
            <circle cx={c} cy={c} r={r} className="extras-cause-track" strokeWidth={CAUSE_STROKE} />
            <g transform={`rotate(-90 ${c} ${c})`}>
              {ringArcs(parts, 0.015).map((arc) => (
                <circle
                  key={arc.value}
                  cx={c}
                  cy={c}
                  r={r}
                  className="extras-cause-arc"
                  strokeWidth={CAUSE_STROKE}
                  strokeDasharray={`${arc.length * circ} ${circ}`}
                  transform={`rotate(${arc.start * 360} ${c} ${c})`}
                  style={{ ["--seg" as string]: causalColor(dim, arc.value), ["--len" as string]: arc.length * circ, ["--at" as string]: arc.start }}
                />
              ))}
            </g>
          </svg>
          {top && (
            <b className="extras-cause-top tabular" aria-hidden="true">
              {pct(top.share)}%
            </b>
          )}
        </span>
        <ul className="extras-cause-list">
          {parts.map((p, i) => (
            <li key={p.value} className="extras-cause-part" data-top={i === 0 || undefined}>
              <span className="labs-dot" style={{ ["--dot" as string]: causalColor(dim, p.value) }} aria-hidden="true" />
              <span className="extras-cause-name">{causalLabel(p.value)}</span>
              <span className="extras-cause-pct tabular">{pct(p.share)}%</span>
              <span className="extras-cause-bar" aria-hidden="true">
                <span style={{ width: `${p.share * 100}%`, ["--seg" as string]: causalColor(dim, p.value) }} />
              </span>
            </li>
          ))}
        </ul>
      </div>
      {verdict && <p className="extras-cause-verdict ts-body-sm">{verdict}</p>}
    </div>
  );
}

/** One vendor dataset row: share of use, then the mini visuals its metrics allow (never on a shared scale). */
function VendorRow({ g }: { g: VendorMetricGroup }) {
  const vis = vendorVisuals(g.items);
  const color = vendorColor(g.vendor);
  const shown = new Set([vis.share?.metric, vis.dots?.metric, ...(vis.arcs ?? []).map((x) => x.metric), ...(vis.split ? ["automation_pct", "augmentation_pct"] : [])]);
  const rest = g.items.filter((m: VendorMetric) => !shown.has(m.metric));
  return (
    <li className="extras-vrow">
      <span className="extras-vname ts-caption">
        <Vendor v={g.vendor} /> <span className="ts-muted">{g.label}</span>
      </span>
      <span className="extras-vshare">
        {vis.share && (
          <>
            <b className="tabular">{pctText(vis.share.pct)}</b>
            <span className="ts-caption ts-muted">{t(`extras.metric.name.${vis.share.metric}`)}</span>
          </>
        )}
      </span>
      <span className="extras-vvis">
        {vis.split && (
          <span className="extras-vsplit">
            <SplitBar
              label={t("extras.usage.splitLabel", { a: pctText(vis.split.automation), b: pctText(vis.split.augmentation) })}
              parts={[
                { value: vis.split.automation, color, label: `${t("extras.metric.name.automation_pct")} ${pctText(vis.split.automation)}` },
                { value: vis.split.augmentation, color: `color-mix(in oklab, ${color} 35%, var(--c-surface-2))`, label: `${t("extras.metric.name.augmentation_pct")} ${pctText(vis.split.augmentation)}` },
              ]}
            />
            <span className="ts-caption ts-muted tabular">
              {t("extras.usage.split", { a: pctText(vis.split.automation), b: pctText(vis.split.augmentation) })}
            </span>
          </span>
        )}
        {vis.arcs?.map((arc) => (
          <span key={arc.metric} className="extras-varc">
            <Ring value={arc.value} color={color} size={40} stroke={4} label={`${t(`extras.metric.name.${arc.metric}`)} ${pctText(arc.value * 100)}`}>
              <span className="extras-varc-v tabular">{Math.round(arc.value * 100)}</span>
            </Ring>
            <span className="ts-caption ts-muted">{t(`extras.metric.name.${arc.metric}`)}</span>
          </span>
        ))}
        {vis.dots && (
          <span className="extras-vdots">
            <DotScale value={vis.dots.value} color={color} label={t("extras.usage.autonomy", { v: Math.round(vis.dots.value * 10) / 10 })} />
            <span className="ts-caption ts-muted tabular">{t("extras.usage.autonomy", { v: Math.round(vis.dots.value * 10) / 10 })}</span>
          </span>
        )}
        {rest.length > 0 && <span className="ts-caption ts-muted">{rest.map(formatMetric).join(" · ")}</span>}
      </span>
    </li>
  );
}

/** "AI usage for this kind of work": one card per matched work activity, one row per vendor dataset. */
function UsageBlock({ usage }: { usage: NonNullable<AssessmentResult["usage_context"]> }) {
  return (
    <section className="extras-block" aria-labelledby="extras-usage-h">
      <h2 id="extras-usage-h" className="ts-heading">{t("extras.results.usage")}</h2>
      <p className="ts-body-sm at-muted">{t("extras.results.usageBody")}</p>
      <div className="extras-grid">
        {usage.activities.map((act) => (
          <article key={act.match.iwa_code} className="extras-card panel panel-pad">
            <div className="extras-act-head">
              <span className="ts-body-sm">{act.match.title}</span>
              <span className="ts-caption ts-muted">{act.match.gwa_title} · {t("extras.results.vendorMatch", { pct: pct(act.match.score) })}</span>
            </div>
            <ul className="extras-vrows">
              {metricsByVendor(act.metrics ?? []).map((g) => (
                <VendorRow key={`${g.vendor}-${g.dataset}`} g={g} />
              ))}
            </ul>
          </article>
        ))}
      </div>
      {usage.occupations?.length ? (
        <p className="ts-caption">
          {t("extras.results.occupations")}: {usage.occupations.map((o) => o.title ?? o.soc_code).join(", ")}
        </p>
      ) : null}
      <Link className="ts-body-sm" to="/labs/usage">{t("extras.results.usageMore")}</Link>
    </section>
  );
}

/** Horizontal attack chain of the 16 ATLAS tactics; matched tactics glow, sized by their technique count. Click pins, hover/focus previews. */
function AtlasChainView(props: {
  steps: ChainStep[];
  active: string | null;
  pinned: string | null;
  onPreview: (id: string | null) => void;
  onPin: (id: string | null) => void;
}) {
  const { steps, active, pinned, onPreview, onPin } = props;
  const max = Math.max(1, ...steps.map((s) => s.count));
  return (
    <ol className="extras-chain">
      {steps.map((s, i) => (
        <li key={s.id} className="extras-chain-step" data-on={s.count > 0 || undefined} data-active={active === s.id || undefined}>
          <button
            type="button"
            className="extras-chain-node"
            disabled={!s.count}
            aria-pressed={s.count ? pinned === s.id : undefined}
            onClick={() => onPin(pinned === s.id ? null : s.id)}
            aria-label={t("extras.atlas.node", { n: i + 1, name: s.name, count: s.count })}
            style={{ ["--w" as string]: s.count / max } as CSSProperties}
            onMouseEnter={() => s.count && onPreview(s.id)}
            onMouseLeave={() => onPreview(null)}
            onFocus={() => s.count && onPreview(s.id)}
            onBlur={() => onPreview(null)}
          >
            <span className="extras-chain-dot" aria-hidden="true">{s.count > 0 ? s.count : ""}</span>
          </button>
          <span className="extras-chain-name" aria-hidden="true">{s.name}</span>
        </li>
      ))}
    </ol>
  );
}

/** MITRE ATLAS block: attack chain on a dark strip, then the matched techniques with tactic and mitigation tags. */
function AtlasBlock({ atlas }: { atlas: AtlasTechniqueRef[] }) {
  const file = useLabsFile("atlas-tactics");
  const chain = useMemo(() => atlasChain(file.data?.data.tactics ?? [], atlas), [file.data, atlas]);
  const [preview, setPreview] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  // A pin from an earlier result is ignored when its tactic has no techniques now.
  const pin = chain.steps.some((x) => x.id === pinned && x.count > 0) ? pinned : null;
  const active = preview ?? pin;
  const hl = new Set(chain.steps.find((s) => s.id === active)?.techniques ?? []);
  const matched = chain.steps.filter((s) => s.count).length;
  return (
    <section className="extras-block" aria-labelledby="extras-atlas-h">
      <h2 id="extras-atlas-h" className="ts-heading">{t("extras.results.atlas")}</h2>
      <p className="ts-body-sm at-muted">{t("extras.results.atlasBody")}</p>
      <div className="extras-atlas fx-stage">
        {chain.steps.length > 0 && (
          <div className="extras-atlas-chain" role="group"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setPinned(null);
                setPreview(null);
              }
            }} aria-label={t("extras.atlas.chainLabel", { n: matched, total: chain.steps.length })}>
            <p className="ts-caption extras-atlas-cap">{t("extras.atlas.chain", { n: matched, total: chain.steps.length, release: file.data?.data.release ?? "" })}</p>
            <AtlasChainView steps={chain.steps} active={active} pinned={pin} onPreview={setPreview} onPin={setPinned} />
          </div>
        )}
        <ul className="extras-tech" data-dim={active ? true : undefined}>
          {atlas.map((tech) => (
            <li key={tech.atlas_id} className="extras-tech-row" data-hl={hl.has(tech.atlas_id) || undefined}>
              <span className="extras-tech-title">
                <span className="extras-tech-id tabular">{tech.atlas_id}</span>
                <ExternalLink href={`https://atlas.mitre.org/techniques/${tech.atlas_id}`}>{tech.name}</ExternalLink>
              </span>
              <span className="extras-tags">
                {(tech.tactics ?? []).map((x) => (
                  <span key={x} className="extras-tag extras-tag-tactic">{x}</span>
                ))}
                {(tech.mitigations ?? []).map((m) => (
                  <span key={m.atlas_id} className="extras-tag" title={t("extras.results.atlasMitigations")}>
                    <span className="extras-tag-k">{t("extras.atlas.fix")}</span> {m.name}
                  </span>
                ))}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/** "Vendor-disclosed similar cases": one card per case with a match ring in the vendor color. */
function VendorBlock({ cases }: { cases: NonNullable<AssessmentResult["vendor_disclosures"]> }) {
  return (
    <section className="extras-block" aria-labelledby="extras-vendor-h">
      <h2 id="extras-vendor-h" className="ts-heading">{t("extras.results.vendor")}</h2>
      <p className="ts-body-sm at-muted">{t("extras.results.vendorBody")}</p>
      <ul className="extras-grid extras-cases">
        {cases.map(({ disclosure: d, score }) => {
          const color = vendorColor(d.vendor);
          return (
            <li key={d.disclosure_id} className="extras-case panel panel-pad">
              <Ring value={score} color={color} size={56} stroke={5} label={t("extras.results.vendorMatch", { pct: pct(score) })}>
                <span className="extras-case-pct tabular">{pct(score)}<small>%</small></span>
              </Ring>
              <span className="extras-case-body">
                <span className="extras-case-title ts-body-sm">
                  <KindGlyph kind={d.kind} color={color} className="extras-glyph" />
                  {d.title}
                </span>
                <span className="ts-caption ts-muted extras-case-meta">
                  {d.kind in KIND_GLYPH ? `${t(`disc.kind.${d.kind}`)} · ` : ""}<Vendor v={d.vendor} /> · {date(d.published_date)}
                </span>
                <span className="labs-self extras-case-self">{t("labs.selfReported")}</span>
                <span className="ts-caption">
                  <ExternalLink href={d.case_url ?? d.report_url}>{`${d.report_title} (${d.page_ref})`}</ExternalLink>
                </span>
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** Usage, ATLAS and vendor-case blocks; renders nothing when the assessment carries none of them. */
export function ContextSections({ a }: { a: AssessmentResult }) {
  const usage = a.usage_context;
  const atlas = a.atlas_techniques ?? [];
  const cases = a.vendor_disclosures ?? [];
  if (!usage?.activities.length && !atlas.length && !cases.length) return null;
  return (
    <section className="at-wrap at-sec extras-blocks" aria-label={t("extras.results.context")}>
      {usage && usage.activities.length > 0 && <UsageBlock usage={usage} />}
      {atlas.length > 0 && <AtlasBlock atlas={atlas} />}
      {cases.length > 0 && <VendorBlock cases={cases} />}
    </section>
  );
}
