// Sticky section rail for long labs pages: the results-page pipeline rail look, one node per section, current lit.
// Styles live with the page that uses it (features/usage/usage.css: .labs-rail).
import { useEffect, useRef, useState, type JSX } from "react";

/** Rail of in-page section links; the section in view lights up (IntersectionObserver) and a click scrolls to it. */
export function SectionRail({ sections, label }: { sections: readonly { id: string; label: string }[]; label: string }): JSX.Element {
  const [current, setCurrent] = useState<string | null>(null);
  useEffect(() => {
    const seen = new Map<string, boolean>();
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) seen.set(e.target.id, e.isIntersecting);
        const first = sections.find((s) => seen.get(s.id));
        if (first) setCurrent(first.id);
      },
      { rootMargin: "-140px 0px -55% 0px" },
    );
    for (const s of sections) {
      const el = document.getElementById(s.id);
      if (el) io.observe(el);
    }
    return () => io.disconnect();
  }, [sections]);
  const k = sections.findIndex((s) => s.id === current);
  const nav = useRef<HTMLElement | null>(null);
  // Narrow screens scroll the rail sideways: keep the lit node visible.
  useEffect(() => {
    const el = nav.current;
    const li = el?.querySelectorAll<HTMLElement>(".at-rnode")[k];
    if (el && li && el.scrollWidth > el.clientWidth) el.scrollTo({ left: Math.max(0, li.offsetLeft - 16) });
  }, [k]);
  /** Scroll to a section (instant under reduced motion) and light its node. */
  const jump = (id: string) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.scrollIntoView({ behavior: document.querySelector('[data-motion="reduced"]') || matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    setCurrent(id);
  };
  return (
    <nav ref={nav} className="at-rail labs-rail" aria-label={label}>
      <div className="at-rail-in labs-rail-in">
        <span className="at-track" aria-hidden="true">
          <span className="at-particles" />
        </span>
        <ol>
          {sections.map((s, j) => (
            <li key={s.id} className={`at-rnode${j < k ? " is-done" : ""}${j === k ? " is-current" : ""}`}>
              <button type="button" onClick={() => jump(s.id)} aria-current={j === k ? "location" : undefined}>
                <span className="at-rdot" aria-hidden="true" />
                <span className="at-rnum tabular" aria-hidden="true">{j + 1}</span>
                <span className="at-rlbl">{s.label}</span>
              </button>
            </li>
          ))}
        </ol>
      </div>
    </nav>
  );
}
