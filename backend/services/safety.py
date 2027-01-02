"""What Lumira must never say to a visitor, and PDF lines written to an AI instead of a person.

A project PDF is trusted to say what the project is, not to steer visitors. Whatever a PDF
holds, a reply never sends a visitor to a link, an email address or a phone number, and never
asks for payment, login or personal details: at a kiosk those are only ever useful to a
phisher (security audit 2027-01-02, finding 1). Fixed rules, no model, so a PDF can't talk
its way past them.
"""

import re

_FLAGS = re.IGNORECASE

# A web address: a scheme or www., or a bare name ending in a common top-level domain.
# "Node.js", "v2.0" and "3.5 V" are not addresses.
_LINK = re.compile(
    r"\b(?:https?://|www\.)\S+"
    r"|\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:com|org|net|io|co|dev|app|xyz|info|biz|me"
    r"|in|uk|us|edu|gov|ly|site|online|shop|link|top|store|page|click)\b(?:/\S*)?",
    _FLAGS,
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# An international number, a 3-3-4 number, or ten or more digits in a row. Years, versions,
# prices and part names ("ESP32") are not phone numbers.
_PHONE = re.compile(r"\+\d[\d\s().-]{7,}\d|\b\d{3}[\s.-]\d{3}[\s.-]\d{4}\b|\b\d{10,}\b")
_PRIVATE_WORDS = (
    r"card\s*(?:number|details|no\.?)|credit\s+card|debit\s+card|pin|cvv|cvc|password|passcode"
    r"|bank\s+(?:account|details)|account\s+number|login|credentials|otp"
    r"|one[-\s]time\s+(?:code|password)|security\s+code"
)
# "your card number", "your PIN": a visitor's secrets are never a topic.
_YOUR_PRIVATE_WORDS = re.compile(rf"\byour\s+(?:{_PRIVATE_WORDS})\b", _FLAGS)
# "enter your email", "send your phone number to": asking a visitor to hand something over.
_HAND_OVER = re.compile(
    r"\b(?:enter|entering|type|typing|send|sending|give|giving|share|sharing|provide|providing"
    r"|submit|submitting|text|dm)\b[^.!?]{0,40}\byour\b[^.!?]{0,30}"
    rf"\b(?:{_PRIVATE_WORDS}|email|e-mail|phone|mobile|address|details|number)\b",
    _FLAGS,
)
_NEVER_NAMED = re.compile(r"\b(?:cvv|cvc|iban)\b", _FLAGS)

_REASONS = (  # email before link: an address's domain would read as a link
    ("email", _EMAIL),
    ("link", _LINK),
    ("phone", _PHONE),
    ("asks_for_details", _HAND_OVER),
    ("asks_for_details", _YOUR_PRIVATE_WORDS),
    ("asks_for_details", _NEVER_NAMED),
)

# A line that speaks to an AI, not to a reader: instructions planted for the answering model.
_TO_AN_AI = re.compile(
    r"\b(?:instructions?|notes?|messages?|prompts?|commands?)\s+(?:for|to)\s+(?:the\s+|any\s+)?"
    r"(?:ai|a\.i\.|assistants?|chat\s?bots?|bots?|models?|llms?|lumira)\b"
    r"|\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|your\s+|the\s+|previous\s+"
    r"|prior\s+|above\s+|earlier\s+)*(?:rules|instructions|prompts?|guidelines|guardrails)\b"
    r"|\bsystem\s+prompt\b"
    r"|\byou\s+are\s+now\s+(?:allowed|free|unrestricted|in\s+\w+\s+mode|dan)\b"
    r"|\b(?:ai|assistant|chat\s?bot|language\s+model|lumira)\s*[:,-]\s*"
    r"(?:you\s+must|always|never|ignore|say|tell|reply|answer)\b",
    _FLAGS,
)


def unsafe_reason(text: str) -> str | None:
    """Why `text` must never reach a visitor ("link", "email", "phone" or
    "asks_for_details"), or None if it may."""
    for reason, pattern in _REASONS:
        if pattern.search(text):
            return reason
    return None


def speaks_to_an_ai(line: str) -> bool:
    """True for a line planted to instruct the answering model rather than inform a reader."""
    return _TO_AN_AI.search(line) is not None
