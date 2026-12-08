// The five AI vendors with fixed chart colors: the same vendor has the same series color in every chart.
// Series 4 (pink/magenta) is never used, so vendor colors never read as red (reserved) or purple.
import type { SeriesIndex } from "../../design/tokens";
import { t } from "../../i18n";
import type { VizTokens } from "../../lib/viz/theme";

/** Vendor keys, in display order (same keys as the API and static files). */
export const VENDORS = ["openai", "anthropic", "google", "microsoft", "meta"] as const;
/** One vendor key. */
export type Vendor = (typeof VENDORS)[number];

/** Fixed series index per vendor (teal, orange, blue, green, slate in the Frost Teal palette). */
export const VENDOR_SERIES: Readonly<Record<Vendor, SeriesIndex>> = { openai: 2, anthropic: 6, google: 1, microsoft: 5, meta: 7 };

/** True when `v` is one of the five vendor keys. */
export const isVendor = (v: unknown): v is Vendor => typeof v === "string" && (VENDORS as readonly string[]).includes(v);

/** Display name of a vendor. */
export const vendorName = (v: Vendor): string => t(`vendor.${v}`);

/** Chart color of a vendor from the host's viz tokens. */
export const vendorColor = (k: VizTokens, v: Vendor): string => k.series[VENDOR_SERIES[v]];

/** CSS color (custom property) of a vendor for HTML dots and swatches. */
export const vendorVar = (v: Vendor): string => `var(--c-series-${VENDOR_SERIES[v]})`;
