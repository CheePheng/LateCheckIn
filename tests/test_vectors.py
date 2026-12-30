"""The recorded vectors have to be the small model's own."""

import os
from pathlib import Path

import pytest

from nightdesk import vectors

FILE = Path(__file__).parent.parent / "recordings" / "vectors.jsonl"


def test_a_packed_vector_points_in_the_same_direction() -> None:
    vector = [0.3, -0.8, 0.02, 0.5]
    again = vectors.unpack(vectors.pack(vector))
    assert sum(x * x for x in again) == pytest.approx(1)
    assert _same_direction(vector, again) > 0.999


@pytest.mark.skipif("SMALL_MODEL" not in os.environ, reason="downloads the small model (67 MB)")
def test_the_recorded_vectors_are_the_ones_of_the_small_model() -> None:
    recorded = vectors.Recorded(FILE)
    some = sorted(recorded.packed)[::20]
    assert len(some) > 30
    for text, fresh in zip(some, vectors.live().embed(some), strict=True):
        assert _same_direction([float(x) for x in fresh], recorded.one(text)) > 0.995, text


def _same_direction(a: list[float], b: list[float]) -> float:
    length = (sum(x * x for x in a) * sum(x * x for x in b)) ** 0.5
    return sum(x * y for x, y in zip(a, b, strict=True)) / length
