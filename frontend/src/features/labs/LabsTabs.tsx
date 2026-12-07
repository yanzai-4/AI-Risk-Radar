// AI labs tabs as route links: Usage | Disclosures.
import { Activity, FileWarning } from "lucide-react";
import { RouteTabs } from "../../components";
import { t } from "../../i18n";

/** Tab bar switching between /labs/usage and /labs/disclosures. */
export function LabsTabs() {
  return (
    <RouteTabs
      label={t("labs.tabs")}
      items={[
        { to: "/labs/usage", label: t("labs.tab.usage"), icon: Activity },
        { to: "/labs/disclosures", label: t("labs.tab.disclosures"), icon: FileWarning },
      ]}
    />
  );
}
