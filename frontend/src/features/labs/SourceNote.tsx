// Notes under charts: the caveat (scope and limits) and the sources it comes from, linked to /sources.
import { Fragment } from "react";
import { Link } from "react-router";
import { useLabsSources } from "../../api/queries";
import { t } from "../../i18n";
import { pickSources } from "./sources";

/** Caveat line plus "Source: A, B" built from the registry entries of `ids`. */
export function SourceNote({ ids, caveat }: { ids: readonly string[]; caveat?: string }) {
  const sources = useLabsSources();
  const picked = pickSources(sources.data?.data.sources, ids);
  return (
    <>
      {caveat && <p className="ts-caption labs-note">{caveat}</p>}
      <p className="ts-caption labs-note">
        {picked.length ? (
          <>
            {t("labs.source")}{" "}
            {picked.map((s, i) => (
              <Fragment key={s.id}>
                {i > 0 && "; "}
                <Link to={`/sources#${s.id}`}>{s.name}</Link>
              </Fragment>
            ))}
            {" · "}
            <Link to="/sources">{t("footer.sources")}</Link>
          </>
        ) : sources.isError ? (
          t("labs.sourceMissing")
        ) : null}
      </p>
    </>
  );
}

/** Attribution lines returned by the API next to external data. */
export function AttributionNote({ lines }: { lines: readonly string[] }) {
  if (!lines.length) return null;
  return (
    <p className="ts-caption labs-note">
      {t("labs.source")} {lines.join(" · ")} · <Link to="/sources">{t("footer.sources")}</Link>
    </p>
  );
}
