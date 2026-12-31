"""Reads every answer before a guest does. Code does it, and it is strict: a number that isn't in the facts doesn't get out."""

import re
import unicodedata
from typing import Any

from nightdesk.forms import LANGUAGES

COMMON = {
    "en": "the and you your is are for with it at in on have will can to we of not this that there from they their about or please my no",
    "ms": "yang dan anda di ke untuk dengan ini itu boleh tidak sila akan pada dari ada kami saya tak nak ya lagi jangan kalau sudah tu ni"
    " kan pun macam orang esok malam nanti sekarang mana apa berapa rumah pintu tolong ye je kena sampai buka dah",
    "de": "der die das und sie ihr ist mit nicht bitte im den auf ein eine ich zu wir für von dem es sind hier kein noch wenn uns hab da"
    " jetzt nichts mehr gar wie was kann",
    "es": "el la los las y usted su es son para con no por en un una de del que lo le nos está al si hay pero puede mi muy cuándo dónde"
    " qué",
    "fr": "le la les et vous votre est sont pour avec pas ne dans un une des de du nous que il au on sur je mais ce si où ça cette elle"
    " mon à",
}
HOW_LONG = {"zh": 260, "ja": 340, "ko": 340}


def tidy(answer: str) -> str:
    """Plain characters for a plain phone: no bold signs, no hyphens and spaces that only look like the normal ones."""
    answer = re.sub(r"[\u2010\u2011\u2012\u2212]", "-", answer)
    answer = re.sub(r"[\u00a0\u2007\u2009\u202f]", " ", answer).replace("**", "")
    return re.sub(r"\s*\n\s*", "\n", answer).strip()


def spoken(text: str) -> str:
    """Which language is this? By its letters, or by its most common words. Empty if that isn't clear."""
    if re.search(r"[\uac00-\ud7af]", text):
        return "ko"
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\u4e00-\u9fff]{2}", text):
        return "zh"
    counts = _signs(text)
    first, second, *_ = sorted(counts, key=lambda language: -counts[language])
    return first if counts[first] >= max(2, 2 * counts[second] + 1) else ""


def is_english(text: str) -> bool:
    """Even "per night I guess? so 70 for us" is English enough, and needs no translation."""
    signs = _signs(text)
    return spoken(text) in ("en", "") and signs["en"] > max(count for language, count in signs.items() if language != "en")


def sentences(text: str) -> list[str]:
    """Takes a message apart. "Nr. 9" is no end of a sentence."""
    return [part for part in re.split(r"(?<=[。！？])\s*|(?<=[.!?])\s+(?!\d)|\s*\n\s*", text.strip()) if part]


def _signs(text: str) -> dict[str, int]:
    words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", text.lower())
    return {language: sum(word in common.split() for word in words) for language, common in COMMON.items()}


def is_in(text: str, language: str) -> bool:
    """Is an answer in this language, as far as code can tell?"""
    if language not in COMMON:
        return spoken(text) == language or language not in HOW_LONG
    signs = _signs(text)
    return spoken(text) not in HOW_LONG and signs[language] == max(signs.values())


WORDS = [
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
AS_DIGITS = {word: str(number) for words in (WORDS, MONTHS) for number, word in enumerate(words, 1)}
AS_DIGITS |= {"fifteen": "15", "twenty": "20", "thirty": "30", "forty": "40", "sixty": "60", "half": "30"}


def numbers(text: str) -> set[str]:
    """The groups of digits in a text: 13:00 is 13 and 00."""
    return {number.lstrip("0") or "0" for number in re.findall(r"\d+", unicodedata.normalize("NFKC", text))}


PAST_NOON = re.compile(r"\b(\d{1,2}|[a-z]+)(?:[:.]\d\d)?(?: o'?clock)?\s?(?:pm\b|p\.\s?m|in the (?:afternoon|evening)|at night)", re.I)


def known(text: str) -> set[str]:
    """Every number that somebody can take from an English text. "Four coins in December" holds a 4 and, for a Chinese guest, a 12. And
    three in the afternoon is 15:00."""
    past_noon = (AS_DIGITS.get(hour.lower(), hour) for hour in PAST_NOON.findall(text))
    hours = {str(int(hour) + 12) for hour in past_noon if hour.isdigit() and int(hour) < 12}
    return numbers(text) | {AS_DIGITS[word] for word in re.findall(r"[a-z]+", text.lower()) if word in AS_DIGITS} | {"1"} | hours


SECRET = re.compile(r"\b[a-z]+(?:-[a-z]+)+-\d+\b|(?<!\d)\d{4,6}(?!\d)", re.I)  # Passwords and codes: seven-knots-31, 7264 and 476302.


def problems(answer: str, plan: dict[str, Any], language: str, also_known: str, last_try: bool = False) -> list[str]:
    """What is wrong with this answer, in words that help the AI to write a better one. In the end, a square with a Korean name is better
    than an answer in English. A code with a wrong number never is."""
    if not re.search(r"\w", answer):
        return ["At least one line is empty. Every request needs one."]
    found = []
    facts, asks = (
        " ".join(part) for part in ([line for point in plan["points"] for line in point["tell"]], [p["asks"] for p in plan["points"]])
    )
    # Small numbers may come from the translated request: "drei Uhr" is 3. But the AI wrote that one, so it proves no code and no password.
    made_up = numbers(answer) - known(f"{facts} {asks}") - known(also_known)
    if made_up := made_up | {secret for secret in SECRET.findall(answer) if secret not in f"{facts} {also_known}"}:
        found.append(f"Nobody has told you these numbers, so leave them out: {', '.join(sorted(made_up))}. Never convert a time.")
    missing = [must for point in plan["points"] for must in point["must"] if not _holds(answer, must)]
    if missing and not (last_try and not numbers(" ".join(missing))):
        found.append(f"You forgot this. Copy it exactly: {', '.join(missing)}.")
    if AT_NIGHT.search(unicodedata.normalize("NFKC", answer)):
        found.append("12:30 is in the middle of the day, and not at night. Copy it exactly, and leave out the word for the morning.")
    if "farah" in answer.lower():
        found.append("Leave Farah out. What Farah does is added below your lines.")
    if not is_in(answer, language):
        found.append(f"It isn't in {LANGUAGES[language]}. Translate everything.")
    if len(answer) > HOW_LONG[language] if language in HOW_LONG else len(answer.split()) > 130:
        found.append("It is too long. Leave out what they don't need.")
    return found


AT_NIGHT = re.compile(
    r"(오전|午前|上午|凌晨|早上)\s*12\D|\b12([:.]\d\d)?\s?(am\b|a\.\s?m|pagi|uhr (morgens|nachts)|de la (mañana|madrugada)|du matin)", re.I
)
HOURS = r"\s?(?:uhr|h\b|heures?|時|时|点|點|시|am\b|a\.\s?m|pagi|petang|malam)"


def _holds(answer: str, must: str) -> bool:
    """Is a code, a price, a time or a word in the answer? 8:00 may also be written as 8 Uhr or 8時."""
    answer = unicodedata.normalize("NFKC", answer)
    if re.search(r"[a-z]", must):
        return must in answer
    digits = re.sub(r"\D", "", must)
    if re.search(r"(?<!\d)" + r"\D{0,2}".join(digits) + r"(?!\d)", answer):
        return True
    return must.endswith(":00") and re.search(rf"(?<!\d)0?{must[:-3]}{HOURS}", answer.lower()) is not None
