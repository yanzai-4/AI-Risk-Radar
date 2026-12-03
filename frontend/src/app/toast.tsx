// Toasts on sonner with the lab's tone recipes: success/info/caution auto-hide, critical stays with request id + retry.
import { CircleCheck, Info, OctagonAlert, TriangleAlert, X, type LucideIcon } from "lucide-react";
import { toast as sonner, Toaster as SonnerToaster } from "sonner";
import { ApiError } from "../api/client";
import type { Tone } from "../design/tokens";
import { MOTION } from "../design/tokens";
import { t } from "../i18n";

const ICONS: Record<Tone, LucideIcon> = { success: CircleCheck, info: Info, caution: TriangleAlert, critical: OctagonAlert };

/** Options for one toast. */
export interface ToastOptions {
  body?: string;
  requestId?: string | null;
  onRetry?: () => void;
  action?: { label: string; onClick: () => void };
  id?: string;
}

/** Show a toast in `tone`; critical toasts persist until closed. Returns the toast id. */
export function notify(tone: Tone, title: string, o: ToastOptions = {}): string | number {
  const Icon = ICONS[tone];
  const critical = tone === "critical";
  return sonner.custom(
    (id) => (
      <div className={`toast toast-${tone}`} role={critical ? "alert" : "status"}>
        <Icon className="ic toast-icon" aria-hidden="true" />
        <div>
          <div className="toast-title">{title}</div>
          {o.body && <div className="toast-body">{o.body}</div>}
          {o.requestId && <div className="rr-req">{t("toast.requestId", { id: o.requestId })}</div>}
        </div>
        <button type="button" className="btn btn-quiet btn-sm btn-icon rr-toast-close" aria-label={t("toast.dismiss")} onClick={() => sonner.dismiss(id)}>
          <X className="ic" aria-hidden="true" />
        </button>
        {(o.onRetry || o.action) && (
          <div className="toast-actions">
            {o.onRetry && (
              <button type="button" className="btn btn-secondary btn-sm mo-press" onClick={() => { sonner.dismiss(id); o.onRetry?.(); }}>
                {t("toast.retry")}
              </button>
            )}
            {o.action && (
              <button type="button" className="btn btn-quiet btn-sm mo-press" onClick={() => { sonner.dismiss(id); o.action?.onClick(); }}>
                {o.action.label}
              </button>
            )}
          </div>
        )}
      </div>
    ),
    { id: o.id, duration: critical ? Infinity : MOTION.toast },
  );
}

/** Critical toast for any error; ApiError adds its request id, network errors use the offline copy. */
export function notifyError(err: unknown, onRetry?: () => void): string | number {
  if (err instanceof ApiError) {
    const title = err.status === 0 ? t("toast.network") : err.message || t("toast.error");
    return notify("critical", title, { requestId: err.requestId, onRetry });
  }
  return notify("critical", t("toast.error"), { onRetry });
}

/** The single toast area (top-right, unstyled sonner so the lab recipe applies). */
export function Toaster() {
  // Toasts start below the glass header + rail (its height lives in --head-h), so they never cover navigation.
  return <SonnerToaster position="top-right" offset={{ top: "calc(var(--lab-h, 0px) + var(--head-h, 101px) + 12px)", right: 16 }} mobileOffset={{ top: "calc(var(--head-h, 101px) + 8px)", right: 8, left: 8 }} gap={8} visibleToasts={4} className="rr-toaster" toastOptions={{ unstyled: true }} />;
}
