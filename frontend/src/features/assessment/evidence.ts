// Pure helpers for the results Summary: inline citation parsing and action title splitting.

/** A rationale piece: plain text or an in-place group of cited incident ids. */
export type CiteSegment = { kind: "text"; text: string } | { kind: "cite"; ids: number[] };

/** Splits text into segments where "(1281)" / "(1812, 1783)" become cite groups when all ids are cited; rest = cited ids not mentioned inline. */
export function inlineCites(text: string, ids: readonly number[]): { segments: CiteSegment[]; rest: number[] } {
  const cited = new Set(ids);
  const used = new Set<number>();
  const segments: CiteSegment[] = [];
  let buf = "";
  let last = 0;
  for (const m of text.matchAll(/\((\d+(?:\s*,\s*\d+)*)\)/g)) {
    const group = m[1].split(",").map((x) => Number(x.trim()));
    if (!group.every((n) => cited.has(n))) continue;
    buf += text.slice(last, m.index);
    if (buf) segments.push({ kind: "text", text: buf });
    buf = "";
    segments.push({ kind: "cite", ids: group });
    for (const n of group) used.add(n);
    last = m.index + m[0].length;
  }
  buf += text.slice(last);
  if (buf) segments.push({ kind: "text", text: buf });
  return { segments, rest: ids.filter((n) => !used.has(n)) };
}

/** Mitigation reference parsed from an action prefix. */
export interface ActionRef {
  name: string;
  id: string;
}

const REF = /^\s*([^():]+?)\s*\((A\d{4}_[A-Za-z0-9_]+)\)/;

/** Splits "Name (ID) and Name2 (ID2): body" (or "Name (ID).") into refs and body; otherwise body only. */
export function splitAction(text: string): { refs: ActionRef[]; body: string } {
  const refs: ActionRef[] = [];
  let s = text;
  for (;;) {
    const m = REF.exec(s);
    if (!m || /[.!?]\s/.test(m[1])) return { refs: [], body: text };
    refs.push({ name: m[1], id: m[2] });
    s = s.slice(m[0].length);
    const join = /^\s*(?:and|,)\s+/.exec(s);
    if (join) {
      s = s.slice(join[0].length);
      continue;
    }
    if (/^\s*:/.test(s)) return { refs, body: s.replace(/^\s*:\s*/, "").trim() };
    if (/^\s*\.?\s*$/.test(s)) return { refs, body: "" };
    return { refs: [], body: text };
  }
}
