// Query helper tests: slug fallback names, single in-flight assessment.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { slugToName, useCreateAssessment } from "./queries";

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
