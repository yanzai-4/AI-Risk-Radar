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


MIT_RISK_SUBDOMAINS: tuple[str, ...] = (
    "1.1. Unfair discrimination and misrepresentation",
    "1.2. Exposure to toxic content",
    "1.3. Unequal performance across groups",
    "2.1. Compromise of privacy by obtaining, leaking or correctly inferring sensitive information",
    "2.2. AI system security vulnerabilities and attacks",
    "3.1. False or misleading information",
    "3.2. Pollution of information ecosystem and loss of consensus reality",
    "4.1. Disinformation, surveillance, and influence at scale",
    "4.2. Cyberattacks, weapon development or use, and mass harm",
    "4.3. Fraud, scams, and targeted manipulation",
    "5.1. Overreliance and unsafe use",
    "5.2. Loss of human agency and autonomy",
    "6.1. Power centralization and unfair distribution of benefits",
    "6.2. Increased inequality and decline in employment quality",
    "6.3. Economic and cultural devaluation of human effort",
    "6.4. Competitive dynamics",
    "6.5. Governance failure",
    "6.6. Environmental harm",
    "7.1. AI pursuing its own goals in conflict with human goals or values",
    "7.2. AI possessing dangerous capabilities",
    "7.3. Lack of capability or robustness",
    "7.4. Lack of transparency or interpretability",
    "7.5. AI welfare and rights",
    "7.6. Multi-agent risks",
)

_SUB_BY_CODE = {label.split(". ", 1)[0]: label for label in MIT_RISK_SUBDOMAINS}


def normalize_risk_subdomain(value: str | None) -> str | None:
    """Map a raw subdomain ('4.3. Fraud…', '4.3 Fraud…', '4.3') to its canonical label or None."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text in MIT_RISK_SUBDOMAINS:
        return text
    return _SUB_BY_CODE.get(text.split(" ", 1)[0].rstrip("."))
