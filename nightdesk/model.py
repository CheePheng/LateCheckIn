"""The AI. It only ever fills in forms, so what comes back always has the same shape."""

import asyncio
import hashlib
import json
import time
from pathlib import Path
from typing import Any, Protocol

import httpx


class Model(Protocol):
    async def fill(self, form: str, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]: ...


class Down(Exception):
    """The AI doesn't answer. The desk has to go on without it."""


class Lost(Down):
    """It thought for too long, three times in a row, and never got to the form."""


def key(system: str, user: str, schema: dict[str, Any]) -> str:
    """Everything that the AI was told, as one short number. The same question always has the same one."""
    everything = json.dumps([system, user, schema], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(everything.encode()).hexdigest()[:20]


def with_the_form(system: str, form: str, schema: dict[str, Any]) -> str:
    """The AI has to see the form. A server that only stops it from writing anything else isn't enough: then it plans one answer, and has to
    squeeze it into another one. This is how gpt-oss has learned it: https://developers.openai.com/cookbook/articles/openai-harmony"""
    return f"{system}\n\n# Response Formats\n\n## {form.replace(' ', '_')}\n\n{json.dumps(schema, ensure_ascii=False)}"


# Second looks happen seldom, and much depends on them. So the AI gets more time to think for them.
SLOWLY = {"look twice", "sort again", "where", "choose again", "compare"}


class Live:
    """Any server that speaks OpenAI's chat format and keeps to a JSON schema, such as llama.cpp."""

    def __init__(self, address: str, name: str = "gpt-oss-20b", effort: str = "low") -> None:
        self.http, self.name, self.effort = httpx.AsyncClient(base_url=address, timeout=120), name, effort
        self.tokens = 0

    async def fill(self, form: str, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        question = {
            "model": self.name,
            "messages": [{"role": "system", "content": with_the_form(system, form, schema)}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": form, "schema": schema, "strict": True}},
            "temperature": 0,
            "seed": 7,
            "max_tokens": 3000,
            "chat_template_kwargs": {"reasoning_effort": "medium" if form in SLOWLY else self.effort},
        }
        why = Down
        for again in range(3):
            try:
                answer = (await self.http.post("/v1/chat/completions", json=question)).raise_for_status().json()
                self.tokens += answer.get("usage", {}).get("completion_tokens", 0)
                filled: dict[str, Any] = json.loads(answer["choices"][0]["message"]["content"])
                return filled
            except httpx.HTTPError:
                why = Down
                await asyncio.sleep(2**again)
            except json.JSONDecodeError, TypeError:
                # It thought for too long. A little chance brings it onto another path.
                why = Lost
                question |= {"seed": 8 + again, "temperature": 0.3}
        raise why(form)


class Recorder:
    """Asks the real model and keeps its answers, so that everybody can replay them without a graphics card."""

    def __init__(self, live: Live, file: Path) -> None:
        self.live, self.file, self.kept = live, file, load(file)

    async def fill(self, form: str, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        number = key(system, user, schema)
        if number not in self.kept:
            began = time.perf_counter()
            try:
                answer: dict[str, Any] | None = await self.live.fill(form, system, user, schema)
            except Lost:
                answer = None
            self.kept[number] = {"key": number, "form": form, "seconds": round(time.perf_counter() - began, 2), "answer": answer}
            with self.file.open("a", encoding="utf-8", newline="\n") as out:
                out.write(json.dumps(self.kept[number], ensure_ascii=False) + "\n")
        return _said(self.kept[number])


class NotRecorded(LookupError):
    """Nobody has ever asked the real model this. Either the question or the desk has changed since the recording."""


class Recorded:
    """Gives the answers that the real model gave when it was asked the same thing. With the pace 1 they take as long as they once took, but
    never more than ten seconds. Once in a while the model has thought for much longer."""

    def __init__(self, answers: dict[str, dict[str, Any]], pace: float = 0) -> None:
        self.answers, self.pace = answers, pace

    async def fill(self, form: str, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        number = key(system, user, schema)
        if number not in self.answers:
            raise NotRecorded(f"{form} {number}: {user[-200:]}")
        if self.pace:
            await asyncio.sleep(min(self.answers[number]["seconds"] * self.pace, 10))
        return _said(self.answers[number])


class Silent:
    """An AI that is down."""

    async def fill(self, form: str, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        raise Down(form)


def _said(line: dict[str, Any]) -> dict[str, Any]:
    filled: dict[str, Any] | None = line["answer"]
    if filled is None:
        raise Lost(line["form"])
    return filled


def load(file: Path) -> dict[str, dict[str, Any]]:
    if not file.exists():
        return {}
    lines = (json.loads(line) for line in file.read_text("utf-8").splitlines() if line)
    return {line["key"]: line for line in lines}
