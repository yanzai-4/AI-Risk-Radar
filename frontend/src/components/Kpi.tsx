// KPI tile: label plus a NumberFlow count-up number (static under reduced motion).
import NumberFlow, { type Format } from "@number-flow/react";
import type { ReactNode } from "react";
import { Skeleton } from "./Feedback";

/** Headline number with label; `value` undefined shows a skeleton. */
export function Kpi({ label, value, hint, format }: { label: string; value: number | undefined; hint?: ReactNode; format?: Format }) {
  return (
    <div className="rr-kpi">
      <span className="ts-caption">{label}</span>
      {value == null ? (
        <Skeleton width="60%" height="1.9rem" />
      ) : (
        <NumberFlow className="rr-kpi-value" value={value} locales="en-US" format={format} respectMotionPreference />
      )}
      {hint && <span className="ts-caption">{hint}</span>}
    </div>
  );
}
