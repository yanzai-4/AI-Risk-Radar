// Chart helpers on Apache ECharts. Colors and fonts are read from the color and text libraries at render time,
// so a palette or style switch only needs a re-render. Directions pass style hints, never raw colors.
(function () {
  "use strict";
  const { t, domainIndex } = window.LabCore;
  const live = new Set();

  /** Read a CSS custom property from the app root. */
  function cssVar(root, name) {
    return getComputedStyle(root).getPropertyValue(name).trim();
  }

  /** Collect the theme (colors, fonts) for charts from the current app root. */
  function theme(root) {
    const v = (n) => cssVar(root, n);
    return {
      text: v("--c-text"), muted: v("--c-text-muted"), grid: v("--c-grid"), border: v("--c-border"), surface: v("--c-surface"),
      surface2: v("--c-surface-2"), accent: v("--c-accent"), critical: v("--c-critical"), inverse: v("--c-surface-inverse"), inverseText: v("--c-text-inverse"),
      series: [1, 2, 3, 4, 5, 6, 7].map((i) => v(`--c-series-${i}`)),
      font: getComputedStyle(root).fontFamily, mono: v("--f-mono"),
    };
  }

  /** Mix a hex color with transparency (for model-guessed labels). */
  function alpha(hex, a) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex);
    if (!m) return hex;
    const n = parseInt(m[1], 16);
    return `rgba(${n >> 16}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  }

  /** Base option shared by every chart: fonts, tooltip and axis styling from tokens. */
  function base(th) {
    return {
      animationDuration: 500, animationEasing: "cubicOut", animationDurationUpdate: 300,
      textStyle: { fontFamily: th.font, color: th.muted, fontSize: 11 },
      tooltip: {
        trigger: "axis", confine: true, backgroundColor: th.inverse, borderWidth: 0, padding: [6, 8],
        textStyle: { color: th.inverseText, fontFamily: th.font, fontSize: 12 }, axisPointer: { type: "shadow", shadowStyle: { color: alpha(th.text.length === 7 ? th.text : "#000000", 0.06) } },
      },
      grid: { left: 8, right: 12, top: 16, bottom: 8, containLabel: true },
    };
  }

  const axis = (th, extra = {}) => ({
    axisLine: { lineStyle: { color: th.border } }, axisTick: { show: false },
    axisLabel: { color: th.muted, fontSize: 11, fontFamily: th.font }, splitLine: { lineStyle: { color: th.grid } }, ...extra,
  });

  /** Aggregate trend rows into per-year counts per domain, split by label source. */
  function yearMatrix(trend, fromYear) {
    const years = [...new Set(trend.rows.map((r) => Number(r.period)))].filter((y) => y >= fromYear).sort((a, b) => a - b);
    const human = Array.from({ length: 8 }, () => years.map(() => 0));
    const model = Array.from({ length: 8 }, () => years.map(() => 0));
    for (const r of trend.rows) {
      const y = years.indexOf(Number(r.period));
      if (y < 0) continue;
      const d = domainIndex(r.risk_domain);
      (r.label_source === "model" ? model : human)[d][y] += r.count;
    }
    return { years, human, model };
  }

  const builders = {
    /** Incidents per year, stacked by domain; the partial last year is hatched. */
    perYear(data, th, o) {
      const { years, human, model } = yearMatrix(data.trend, o.fromYear ?? 2012);
      const partialIndex = years.indexOf(Number((data.trend.partial_period_end || "").slice(0, 4)));
      const kind = o.kind || "bar";
      const series = [];
      for (let d = 1; d <= 7; d++) {
        const color = th.series[d - 1];
        const common = { name: t(`domain.${d}.short`), stack: "all", emphasis: { focus: "series" }, blur: { itemStyle: { opacity: 0.15 }, lineStyle: { opacity: 0.15 }, areaStyle: { opacity: 0.05 } } };
        if (kind === "bar") {
          series.push({ ...common, type: "bar", barMaxWidth: 22, itemStyle: { color }, data: human[d].map((v, k) => ({ value: v, itemStyle: k === partialIndex ? { decal: { symbol: "rect", dashArrayX: [1, 0], dashArrayY: [2, 4], rotation: -0.785, color: alpha("#ffffff", 0.45) } } : {} })) });
          if (o.predicted !== false) series.push({ ...common, name: `${t(`domain.${d}.short`)} (model)`, type: "bar", barMaxWidth: 22, itemStyle: { color: alpha(color, 0.38) }, data: model[d] });
        } else {
          const total = human[d].map((v, k) => v + (o.predicted === false ? 0 : model[d][k]));
          series.push({ ...common, type: "line", smooth: kind === "smooth", symbol: kind === "stations" ? "circle" : "none", symbolSize: kind === "stations" ? 7 : 0, showSymbol: kind === "stations",
            itemStyle: { color, borderColor: th.surface, borderWidth: 2 }, lineStyle: { width: kind === "stations" ? 4 : 2, color }, stack: kind === "stations" ? undefined : "all",
            areaStyle: kind === "area" ? { color: alpha(color, 0.55) } : undefined, data: total });
        }
      }
      return {
        ...base(th), legend: o.legend ? { data: [1, 2, 3, 4, 5, 6, 7].map((d) => t(`domain.${d}.short`)), bottom: 0, icon: "circle", itemWidth: 8, itemHeight: 8, textStyle: { color: th.muted, fontSize: 11 } } : { show: false },
        grid: { left: 8, right: 12, top: 16, bottom: o.legend ? 36 : 8, containLabel: true },
        xAxis: { type: "category", data: years.map(String), ...axis(th, { splitLine: { show: false } }) },
        yAxis: { type: "value", ...axis(th, { axisLine: { show: false } }) },
        series,
      };
    },

    /** Incidents by risk type (people-labeled), sorted descending as horizontal bars. */
    byRisk(data, th, o) {
      const rows = [...data.distribution.rows].sort((a, b) => a.count - b.count);
      return {
        ...base(th), tooltip: { ...base(th).tooltip, trigger: "item", formatter: (p) => `${p.name}: ${p.value}` },
        xAxis: { type: "value", ...axis(th, { axisLine: { show: false } }) },
        yAxis: { type: "category", data: rows.map((r) => t(`domain.${domainIndex(r.label)}.short`)), ...axis(th, { splitLine: { show: false }, axisLabel: { color: th.text, fontSize: 12, fontFamily: th.font } }) },
        series: [{ type: "bar", barMaxWidth: o.barWidth || 16, emphasis: { focus: "self" }, label: { show: true, position: "right", color: th.muted, fontSize: 11, fontFamily: th.font },
          itemStyle: { borderRadius: o.radius ?? [0, 3, 3, 0] }, data: rows.map((r) => ({ value: r.count, itemStyle: { color: th.series[domainIndex(r.label) - 1] } })) }],
      };
    },

    /** Top organizations by incident count for one role. */
    topOrgs(data, th, o) {
      const table = o.role === "deployer" ? data.topDeployers : data.topDevelopers;
      const rows = [...table.rows].slice(0, o.n || 8).reverse();
      return {
        ...base(th), tooltip: { ...base(th).tooltip, trigger: "item", formatter: (p) => `${p.name}: ${p.value}` },
        xAxis: { type: "value", ...axis(th, { axisLine: { show: false } }) },
        yAxis: { type: "category", data: rows.map((r) => r.display_name), ...axis(th, { splitLine: { show: false }, axisLabel: { color: th.text, fontSize: 12, width: 150, overflow: "truncate", fontFamily: th.font } }) },
        series: [{ type: "bar", barMaxWidth: o.barWidth || 14, label: { show: true, position: "right", color: th.muted, fontSize: 11 }, itemStyle: { color: o.color || th.accent, borderRadius: o.radius ?? [0, 3, 3, 0] }, data: rows.map((r) => r.incidents) }],
      };
    },

    /** Label coverage per year: people, model, none as a 100% stacked bar. */
    coverage(data, th, o) {
      const rows = data.coverage.rows.filter((r) => r.year >= (o.fromYear ?? 2012));
      const share = (k) => rows.map((r) => Math.round((r[k] / r.total) * 1000) / 10);
      const s = (name, key, color) => ({ name, type: "bar", stack: "c", barMaxWidth: 22, itemStyle: { color }, data: share(key) });
      return {
        ...base(th), tooltip: { ...base(th).tooltip, valueFormatter: (v) => `${v}%` },
        legend: { bottom: 0, icon: "rect", itemWidth: 10, itemHeight: 10, textStyle: { color: th.muted, fontSize: 11 } },
        grid: { left: 8, right: 12, top: 16, bottom: 36, containLabel: true },
        xAxis: { type: "category", data: rows.map((r) => String(r.year)), ...axis(th, { splitLine: { show: false } }) },
        yAxis: { type: "value", max: 100, ...axis(th, { axisLine: { show: false }, axisLabel: { color: th.muted, fontSize: 11, formatter: "{value}%" } }) },
        series: [s(t("trends.coverage.human"), "human_labeled", th.accent), s(t("trends.coverage.model"), "model_labeled", alpha(th.accent, 0.4)), s(t("trends.coverage.none"), "unlabeled", th.surface2)],
      };
    },

    /** Tiny line of total incidents per year (recent history next to a headline number). */
    spark(data, th, o) {
      const { years, human, model } = yearMatrix(data.trend, o.fromYear ?? 2016);
      const totals = years.map((_, k) => human.reduce((s, row) => s + row[k], 0) + model.reduce((s, row) => s + row[k], 0));
      return {
        animation: false, grid: { left: 0, right: 0, top: 2, bottom: 2 }, xAxis: { type: "category", show: false, data: years }, yAxis: { type: "value", show: false },
        series: [{ type: "line", data: totals, symbol: "none", lineStyle: { width: 1.5, color: o.color || th.accent }, areaStyle: { color: alpha(o.color || th.accent, 0.12) } }],
      };
    },
  };

  /** Render a chart into an element; returns the ECharts instance. Options in `o.patch` are merged last. */
  function render(el, kind, o = {}) {
    if (!el || !window.echarts) return null;
    const root = el.closest(".app") || document.documentElement;
    const th = theme(root);
    const chart = window.echarts.init(el, null, { renderer: "svg" });
    const option = builders[kind](window.DEMO_DATA, th, o);
    chart.setOption(o.patch ? window.echarts.util.merge(option, o.patch(th), true) : option);
    live.add(chart);
    return chart;
  }

  /** Dispose every live chart (called before each re-render). */
  function disposeAll() {
    for (const c of live) c.dispose();
    live.clear();
  }

  /** Highlight one domain series in every live chart and dim the rest (focus plus context). */
  function focusDomain(name) {
    for (const c of live) {
      c.dispatchAction({ type: "downplay" });
      if (name) c.dispatchAction({ type: "highlight", seriesName: name });
    }
  }

  window.addEventListener("resize", () => live.forEach((c) => c.resize()));
  window.LabCharts = { render, disposeAll, focusDomain, theme, alpha, yearMatrix };
})();
