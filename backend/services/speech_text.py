"""Turns an answer into what should be said aloud. The text on screen is never changed.

The voice misreads digits and symbols ("3.5" comes out as "3 5"), so numbers, units and
currency become words, and formatting that makes no sense aloud is dropped.
"""

import re
import unicodedata

_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
_SCALES = ((10**9, "billion"), (10**6, "million"), (1000, "thousand"))

# symbol: (one, many). Case matters: mA is not MA.
_UNITS = {
    "%": ("percent", "percent"),
    "km": ("kilometer", "kilometers"),
    "m": ("meter", "meters"),
    "cm": ("centimeter", "centimeters"),
    "mm": ("millimeter", "millimeters"),
    "kg": ("kilogram", "kilograms"),
    "mg": ("milligram", "milligrams"),
    "V": ("volt", "volts"),
    "mV": ("millivolt", "millivolts"),
    "mA": ("milliamp", "milliamps"),
    "mAh": ("milliamp hour", "milliamp hours"),
    "W": ("watt", "watts"),
    "kW": ("kilowatt", "kilowatts"),
    "Hz": ("hertz", "hertz"),
    "kHz": ("kilohertz", "kilohertz"),
    "MHz": ("megahertz", "megahertz"),
    "GHz": ("gigahertz", "gigahertz"),
    "dB": ("decibel", "decibels"),
    "ms": ("millisecond", "milliseconds"),
    "KB": ("kilobyte", "kilobytes"),
    "MB": ("megabyte", "megabytes"),
    "GB": ("gigabyte", "gigabytes"),
    "TB": ("terabyte", "terabytes"),
}
_CURRENCIES = {
    "$": ("dollar", "dollars"),
    "₹": ("rupee", "rupees"),
    "€": ("euro", "euros"),
    "£": ("pound", "pounds"),
}

# Not inside a name such as ESP32 or a version such as 1.2.3.
_DIGITS = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\.?\d)"
_NUMBER = rf"(?<![\w.,]){_DIGITS}"
_UNIT = "|".join(sorted(map(re.escape, _UNITS), key=len, reverse=True))
_CURRENCY = "".join(map(re.escape, _CURRENCIES))


def for_speech(text: str) -> str:
    """Returns "" when there is nothing to say."""
    text = _drop_formatting(text)
    text = _say_numbers(text)
    text = text.replace(" & ", " and ")
    text = re.sub(r"[{}()\[\]<>|\\/@#$%^&*_~=+]", " ", text)
    text = "".join(" " if unicodedata.category(char) == "So" else char for char in text)  # emoji
    text = re.sub(r"([.!?]){2,}", r"\1", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r" ([.,:;!?])", r"\1", text)
    text = re.sub(r"^[\s.,:;!?]+", "", text).strip()
    return text if any(char.isalnum() for char in text) else ""


def _drop_formatting(text: str) -> str:
    text = re.sub(r"#{1,6}\s+", "", text)
    text = re.sub(r"\*{1,3}(.+?)\*{1,3}", r"\1", text)
    text = re.sub(r"`{1,3}[^`]*`{1,3}", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # links
    text = re.sub(r"^\s*[-•*]\s+", "", text, flags=re.MULTILINE)
    return re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)


def _say_numbers(text: str) -> str:
    text = re.sub(
        rf"([{_CURRENCY}])\s?({_DIGITS})"
        r"(\s(?:thousand|million|billion|lakh|crore))?",
        lambda m: f"{_words(m[2])}{m[3] or ''} {_plural(_CURRENCIES[m[1]], m[2] + (m[3] or ''))}",
        text,
    )
    text = re.sub(
        rf"({_NUMBER})\s?°\s?([CF])\b",
        lambda m: f"{_words(m[1])} degrees {'Celsius' if m[2] == 'C' else 'Fahrenheit'}",
        text,
    )
    text = re.sub(r"(?<![\d:])(\d{1,2}):00(?![\d:])", r"\1 o'clock", text)
    text = re.sub(r"(?<![\d:])(\d{1,2}):(\d{2})(?![\d:])", r"\1 \2", text)
    text = re.sub(r"(?<!\S)-(?=\d)", "minus ", text)
    # 10-20 is a range; 2024-12-10 and 555-12-34 are not.
    text = re.sub(
        r"(?<![\w.,-])(\d[\d,.]*)\s?[-–—]\s?(\d[\d,.]*)(?![\d]|[-–—]\d)", r"\1 to \2", text
    )
    text = re.sub(
        rf"({_NUMBER})\s?({_UNIT})(?!\w)",
        lambda m: f"{_words(m[1])} {_plural(_UNITS[m[2]], m[1])}",
        text,
    )
    return re.sub(rf"{_NUMBER}(?!\w)", lambda m: _words(m[0], may_be_year=True), text)


def _plural(names: tuple[str, str], number: str) -> str:
    return names[0] if number == "1" else names[1]


def _words(number: str, *, may_be_year: bool = False) -> str:
    whole, _, fraction = number.partition(".")
    if fraction:
        digits = " ".join(_ONES[int(digit)] for digit in fraction)
        return f"{_cardinal(int(whole.replace(',', '')))} point {digits}"
    if "," not in whole:
        if len(whole) >= 10 or (len(whole) > 1 and whole[0] == "0"):  # phone numbers, codes
            return " ".join(_ONES[int(digit)] for digit in whole)
        if may_be_year and 1900 <= int(whole) <= 2099:
            return _year(int(whole))
    value = int(whole.replace(",", ""))
    if value >= 10**12:
        return " ".join(_ONES[int(digit)] for digit in whole.replace(",", ""))
    return _cardinal(value)


def _year(year: int) -> str:
    century, rest = divmod(year, 100)
    if 2000 <= year <= 2009:
        return _cardinal(year)
    if rest == 0:
        return f"{_cardinal(century)} hundred"
    return f"{_cardinal(century)} {'oh ' if rest < 10 else ''}{_cardinal(rest)}"


def _cardinal(value: int) -> str:
    if value < 20:
        return _ONES[value]
    if value < 100:
        tens, ones = divmod(value, 10)
        return _TENS[tens] + (f"-{_ONES[ones]}" if ones else "")
    if value < 1000:
        hundreds, rest = divmod(value, 100)
        return f"{_ONES[hundreds]} hundred" + (f" and {_cardinal(rest)}" if rest else "")
    for size, name in _SCALES:
        if value >= size:
            count, rest = divmod(value, size)
            joiner = " and " if 0 < rest < 100 else " "
            return f"{_cardinal(count)} {name}" + (joiner + _cardinal(rest) if rest else "")
    raise AssertionError("unreachable")
