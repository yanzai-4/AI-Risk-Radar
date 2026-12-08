import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { RouteTabs } from "./RouteTabs";

describe("RouteTabs", () => {
  it("marks only the current route's tab as the current page", () => {
    render(
      <MemoryRouter initialEntries={["/labs/disclosures?vendor=openai"]}>
        <RouteTabs label="Sections" items={[{ to: "/labs/usage", label: "Usage" }, { to: "/labs/disclosures", label: "Disclosures" }]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Disclosures" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Usage" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("navigation", { name: "Sections" })).toBeInTheDocument();
  });
});
