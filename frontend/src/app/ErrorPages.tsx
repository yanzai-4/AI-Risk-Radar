// Error pages (404, 500, offline) and the route error element that picks between them.
import { House, RotateCw, Undo2 } from "lucide-react";
import { isRouteErrorResponse, useNavigate, useRouteError, useSearchParams } from "react-router";
import { Button } from "../components/Button";
import { Mark } from "../components/Mark";
import { ProgressBar } from "../components/Feedback";
import { t } from "../i18n";
import { useHealthStatus } from "./health";
import { safeReturnPath } from "./params";

/** Shared layout: mark, code, title, body, actions. */
function ErrorLayout({ code, title, body, children }: { code?: string; title: string; body: string; children: React.ReactNode }) {
  return (
    <div className="rr-page rr-error">
      <div className="err">
        <span className="rr-error-mark"><Mark size={48} broken lit={-1} /></span>
        {code && <span className="err-code" aria-hidden="true">{code}</span>}
        <h1 className="ts-title">{title}</h1>
        <p className="ts-body ts-muted">{body}</p>
        <div className="err-actions">{children}</div>
      </div>
    </div>
  );
}

/** 404: unknown route or invalid route parameter. */
export function NotFoundPage() {
  const navigate = useNavigate();
  return (
    <ErrorLayout code="404" title={t("error.404.title")} body={t("error.404.body")}>
      <Button variant="primary" icon={House} onClick={() => navigate("/")}>{t("error.action.home")}</Button>
      <Button icon={Undo2} onClick={() => navigate(-1)}>{t("error.action.back")}</Button>
    </ErrorLayout>
  );
}

/** 500: a render or loader error. */
export function ServerErrorPage() {
  const navigate = useNavigate();
  return (
    <ErrorLayout code="500" title={t("error.500.title")} body={t("error.500.body")}>
      <Button variant="primary" icon={RotateCw} onClick={() => window.location.reload()}>{t("error.action.retry")}</Button>
      <Button icon={House} onClick={() => navigate("/")}>{t("error.action.home")}</Button>
    </ErrorLayout>
  );
}

/** /offline: server unreachable (or browser offline); the health monitor brings the user back automatically. */
export function OfflinePage() {
  const { browserOnline, status } = useHealthStatus();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const browser = !browserOnline;
  return (
    <ErrorLayout
      title={t(browser ? "error.offline.title" : "error.offline.server.title")}
      body={t(browser ? "error.offline.body" : "error.offline.server.body")}
    >
      <div style={{ display: "grid", gap: "var(--s-4)", width: "min(360px, 100%)" }}>
        {status !== "ok" && <ProgressBar label={t("error.offline.checking")} />}
        <div className="err-actions" style={{ margin: 0 }}>
          <Button variant="primary" icon={RotateCw} onClick={() => window.location.assign(safeReturnPath(params.get("from")))}>
            {t("error.action.retry")}
          </Button>
          <Button icon={House} onClick={() => navigate("/")}>{t("error.action.home")}</Button>
        </div>
      </div>
    </ErrorLayout>
  );
}

/** Route errorElement: 404 responses render NotFound, anything else the 500 page. */
export function RouteError() {
  const err = useRouteError();
  if (isRouteErrorResponse(err) && err.status === 404) return <NotFoundPage />;
  if (import.meta.env.DEV) console.error(err);
  return <ServerErrorPage />;
}
