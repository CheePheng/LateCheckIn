"""Turns sentences into vectors, so that "Where can I put the car?" finds the note about parking."""

import base64
import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

NAME = "BAAI/bge-small-en-v1.5"


class NotRecorded(LookupError):
    """This text has no vector yet, and the small model isn't there to make one."""


class Vectors(Protocol):
    async def of(self, texts: list[str]) -> list[Sequence[float]]: ...


def pack(vector: Sequence[float]) -> str:
    """One byte for each number. That is exact enough, and four times smaller."""
    largest = max(abs(x) for x in vector)
    return base64.b64encode(bytes(round(x / largest * 127) & 0xFF for x in vector)).decode()


def unpack(packed: str) -> list[float]:
    """The same direction again, with the length 1."""
    raw = [byte - 256 if byte > 127 else byte for byte in base64.b64decode(packed)]
    length = math.sqrt(sum(x * x for x in raw))
    return [x / length for x in raw]


class Recorded:
    """Vectors that were calculated before. If the small model is there, too, it calculates the missing ones."""

    def __init__(self, file: Path, live: Any = None) -> None:
        self.file, self.live = file, live
        lines = file.read_text("utf-8").splitlines() if file.exists() else []
        self.packed: dict[str, str] = {line["text"]: line["vector"] for line in map(json.loads, lines)}
        self.ready: dict[str, list[float]] = {}

    async def of(self, texts: list[str]) -> list[Sequence[float]]:
        return [self.one(text) for text in texts]

    def one(self, text: str) -> list[float]:
        if text not in self.packed:
            if self.live is None:
                raise NotRecorded(text)
            self.packed[text] = pack([float(x) for x in next(iter(self.live.embed([text])))])
            with self.file.open("a", encoding="utf-8", newline="\n") as out:
                out.write(json.dumps({"text": text, "vector": self.packed[text]}, ensure_ascii=False) + "\n")
        if text not in self.ready:
            self.ready[text] = unpack(self.packed[text])
        return self.ready[text]


def live() -> Any:
    """The small model itself. It runs on a normal processor."""
    from fastembed import TextEmbedding

    return TextEmbedding(NAME, threads=4)
