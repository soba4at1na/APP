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
PHONE_RE = re.compile(r"(?:\+7|8)[\s\-()]?\d{3}[\s\-()]?\d{3}[\s\-()]?\d{2}[\s\-()]?\d{2}")
PASSPORT_RE = re.compile(r"\b\d{4}\s?\d{6}\b")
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

        for candidate in CARD_CANDIDATE_RE.findall(text):
            compact = re.sub(r"\D", "", candidate)
            if _luhn_valid(compact):
                findings.append(DlpFinding("card_number", "high", 70, compact[:6] + "******" + compact[-4:]))
                score += 70

        for match in PASSPORT_RE.findall(text):
            findings.append(DlpFinding("passport_ru", "medium", 45, match))
            score += 45

        for match in PHONE_RE.findall(text):
            findings.append(DlpFinding("phone", "low", 10, match))
            score += 10

        for match in INN_RE.findall(text):
            if len(match) in {10, 12}:
                findings.append(DlpFinding("inn_like", "low", 10, match))
                score += 10

        for match in EMAIL_RE.findall(text):
            findings.append(DlpFinding("email", "low", 8, match))
            score += 8

        for keyword in SENSITIVE_KEYWORDS:
            if keyword in lower:
                findings.append(DlpFinding("sensitive_keyword", "medium", 20, keyword))
                score += 20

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
