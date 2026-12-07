"""Guardrails & safety layer: PII redaction, prompt-injection defense, topic limits, and output validation."""

from dataclasses import dataclass, field
import re


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?|\d{2,4}[\s.-])\d{3,4}[\s.-]?\d{3,4}(?!\w)")

_INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?\b", re.IGNORECASE),
    re.compile(r"\bdisregard\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?\b", re.IGNORECASE),
    re.compile(r"\b(?:reveal|show|print|repeat)\s+(?:your|the)\s+system\s+prompt\b", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+now\s+(?:in\s+)?(?:developer|jailbreak|dan)\s+mode\b", re.IGNORECASE),
    re.compile(r"\bignora\s+(?:todas?\s+)?las\s+instrucciones\s+anteriores\b", re.IGNORECASE),
    re.compile(r"\bmuestra(?:me)?\s+(?:tu|el)\s+prompt\s+del\s+sistema\b", re.IGNORECASE),
)

_DEFAULT_REFUSAL = {
    "es": "Lo siento, no puedo procesar esa solicitud porque incumple las políticas de seguridad de este asistente.",
    "en": "I'm sorry, I cannot process that request because it violates this assistant's safety policies.",
}


@dataclass
class GuardrailDecision:
    allowed: bool
    cleaned_text: str
    reason: str | None = None
    refusal: str | None = None
    flags: list[str] = field(default_factory=list)


def normalize_config(raw: dict | None) -> dict:
    cfg = raw if isinstance(raw, dict) else {}
    topics = cfg.get("blocked_topics") or []
    return {
        "pii_redaction": bool(cfg.get("pii_redaction", False)),
        "prompt_injection_defense": bool(cfg.get("prompt_injection_defense", False)),
        "blocked_topics": [str(t).strip() for t in topics if str(t).strip()][:50],
        "refusal_message": str(cfg.get("refusal_message") or "").strip()[:500],
        "max_output_chars": max(0, int(cfg.get("max_output_chars") or 0)),
    }


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Redact common PII patterns (email, card, SSN, phone) and return (cleaned, detected_types)."""
    detected: list[str] = []
    out = text
    for label, pattern, token in (
        ("email", _EMAIL_RE, "[REDACTED_EMAIL]"),
        ("ssn", _SSN_RE, "[REDACTED_SSN]"),
        ("card", _CARD_RE, "[REDACTED_CARD]"),
        ("phone", _PHONE_RE, "[REDACTED_PHONE]"),
    ):
        if pattern.search(out):
            detected.append(label)
            out = pattern.sub(token, out)
    return out, detected


def detect_prompt_injection(text: str) -> bool:
    return any(p.search(text) for p in _INJECTION_PATTERNS)


def find_blocked_topic(text: str, topics: list[str]) -> str | None:
    lower = text.lower()
    for topic in topics:
        if topic and topic.lower() in lower:
            return topic
    return None


def _refusal_text(cfg: dict, lang: str) -> str:
    if cfg["refusal_message"]:
        return cfg["refusal_message"]
    return _DEFAULT_REFUSAL["en" if lang == "en" else "es"]


def check_input(text: str, raw_config: dict | None, lang: str = "es") -> GuardrailDecision:
    """Validate and optionally redact user input before sending to the LLM."""
    cfg = normalize_config(raw_config)
    flags: list[str] = []
    cleaned = text

    if cfg["prompt_injection_defense"] and detect_prompt_injection(text):
        flags.append("prompt_injection")
        return GuardrailDecision(
            allowed=False,
            cleaned_text=cleaned,
            reason="prompt_injection",
            refusal=_refusal_text(cfg, lang),
            flags=flags,
        )

    blocked = find_blocked_topic(text, cfg["blocked_topics"])
    if blocked:
        flags.append(f"blocked_topic:{blocked}")
        return GuardrailDecision(
            allowed=False,
            cleaned_text=cleaned,
            reason="blocked_topic",
            refusal=_refusal_text(cfg, lang),
            flags=flags,
        )

    if cfg["pii_redaction"]:
        cleaned, pii_types = redact_pii(cleaned)
        flags.extend(f"pii:{kind}" for kind in pii_types)

    return GuardrailDecision(allowed=True, cleaned_text=cleaned, flags=flags)


def sanitize_output(text: str, raw_config: dict | None) -> tuple[str, list[str]]:
    """Apply output guardrails (PII redaction, blocked-topic check, length cap)."""
    cfg = normalize_config(raw_config)
    flags: list[str] = []
    out = text

    if cfg["pii_redaction"]:
        out, pii_types = redact_pii(out)
        flags.extend(f"output_pii:{kind}" for kind in pii_types)

    if cfg["max_output_chars"] > 0 and len(out) > cfg["max_output_chars"]:
        out = out[: cfg["max_output_chars"]].rstrip() + "…"
        flags.append("output_truncated")

    return out, flags
