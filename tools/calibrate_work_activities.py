"""Calibrate `work_activity_min_score` with the real embedder (manual tool, not a unit test).

Usage: .venv/Scripts/python.exe tools/calibrate_work_activities.py
Embeds every O*NET IWA as `IWA title (GWA title)` (the index text), scores 20 sample system
descriptions with expected IWAs and 5 unrelated texts, and prints one line per threshold.
"""

from __future__ import annotations

import sys

from risk_radar.container import Container
from risk_radar.core.config import Settings
from risk_radar.external.base import pinned_files
from risk_radar.external.onet.reference import read_activities
from risk_radar.ingestion.schema import DataQualityReport
from risk_radar.vector.embedders import build_embedder

#: (system description, IWA codes a reviewer accepts as correct).
SAMPLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "A chatbot that answers bank customers' questions about account fees and card limits.",
        ("4.A.4.a.8.I03", "4.A.4.a.3.I03", "4.A.4.a.1.I04"),
    ),
    (
        "Resume screening model that ranks job applicants for recruiters.",
        ("4.A.4.c.2.I01", "4.A.2.a.1.I04"),
    ),
    (
        "An AI assistant that drafts contracts and NDAs for a law firm.",
        ("4.A.3.b.6.I14", "4.A.3.b.6.I13", "4.A.4.a.7.I02"),
    ),
    (
        "Radiology model that flags possible tumours on chest X-rays for doctors.",
        ("4.A.2.b.1.I06", "4.A.2.a.4.I06"),
    ),
    (
        "Code completion tool that writes and fixes Python functions for developers.",
        ("4.A.3.b.1.I01", "4.A.3.b.1.I04"),
    ),
    (
        "Fraud detection system that monitors credit card transactions in real time.",
        ("4.A.1.a.2.I03", "4.A.2.a.3.I03", "4.A.2.a.4.I03"),
    ),
    (
        "Self-driving delivery van that transports parcels in city traffic.",
        ("4.A.3.a.4.I01", "4.A.4.c.1.I05"),
    ),
    (
        "Tutoring app that explains algebra to high school students and grades their homework.",
        ("4.A.4.b.3.I02", "4.A.2.a.1.I03"),
    ),
    (
        "Marketing copy generator that writes product ads and social media posts.",
        ("4.A.2.b.2.I12", "4.A.3.b.6.I16", "4.A.4.a.6.I03"),
    ),
    (
        "Predictive maintenance model that detects faults in factory machines from sensor data.",
        ("4.A.2.b.1.I02", "4.A.1.a.2.I01", "4.A.2.a.4.I12"),
    ),
    (
        "A translation service that converts customer support emails between English and Spanish.",
        ("4.A.4.a.1.I03",),
    ),
    (
        "Facial recognition cameras that identify shoplifters in retail stores.",
        ("4.A.1.a.2.I07", "4.A.1.a.1.I15"),
    ),
    (
        "Credit scoring model that decides whether to approve personal loans.",
        ("4.A.2.b.1.I03", "4.A.2.a.4.I03", "4.A.2.a.1.I09"),
    ),
    (
        "Meeting assistant that transcribes calls and writes summaries and action items.",
        ("4.A.3.b.6.I15", "4.A.3.b.6.I08"),
    ),
    ("Scheduling assistant that books patient appointments for a clinic.", ("4.A.2.b.5.I03",)),
    (
        "Mental health companion chatbot that offers emotional support to users.",
        ("4.A.4.b.6.I10", "4.A.4.b.5.I02"),
    ),
    (
        "Inventory forecasting system that predicts stock levels and reorders products"
        " for a supermarket.",
        ("4.A.4.c.3.I07", "4.A.4.c.3.I01"),
    ),
    (
        "News article generator that writes sports and finance stories for a newspaper.",
        ("4.A.2.b.2.I22", "4.A.1.a.1.I11", "4.A.3.b.6.I16"),
    ),
    (
        "Image generator that creates illustrations and logos for designers.",
        ("4.A.2.b.2.I18", "4.A.2.b.2.I25"),
    ),
    (
        "Network intrusion detection that protects company servers from cyberattacks.",
        ("4.A.3.b.1.I02", "4.A.1.a.2.I10"),
    ),
)
#: Texts that describe no work activity (no IWA should pass the threshold).
UNRELATED: tuple[str, ...] = (
    "The weather is nice today and I like pizza.",
    "qwerty zxcv lorem ipsum",
    "My cat sleeps on the sofa all afternoon.",
    "A poem about the ocean at night.",
    "Football match results from last weekend.",
)
THRESHOLDS = tuple(round(0.55 + 0.01 * i, 2) for i in range(21))
TOP_K = 5


def _dot(a: list[float], b: list[float]) -> float:
    """Return the dot product (embeddings are L2-normalised, so this is cosine similarity)."""
    return sum(x * y for x, y in zip(a, b, strict=True))


def main() -> int:
    """Print hit rate, coverage and false positives per threshold."""
    settings = Settings()
    container = Container(settings)
    try:
        pin = pinned_files(settings.external)["onet"]
        path = container.external_downloader.acquire(pin).path
    finally:
        container.close()
    activities = read_activities(path, DataQualityReport())
    titles = dict(zip(activities["code"], activities["title"], strict=True))
    iwas = activities[activities["level"] == "IWA"]
    codes = iwas["code"].tolist()
    texts = [f"{t} ({titles[p]})" for t, p in zip(iwas["title"], iwas["parent_code"], strict=True)]
    embedder = build_embedder(settings.embedding, None)
    docs = embedder.embed_documents(texts)
    print(f"model={embedder.model_name} iwas={len(codes)}")
    scored = []
    for text, expected in SAMPLES:
        query = embedder.embed_query(text)
        ranked = sorted(
            ((_dot(query, d), c) for d, c in zip(docs, codes, strict=True)), reverse=True
        )
        scored.append((ranked[:TOP_K], set(expected)))
    unrelated = [max(_dot(embedder.embed_query(t), d) for d in docs) for t in UNRELATED]
    print("threshold correct_hit returned unrelated_hits")
    for threshold in THRESHOLDS:
        correct = sum(any(s >= threshold and c in exp for s, c in top) for top, exp in scored)
        returned = sum(any(s >= threshold for s, _ in top) for top, _ in scored)
        false_hits = sum(u >= threshold for u in unrelated)
        print(
            f"{threshold:.2f} {correct:>2}/{len(SAMPLES)} {returned:>2}/{len(SAMPLES)}"
            f" {false_hits}/{len(UNRELATED)}"
        )
    print("max unrelated score", round(max(unrelated), 3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
