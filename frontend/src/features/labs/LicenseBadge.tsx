// Licence badge: one uniform pill with the licence family's short name; the full registry text on hover.
import type { JSX } from "react";
import { t } from "../../i18n";
import { licenseKind } from "./sourceAreas";

/** Short licence pill (CC BY, Apache 2.0, Vendor copyright…) titled with the full licence text. */
export function LicenseBadge({ license }: { license: string }): JSX.Element {
  const kind = licenseKind(license);
  return (
    <span className={`license-badge license-${kind}`} title={license}>
      <span className="license-dot" aria-hidden="true" />
      {t(`sources.lic.${kind}`)}
    </span>
  );
}
