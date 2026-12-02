// Effect "ticker": a live feed strip of the newest incidents (DEMO_DATA.latest), one line, seamless horizontal loop.
// Pauses on hover/focus; click or Enter opens an incident. Reduced motion: a static list that scrolls by hand.
// opts: { items, onStage (true = dark stage colors, false = light surface), speed (px/s), onPick(id) }.
(function () {
  "use strict";
  Object.assign(window.STRINGS["en-US"], {
    "fx.ticker.aria": "Newest incidents: {n} reports, latest #{id}.",
    "fx.ticker.open": "Open incident #{id}",
  });

  window.LabFx.register("ticker", {
    mount(el, opts, kit) {
      const C = window.LabCore;
      const reduced = kit.reduced();
      let o = { items: window.DEMO_DATA.latest, onStage: true, speed: 42, ...opts };
      const view = document.createElement("div");
      view.style.cssText = `position:relative;z-index:1;overflow:${reduced ? "auto hidden" : "hidden"};white-space:nowrap;height:100%;display:flex;align-items:center;padding:0 44px 0 16px;box-sizing:border-box;-webkit-mask-image:linear-gradient(90deg,transparent,#000 3%,#000 92%,transparent 97%);mask-image:linear-gradient(90deg,transparent,#000 3%,#000 92%,transparent 97%);`;
      const track = document.createElement("div");
      track.style.cssText = "display:inline-flex;align-items:center;will-change:transform";
      view.appendChild(track);
      el.appendChild(view);
      let pal, w = 0, x = 0, hold = false;

      function readColors() {
        const s = o.onStage;
        pal = {
          text: kit.color(s ? "--c-stage-text" : "--c-text"), muted: kit.color(s ? "--c-stage-muted" : "--c-text-muted"),
          line: kit.color(s ? "--c-stage-line" : "--c-border"), glow: kit.color(s ? "--c-glow" : "--c-accent"),
          dom: (i) => kit.color(i ? `--c-${s ? "stage-" : ""}series-${i}` : s ? "--c-stage-unlabeled" : "--c-text-muted"),
        };
      }

      function item(inc, copy) {
        const d = C.domainIndex(inc.risk?.domain);
        const b = document.createElement("button");
        b.type = "button";
        b.dataset.id = inc.incident_id;
        if (copy) { b.tabIndex = -1; b.setAttribute("aria-hidden", "true"); }
        else b.setAttribute("aria-label", `${C.t("fx.ticker.open", { id: inc.incident_id })}: ${inc.title}`);
        b.style.cssText = `all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;gap:8px;padding:6px 0;margin-right:20px;font:${kit.font(13, 500)};color:${pal.text};border-radius:4px;`;
        b.innerHTML = `<span style="width:7px;height:7px;border-radius:50%;flex:none;background:${pal.dom(d)};box-shadow:0 0 0 3px ${kit.color(d ? `--c-${o.onStage ? "stage-" : ""}series-${d}` : "--c-stage-unlabeled", 0.18)}"></span><span style="font-family:${getComputedStyle(el).getPropertyValue("--f-mono").trim() || "monospace"};font-size:12px;color:${pal.glow};font-variant-numeric:tabular-nums">#${inc.incident_id}</span><span>${C.esc(inc.title)}</span><span style="color:${pal.muted};font-size:12px;font-variant-numeric:tabular-nums">${C.esc(C.date(inc.incident_date))}</span><span aria-hidden="true" style="width:3px;height:3px;border-radius:50%;flex:none;margin-left:12px;background:${pal.muted}"></span>`;
        return b;
      }

      function build() {
        readColors();
        track.textContent = "";
        for (const inc of o.items) track.appendChild(item(inc, false));
        if (!reduced) for (const inc of o.items) track.appendChild(item(inc, true));
        w = reduced ? 0 : track.scrollWidth / 2;
        const first = o.items[0];
        el.setAttribute("aria-label", C.t("fx.ticker.aria", { n: o.items.length, id: first?.incident_id ?? "" }));
      }

      const draw = (t, dt) => {
        if (hold || !w) return;
        x = (x + dt * o.speed) % w;
        track.style.transform = `translate3d(${-x}px,0,0)`;
      };

      const onClick = (e) => { const b = e.target.closest("button[data-id]"); if (b && track.contains(b)) o.onPick?.(Number(b.dataset.id)); };
      const onEnter = () => (hold = true);
      const onLeave = () => { hold = view.contains(document.activeElement); };
      const onFocus = (e) => {
        hold = true;
        const b = e.target.closest("button[data-id]");
        if (!b) return;
        b.style.outline = `2px solid ${pal.glow}`;
        b.style.outlineOffset = "2px";
        if (!reduced) {
          // Bring the focused item into view inside the loop.
          const left = b.offsetLeft - x;
          if (left < 0 || left + b.offsetWidth > view.clientWidth) { x = Math.max(0, b.offsetLeft - 24) % w; track.style.transform = `translate3d(${-x}px,0,0)`; }
        }
      };
      const onBlur = (e) => { const b = e.target.closest("button[data-id]"); if (b) b.style.outline = ""; hold = view.matches(":hover") || view.contains(e.relatedTarget); };
      view.addEventListener("click", onClick);
      view.addEventListener("pointerenter", onEnter);
      view.addEventListener("pointerleave", onLeave);
      view.addEventListener("focusin", onFocus);
      view.addEventListener("focusout", onBlur);

      build();
      const L = kit.loop(draw);
      const btn = kit.pauseButton(L);
      btn.style.top = "50%";
      btn.style.bottom = "auto";
      btn.style.transform = "translateY(-50%)";
      btn.style.right = "6px";
      if (!o.onStage) el.classList.add("fx-on-light");

      return {
        update(next = {}) {
          o = { ...o, ...next };
          build();
        },
        pause: () => L.pause(),
        resume: () => L.resume(),
        destroy() {
          L.stop();
          view.removeEventListener("click", onClick);
          view.removeEventListener("pointerenter", onEnter);
          view.removeEventListener("pointerleave", onLeave);
          view.removeEventListener("focusin", onFocus);
          view.removeEventListener("focusout", onBlur);
          view.remove(); btn.remove(); el.classList.remove("fx-on-light");
          el.removeAttribute("aria-label");
        },
      };
    },
  });
})();
