// Effect "graph": the knowledge graph around a check. ECharts force layout (vendor/echarts.min.js, canvas renderer):
// "Your system" in the center, linked to its 8 closest incidents (size = match score); their Neo4j neighbours from
// DEMO_DATA.related; organizations and subdomains parsed from the link reasons as hub nodes. A canvas overlay sends
// light pulses along the edges (data flowing from your system outward). opts: { assessment, related, onPick(id) }.
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "fx.graph.you": "Your system",
    "fx.graph.aria": "Knowledge graph: your system links to {n} similar incidents, {r} related incidents, {o} organizations and {s} subdomains. Closest: {top}.",
    "fx.graph.match": "Match {pct}%",
    "fx.graph.related": "Related incident",
    "fx.graph.deployer": "Deployer",
    "fx.graph.developer": "Developer",
    "fx.graph.harmed": "Harmed party",
    "fx.graph.org": "Organization",
    "fx.graph.subdomain": "Subdomain",
    "fx.graph.links": "{n} links",
  });

  const ACRONYM = new Set(["ai", "llm", "us", "uk", "eu", "ice", "nyc", "nhs"]);
  const titleCase = (slug) => slug.split("-").filter(Boolean).map((w) => (ACRONYM.has(w) ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1))).join(" ");

  window.LabFx.register("graph", {
    mount(el, opts, kit) {
      const C = window.LabCore;
      const reduced = kit.reduced();
      let o = { assessment: window.DEMO_DATA.assessments[0], related: window.DEMO_DATA.related, ...opts };
      const host = document.createElement("div");
      host.style.cssText = "position:absolute;inset:0;z-index:1";
      el.appendChild(host);
      const box = kit.canvas();
      box.canvas.style.zIndex = "2";
      box.canvas.style.pointerEvents = "none";
      const tip = document.createElement("div");
      tip.className = "fx-tip";
      el.appendChild(tip);
      el.tabIndex = 0;
      const chart = window.echarts.init(host, null, { renderer: "canvas", devicePixelRatio: Math.min(window.devicePixelRatio || 1, 2) });

      const domOf = {};
      for (const r of window.INCIDENT_MAP?.rows || []) domOf[r[0]] = r[3];
      let pal, model, focus = -1;

      function readColors() {
        pal = {
          text: kit.color("--c-stage-text"), muted: kit.color("--c-stage-muted"), line: kit.color("--c-stage-text", 0.12),
          glow: kit.color("--c-glow"), stage: kit.color("--c-stage"), stage2: kit.color("--c-stage-2"),
          dom: [kit.color("--c-stage-unlabeled")].concat([1, 2, 3, 4, 5, 6, 7].map((i) => kit.color(`--c-stage-series-${i}`))),
          domA: (i, a) => (i ? kit.color(`--c-stage-series-${i}`, a) : kit.color("--c-stage-unlabeled", a)),
        };
        const mono = getComputedStyle(el).getPropertyValue("--f-mono").trim() || "monospace";
        pal.mono = mono;
        pal.ui = getComputedStyle(el).fontFamily;
      }

      function buildModel() {
        const nodes = [], links = [], idx = new Map(), seen = new Set();
        const add = (n) => { if (idx.has(n.id)) return idx.get(n.id); idx.set(n.id, nodes.length); nodes.push(n); return nodes.length - 1; };
        const link = (a, b, kind) => {
          const k = a < b ? `${a}|${b}` : `${b}|${a}`;
          if (a === b || seen.has(k)) return;
          seen.add(k);
          links.push({ source: a, target: b, kind });
        };
        const sims = C.similar(o.assessment);
        const you = add({ id: "you", kind: "you", name: C.t("fx.graph.you") });
        const counts = { r: 0, o: 0, s: 0 };
        sims.forEach((s) => {
          const m = add({ id: `i${s.incident_id}`, kind: "match", incident: s.incident_id, title: s.title, score: s.score, dom: s.i });
          link(you, m, "you");
        });
        sims.forEach((s) => {
          const m = idx.get(`i${s.incident_id}`);
          for (const r of o.related[s.incident_id] || []) {
            let ri = idx.get(`i${r.incident_id}`);
            if (ri == null) { ri = add({ id: `i${r.incident_id}`, kind: "related", incident: r.incident_id, title: r.title, dom: domOf[r.incident_id] || 0 }); counts.r++; }
            let hub = false;
            for (const reason of r.reasons) {
              const at = reason.indexOf(":");
              const type = reason.slice(0, at), val = reason.slice(at + 1);
              let h;
              if (type === "subdomain") {
                if (!idx.has(`s${val}`)) counts.s++;
                h = add({ id: `s${val}`, kind: "sub", name: val, dom: C.domainIndex(val) });
              } else {
                if (!idx.has(`o${val}`)) counts.o++;
                h = add({ id: `o${val}`, kind: "org", name: titleCase(val), role: type });
              }
              link(m, h, "hub");
              link(ri, h, "hub");
              hub = true;
            }
            if (!hub) link(m, ri, "rel");
          }
        });
        const deg = new Array(nodes.length).fill(0);
        for (const l of links) { deg[l.source]++; deg[l.target]++; }
        nodes.forEach((n, i) => (n.deg = deg[i]));
        model = { nodes, links, sims, counts };
        const top = sims.slice(0, 3).map((s) => `#${s.incident_id}`).join(", ");
        el.setAttribute("aria-label", C.t("fx.graph.aria", { n: sims.length, r: counts.r, o: counts.o, s: counts.s, top }));
      }

      function option() {
        const maxS = Math.max(...model.sims.map((s) => s.score)), minS = Math.min(...model.sims.map((s) => s.score));
        const data = model.nodes.map((n) => {
          const base = { name: n.id, value: n.score || 0, label: { show: false } };
          if (n.kind === "you") return { ...base, x: box.width / 2, y: box.height / 2, fixed: true, symbolSize: 26, itemStyle: { color: pal.glow, borderColor: pal.stage, borderWidth: 4, shadowBlur: 24, shadowColor: pal.glow }, label: { show: true, position: "bottom", color: pal.text, fontFamily: pal.ui, fontSize: 12, fontWeight: 600, formatter: n.name, distance: 8 } };
          if (n.kind === "match") {
            const k = maxS > minS ? (n.score - minS) / (maxS - minS) : 1;
            return { ...base, symbolSize: 12 + k * 14, itemStyle: { color: pal.dom[n.dom], borderColor: pal.stage, borderWidth: 2, shadowBlur: 14, shadowColor: pal.domA(n.dom, 0.7) }, label: { show: true, position: "right", color: pal.text, fontFamily: pal.mono, fontSize: 11, formatter: `#${n.incident}` } };
          }
          if (n.kind === "related") return { ...base, symbolSize: 6, itemStyle: { color: pal.domA(n.dom, 0.85), borderColor: pal.stage, borderWidth: 1 }, label: { show: false, position: "right", color: pal.muted, fontFamily: pal.mono, fontSize: 10, formatter: `#${n.incident}` } };
          if (n.kind === "org") return { ...base, symbol: "roundRect", symbolSize: [9, 9], itemStyle: { color: pal.stage2, borderColor: pal.muted, borderWidth: 1.2 }, label: { show: n.deg >= 4, position: "right", color: pal.muted, fontFamily: pal.ui, fontSize: 11, formatter: n.name, width: 150, overflow: "truncate" } };
          return { ...base, symbolSize: 9, itemStyle: { color: "rgba(0,0,0,0)", borderColor: pal.domA(n.dom, 0.9), borderWidth: 1.5 }, label: { show: false, position: "right", color: pal.muted, fontFamily: pal.ui, fontSize: 10, formatter: n.name } };
        });
        const links = model.links.map((l) => ({ source: l.source, target: l.target, lineStyle: { color: l.kind === "you" ? pal.domA(model.nodes[l.target].dom, 0.45) : pal.line, width: l.kind === "you" ? 1.4 : 0.8, curveness: l.kind === "you" ? 0 : 0.12 } }));
        return {
          animation: !reduced,
          animationDurationUpdate: reduced ? 0 : 600,
          series: [{
            type: "graph", layout: "force", roam: true, draggable: true, data, links,
            force: { repulsion: [110, 260], edgeLength: [40, 130], gravity: 0.06, friction: 0.12, layoutAnimation: !reduced },
            emphasis: { focus: "adjacency", label: { show: true }, lineStyle: { width: 1.6, opacity: 1 } },
            blur: { itemStyle: { opacity: 0.15 }, lineStyle: { opacity: 0.05 }, label: { opacity: 0.2 } },
            labelLayout: { hideOverlap: true },
            scaleLimit: { min: 0.4, max: 4 },
          }],
        };
      }

      function tipHtml(n) {
        if (n.kind === "you") return `<strong>${C.esc(n.name)}</strong><div>${C.esc(C.t("fx.graph.links", { n: n.deg }))}</div>`;
        if (n.kind === "match") return `<strong>#${n.incident}</strong> · ${C.esc(C.t("fx.graph.match", { pct: C.pct(n.score) }))}<div>${C.esc(n.title)}</div>`;
        if (n.kind === "related") return `<strong>#${n.incident}</strong> · ${C.esc(C.t("fx.graph.related"))}<div>${C.esc(n.title)}</div>`;
        if (n.kind === "org") return `<strong>${C.esc(n.name)}</strong><div>${C.esc(C.t(`fx.graph.${n.role}`))} · ${C.esc(C.t("fx.graph.links", { n: n.deg }))}</div>`;
        return `<strong>${C.esc(C.t("fx.graph.subdomain"))}</strong><div>${C.esc(n.name)}</div>`;
      }
      function showTip(i) {
        if (i < 0) { tip.removeAttribute("data-show"); return; }
        const p = pos(i);
        if (!p) return;
        tip.innerHTML = tipHtml(model.nodes[i]);
        tip.setAttribute("data-show", "");
        const tw = tip.offsetWidth, th = tip.offsetHeight;
        tip.style.left = `${Math.max(4, Math.min(box.width - tw - 4, p[0] - tw / 2))}px`;
        tip.style.top = `${p[1] - th - 16 < 4 ? p[1] + 16 : p[1] - th - 16}px`;
      }

      function pos(i) {
        const lay = chart.getModel()?.getSeriesByIndex(0)?.getData().getItemLayout(i);
        return lay ? chart.convertToPixel({ seriesIndex: 0 }, lay) : null;
      }

      // Overlay: pulses travel from your system to each match, and along hub edges, so the graph reads as live data.
      const rand = kit.rng(5);
      let pulses = [];
      function draw(t) {
        const { ctx } = box;
        ctx.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
        ctx.clearRect(0, 0, box.width, box.height);
        if (reduced || !model) return;
        if (pulses.length < 26 && rand() < 0.35) {
          const l = model.links[Math.floor(rand() * model.links.length)];
          const fromYou = l.kind === "you";
          pulses.push({ l, t0: t, dur: fromYou ? 1.1 : 1.6 + rand(), rev: !fromYou && rand() < 0.5 });
        }
        ctx.globalCompositeOperation = "lighter";
        pulses = pulses.filter((p) => {
          const k = (t - p.t0) / p.dur;
          if (k >= 1) return false;
          const a = pos(p.l.source), b = pos(p.l.target);
          if (!a || !b) return true;
          const e = p.rev ? 1 - k : k;
          const col = p.l.kind === "you" ? pal.dom[model.nodes[p.l.target].dom] : pal.glow;
          for (let s = 0; s < 6; s++) {
            const q = Math.max(0, e - s * 0.025 * (p.rev ? -1 : 1));
            const x = a[0] + (b[0] - a[0]) * q, y = a[1] + (b[1] - a[1]) * q;
            ctx.globalAlpha = Math.sin(k * Math.PI) * (1 - s / 6) * (p.l.kind === "you" ? 1 : 0.7);
            ctx.fillStyle = col;
            ctx.beginPath();
            ctx.arc(x, y, s === 0 ? 2.4 : 1.6, 0, Math.PI * 2);
            ctx.fill();
          }
          return true;
        });
        ctx.globalCompositeOperation = "source-over";
        ctx.globalAlpha = 1;
      }

      const onOver = (e) => { if (e.dataType === "node") { showTip(e.dataIndex); host.style.cursor = model.nodes[e.dataIndex].incident ? "pointer" : "grab"; } };
      const onOut = () => { showTip(-1); host.style.cursor = ""; };
      const onClick = (e) => { const n = e.dataType === "node" && model.nodes[e.dataIndex]; if (n && n.incident) o.onPick?.(n.incident); };
      chart.on("mouseover", onOver);
      chart.on("mouseout", onOut);
      chart.on("click", onClick);

      const setFocus = (i) => {
        chart.dispatchAction({ type: "downplay", seriesIndex: 0 });
        focus = i;
        if (i >= 0) { chart.dispatchAction({ type: "highlight", seriesIndex: 0, dataIndex: i }); showTip(i); } else showTip(-1);
      };
      const onKey = (e) => {
        const n = model.sims.length;
        if (["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"].includes(e.key)) {
          e.preventDefault();
          const fwd = e.key === "ArrowRight" || e.key === "ArrowDown";
          // Focus walks the 8 matches (node indices 1..n).
          setFocus(focus < 1 ? (fwd ? 1 : n) : ((focus - 1 + (fwd ? 1 : n - 1)) % n) + 1);
        } else if ((e.key === "Enter" || e.key === " ") && focus > 0) {
          e.preventDefault();
          o.onPick?.(model.nodes[focus].incident);
        } else if (e.key === "Escape") setFocus(-1);
      };
      const onBlur = () => setFocus(-1);
      el.addEventListener("keydown", onKey);
      el.addEventListener("blur", onBlur);

      readColors();
      buildModel();
      chart.setOption(option());
      const L = kit.loop(draw);
      const btn = kit.pauseButton(L);
      const ro = new ResizeObserver(() => { chart.resize(); box.resize(); });
      ro.observe(el);

      return {
        update(next = {}) {
          o = { ...o, ...next };
          readColors();
          if (next.assessment || next.related) { buildModel(); pulses = []; }
          chart.setOption(option(), true);
        },
        pause: () => L.pause(),
        resume: () => L.resume(),
        destroy() {
          L.stop(); ro.disconnect();
          el.removeEventListener("keydown", onKey);
          el.removeEventListener("blur", onBlur);
          chart.dispose();
          host.remove(); box.canvas.remove(); tip.remove(); btn.remove();
          el.removeAttribute("aria-label");
        },
      };
    },
  });
})();
