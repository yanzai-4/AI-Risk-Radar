// Health monitor state machine tests: two failures go down once, recovery fires once, poll intervals.
import { describe, expect, it } from "vitest";
import { initialHealth, nextHealth, pollDelay, POLL_FAILING_MS, POLL_OK_MS, type HealthState } from "./healthMachine";

const ok = { ok: true as const, version: "0.2.0" };
const fail = { ok: false as const };

describe("health machine", () => {
  it("stays up after a single failure, goes down on the second", () => {
    let s: HealthState = nextHealth(initialHealth, ok).state;
    const one = nextHealth(s, fail);
    expect(one.state.status).toBe("failing");
    expect(one.effect).toBe("none");
    expect(pollDelay(one.state)).toBe(POLL_FAILING_MS);
    const two = nextHealth(one.state, fail);
    expect(two.state.status).toBe("down");
    expect(two.effect).toBe("wentDown");
    s = nextHealth(two.state, fail).state;
    expect(nextHealth(two.state, fail).effect).toBe("none");
    expect(s.apiVersion).toBe("0.2.0");
  });

  it("recovers once and resets the failure count", () => {
    const down = nextHealth(nextHealth(initialHealth, fail).state, fail).state;
    const up = nextHealth(down, ok);
    expect(up.effect).toBe("recovered");
    expect(up.state).toEqual({ status: "ok", failures: 0, apiVersion: "0.2.0" });
    expect(pollDelay(up.state)).toBe(POLL_OK_MS);
    expect(nextHealth(up.state, ok).effect).toBe("none");
  });

  it("a success after one failure is not a recovery", () => {
    const failing = nextHealth(initialHealth, fail).state;
    expect(nextHealth(failing, ok).effect).toBe("none");
  });
});

describe("isApiDown (badge/banner)", () => {
  it("a single failed poll does not flip the API to offline", async () => {
    const { isApiDown } = await import("./healthMachine");
    const up = nextHealth(initialHealth, ok).state;
    const once = nextHealth(up, fail).state;
    expect(isApiDown(once)).toBe(false);
    expect(once.apiVersion).toBe("0.2.0");
    expect(isApiDown(nextHealth(once, ok).state)).toBe(false);
    expect(isApiDown(nextHealth(once, fail).state)).toBe(true);
  });
});

describe("badgeState", () => {
  it("is neutral before the first answer, red only when confirmed down", async () => {
    const { badgeState } = await import("./healthMachine");
    expect(badgeState(initialHealth)).toBe("checking");
    expect(badgeState(nextHealth(initialHealth, fail).state)).toBe("checking");
    expect(badgeState(nextHealth(initialHealth, ok).state)).toBe("ok");
    const down = nextHealth(nextHealth(initialHealth, fail).state, fail).state;
    expect(badgeState(down)).toBe("down");
  });
});
