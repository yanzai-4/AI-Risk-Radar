// Ctrl/Cmd K command palette: searches incidents (GET /incidents?query=) and companies (GET /organizations?prefix=).
import * as RDialog from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import { Building2, FileWarning } from "lucide-react";
import { useDeferredValue, useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { useIncidents, useOrganizations } from "../api/queries";
import { t } from "../i18n";

/** Debounce a value by `ms`. */
function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return v;
}

/** Open state for the palette with the global Ctrl/Cmd+K shortcut. */
export function useSearchShortcut(): [boolean, (o: boolean) => void] {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return [open, setOpen];
}

/** The palette dialog. */
export function SearchPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const [text, setText] = useState("");
  const q = useDeferredValue(useDebounced(text.trim(), 220));
  const enabled = open && q.length >= 2;
  const incidents = useIncidents({ query: q, limit: 6 }, enabled);
  const orgs = useOrganizations(q.toLowerCase(), 6, enabled);
  const navigate = useNavigate();
  const go = (path: string) => {
    onOpenChange(false);
    setText("");
    navigate(path);
  };
  const loading = enabled && (incidents.isFetching || orgs.isFetching);
  const incItems = enabled ? (incidents.data?.items ?? []) : [];
  const orgItems = enabled ? (orgs.data?.items ?? []) : [];

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label={t("search.title")}
      shouldFilter={false}
      contentClassName="rr-cmd"
      overlayClassName="scrim"
    >
      <RDialog.Title className="sr-only">{t("search.title")}</RDialog.Title>
      <RDialog.Description className="sr-only">{t("nav.search")}</RDialog.Description>
      <Command.Input value={text} onValueChange={setText} placeholder={t("search.placeholder")} aria-label={t("nav.search")} maxLength={200} autoComplete="off" spellCheck={false} name="search" />
      <Command.List>
        {!enabled && <div cmdk-empty="">{t("search.hint")}</div>}
        {loading && incItems.length + orgItems.length === 0 && <Command.Loading>{t("search.searching")}</Command.Loading>}
        {enabled && !loading && <Command.Empty>{t("search.empty")}</Command.Empty>}
        {incItems.length > 0 && (
          <Command.Group heading={t("search.incidents")}>
            {incItems.map((i) => (
              <Command.Item key={`i${i.incident_id}`} value={`incident-${i.incident_id}`} onSelect={() => go(`/library/incidents/${i.incident_id}`)}>
                <FileWarning className="ic" aria-hidden="true" />
                <span className="rr-cmd-id">#{i.incident_id}</span>
                <span className="rr-cmd-text" title={i.title}>{i.title}</span>
              </Command.Item>
            ))}
          </Command.Group>
        )}
        {orgItems.length > 0 && (
          <Command.Group heading={t("search.companies")}>
            {orgItems.map((o) => (
              <Command.Item key={`o${o.slug}`} value={`org-${o.slug}`} onSelect={() => go(`/companies/${encodeURIComponent(o.slug)}`)}>
                <Building2 className="ic" aria-hidden="true" />
                <span className="rr-cmd-text" title={o.display_name}>{o.display_name}</span>
              </Command.Item>
            ))}
          </Command.Group>
        )}
      </Command.List>
    </Command.Dialog>
  );
}
