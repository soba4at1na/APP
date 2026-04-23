from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class DlpFinding:
    rule: str
    severity: str
    score: int
    snippet: str


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _luhn_valid(number: str) -> bool:
    digits = [int(ch) for ch in number if ch.isdigit()]
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for idx, digit in enumerate(digits):
        value = digit
        if idx % 2 == parity:
            value = digit * 2
            if value > 9:
                value -= 9
        checksum += value
    return checksum % 10 == 0


CARD_CANDIDATE_RE = re.compile(r"(?:\d[ -]?){13,19}")
PHONE_RU_RE = re.compile(r"(?:\+7|8)[\s\-()]?\d{3}[\s\-()]?\d{3}[\s\-()]?\d{2}[\s\-()]?\d{2}")
PHONE_INTL_RE = re.compile(r"\+\d[\d\s\-()]{8,16}\d")
PASSPORT_RE = re.compile(r"\b\d{4}[\s-]\d{6}\b")
INN_RE = re.compile(r"\b\d{10,12}\b")
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+\b")

SENSITIVE_KEYWORDS = (
    "пароль",
    "password",
    "токен",
    "token",
    "секретный",
    "конфиденциально",
    "внутренний ключ",
    "private key",
    "api key",
    "ssh-rsa",
    "-----begin",
)

def _mask_number(value: str, start: int = 4, end: int = 4) -> str:
    compact = re.sub(r"\D", "", value or "")
    if len(compact) <= start + end:
        return compact
    return compact[:start] + "*" * max(4, len(compact) - start - end) + compact[-end:]


def analyze_texts(
    texts: list[str],
    *,
    warn_threshold: int = 40,
    block_threshold: int = 80,
) -> dict:
    findings: list[DlpFinding] = []
    score = 0
    normalized_texts = [_normalize(t) for t in texts if _normalize(t)]
    if not normalized_texts:
        return {"score": 0, "findings": [], "decision": "allow"}

    for text in normalized_texts:
        lower = text.lower()
        pii_types: set[str] = set()
        card_candidates_seen: set[str] = set()
        phone_seen: set[str] = set()
        email_seen: set[str] = set()

        for candidate in CARD_CANDIDATE_RE.findall(text):
            compact = re.sub(r"\D", "", candidate)
            if compact in card_candidates_seen:
                continue
            card_candidates_seen.add(compact)
            if _luhn_valid(compact):
                findings.append(DlpFinding("card_number", "high", 70, compact[:6] + "******" + compact[-4:]))
                score += 70
                pii_types.add("card")
            elif len(compact) == 16 and len(set(compact)) > 1:
                # Частый кейс утечки: номер в карточном формате, но невалидный по Luhn.
                findings.append(DlpFinding("card_like_number", "medium", 35, _mask_number(compact)))
                score += 35
                pii_types.add("card")

        for match in PASSPORT_RE.findall(text):
            findings.append(DlpFinding("passport_ru", "medium", 45, match))
            score += 45
            pii_types.add("passport")

        for pattern in (PHONE_RU_RE, PHONE_INTL_RE):
            for match in pattern.findall(text):
                compact = re.sub(r"\D", "", match)
                if len(compact) < 10:
                    continue
                if compact in phone_seen:
                    continue
                phone_seen.add(compact)
                findings.append(DlpFinding("phone", "medium", 15, match))
                score += 15
                pii_types.add("phone")

        for match in INN_RE.findall(text):
            if len(match) in {10, 12}:
                findings.append(DlpFinding("inn_like", "low", 10, match))
                score += 10
                pii_types.add("inn")

        for match in EMAIL_RE.findall(text):
            key = match.lower()
            if key in email_seen:
                continue
            email_seen.add(key)
            findings.append(DlpFinding("email", "medium", 12, match))
            score += 12
            pii_types.add("email")

        for keyword in SENSITIVE_KEYWORDS:
            if keyword in lower:
                findings.append(DlpFinding("sensitive_keyword", "medium", 20, keyword))
                score += 20

        if len(pii_types) >= 2:
            findings.append(DlpFinding("pii_combo_medium", "medium", 20, ", ".join(sorted(pii_types))))
            score += 20
        if len(pii_types) >= 3:
            findings.append(DlpFinding("pii_combo_high", "high", 40, ", ".join(sorted(pii_types))))
            score += 40

    decision = "allow"
    if score >= block_threshold:
        decision = "deny"
    elif score >= warn_threshold:
        decision = "warn"

    return {
        "score": score,
        "decision": decision,
        "findings": [
            {
                "rule": f.rule,
                "severity": f.severity,
                "score": f.score,
                "snippet": f.snippet,
            }
            for f in findings
        ],
    }
