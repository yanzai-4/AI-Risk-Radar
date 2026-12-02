// Pure state machine behind the health monitor (unit-tested; the React side only wires timers and navigation).

/** Server reachability as the monitor sees it. */
export type HealthStatus = "unknown" | "ok" | "failing" | "down";

/** Monitor state. */
export interface HealthState {
  status: HealthStatus;
  failures: number;
  apiVersion: string | null;
}

/** Side effect requested by a transition. */
export type HealthEffect = "none" | "wentDown" | "recovered";

/** Consecutive failures before the app counts as offline. */
export const FAILURES_TO_DOWN = 2;
/** Poll interval while healthy. */
export const POLL_OK_MS = 30_000;
/** Poll interval while failing or down. */
export const POLL_FAILING_MS = 5_000;

/** Initial state before the first poll. */
export const initialHealth: HealthState = { status: "unknown", failures: 0, apiVersion: null };

/** Apply one poll result; returns the next state and the effect to run. */
export function nextHealth(state: HealthState, result: { ok: true; version: string } | { ok: false }): { state: HealthState; effect: HealthEffect } {
  if (result.ok) {
    return {
      state: { status: "ok", failures: 0, apiVersion: result.version },
      effect: state.status === "down" ? "recovered" : "none",
    };
  }
  const failures = state.failures + 1;
  const down = failures >= FAILURES_TO_DOWN;
  return {
    state: { ...state, status: down ? "down" : "failing", failures },
    effect: down && state.status !== "down" ? "wentDown" : "none",
  };
}

/** True when the UI should treat the API as offline: only after FAILURES_TO_DOWN consecutive real failures. */
export function isApiDown(state: HealthState): boolean {
  return state.status === "down";
}

/** What the version badge shows: "checking" (neutral) until the first answer, "down" only when confirmed. */
export function badgeState(state: HealthState): "checking" | "ok" | "down" {
  if (state.status === "down") return "down";
  return state.apiVersion ? "ok" : "checking";
}

/** Delay before the next poll for a state. */
export function pollDelay(state: HealthState): number {
  return state.status === "ok" || state.status === "unknown" ? POLL_OK_MS : POLL_FAILING_MS;
}
