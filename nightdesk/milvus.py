"""The house books in Milvus. Every home has its own partition, so a search for one home never even looks at the notes of another one."""

import asyncio
from collections.abc import Iterable
from typing import Any

from pymilvus import DataType, MilvusClient

from nightdesk.book import TOWN, Note, Vector

NOTES = "notes"
HERE = "listing in {here}"  # Milvus takes a list only as a whole.
FIELDS = ["note", "listing", "about", "text", "secret"]


class Milvus:
    def __init__(self, uri: str) -> None:
        self.client = MilvusClient(uri)

    def fill(self, notes: list[Note], vectors: dict[str, Vector]) -> None:
        """Starts again with these notes."""
        size = len(next(iter(vectors.values())))
        if self.client.has_collection(NOTES):
            self.client.drop_collection(NOTES)
        schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=40)
        schema.add_field("listing", DataType.INT64, is_partition_key=True)
        schema.add_field("note", DataType.VARCHAR, max_length=20)
        schema.add_field("about", DataType.VARCHAR, max_length=80)
        schema.add_field("text", DataType.VARCHAR, max_length=2000)
        schema.add_field("secret", DataType.BOOL)
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=size)
        index = self.client.prepare_index_params()
        # A home has about twenty notes. Comparing all of them is exact, and no slower than an index that guesses.
        index.add_index("vector", index_type="FLAT", metric_type="COSINE")
        self.client.create_collection(NOTES, schema=schema, index_params=index, consistency_level="Strong")
        rows = [self._row(note, vectors[note.line]) for note in notes]
        for start in range(0, len(rows), 1000):
            self.client.insert(NOTES, rows[start : start + 1000])

    @staticmethod
    def _row(note: Note, vector: Vector) -> dict[str, Any]:
        content = {"note": note.id, "listing": note.listing, "about": note.about, "text": note.text, "secret": note.secret}
        return {"id": f"{note.listing}/{note.id}", "vector": list(vector)} | content

    @staticmethod
    def _note(row: dict[str, Any]) -> Note:
        return Note(row["note"], row["listing"], row["about"], row["text"], row["secret"])

    async def headings(self, listing: int | None) -> list[str]:
        rows = await asyncio.to_thread(self.client.query, NOTES, HERE, ["about"], filter_params=self._here(listing))
        return sorted({row["about"] for row in rows})

    async def heading(self, listing: int | None, about: str, secrets: bool) -> Note | None:
        rows: Iterable[dict[str, Any]] = await asyncio.to_thread(
            self.client.query, NOTES, f"{HERE} and about == {{about}}", FIELDS, filter_params=self._here(listing) | {"about": about}
        )
        return next((self._note(row).for_eyes(secrets) for row in rows), None)

    async def house(self, listing: int, secrets: bool) -> list[Note]:
        rows: Iterable[dict[str, Any]] = await asyncio.to_thread(
            self.client.query, NOTES, "listing == {home}", FIELDS, filter_params={"home": listing}
        )
        return sorted((self._note(row).for_eyes(secrets) for row in rows), key=lambda note: note.id)

    async def search(self, listing: int | None, vectors: list[Vector], secrets: bool, limit: int = 5) -> list[list[Note]]:
        found: Any = await asyncio.to_thread(
            self.client.search,
            NOTES,
            [list(vector) for vector in vectors],
            filter=HERE,
            filter_params=self._here(listing),
            limit=limit,
            output_fields=FIELDS,
        )
        return [[self._note(hit["entity"]).for_eyes(secrets) for hit in hits] for hits in found]

    @staticmethod
    def _here(listing: int | None) -> dict[str, Any]:
        return {"here": [TOWN if listing is None else listing, TOWN]}
