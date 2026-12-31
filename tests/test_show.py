"""The desk behind the page. Whoever pulls the plug, at whatever moment, finds the same night when somebody takes over."""

import asyncio
import json
from typing import Any

import pytest

from nightdesk import show
from nightdesk.model import Recorded, load
from nightdesk.vectors import Recorded as RecordedVectors

ANSWERS = load(show.RECORDINGS / "desk-scenes.jsonl")
VECTORS = RecordedVectors(show.RECORDINGS / "vectors.jsonl")


async def play(scene: dict[str, Any], cut: int = 0) -> tuple[str, str, list[dict[str, Any]], list[str]]:
    """Plays one situation and pulls the plug after so many lines. Says how that ended, how the whole night ended, and what was told."""
    here = show.Show(Recorded(ANSWERS), VECTORS, time_to_read=0.005)
    await here.begin(scene)
    lines: list[dict[str, Any]] = []

    def tell(line: str) -> None:
        lines.append(json.loads(line))
        if len(lines) == cut:
            asyncio.get_running_loop().call_soon(here.pull_the_plug)

    first = ended = await here.answer(tell)
    if ended == "dead":
        ended = await here.go_on(tell)
    return first, ended, lines, here.desk.replies(here.conversation, here.message)


def logbook(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What stands in the logbook on the page: a line that is told again isn't written down twice."""
    written: list[dict[str, Any]] = []
    for line in lines:
        if "log" in line and not (line.get("again") and line["log"] in written):
            written.append(line["log"])
    return sorted(written, key=str)


@pytest.mark.parametrize("name", ["empty-box", "gas", "not-in-the-book", "power-cut"])
def test_nobody_loses_a_line_or_reads_one_twice(name: str) -> None:
    async def every_moment() -> None:
        _, end, whole, replies = await play(show.SCENES[name])
        last = max(number for number, line in enumerate(whole) if "log" in line)
        cuts = range(1, last + 1)
        for cut, (first, ended, lines, said) in zip(cuts, await asyncio.gather(*(play(show.SCENES[name], c) for c in cuts)), strict=True):
            assert first == "dead", f"The plug was pulled after line {cut}, and nothing happened."
            assert (ended, said) == (end, replies), cut
            assert logbook(lines) == logbook(whole), cut

    asyncio.run(every_moment())
