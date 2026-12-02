// Pipeline rail: six stages joined by a line with moving dots. Pages drive it through useRailControl().
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { STAGES, type Stage } from "../design/tokens";
import { t } from "../i18n";

/** Rail props: active stage, playing (fast particles), onJump (stages become buttons), neutral (error pages). */
export interface RailProps {
  active?: Stage | null;
  playing?: boolean;
  onJump?: (stage: Stage) => void;
  neutral?: boolean;
}

/** The rail itself (pure component). Stages before `active` show as done. */
export function PipelineRail({ active = null, playing = false, onJump, neutral = false }: RailProps) {
  const k = active ? STAGES.indexOf(active) : -1;
  return (
    <nav className={`at-rail${playing ? " is-playing" : ""}${neutral ? " is-neutral" : ""}`} aria-label={t("atlas.rail")}>
      <div className="at-rail-in">
        <span className="at-track" aria-hidden="true">
          <span className="at-particles" />
        </span>
        <ol>
          {STAGES.map((s, j) => {
            const inner = (
              <>
                <span className="at-rdot" aria-hidden="true" />
                <span className="at-rnum tabular" aria-hidden="true">{j + 1}</span>
                <span className="at-rlbl">{t(`atlas.stage.${s}`)}</span>
              </>
            );
            return (
              <li key={s} className={`at-rnode${j < k ? " is-done" : ""}${j === k ? " is-current" : ""}`} data-node={s}>
                {onJump ? (
                  <button type="button" onClick={() => onJump(s)} aria-current={j === k ? "step" : undefined}>
                    {inner}
                  </button>
                ) : (
                  <span aria-current={j === k ? "step" : undefined}>{inner}</span>
                )}
              </li>
            );
          })}
        </ol>
      </div>
    </nav>
  );
}

const RailCtx = createContext<{ state: RailProps; set: (s: RailProps) => void } | null>(null);

/** Holds the shell rail's state. */
export function RailProvider({ children }: { children: ReactNode }) {
  const [state, set] = useState<RailProps>({});
  return <RailCtx.Provider value={{ state, set }}>{children}</RailCtx.Provider>;
}

/** Current rail state (used by the shell). */
export function useRailState(): RailProps {
  return useContext(RailCtx)?.state ?? {};
}

/** Drive the shell rail from a page while it is mounted; resets to idle on unmount. */
export function useRailControl(props: RailProps): void {
  const set = useContext(RailCtx)?.set;
  const { active, playing, onJump, neutral } = props;
  useEffect(() => {
    set?.({ active, playing, onJump, neutral });
  }, [set, active, playing, onJump, neutral]);
  useEffect(() => () => set?.({}), [set]);
}
