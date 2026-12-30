"""Calculates the vectors of all notes, and puts the notes into Milvus.

python -m nightdesk.notes vectors             after a change in the house books
python -m nightdesk.notes milvus [streets]    before the desk opens. A test can have many copies of the street.
"""

import asyncio
import os
import sys

from nightdesk import vectors
from nightdesk.book import WORLD, street, town

VECTORS = WORLD.parent / "recordings" / "vectors.jsonl"


async def main(what: str, streets: int = 1) -> None:
    notes = [*town(), *(note for branch in range(streets) for note in street(branch))]
    lines = sorted({note.line for note in notes})
    ready = vectors.Recorded(VECTORS, vectors.live() if what == "vectors" else None)
    found = dict(zip(lines, await ready.of(lines), strict=True))
    if what == "milvus":
        from nightdesk.milvus import Milvus

        Milvus(os.environ["MILVUS_URI"]).fill(notes, found)
    print(f"{len(notes)} notes with {len(lines)} different texts are ready.")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], *map(int, sys.argv[2:])))
