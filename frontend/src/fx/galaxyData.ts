// Place an assessment on the incident map so the galaxy effect can fly it in among its matches.
import type { AssessmentResult, GalaxyCheck, IncidentMap } from "../api/schemas";

/**
 * Position a check at the similarity-weighted mean of its matched incidents (an approximation the UI must label,
 * see "fx.galaxy.method"). Returns the map with `checks: [check]`, the index to pass as galaxy `check: 0`.
 */
export function placeCheck(map: IncidentMap, assessment: AssessmentResult): IncidentMap {
  const pos = new Map(map.rows.map((r) => [r[0], r]));
  let sx = 0;
  let sy = 0;
  let sw = 0;
  const neighbours: number[] = [];
  for (const s of assessment.similar_incidents) {
    const row = pos.get(s.incident.incident_id);
    if (!row) continue;
    const w = Math.max(0.0001, s.score);
    sx += row[1] * w;
    sy += row[2] * w;
    sw += w;
    neighbours.push(row[0]);
  }
  if (!sw) return { ...map, checks: [] };
  const check: GalaxyCheck = { id: assessment.assessment_id, x: sx / sw, y: sy / sw, neighbours, assessment };
  return { ...map, checks: [check] };
}
