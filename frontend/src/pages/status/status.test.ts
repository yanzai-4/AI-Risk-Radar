import { describe, expect, it } from "vitest";
import { ApiError } from "../../api/client";
import { overall, readChecks } from "./status";

describe("readChecks", () => {
  it("maps ok, disabled and error strings", () => {
    const parts = readChecks({ mysql: "ok", qdrant: "error: vector_store_unavailable", neo4j: "ok", llm: "disabled" }, null);
    expect(parts.qdrant).toEqual({ state: "down", code: "vector_store_unavailable" });
    expect(parts.llm.state).toBe("degraded");
    expect(overall(parts, false)).toBe("down");
  });

  it("treats a 503 as database down and other failures as API down", () => {
    const parts = readChecks(undefined, new ApiError({ code: "not_ready", message: "x", status: 503 }));
    expect(parts.mysql.state).toBe("down");
    expect(parts.neo4j.state).toBe("unknown");
    const offline = readChecks({ mysql: "ok" }, new ApiError({ code: "network", message: "x", status: 0 }));
    expect(offline.mysql.state).toBe("unknown");
    expect(overall(offline, true)).toBe("api");
  });
});
