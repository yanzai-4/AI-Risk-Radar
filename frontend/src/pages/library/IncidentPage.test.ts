import { describe, expect, it } from "vitest";
import { relatedOption } from "./IncidentPage";

describe("relatedOption", () => {
  it("escapes incident titles in the HTML tooltip", () => {
    const title = `<img src=x onerror="alert(1)">`;
    const opt = relatedOption(1, { incident_id: 1, items: [{ incident_id: 2, title, score: 0.5 }] });
    const fmt = (opt.tooltip as { formatter: (p: unknown) => string }).formatter;
    const html = fmt({ data: { title } });
    expect(html).not.toContain("<img");
    expect(html).toBe("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;");
  });
});
