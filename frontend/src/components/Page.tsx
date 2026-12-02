// Page container: sets the document title, renders the heading row and the content column.
import { Construction } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import { t } from "../i18n";
import { EmptyState } from "./Feedback";

/** Standard page frame: h1 title (also the tab title), optional lead text and actions. */
export function Page({ title, lead, actions, children, wide = false }: { title: string; lead?: ReactNode; actions?: ReactNode; children?: ReactNode; wide?: boolean }) {
  useEffect(() => {
    document.title = `${title} · ${t("app.name")}`;
  }, [title]);
  return (
    <div className="rr-page" style={wide ? { width: "100%" } : undefined}>
      <div className="rr-page-head" style={{ display: "flex", alignItems: "end", gap: "var(--s-3)", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 18rem", display: "grid", gap: "var(--s-1)" }}>
          <h1 className="ts-title">{title}</h1>
          {lead && <p className="ts-body ts-muted">{lead}</p>}
        </div>
        {actions}
      </div>
      {children}
    </div>
  );
}

/** Placeholder page body: titled empty state (page agents replace the page files). */
export function PlaceholderPage({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <Page title={title}>
      <EmptyState icon={Construction} title={t("page.placeholder")} body={title} />
      {children}
    </Page>
  );
}
