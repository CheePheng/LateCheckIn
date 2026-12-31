"""The recordings must say exactly what the real model said, also when it said nothing."""

import json
from pathlib import Path

import httpx
import pytest

from nightdesk import model

FORM = {"type": "object", "properties": {"word": {"type": "string"}}}


def live(*says: str | int) -> model.Live:
    """A model server that gives these answers one after the other. A number is a failed call."""
    left = list(says)

    def answer(_: httpx.Request) -> httpx.Response:
        said = left.pop(0)
        if isinstance(said, int):
            return httpx.Response(said)
        return httpx.Response(200, json={"choices": [{"message": {"content": said}}]})

    ai = model.Live("http://model")
    ai.http = httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://model")
    return ai


async def test_a_recorded_answer_is_the_same_one_again(tmp_path: Path) -> None:
    file = tmp_path / "said.jsonl"
    recorder = model.Recorder(live('{"word": "Schlüssel"}'), file)
    first = await recorder.fill("test", "system", "user", FORM)
    assert await recorder.fill("test", "system", "user", FORM) == first == {"word": "Schlüssel"}
    assert len(file.read_text("utf-8").splitlines()) == 1

    replay = model.Recorded(model.load(file))
    assert await replay.fill("test", "system", "user", FORM) == first
    with pytest.raises(model.NotRecorded):
        await replay.fill("test", "system", "another question", FORM)


async def test_an_ai_that_never_gets_to_the_form_does_the_same_in_the_replay(tmp_path: Path) -> None:
    file = tmp_path / "said.jsonl"
    with pytest.raises(model.Lost):
        await model.Recorder(live("", "Let me think", '{"word":'), file).fill("test", "system", "user", FORM)
    assert json.loads(file.read_text("utf-8"))["answer"] is None
    with pytest.raises(model.Down):
        await model.Recorded(model.load(file)).fill("test", "system", "user", FORM)


async def test_a_server_that_fails_is_never_recorded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def no_waiting(_: float) -> None: ...

    monkeypatch.setattr(model.asyncio, "sleep", no_waiting)
    file = tmp_path / "said.jsonl"
    with pytest.raises(model.Down) as gone:
        await model.Recorder(live(503, 503, 503), file).fill("test", "system", "user", FORM)
    assert not isinstance(gone.value, model.Lost) and not file.exists()
    assert await model.Recorder(live(503, '{"word": "key"}'), file).fill("test", "system", "user", FORM) == {"word": "key"}


async def test_the_ai_sees_the_form_that_it_has_to_fill_in() -> None:
    """Without it, the AI planned a sentence of its own, and the server forced it into the name of some note."""
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content)["messages"][0]["content"])
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"word": "key"}'}}]})

    ai = model.Live("http://model")
    ai.http = httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://model")
    await ai.fill("choose again", "You look things up.", "user", FORM)
    assert asked == [f"You look things up.\n\n# Response Formats\n\n## choose_again\n\n{json.dumps(FORM)}"]
