# mit_tracker fixture

Sample of the MIT AI Incident Tracker incident list (https://airisk.mit.edu/ai-incident-tracker,
MIT AI Risk Initiative, LLM classification by Arcola AI), licensed CC BY 4.0, taken from the
public list endpoint on 2026-12-07. Items 1-6 (incidents 4, 95, 1, 112, 637, 1847) are real and
unchanged; 112 has no `aiSystem` key in the source. Only four top-level metadata keys are kept.

Synthetic quirk items:
- 90001: severity 9 (`invalid_severity`), subdomain `9.9 Space hazards` (`unknown_subdomain`),
  blank `aiSystem`.
- x90002: non-numeric id (`invalid_id`).
- 209 twice: the last one wins (`duplicate_incident`).
