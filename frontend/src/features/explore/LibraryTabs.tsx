// Library tabs as route links: Incidents | Fixes.
import { BookOpen, Wrench } from "lucide-react";
import { RouteTabs } from "../../components";
import { t } from "../../i18n";

/** Tab bar switching between /library/incidents and /library/fixes. */
export function LibraryTabs() {
  return (
    <RouteTabs
      label={t("library.tabs")}
      items={[
        { to: "/library/incidents", label: t("page.incidents"), icon: BookOpen, end: true },
        { to: "/library/fixes", label: t("page.fixes"), icon: Wrench },
      ]}
    />
  );
}
