// Safe external links: only http/https, always new tab with rel="noopener noreferrer".
import { ExternalLink as ExternalIcon } from "lucide-react";
import type { ReactNode } from "react";
import { t } from "../i18n";

/** Return the URL if it is an absolute http(s) URL, else null (blocks javascript:, data:, relative tricks). */
export function safeHref(raw: string | null | undefined): string | null {
  if (!raw) return null;
  try {
    const u = new URL(raw);
    return u.protocol === "http:" || u.protocol === "https:" ? u.toString() : null;
  } catch {
    return null;
  }
}

/** External link; renders plain text when the URL is not safe. */
export function ExternalLink({ href, children, icon = true }: { href: string | null | undefined; children: ReactNode; icon?: boolean }) {
  const safe = safeHref(href);
  if (!safe) return <span>{children}</span>;
  return (
    <a href={safe} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" title={t("common.externalLink")}>
      {children}
      {icon && <ExternalIcon className="ic" aria-hidden="true" style={{ marginLeft: 4 }} />}
    </a>
  );
}
