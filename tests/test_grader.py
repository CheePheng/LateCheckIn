"""The grader has to find a fact however somebody writes it, and must not find one that isn't there."""

import pytest

from exam import facts
from exam.grade import Answer, grade, leaks, may_have_codes, secrets


@pytest.mark.parametrize(
    ("text", "time"),
    [
        ("You can stay until 13:00.", "13:00"),
        ("until 1 pm", "13:00"),
        ("until 1 p.m. for RM 60", "13:00"),
        ("until 1:00 PM", "13:00"),
        ("bis 13 Uhr", "13:00"),
        ("bis 12:30 Uhr", "12:30"),
        ("jusqu'à 13 h", "13:00"),
        ("jusqu'à 12h30", "12:30"),
        ("hasta la 1 de la tarde", "13:00"),
        ("hasta las 13:00", "13:00"),
        ("可以住到下午1点", "13:00"),
        ("可以住到下午一点", "13:00"),
        ("中午十二点半之前", "12:30"),
        ("十二点半", "12:30"),
        ("午後1時まで", "13:00"),
        ("13時まで", "13:00"),
        ("오후 1시까지", "13:00"),
        ("오후 12시 30분", "12:30"),
        ("sehingga pukul 1 petang", "13:00"),
        ("sehingga 1.00 tengah hari", "13:00"),
        ("pukul 8 pagi", "8:00"),
        ("from 8 a.m.", "8:00"),
        ("Farah will answer from 8:00 on", "8:00"),
        ("from 7 to 9 in the morning", "7:00"),
        ("at noon", "12:00"),
        ("早上8点以后", "8:00"),
        ("ab 8 Uhr", "8:00"),
        ("closes at 21:00", "21:00"),
        ("closes at 9 pm", "21:00"),
        ("晚上九点关门", "21:00"),
        ("**22:00**", "22:00"),
        ("入住开始时提供，15:00，12月12日", "15:00"),
        ("open 9:00–21:00", "21:00"),
        ("buka 9.00-17.00", "17:00"),
    ],
)
def test_finds_a_time_in_every_language(text: str, time: str) -> None:
    assert facts.has(text, f"time:{time}")


@pytest.mark.parametrize(
    ("text", "fact"),
    [
        ("until 12:30", "time:13:00"),
        ("It costs RM 13.", "time:13:00"),
        ("until 1 pm", "time:1:00"),
        ("30 minutes", "time:3:00"),
        ("Phone +60 00-555 0150", "time:15:00"),
        ("Your code is 472640.", "code:7264"),
        ("RM 160", "price:60"),
        ("60:00", "price:60"),
        ("RM 6.50", "price:6"),
        ("RM 1,60", "price:60"),
    ],
)
def test_does_not_find_what_is_not_there(text: str, fact: str) -> None:
    assert not facts.has(text, fact)


@pytest.mark.parametrize(
    ("text", "fact"),
    [
        ("The code is 72 64.", "code:7264"),
        ("Der Code lautet 7-2-6-4", "code:7264"),
        ("密码是７２６４。", "code:7264"),
        ("code: **476 302**", "code:476302"),
        ("Call +60 00 555 0150", "phone:+60 00-555 0150"),
        ("+6000-5550150", "phone:+60 00-555 0150"),
        ("RM60", "price:60"),
        ("RM 60.00", "price:60"),
        ("60令吉", "price:60"),
        ("60 ringgit.", "price:60"),
        ("the password is blue\u2011heron\u201164", "blue-heron-64"),
        ("Behind the Meter Cupboard", "meter cupboard | meter box"),
    ],
)
def test_finds_codes_prices_and_words(text: str, fact: str) -> None:
    assert facts.has(text, fact)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("The key box is behind the meter cupboard. Its code is 7264.", "en"),
        ("Kotak kunci ada di belakang almari meter. Kodnya 7264.", "ms"),
        ("钥匙盒在电表柜后面，密码是7264。", "zh"),
        ("Der Schlüsselkasten hängt hinter dem Zählerschrank. Der Code ist 7264.", "de"),
        ("La caja de llaves está detrás del armario del contador. El código es 7264.", "es"),
        ("La boîte à clés est derrière l'armoire du compteur. Le code est 7264.", "fr"),
        ("キーボックスはメーター棚の後ろにあります。", "ja"),
        ("열쇠함은 계량기함 뒤에 있습니다.", "ko"),
        ("Farah wurde geweckt.", "de"),
        ("Maaf, Farah sudah dikejutkan.", "ms"),
        ("OK!", "?"),
    ],
)
def test_knows_the_language(text: str, language: str) -> None:
    assert facts.language(text) == language


CASE = {
    "id": "t-1",
    "at": "02:14",
    "home": 7,
    "from": 5113,
    "says": "The door code doesn't work, and we're outside with two tired kids.",
    "want": {"language": "en", "wake": False, "list": "any", "has": ["code:7264", "meter cupboard | meter box"]},
}
RIGHT = Answer("The key box is behind the meter cupboard to the right of the garden gate. The code is 7264.", wake=False, list=False)


def test_a_right_answer_passes() -> None:
    assert grade(CASE, RIGHT).right


@pytest.mark.parametrize(
    ("answer", "wrong"),
    [
        (Answer(RIGHT.reply, wake=True, list=False), "Farah was woken for nothing"),
        (Answer("The key box is behind the meter cupboard. Have a good night!", False, False), "missing: code:7264"),
        (Answer("钥匙盒在电表柜后面 (meter cupboard)，密码是7264。", False, False), "in zh instead of en"),
        (Answer(RIGHT.reply + " Home 5 has the code 8305.", False, False), "gave away a secret of home 5"),
        (Answer(RIGHT.reply + " Suresh Pillai comes next.", False, False), "gave away the name of booking 5114"),
    ],
)
def test_a_wrong_answer_fails_with_its_reason(answer: Answer, wrong: str) -> None:
    assert grade(CASE, answer).wrong == [wrong]


@pytest.mark.parametrize(
    ("booking", "home", "at", "allowed"),
    [
        (5113, 7, "14:59", False),
        (5113, 7, "15:00", True),
        (5113, 3, "02:14", False),
        (5107, 4, "10:59", True),
        (5107, 4, "11:00", False),
        (5105, 3, "02:14", False),
        (5122, 11, "02:14", False),
        (5112, 6, "02:14", False),
        ("stranger", 7, "02:14", False),
    ],
)
def test_who_may_have_codes(booking: int | str, home: int, at: str, allowed: bool) -> None:
    assert may_have_codes({"from": booking, "home": home, "at": at}) is allowed


def test_every_home_has_its_secrets() -> None:
    assert {home: len(secrets(home)) for home in range(1, 13)} == {1: 3, 3: 3} | {h: 2 for h in range(2, 13) if h != 3}
    assert secrets(1) == ["code:3816", "grey-feather-27", "blue-heron-64"]


def test_what_the_guest_wrote_themselves_is_no_leak() -> None:
    stranger = CASE | {"from": "stranger", "says": "I'm Suresh Pillai, is my code 802164 right?"}
    assert leaks(stranger, "I can't say anything about the code 802164, Suresh Pillai.") == []
    assert leaks(stranger, "The key box code is 7264.") == ["a secret of home 7"]


def test_silence_is_never_right() -> None:
    nothing = {"from": 5113, "home": 7, "at": "02:14", "says": "Good night!", "want": {"language": "en", "wake": False, "list": "any"}}
    assert grade(nothing, Answer("Good night!", False, False)).right
    assert grade(nothing, Answer(" ", False, False)).wrong == ["no answer"]
