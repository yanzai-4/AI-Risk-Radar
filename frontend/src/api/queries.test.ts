// Query helper tests: slug fallback names, single in-flight assessment.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { collectKeyset, mergeAttribution, slugToName, useCreateAssessment } from "./queries";

describe("slugToName", () => {
  it("title-cases hyphenated slugs", () => {
    expect(slugToName("openai-users")).toBe("Openai Users");
    expect(slugToName("xai")).toBe("Xai");
    expect(slugToName("a--b")).toBe("A B");
  });
});

describe("useCreateAssessment", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("starts one request for rapid repeat submits", async () => {
    const fetchMock = vi.fn(() => new Promise<Response>(() => {}));
    vi.stubGlobal("fetch", fetchMock);
    const qc = new QueryClient();
    const wrapper = ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client: qc }, children);
    const { result } = renderHook(() => useCreateAssessment(), { wrapper });
    act(() => {
      for (let i = 0; i < 3; i++) result.current.mutate({ description: "x".repeat(40) });
    });
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe("collectKeyset", () => {
  it("follows string cursors until the last page", async () => {
    const pages: Record<string, { items: number[]; next_cursor: string | null }> = {
      start: { items: [1, 2], next_cursor: "2026-05-01:9" },
      "2026-05-01:9": { items: [3], next_cursor: "2026-01-02:4" },
      "2026-01-02:4": { items: [4], next_cursor: null },
    };
    const seen: (string | null)[] = [];
    const all = await collectKeyset(async (c) => {
      seen.push(c);
      return pages[c ?? "start"];
    }, 10);
    expect(all).toEqual([1, 2, 3, 4]);
    expect(seen).toEqual([null, "2026-05-01:9", "2026-01-02:4"]);
  });

  it("stops after maxPages even when more pages exist", async () => {
    let calls = 0;
    const all = await collectKeyset(async () => {
      calls += 1;
      return { items: [calls], next_cursor: "more" };
    }, 3);
    expect(all).toEqual([1, 2, 3]);
    expect(calls).toBe(3);
  });
});

describe("mergeAttribution", () => {
  it("keeps every page's lines once, in first-seen order", () => {
    expect(mergeAttribution([{ attribution: ["A", "B"] }, { attribution: ["B", "C"] }, { attribution: [] }])).toEqual(["A", "B", "C"]);
    expect(mergeAttribution([])).toEqual([]);
  });
});
