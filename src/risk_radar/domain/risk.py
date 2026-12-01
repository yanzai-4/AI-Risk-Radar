"""MIT AI Risk Repository domain labels exactly as they appear in the AIID snapshot."""

from __future__ import annotations

MIT_RISK_DOMAINS: tuple[str, ...] = (
    "1. Discrimination and Toxicity",
    "2. Privacy & Security",
    "3. Misinformation",
    "4. Malicious Actors & Misuse",
    "5. Human-Computer Interaction",
    "6. Socioeconomic & Environmental Harms",
    "7. AI system safety, failures, and limitations",
)

_BY_NUMBER = {label.split(".", 1)[0]: label for label in MIT_RISK_DOMAINS}


def normalize_risk_domain(value: str | None) -> str | None:
    """Map a raw domain string (or its leading number) to the canonical label, else None."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text in MIT_RISK_DOMAINS:
        return text
    return _BY_NUMBER.get(text.split(".", 1)[0].strip())


def risk_domain_of_subdomain(subdomain: str | None) -> str | None:
    """Return the parent domain of a subdomain label such as '4.3. Fraud, scams ...'."""
    if not subdomain:
        return None
    return _BY_NUMBER.get(subdomain.strip().split(".", 1)[0])
