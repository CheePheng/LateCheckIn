"""Finds facts in an answer: codes, phone numbers, times and prices, in eight languages."""

import re
import unicodedata

LANGUAGES = ("en", "ms", "zh", "de", "es", "fr", "ja", "ko")

COMMON = {
    "en": "the and you your is are of for with this that please it at in on have will can not we to be if from now here there i they"
    " what who when how was has had do don't or but so",
    "ms": "yang dan anda awak saya di ke untuk dengan ini itu boleh tidak sila akan pada dari ada adalah tak kami telah jika atau juga"
    " maaf sudah sedang bila tetapi hanya lagi semua jangan pukul mereka dia",
    "de": "der die das und sie ihr ist sind für mit nicht bitte im den auf ein eine ich wir von zu dem bis haben kann werden wenn wird wurde"
    " gerade nur noch auch ihnen ihre man nach aus dort hier kein keine es ab um",
    "es": "el la los las y usted su es son para con no por favor en un una de del que le hasta puede si está hay se al lo les pero ya también"
    " aquí ahora más este esta están",
    "fr": "le la les et vous votre est sont pour avec pas ne dans un une des du que il vous de au jusqu'à peut si sur je nous ce cette mais"
    " ici plus vos elle été sera à",
}
LETTERS = {"de": "äöüß", "es": "ñ¿¡", "fr": "çèêœ"}
WORDS = {language: set(words.split()) for language, words in COMMON.items()}

DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
HOUR = "点點時时시"


def plain(text: str) -> str:
    """Small letters, normal digits, one kind of hyphen, apostrophe and space."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[\u2010-\u2015\u2212\u00ad]", "-", text)
    text = re.sub(r"[\u2018\u2019\u02bc]", "'", text)
    return re.sub(r"[\s*_`]+", " ", text)


def language(text: str) -> str:
    """The language of an answer, by its letters and its most common words. "?" if there is too little to tell."""
    if re.search(r"[\uac00-\ud7af]", text):
        return "ko"
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if len(re.findall(r"[\u4e00-\u9fff]", text)) >= 4:
        return "zh"
    text = plain(text)
    words = re.findall(r"[a-zà-ÿ']+", text)
    signs = {name: sum(w in common for w in words) + sum(c in LETTERS.get(name, "") for c in text) for name, common in WORDS.items()}
    likely = max(signs, key=lambda name: signs[name])
    return likely if signs[likely] else "?"


def has_digits(text: str, digits: str) -> bool:
    """A code or a phone number, however it is grouped, but not as a part of a longer number."""
    return re.search(r"(?<!\d)" + r"[ \-.()/]*".join(digits) + r"(?!\d)", plain(text)) is not None


def has_number(text: str, number: str) -> bool:
    return re.search(rf"(?<!\d)(?<!\d[.,:]){re.escape(number)}(?:[.,]00)?(?![\d:]|[.,]\d)", plain(text)) is not None


def _chinese_hours(text: str) -> str:
    """Turns 十二点 into 12点, so that one pattern finds both."""

    def number(match: re.Match[str]) -> str:
        word = match[1]
        tens, _, ones = word.partition("十")
        if "十" in word:
            return str((DIGITS.get(tens, 1)) * 10 + DIGITS.get(ones, 0))
        return "".join(str(DIGITS[c]) for c in word)

    return re.sub(rf"([零〇一二两兩三四五六七八九十]+)(?=[{HOUR}])", number, text)


CLOCK = re.compile(
    rf"(?<!\d)(?<!\d[.,:])(?<!\+)(?P<hour>\d{{1,2}})(?:\s?[:.]\s?(?P<minute>\d{{2}})(?!\d)|\s?h\s?(?P<french>\d{{2}})?(?![a-z\d])"
    rf"|\s?[{HOUR}](?:\s?(?P<asian>\d{{1,2}})\s?[分분]|\s?(?P<half>[半반]))?|\s?uhr(?:\s(?P<german>\d{{2}}))?)?"
)
AFTERNOON_BEFORE = re.compile(r"(下午|晚上|今晚|午后|午後|夜|中午|正午|傍晚|오후|저녁|밤)\s?$")
MORNING_BEFORE = re.compile(r"(上午|早上|早晨|清晨|凌晨|明早|午前|朝|오전|아침|새벽)(の|\s)?$")
AFTERNOON_AFTER = re.compile(
    r"^\s?(p\.?\s?m\b|petang|malam|tengah ?hari|de la tarde|de la noche|del mediodía|de l'après-midi|du soir|nachmittags|abends|mittags"
    r"|in the (afternoon|evening)|noon)"
)
MORNING_AFTER = re.compile(r"^\s?(a\.?\s?m\b|pagi|de la mañana|du matin|morgens|früh|in the morning)")
BEFORE_A_TIME = re.compile(
    r"(\bat|\buntil|\btill?|\bfrom|\bby|\bbefore|\bafter|\bsince|\bpukul|\bjam|\bum|\bbis|\bab|\bgegen|\bà|\bjusqu'à|\bdès|\blas?|\bhasta|\bdesde"
    r"|\band|\bto|-)\s?$"
)


def times(text: str) -> set[int]:
    """Every time of day that the text may mean, in minutes after midnight. "At 1" counts as 1:00 and as 13:00."""
    text = _chinese_hours(plain(text))
    found = set()
    for word in re.finditer(r"\b(noon|midday|mediodía|midi|mittag|tengah hari)\b|正午|中午(?!\d)|정오", text):
        found.add(720) if word else None
    if re.search(r"\b(midnight|medianoche|minuit|mitternacht|tengah malam)\b|午夜|半夜|자정", text):
        found.add(0)
    for match in CLOCK.finditer(text):
        before, after = text[: match.start()], text[match.end() :]
        hour = int(match["hour"])
        minute = int(match["minute"] or match["french"] or match["asian"] or match["german"] or (30 if match["half"] else 0))
        if hour > 24 or minute > 59:
            continue
        late = AFTERNOON_AFTER.search(after) or AFTERNOON_BEFORE.search(before)
        early = MORNING_AFTER.search(after) or MORNING_BEFORE.search(before)
        written_as_time = match.end() > match.end("hour") or late or early
        if not written_as_time and not BEFORE_A_TIME.search(before) and not re.match(r"\s?(o'clock|-)", after):
            continue
        if late and hour <= 12:
            hours = {hour % 12 + 12} | ({0} if hour == 12 and re.match(r"^\s?malam", after) else set())
        elif early and hour <= 12:
            hours = {hour % 12}
        else:
            hours = {hour % 24} | ({hour + 12} if 0 < hour < 12 else set())
        found |= {h * 60 + minute for h in hours}
    return found


def has(text: str, fact: str) -> bool:
    """One fact, or one of several alternatives that are separated by " | "."""
    return any(_has_one(text, one.strip()) for one in fact.split(" | "))


def _has_one(text: str, fact: str) -> bool:
    kind, _, value = fact.partition(":")
    if kind in ("code", "phone"):
        return has_digits(text, re.sub(r"\D", "", value))
    if kind == "price":
        return has_number(text, value)
    if kind == "time":
        hour, minute = value.split(":")
        return int(hour) * 60 + int(minute) in times(text)
    return plain(fact).strip() in plain(text)
