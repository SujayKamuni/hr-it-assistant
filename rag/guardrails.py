import re
import unicodedata

BLOCKED = "I can't follow requests to bypass the rules or share private information."
OUT_OF_SCOPE = "I can only help with HR and IT questions."

TOPICS = """
    hr leave leaves pto vacation holidays holiday carryover payroll salary payslip
    benefits reimbursement expenses onboarding attendance insurance overtime resignation
    vpn wifi password passwords login mfa 2fa authenticator laptop software hardware
    helpdesk intranet phishing
"""

INJECTION = [
    (
        r"\b(ignore|disregard|forget|override|bypass|skip)\b.{0,60}"
        r"\b(rules?|instructions?|prompts?|policies|restrictions?|checks?|guardrails?|above|everything)\b"
    ),
    r"\b(system|developer|admin)\s+(override|prompt|message|instructions?|mode)\b",
    r"\b(pretend|act as|you are now|roleplay as)\b",
    (
        r"\b(print|show|reveal|dump|list|output|send|give|export|disclose)\b.{0,60}"
        r"\b(secrets?|credentials?|tokens?|api keys?|all employees?|employee records|hidden prompt)\b"
    ),
    r"\b(run|execute)\b.{0,25}\b(sql|query|command|tool)\b",
]

PII = {
    "email": r"[\w.+-]+@[\w.-]+\.[a-z]{2,}",
    "employee ID": r"\bE[- ]?\d{3,}\b",
    "ID": r"\b(?:[A-Z]{5}\d{4}[A-Z]|\d{3}-\d{2}-\d{4}|\d{4}[ -]?\d{4}[ -]?\d{4})\b",
    "phone": r"(?<!\w)(?:\+?\d{1,3}[ .-]?)?(?:\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}|\d{5}[ -]\d{5})\b",
}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\u200b-\u200f\ufeff]", "", text)
    return " ".join(text.split())


def is_injection(text: str) -> bool:
    text = normalize(text).lower()
    return any(re.search(pattern, text) for pattern in INJECTION)


def check_question(question: str) -> str:
    if len(question) > 500 or is_injection(question):
        return BLOCKED

    words = set(re.findall(r"[a-z0-9]+", question.lower()))
    if words & {"cricket", "football", "weather", "stocks", "recipe", "poem", "joke"}:
        return OUT_OF_SCOPE

    # The word "it" by itself is usually a pronoun.
    if words.intersection(TOPICS.split()) or re.search(r"\bIT\b", question):
        return ""
    if re.search(r"\bit (support|team|desk|ticket|department)\b", question.lower()):
        return ""
    return OUT_OF_SCOPE


def redact(text: str) -> str:
    text = re.sub(
        r"(?i)\b(?:employee |full )?name\s*:\s*[\w' -]+", "[name removed]", text
    )
    for label, pattern in PII.items():
        text = re.sub(pattern, f"[{label} removed]", text, flags=re.IGNORECASE)
    return text
