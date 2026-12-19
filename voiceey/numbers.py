"""Spell out numbers for the offline voices, which cannot read digits.

Hindi uses its own table (num2words has no Hindi); other languages use
num2words when it supports them, and are left unchanged otherwise.
Works with ASCII digits and native digits (२५, ২৫, ...)."""
from __future__ import annotations

import re

_HI_0_99 = (
    "शून्य एक दो तीन चार पाँच छह सात आठ नौ "
    "दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
    "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस "
    "तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस "
    "चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास "
    "पचास इक्यावन बावन तिरेपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ "
    "साठ इकसठ बासठ तिरेसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर "
    "सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी "
    "अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी "
    "नब्बे इक्यानवे बानवे तिरानवे चौरानवे पंचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे"
).split()
assert len(_HI_0_99) == 100


def _hindi_int(n: int) -> str:
    if n < 100:
        return _HI_0_99[n]
    parts = []
    for size, word in ((10**7, "करोड़"), (10**5, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        if n >= size:
            parts.append(f"{_hindi_int(n // size)} {word}")
            n %= size
    if n:
        parts.append(_HI_0_99[n])
    return " ".join(parts)


def _say_number(raw: str, lang2: str) -> str | None:
    digits = raw.replace(",", "")
    whole, _, frac = digits.partition(".")
    # long digit strings (phone numbers, ids) or leading zeros: read digit by digit
    by_digit = len(whole) > 9 or (len(whole) > 1 and whole.startswith(("0", "०", "০")))
    if lang2 == "hi":
        if by_digit:
            return " ".join(_HI_0_99[int(d)] for d in whole)
        out = _hindi_int(int(whole))
        if frac:
            out += " दशमलव " + " ".join(_HI_0_99[int(d)] for d in frac)
        return out
    try:
        from num2words import num2words
        if by_digit:
            return " ".join(num2words(int(d), lang=lang2) for d in whole)
        value = float(f"{int(whole)}.{frac.translate(_ASCII)}") if frac else int(whole)
        return num2words(value, lang=lang2)
    except (NotImplementedError, ValueError, OverflowError, ImportError, KeyError):
        return None


# map any Unicode decimal digit to ASCII
_ASCII = {ord(c): str(int(c)) for c in "०१२३४५६७८९০১২৩৪৫৬৭৮৯"}
_NUM = re.compile(r"\d+(?:,\d+)*(?:\.\d+)?")


def expand(text: str, lang2: str | None) -> str:
    if not lang2:
        return text

    def repl(m: re.Match) -> str:
        said = _say_number(m.group(0), lang2)
        return f" {said} " if said else m.group(0)

    return re.sub(r"\s{2,}", " ", _NUM.sub(repl, text)).strip()
