// Library tabs as route links: Incidents | Fixes.
import { BookOpen, Wrench } from "lucide-react";
import { NavLink } from "react-router";
import { t } from "../../i18n";

/** Tab bar switching between /library/incidents and /library/fixes. */
export function LibraryTabs() {
  return (
    <nav className="tabs" aria-label={t("library.tabs")}>
      <NavLink to="/library/incidents" className="tab" end>
        <BookOpen className="ic" aria-hidden="true" />
        <span>{t("page.incidents")}</span>
      </NavLink>
      <NavLink to="/library/fixes" className="tab">
        <Wrench className="ic" aria-hidden="true" />
        <span>{t("page.fixes")}</span>
      </NavLink>
    </nav>
  );
}
