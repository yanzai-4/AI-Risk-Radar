// Routes: lazy page chunks, redirects, param guards (invalid params → 404), error element (→ 404/500 pages).
import { createBrowserRouter, redirect, type LoaderFunctionArgs, type RouteObject } from "react-router";
import { NotFoundPage, OfflinePage, RouteError } from "./ErrorPages";
import { isValidParam, type ParamKind } from "./params";
import { Shell } from "./Shell";
import { withViewTransitions } from "./transition";

/** Loader that throws a 404 response when `param` is not a valid `kind`. */
export function guard(param: string, kind: ParamKind) {
  return ({ params }: LoaderFunctionArgs) => {
    if (!isValidParam(kind, params[param])) throw new Response("Not found", { status: 404, statusText: "Not Found" });
    return null;
  };
}

/** Lazy route module adapter: a page module's default export becomes the route Component. */
const page = (load: () => Promise<{ default: React.ComponentType }>) => async () => ({ Component: (await load()).default });

/** Route table (exported for tests). */
export const routes: RouteObject[] = [
  {
    path: "/",
    Component: Shell,
    errorElement: <RouteError />,
    children: [
      {
        errorElement: <RouteError />,
        children: [
          { index: true, lazy: page(() => import("../pages/assess/AssessPage")) },
          { path: "assess", loader: () => redirect("/") },
          { path: "checks/:id", loader: guard("id", "uuid"), lazy: page(() => import("../pages/results/ResultsPage")) },
          { path: "trends", lazy: page(() => import("../pages/trends/TrendsPage")) },
          { path: "companies", lazy: page(() => import("../pages/companies/CompaniesPage")) },
          { path: "companies/:slug", loader: guard("slug", "slug"), lazy: page(() => import("../pages/companies/CompanyPage")) },
          { path: "labs", loader: () => redirect("/labs/usage") },
          { path: "labs/usage", lazy: page(() => import("../pages/labs/UsagePage")) },
          { path: "labs/disclosures", lazy: page(() => import("../pages/labs/DisclosuresPage")) },
          { path: "sources", lazy: page(() => import("../pages/sources/SourcesPage")) },
          { path: "library", loader: () => redirect("/library/incidents") },
          { path: "library/incidents", lazy: page(() => import("../pages/library/IncidentsPage")) },
          { path: "library/incidents/:id", loader: guard("id", "int"), lazy: page(() => import("../pages/library/IncidentPage")) },
          { path: "library/fixes", lazy: page(() => import("../pages/library/FixesPage")) },
          { path: "model", lazy: page(() => import("../pages/model/ModelPage")) },
          { path: "status", lazy: page(() => import("../pages/status/StatusPage")) },
          // Dev-only design lab for chart styling directions; not part of production builds.
          ...(import.meta.env.DEV ? [{ path: "lab/viz", lazy: page(() => import("../pages/lab/VizLabPage")) }] : []),
          { path: "offline", Component: OfflinePage },
          { path: "*", Component: NotFoundPage },
        ],
      },
    ],
  },
];

/** Create the browser router; path changes run as view transitions. */
export const createRouter = () => withViewTransitions(createBrowserRouter(routes));
