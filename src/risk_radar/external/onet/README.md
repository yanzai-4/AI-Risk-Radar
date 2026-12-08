# risk_radar.external.onet

O*NET 30.2 work activity reference (`onet_activities`), Microsoft's occupation -> IWA weights
(`occupation_activities`) and the IWA vector rows for Qdrant.

## Modules
- `reference.py`: `OnetSource(downloader, settings)` (`ExternalTableSource`, `cleaning_version` "1") reads
  `Content Model Reference.txt`, `IWA Reference.txt` and `DWA Reference.txt` from the O*NET text zip plus
  `ms_wwai_soc_to_iwas.csv` and `ms_wwai_soc_iwa_weights.csv`. Helpers: `read_gwas(zip_path)`,
  `read_activities(zip_path, quality)`, `read_occupation_activities(soc_to_iwas, weights, iwa_codes, quality)`.
- `vectors.py`: `OnetVectorRows(db)` (`VectorRowSource`, `load_stage` `load_onet`): one row per active IWA, text
  `f"{iwa_title} ({gwa_title})"`, payload `{code, gwa_code}`, `content_hash` = fingerprint of the IWA and GWA row
  hashes (renaming a GWA re-embeds its IWAs).

## Invariants
- `level` is `GWA`, `IWA` or `DWA`; a GWA has no `parent_code`, an IWA's parent is its GWA (IWA code without
  `.Inn`), a DWA's parent is its IWA.
- Weights are normalised per occupation (each SOC code sums to 1); zero weights are dropped and counted.
- Quality rules: `gwa/iwa/dwa_invalid_code`, `*_unknown_parent`, `*_missing_title`, `*_duplicate_code`,
  `invalid_soc`, `unknown_iwa`, `invalid_weight`, `zero_weight`.

Last updated: v0.2.7
