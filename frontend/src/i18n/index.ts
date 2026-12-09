// Text lookup: typed t(key, vars) over the en-US library, with a pseudo-locale (?locale=en-XA, dev only).
import { enUS as base } from "./en-US";
import { assess } from "./areas/assess";
import { chat } from "./areas/chat";
import { company } from "./areas/company";
import { disclosures } from "./areas/disclosures";
import { extras } from "./areas/extras";
import { explore } from "./areas/explore";
import { home } from "./areas/home";
import { labs } from "./areas/labs";
import { trends } from "./areas/trends";
import { usage } from "./areas/usage";

/** The full en-US library: shared keys plus one file per page area (areas/*.ts, each owned by one area). */
const enUS = { ...base, ...assess, ...trends, ...explore, ...chat, ...labs, ...usage, ...disclosures, ...company, ...extras, ...home };

/** Every text key in the library. */
export type TextKey = keyof typeof enUS;
/** Placeholder values for t(). */
export type TextVars = Record<string, string | number>;

/** Pseudo-localize a string (accents plus about 30% expansion) to prove no text is hard-coded. */
export function pseudo(text: string): string {
  const map: Record<string, string> = { a: "á", e: "é", i: "í", o: "ó", u: "ú", c: "ç", n: "ñ", s: "š", y: "ý", A: "Á", E: "É", I: "Í", O: "Ó", U: "Ú" };
  const accented = text.replace(/\{[^}]+\}|[aeioucnsyAEIOU]/g, (m) => (m.length > 1 ? m : (map[m] ?? m)));
  return `[${accented}${"~".repeat(Math.ceil(text.length * 0.3))}]`;
}

/** Active locale id: "en-XA" only in dev builds when the URL asks for it. */
export const locale: "en-US" | "en-XA" =
  import.meta.env.DEV && typeof location !== "undefined" && new URLSearchParams(location.search).get("locale") === "en-XA"
    ? "en-XA"
    : "en-US";

/** Fill {name} placeholders from `vars`; unknown placeholders stay visible. */
export function format(text: string, vars?: TextVars): string {
  return vars ? text.replace(/\{(\w+)\}/g, (_, name: string) => String(vars[name] ?? `{${name}}`)) : text;
}

/** Look up a text key, apply the locale and fill placeholders. Accepts dynamic keys (effects build them). */
export function t(key: TextKey | (string & {}), vars?: TextVars): string {
  const raw = (enUS as Record<string, string>)[key];
  if (raw === undefined) {
    if (import.meta.env.DEV) console.warn("missing text key", key);
    return key;
  }
  return format(locale === "en-XA" ? pseudo(raw) : raw, vars);
}

/** React hook returning t (stable; the locale is fixed per page load). */
export function useT(): typeof t {
  return t;
}
