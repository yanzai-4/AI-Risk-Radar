// Sources page: every card shows its attribution text visibly, and the page states that figures were modified.
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import type { SourceEntry } from "../../data/labsSchemas";
import type * as Fx from "../../fx";
import SourcesPage from "./SourcesPage";

const onet: SourceEntry = {
  id: "onet",
  category: "reference",
  name: "O*NET",
  provider: "USDOL/ETA",
  version: "29.0",
  retrieved: "2026-12-01",
  license: "CC BY 4.0",
  license_url: null,
  url: "https://www.onetcenter.org",
  citation: "c",
  bibtex: null,
  attribution: "O*NET® is a trademark of USDOL/ETA.",
  used_for: ["x"],
};

// The canvas effect needs a real browser; the page itself is under test here.
vi.mock("../../fx", async (importOriginal) => ({ ...(await importOriginal<typeof Fx>()), useEffectFx: () => ({ current: null }) }));
// NumberFlow's custom element does not run in jsdom; the stat values render as plain text.
vi.mock("@number-flow/react", () => ({ default: ({ value }: { value: number }) => <span>{value}</span> }));

vi.mock("../../api/queries", () => ({
  useLabsSources: () => ({ data: { data: { sources: [onet] } }, isPending: false, isError: false, refetch: vi.fn() }),
}));

describe("SourcesPage", () => {
  it("shows each source's attribution as visible text under an anchor named by its id", () => {
    const { container } = render(
      <MemoryRouter>
        <SourcesPage />
      </MemoryRouter>,
    );
    const card = container.querySelector("#onet");
    expect(card).not.toBeNull();
    expect(card).toHaveTextContent("O*NET® is a trademark of USDOL/ETA.");
    expect(screen.getByText(/selected, aggregated, normalised and rounded by AI Risk Radar/)).toBeInTheDocument();
  });
});
