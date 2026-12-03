// Storage tests: validation on read, versioned keys, caps, dedupe, quota failures, clearAll.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { addRecentCheck, clearAll, lastCheckPath, MAX_RECENT, readRecentChecks, readValue, setLastCheck, STORAGE_PREFIX, writeValue } from "./storage";

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const check = (n: number) => ({ id: id(n), headline: `Check ${n}`, createdAt: "2026-12-01T10:00:00Z" });

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

describe("storage", () => {
  it("drops and removes values that fail validation", () => {
    localStorage.setItem(`${STORAGE_PREFIX}recent-checks`, JSON.stringify([{ id: "nope" }]));
    expect(readRecentChecks()).toEqual([]);
    expect(localStorage.getItem(`${STORAGE_PREFIX}recent-checks`)).toBeNull();
  });

  it("drops unparsable JSON", () => {
    localStorage.setItem(`${STORAGE_PREFIX}x`, "{not json");
    expect(readValue("x", z.number(), 7)).toBe(7);
  });

  it("refuses invalid writes", () => {
    expect(writeValue("n", z.number(), "a" as unknown as number)).toBe(false);
    expect(localStorage.getItem(`${STORAGE_PREFIX}n`)).toBeNull();
  });

  it("keeps the newest 20 checks, deduplicated", () => {
    for (let n = 1; n <= MAX_RECENT + 5; n++) addRecentCheck(check(n));
    addRecentCheck(check(10));
    const list = readRecentChecks();
    expect(list).toHaveLength(MAX_RECENT);
    expect(list[0].id).toBe(id(10));
    expect(list.filter((c) => c.id === id(10))).toHaveLength(1);
  });

  it("returns false when the quota is exceeded", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    expect(addRecentCheck(check(1))).toBe(false);
  });

  it("clearAll removes only rr: keys from both areas", () => {
    addRecentCheck(check(1));
    sessionStorage.setItem("rr:v1:chat-session", '"abc"');
    localStorage.setItem("other", "keep");
    clearAll();
    expect(readRecentChecks()).toEqual([]);
    expect(sessionStorage.getItem("rr:v1:chat-session")).toBeNull();
    expect(localStorage.getItem("other")).toBe("keep");
  });
});

describe("lastCheckPath", () => {
  it("falls back to the question page when nothing is known", () => {
    expect(lastCheckPath()).toBe("/");
  });
  it("uses the newest recent check when this tab has no last check", () => {
    addRecentCheck(check(1));
    addRecentCheck(check(2));
    expect(lastCheckPath()).toBe(`/checks/${id(2)}`);
  });
  it("prefers this tab's last check over the recent list", () => {
    addRecentCheck(check(2));
    setLastCheck(id(1));
    expect(lastCheckPath()).toBe(`/checks/${id(1)}`);
  });
  it("ignores a tampered last-check value", () => {
    sessionStorage.setItem(`${STORAGE_PREFIX}lastCheck`, JSON.stringify("../../admin"));
    addRecentCheck(check(3));
    expect(lastCheckPath()).toBe(`/checks/${id(3)}`);
  });
});
