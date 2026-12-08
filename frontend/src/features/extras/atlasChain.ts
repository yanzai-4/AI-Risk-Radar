// MITRE ATLAS attack chain for the results page: the 16 tactics in matrix order with the matched techniques under them.
import type { AtlasTechniqueRef } from "../../api/schemas";

/** One tactic of the chain with the ids of the matched techniques that list it. */
export interface ChainStep {
  id: string;
  name: string;
  count: number;
  techniques: string[];
}

/** Chain steps in tactic order, plus technique/tactic pairs whose tactic name is not in the matrix (kept, not dropped). */
export function atlasChain(
  tactics: readonly { id: string; name: string }[],
  techniques: readonly AtlasTechniqueRef[],
): { steps: ChainStep[]; unmatched: { technique: string; tactic: string }[] } {
  const steps = tactics.map((x) => ({ id: x.id, name: x.name, count: 0, techniques: [] as string[] }));
  const byName = new Map(steps.map((s) => [s.name, s]));
  const unmatched: { technique: string; tactic: string }[] = [];
  for (const tech of techniques) {
    for (const name of new Set(tech.tactics ?? [])) {
      const step = byName.get(name);
      if (step) {
        step.techniques.push(tech.atlas_id);
        step.count += 1;
      } else unmatched.push({ technique: tech.atlas_id, tactic: name });
    }
  }
  return { steps, unmatched };
}
