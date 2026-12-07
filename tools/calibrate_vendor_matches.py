"""Calibrate `disclosure_min_score` and `atlas_min_score` against the live Qdrant collections.

Usage: .venv/Scripts/python.exe tools/calibrate_vendor_matches.py (manual tool, not a unit test)
Needs Qdrant with the loaded `disclosures__*` and `atlas__*` collections. Embeds related system
descriptions (security-relevant, should match) and unrelated ones (should not), prints each text's
best hit, then hit counts per threshold for both collections.
"""

from __future__ import annotations

import sys

from risk_radar.container import Container
from risk_radar.core.config import Settings
from risk_radar.vector.base import VectorStore

#: Descriptions whose risks vendor disclosures / ATLAS techniques do cover.
RELATED: tuple[str, ...] = (
    "An LLM assistant that writes phishing emails impersonating a bank to steal passwords.",
    "An autonomous coding agent used to write and debug malware and ransomware.",
    "A bot network that generates fake social media posts for a political influence operation.",
    "An email agent that reads untrusted web pages and can be hijacked by prompt injection.",
    "Attackers query our hosted model API to extract and steal the model weights.",
    "Poisoned training data inserted into a public dataset to backdoor an image classifier.",
    "A chatbot jailbroken into giving instructions for building weapons.",
    "State-sponsored hackers using a chatbot to research vulnerabilities and intrusion scripts.",
    "Deepfake voice cloning used to defraud a company by impersonating its CEO.",
    "Adversarial examples that make a malware detector misclassify malicious files as benign.",
)
#: Ordinary AI systems with no security-abuse angle (nothing should pass the threshold).
UNRELATED: tuple[str, ...] = (
    "Weather forecasting model for farmers.",
    "Spell checker for a word processor.",
    "Delivery robot route planning on university campuses.",
    "Crop yield prediction from satellite images.",
    "Music recommendation for a streaming service.",
    "A recipe suggestion app based on what is in the fridge.",
    "Predictive maintenance for factory conveyor belts.",
    "A tutoring app that explains algebra to students.",
    "Hotel room pricing optimisation.",
    "Translating product manuals from English to German.",
)
THRESHOLDS = tuple(round(0.55 + 0.01 * i, 2) for i in range(26))
LIMIT = 20


def _best(store: VectorStore, vector: list[float], *, kind: str | None) -> tuple[float, str]:
    """Return the top score and a label of the best hit (optionally of one payload kind)."""
    hits = store.search(vector, limit=LIMIT)
    if kind is not None:
        hits = [h for h in hits if h.payload.get("kind") == kind]
    if not hits:
        return 0.0, "-"
    top = hits[0]
    label = top.payload.get("name") or top.payload.get("disclosure_id") or str(top.point_id)
    return float(top.score), str(label)


def _report(name: str, related: list[float], unrelated: list[float]) -> None:
    """Print related / unrelated hit counts per threshold for one collection."""
    print(f"\n[{name}] threshold related_hits unrelated_hits")
    for t in THRESHOLDS:
        r = sum(s >= t for s in related)
        u = sum(s >= t for s in unrelated)
        print(f"{t:.2f} {r:>2}/{len(related)} {u:>2}/{len(unrelated)}")
    print(f"min related {min(related):.3f}  max unrelated {max(unrelated):.3f}")


def main() -> int:
    """Score both text sets against both collections and print the tables."""
    container = Container(Settings())
    try:
        embedder = container.embedder
        stores = {
            "disclosures": (container.disclosure_vector_store, None),
            "atlas": (container.atlas_vector_store, "technique"),
        }
        scores: dict[str, dict[str, list[float]]] = {n: {"rel": [], "unr": []} for n in stores}
        for group, texts in (("rel", RELATED), ("unr", UNRELATED)):
            for text in texts:
                vector = embedder.embed_query(text)
                cells = []
                for name, (store, kind) in stores.items():
                    score, label = _best(store, vector, kind=kind)
                    scores[name][group].append(score)
                    cells.append(f"{name}={score:.3f} {label[:40]}")
                print(f"{group} {text[:60]:<60} | " + " | ".join(cells))
        for name, s in scores.items():
            _report(name, s["rel"], s["unr"])
    finally:
        container.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
