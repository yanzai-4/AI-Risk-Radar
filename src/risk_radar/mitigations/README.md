# risk_radar.mitigations

MIT AI Risk Mitigation Repository (snapshot 2026-10-08, 2,206 mitigations from 47 source documents,
CC BY 4.0, https://airisk.mit.edu/ai-risk-mitigations).

Contract (owned by the main thread): `schema.py`
- `MITIGATIONS` frame spec (columns of the `mitigations` table, natural key `mitigation_id`).
- `mitigation_point_id(mitigation_id)`: stable 63-bit integer used as the Qdrant point id.
- `RISK_DOMAIN_BY_CODE`: workbook "AI Risk Domain code" 1–7 → canonical `MIT_RISK_DOMAINS` label ('X' → none).
- `DEPLOYER_ACTORS`: implementing actors relevant to teams deploying AI.
- `ATTRIBUTION`: the CC BY 4.0 credit line every export must include.

Download, reader/cleaner and pipeline stages are added in step S5.5b.

Last updated: v0.1.3
