// Star map focused on one company: the galaxy effect with the company's incidents highlighted (lazy-mounted).
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { GalaxyStage, Skeleton } from "../../components";
import { t } from "../../i18n";

/** Galaxy stage lighting `ids`; mounts when scrolled near the viewport. Clicking a star opens the incident. */
export function CompanyMap({ ids, name, height = 420 }: { ids: Set<number>; name: string; height?: number }) {
  const frame = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState(false);
  const navigate = useNavigate();
  useEffect(() => {
    const el = frame.current;
    if (!el || seen) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && setSeen(true), { rootMargin: "200px" });
    io.observe(el);
    return () => io.disconnect();
  }, [seen]);
  const opts = useMemo(
    () => ({ highlightIds: [...ids], autopilot: true, onPick: (id: number) => navigate(`/library/incidents/${id}`) }),
    [ids, navigate],
  );
  return (
    <div ref={frame} style={{ minHeight: height }}>
      {seen ? <GalaxyStage height={height} opts={opts} caption={t("companies.map.caption", { name })} /> : <Skeleton height={height} />}
    </div>
  );
}
